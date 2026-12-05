"""
apps/remesas/views.py
Ubicación: Miami305/apps/remesas/views.py

DESCRIPCIÓN:
API del módulo Remesas (envío de dinero Miami -> Holguín).

  GET  /api/remesas/                       -> listado (filtros: estado, search)
  POST /api/remesas/                       -> registrar solicitud (calcula costo)
  GET  /api/remesas/pendientes/            -> cola de Operaciones Destino ('pagada')
  GET  /api/remesas/<id>/                  -> detalle
  PUT/PATCH /api/remesas/<id>/             -> editar (Miami; recalcula costos)
  GET  /api/remesas/<id>/factura/          -> factura PDF de la remesa
  POST /api/remesas/<id>/confirmar-pago/   -> confirma el pago (pasa a 'pagada',
                                              notifica a holguin + mensajeros)
  POST /api/remesas/<id>/entregar/         -> entrega con foto estampada
  POST /api/remesas/<id>/cancelar/         -> cancelación
  GET/PUT /api/remesas/config/             -> % de envío (solo administración)

La confirmación del pago deja la remesa 'pagada' (visible en Operaciones
Destino) y envía notificación a todo el personal de destino.
"""
import logging
import re
from decimal import Decimal

from django.core.files.base import ContentFile
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.models import Cliente, Destinatario
from apps.core.permissions.roles import ROLES_DESTINO, requiere_rol
from apps.notificaciones.services import notificar, notificar_a_roles
from services.marca_agua_service import estampar_constancia

from apps.core.models import ConfigTasaToque, HistorialTasaToque

from .models import ConfigRemesas, Remesa

logger = logging.getLogger(__name__)

# Personal de Miami que gestiona remesas (solicita, cobra, configura)
ROLES_GESTION = ('admin', 'supervisor', 'empleado')


def _remesa_json(r, completo=True):
    data = {
        'id': r.id,
        'codigo': r.codigo,
        'estado': r.estado,
        'estado_display': r.get_estado_display(),
        'monto_usd': str(r.monto_usd),
        'porcentaje_envio': str(r.porcentaje_envio),
        'costo_envio_usd': str(r.costo_envio_usd),
        'total_cobrado_usd': str(r.total_cobrado_usd),
        'moneda_entrega': r.moneda_entrega,
        'moneda_entrega_display': r.get_moneda_entrega_display(),
        'tasa_toque': str(r.tasa_toque) if r.tasa_toque is not None else None,
        'monto_entregado_mn': str(r.monto_entregado_mn) if r.monto_entregado_mn is not None else None,
        'metodo_pago': r.metodo_pago,
        'referencia_pago': r.referencia_pago,
        'cliente': {
            'id': r.cliente_id,
            'nombre_completo': r.cliente.nombre_completo,
            'telefono': r.cliente.telefono,
        },
        'destinatario': {
            'id': r.destinatario_id,
            'nombre_completo': r.destinatario.nombre_completo,
            'ci': r.destinatario.ci,
            'domicilio_exacto': r.destinatario.domicilio_exacto,
            'telefono': r.destinatario.telefono,
            'telefono2': r.destinatario.telefono2,
            'reparto': r.destinatario.reparto,
            'reparto_display': r.destinatario.get_reparto_display(),
            'municipio': r.destinatario.municipio,
            'municipio_display': r.destinatario.get_municipio_display(),
            'provincia': r.destinatario.provincia,
            'provincia_display': r.destinatario.get_provincia_display(),
            'latitud': str(r.destinatario.latitud or ''),
            'longitud': str(r.destinatario.longitud or ''),
            'referencias': r.destinatario.referencias,
        },
        'fecha_creacion': r.fecha_creacion.isoformat(),
        'fecha_entrega': r.fecha_entrega.isoformat() if r.fecha_entrega else None,
    }
    if completo:
        data['foto_entrega'] = r.foto_entrega.url if r.foto_entrega else None
        data['observacion_entrega'] = r.observacion_entrega
    return data


def _clientes_search_json(qs):
    return [{
        'id': c.id,
        'nombre_completo': c.nombre_completo,
        'telefono': c.telefono,
        'domicilio': c.domicilio,
    } for c in qs]


# ==========================================
# Listado + creación de solicitudes
# ==========================================

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def remesas(request):
    if request.method == 'GET':
        qs = Remesa.objects.select_related(
            'cliente', 'destinatario', 'entregada_por').all()
        estado = request.GET.get('estado')
        if estado:
            qs = qs.filter(estado=estado)
        search = (request.GET.get('search') or '').strip()
        if search:
            from django.db.models import Q
            qs = qs.filter(
                Q(codigo__icontains=search)
                | Q(cliente__nombre_completo__icontains=search)
                | Q(destinatario__nombre_completo__icontains=search)
            )
        # Rango de fechas (para Registros y Reportes)
        desde = request.GET.get('desde')
        hasta = request.GET.get('hasta')
        if desde:
            qs = qs.filter(fecha_creacion__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha_creacion__date__lte=hasta)
        limite = min(int(request.GET.get('limite') or 200), 1000)
        return Response({
            'resultados': [_remesa_json(r) for r in qs[:limite]],
            'total': qs.count(),
            'porcentaje_envio': str(ConfigRemesas.obtener().porcentaje_envio),
            'tasa_toque': str(ConfigTasaToque.obtener().tasa),
        })

    # POST: registrar la solicitud (personal de Miami)
    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or roles & set(ROLES_GESTION)):
        return Response({'error': 'Solo el personal de Miami puede registrar remesas.'},
                        status=403)

    datos = request.data or {}
    cliente_id = datos.get('cliente_id')
    destinatario_id = datos.get('destinatario_id')
    try:
        monto = Decimal(str(datos.get('monto_usd') or '0'))
    except Exception:
        return Response({'error': 'Monto inválido'}, status=400)
    if monto <= 0:
        return Response({'error': 'El monto a enviar debe ser mayor que cero.'}, status=400)

    try:
        cliente = Cliente.objects.get(id=cliente_id) if cliente_id else None
        destinatario = Destinatario.objects.get(id=destinatario_id) if destinatario_id else None
        if not cliente or not destinatario:
            return Response({'error': 'Cliente y destinatario son obligatorios.'}, status=400)
    except (Cliente.DoesNotExist, Destinatario.DoesNotExist):
        return Response({'error': 'Cliente o destinatario inexistente.'}, status=400)

    # Moneda de entrega: USD (por defecto) o MN con la tasa elToque vigente
    moneda_entrega = (datos.get('moneda_entrega') or 'usd').strip().lower()
    if moneda_entrega not in ('usd', 'mn'):
        return Response({'error': 'Moneda de entrega inválida (usd o mn).'}, status=400)

    remesa = Remesa(
        cliente=cliente,
        destinatario=destinatario,
        monto_usd=monto,
        moneda_entrega=moneda_entrega,
        metodo_pago=datos.get('metodo_pago') or '',
        referencia_pago=(datos.get('referencia_pago') or '')[:100],
        solicitada_por=request.user if request.user.is_authenticated else None,
    )
    try:
        remesa.calcular()          # % y comisión ANTES de validar (full_clean exige los campos)
        remesa.full_clean()
        remesa.save()
    except Exception as e:
        return Response({'error': str(e)}, status=400)

    return Response({
        'message': f'Remesa {remesa.codigo} registrada. Confirme el pago para activar la entrega.',
        'remesa': _remesa_json(remesa),
    }, status=201)


# ==========================================
# Detalle + edición (Miami)
# ==========================================

@api_view(['GET', 'PUT', 'PATCH'])
@permission_classes([IsAuthenticated])
def remesa_detalle(request, remesa_id):
    remesa = get_object_or_404(Remesa, id=remesa_id)

    if request.method == 'GET':
        return Response(_remesa_json(remesa))

    # EDICIÓN (solo personal de Miami; no entregadas ni canceladas)
    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or roles & set(ROLES_GESTION)):
        return Response({'error': 'Solo el personal de Miami puede editar remesas.'}, status=403)
    if remesa.estado == 'entregada':
        return Response({'error': 'No se puede editar una remesa ya entregada.'}, status=409)

    datos = request.data or {}
    if 'monto_usd' in datos:
        try:
            monto = Decimal(str(datos.get('monto_usd') or '0'))
        except Exception:
            return Response({'error': 'Monto inválido'}, status=400)
        if monto <= 0:
            return Response({'error': 'El monto debe ser mayor que cero.'}, status=400)
        remesa.monto_usd = monto
    if 'moneda_entrega' in datos:
        moneda = (datos.get('moneda_entrega') or 'usd').strip().lower()
        if moneda not in ('usd', 'mn'):
            return Response({'error': 'Moneda de entrega inválida (usd o mn).'}, status=400)
        remesa.moneda_entrega = moneda
    if 'metodo_pago' in datos:
        remesa.metodo_pago = (datos.get('metodo_pago') or '')[:15]
    if 'referencia_pago' in datos:
        remesa.referencia_pago = (datos.get('referencia_pago') or '')[:100]
    # Cambio de destinatario (opcional)
    if datos.get('destinatario_id'):
        try:
            remesa.destinatario = Destinatario.objects.get(id=datos['destinatario_id'])
        except Destinatario.DoesNotExist:
            return Response({'error': 'Destinatario inexistente.'}, status=400)

    try:
        remesa.calcular()          # recalcula %, comisión y total con el nuevo monto
        remesa.full_clean()
        remesa.save()
    except Exception as e:
        return Response({'error': str(e)}, status=400)

    return Response({'message': f'Remesa {remesa.codigo} actualizada.',
                     'remesa': _remesa_json(remesa)})


# ==========================================
# Factura PDF de la remesa
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def factura_remesa(request, remesa_id):
    """Factura PDF de la remesa (mismo diseño Miami305 que los paquetes)."""
    from django.http import HttpResponse
    from services.factura_service import FacturaService

    remesa = get_object_or_404(Remesa, id=remesa_id)
    try:
        pdf_bytes = FacturaService().generar_factura_remesa(remesa)
    except Exception as e:
        logger.error('Error al generar la factura de %s: %s', remesa.codigo, e)
        return HttpResponse(f'Error: {e}', status=500)
    nombre = re.sub(r'[^a-zA-Z0-9._-]', '_', f"{remesa.codigo}_{remesa.destinatario.nombre_completo}")
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="{nombre[:80]}.pdf"'
    return response


# ==========================================
# Confirmación de pago -> 'pagada' + notificación
# ==========================================

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirmar_pago(request, remesa_id):
    try:
        remesa = Remesa.objects.select_related('cliente', 'destinatario').get(id=remesa_id)
    except Remesa.DoesNotExist:
        return Response({'error': 'Remesa no encontrada'}, status=404)

    if remesa.estado not in ('solicitada', 'cancelada'):
        return Response({'error': f'La remesa ya está {remesa.get_estado_display()}'}, status=409)

    datos = request.data or {}
    remesa.metodo_pago = datos.get('metodo_pago') or remesa.metodo_pago or 'efectivo'
    remesa.referencia_pago = (datos.get('referencia_pago') or remesa.referencia_pago or '')[:100]
    remesa.estado = 'pagada'
    remesa.fecha_confirmacion = timezone.now()
    remesa.confirmada_por = request.user if request.user.is_authenticated else None
    # Entrega en MN: se fija la TASA elToque VIGENTE al momento de confirmar
    # el pago y se calcula el monto en MN a entregar (monto_usd × tasa).
    if remesa.moneda_entrega == 'mn':
        tasa = Remesa.tasa_toque_actual()
        try:
            tasa_manual = Decimal(str(datos.get('tasa_toque') or ''))
            if tasa_manual > 0:
                tasa = tasa_manual
        except Exception:
            pass
        remesa.tasa_toque = tasa
    remesa.save()

    remesa_json = _remesa_json(remesa)
    titulo = f'💵 Remesa {remesa.codigo} por entregar'
    mensaje = (
        f'{remesa.destinatario.nombre_completo} ({remesa.destinatario.get_reparto_display()}) '
        f'debe recibir {remesa.monto_usd}$ de {remesa.cliente.nombre_completo}. '
    )
    if remesa.moneda_entrega == 'mn' and remesa.monto_entregado_mn:
        mensaje += (f'ENTREGA EN MN: {remesa.monto_entregado_mn} CUP '
                    f'(tasa elToque {remesa.tasa_toque}). ')
    mensaje += 'Entregue con foto de constancia.'
    creadas = notificar_a_roles(
        {'holguin', 'mensajero'}, titulo, mensaje,
        tipo='remesa', url='/holguin', datos={'remesa_id': remesa.id},
    )

    return Response({
        'message': f'Pago de {remesa.codigo} confirmado. Notificaciones enviadas: {creadas}.',
        'remesa': remesa_json,
        'notificaciones': creadas,
    })


# ==========================================
# Cola para Operaciones Destino
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def remesas_pendientes(request):
    """
    Remesas 'pagada' (por entregar) para el personal de destino, con su
    histórico de entregadas del día. Solo holguin, mensajeros y admin.
    """
    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or roles & set(ROLES_DESTINO)):
        return Response({'error': 'Solo personal de destino y administración.'}, status=403)

    por_entregar = Remesa.objects.filter(estado='pagada').select_related(
        'cliente', 'destinatario')
    # Fecha LOCAL (no UTC): el lookup __date compara en la zona activa y, si
    # se usara timezone.now().date(), las entregas de la noche (20:00–24:00
    # en Cuba) desaparecerían de "entregadas de hoy".
    hoy = timezone.localdate()
    entregadas_hoy = Remesa.objects.filter(
        estado='entregada', fecha_entrega__date=hoy).select_related(
        'cliente', 'destinatario', 'entregada_por')

    return Response({
        'por_entregar': [_remesa_json(r) for r in por_entregar],
        'entregadas_hoy': [_remesa_json(r) for r in entregadas_hoy[:50]],
        'total_por_entregar': por_entregar.count(),
    })


# ==========================================
# Entrega con foto estampada
# ==========================================

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def entregar_remesa(request, remesa_id):
    """
    Entrega de la remesa al destinatario con foto de evidencia estampada
    (remesa, destinatario, fecha/hora). multipart/form-data:
      { foto: File, observacion?: str, latitud?: str, longitud?: str }
    """
    try:
        remesa = Remesa.objects.select_related('cliente', 'destinatario').get(id=remesa_id)
    except Remesa.DoesNotExist:
        return Response({'error': 'Remesa no encontrada'}, status=404)

    if remesa.estado != 'pagada':
        return Response({'error': f'Solo se entregan remesas pagadas '
                                  f'(estado actual: {remesa.get_estado_display()})'}, status=409)

    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or roles & set(ROLES_DESTINO)):
        return Response({'error': 'Solo el personal de destino puede entregar remesas.'},
                        status=403)

    foto = request.FILES.get('foto') or request.FILES.get('foto_entrega')
    if not foto:
        return Response({'error': 'La foto de constancia de entrega es obligatoria.'},
                        status=400)

    momento = timezone.now()
    try:
        imagen_estampada = estampar_constancia(
            foto.read(),
            momento=momento,
            codigo_paquete=remesa.codigo,
            destinatario_nombre=remesa.destinatario.nombre_completo,
        )
    except Exception as e:
        logger.error('No se pudo estampar la constancia de %s: %s', remesa.codigo, e)
        return Response({'error': f'No se pudo estampar la foto: {e}'}, status=400)

    remesa.estado = 'entregada'
    remesa.fecha_entrega = momento
    remesa.entregada_por = request.user
    remesa.observacion_entrega = (request.data.get('observacion')
                                  or 'Entregada al destinatario con constancia fotográfica')
    remesa.save()

    nombre_archivo = f"entrega_{remesa.codigo}_{momento.strftime('%Y%m%d_%H%M%S')}.jpg"
    remesa.foto_entrega.save(nombre_archivo, ContentFile(imagen_estampada), save=True)

    # Aviso a quien confirmó el pago: la remesa ya llegó a su destinatario
    if remesa.confirmada_por:
        notificar(
            remesa.confirmada_por,
            f'✅ Remesa {remesa.codigo} entregada',
            (f'{remesa.destinatario.nombre_completo} recibió {remesa.monto_usd}$. '
             f'Entregada por {request.user.username}.'),
            tipo='remesa', url='/remesas', datos={'remesa_id': remesa.id},
        )

    return Response({
        'message': f'Remesa {remesa.codigo} entregada. Constancia fotográfica estampada.',
        'remesa': _remesa_json(remesa),
    })


# ==========================================
# Cancelación
# ==========================================

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cancelar_remesa(request, remesa_id):
    try:
        remesa = Remesa.objects.get(id=remesa_id)
    except Remesa.DoesNotExist:
        return Response({'error': 'Remesa no encontrada'}, status=404)
    if remesa.estado == 'entregada':
        return Response({'error': 'No se puede cancelar una remesa ya entregada.'}, status=409)
    remesa.estado = 'cancelada'
    remesa.save()
    return Response({'message': f'Remesa {remesa.codigo} cancelada.',
                     'remesa': _remesa_json(remesa)})


# ==========================================
# Configuración del % de envío (administración)
# ==========================================

@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated])
def tasa_toque_config(request):
    """
    Tasa informal USD→MN de elToque: GET para todos; PUT solo administración.
    Con ella se calculan las remesas entregadas en Moneda Nacional.

    Cada cambio se registra en HistorialTasaToque (fecha, usuario y variación
    respecto a la anterior), que alimenta la gráfica de la configuración.
    """
    config = ConfigTasaToque.obtener()
    if request.method == 'GET':
        return Response({
            'tasa': str(config.tasa),
            'actualizado': config.actualizado.isoformat(),
            'historial': [
                {'id': h.id, 'tasa': str(h.tasa),
                 'variacion': str(h.variacion) if h.variacion is not None else None,
                 'fecha': h.fecha.isoformat()}
                for h in HistorialTasaToque.objects.all()[:60]
            ],
        })

    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or 'admin' in roles or 'supervisor' in roles):
        return Response({'error': 'Solo administración puede cambiar la tasa elToque.'},
                        status=403)
    try:
        valor = Decimal(str(request.data.get('tasa')))
        if valor <= 0:
            raise ValueError
    except Exception:
        return Response({'error': 'Tasa inválida (mayor que cero).'}, status=400)
    config.tasa = valor
    config.save()
    anterior = (HistorialTasaToque.objects
                .order_by('-fecha').values_list('tasa', flat=True).first())
    variacion = (valor - anterior) if anterior is not None else None
    HistorialTasaToque.objects.create(
        tasa=valor,
        variacion=variacion,
        registrado_por=request.user if request.user.is_authenticated else None,
    )
    return Response({'message': f'Tasa elToque actualizada: 1 USD = {valor} MN.',
                     'tasa': str(config.tasa)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def tasa_toque_sincronizar(request):
    """
    Sincroniza la tasa elToque desde https://eltoque.com/tasas-de-cambio-cuba
    (solo administración). Registra el historial si la tasa cambió.
    """
    from services.tasa_toque_service import sincronizar_tasa
    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or 'admin' in roles or 'supervisor' in roles):
        return Response({'error': 'Solo administración puede sincronizar la tasa elToque.'},
                        status=403)
    resultado = sincronizar_tasa(usuario=request.user)
    if not resultado.get('ok'):
        return Response({'error': resultado.get('error', 'No se pudo sincronizar.')}, status=502)
    return Response(resultado)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tasa_toque_historial(request):
    """
    Histórico de tasas elToque registradas (más reciente primero), con la
    variación respecto a la anterior. Limit: 500 registros.
    """
    registros = HistorialTasaToque.objects.all()[:500]
    return Response([
        {
            'id': h.id,
            'tasa': str(h.tasa),
            'variacion': str(h.variacion) if h.variacion is not None else None,
            'fuente': h.fuente,
            'registrado_por': (h.registrado_por.get_full_name()
                               or h.registrado_por.username)
                              if h.registrado_por else None,
            'fecha': h.fecha.isoformat(),
        }
        for h in registros
    ])


@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated])
def remesas_config(request):
    config = ConfigRemesas.obtener()
    if request.method == 'GET':
        return Response({'porcentaje_envio': str(config.porcentaje_envio),
                         'tasa_toque': str(ConfigTasaToque.obtener().tasa),
                         'actualizado': config.actualizado.isoformat()})

    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or 'admin' in roles or 'supervisor' in roles):
        return Response({'error': 'Solo administración puede cambiar el costo de envío.'},
                        status=403)
    try:
        valor = Decimal(str(request.data.get('porcentaje_envio')))
        if not (0 <= valor <= 100):
            raise ValueError
    except Exception:
        return Response({'error': 'Porcentaje inválido (0 a 100).'}, status=400)
    config.porcentaje_envio = valor
    config.save()
    return Response({'message': f'Costo de envío actualizado a {valor}%.',
                     'porcentaje_envio': str(config.porcentaje_envio)})


# ==========================================
# Búsqueda de clientes (selector de la página)
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def remesas_mapa(request):
    """
    Puntos de las remesas por entregar para el Mapa de Destinatarios:
    destinatarios con remesa 'pagada' (pendiente de entrega).
    """
    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or roles & set(ROLES_DESTINO)):
        return Response({'error': 'Solo personal de destino y administración.'}, status=403)

    d = Destinatario.objects.filter(
        remesas__estado='pagada',
        latitud__isnull=False,
    ).distinct().select_related('cliente')

    return Response([
        {
            'id': x.id,
            'nombre_completo': x.nombre_completo,
            'domicilio_exacto': x.domicilio_exacto,
            'reparto': x.reparto,
            'reparto_display': x.get_reparto_display(),
            'municipio_display': x.get_municipio_display(),
            'telefono': x.telefono,
            'telefono2': x.telefono2,
            'latitud': str(x.latitud),
            'longitud': str(x.longitud),
            'modulos': ['remesa'],
            'remesas_pendientes': x.remesas.filter(estado='pagada').count(),
        }
        for x in d
    ])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def clientes_remesas(request):
    search = (request.GET.get('search') or '').strip()
    qs = Cliente.objects.filter(activo=True)
    if search:
        from django.db.models import Q
        qs = qs.filter(Q(nombre_completo__icontains=search)
                       | Q(telefono__icontains=search))
    return Response({'resultados': _clientes_search_json(qs.order_by('nombre_completo')[:20])})
