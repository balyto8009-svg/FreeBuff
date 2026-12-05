"""
apps/core/views/holguin_views.py
Ubicación: Miami305/apps/core/views/holguin_views.py

DESCRIPCIÓN:
Vistas del flujo operativo de la Sede Holguín:
1. Confección de bultos (código imprimible, foto documental, herencia del código).
2. Recepción/desembalaje del bulto al llegar el vuelo del aeropuerto.
3. Clasificación de paquetes pendientes por reparto para agilizar entregas.
4. Registro de entrega con constancia fotográfica estampada (marca de agua).
"""
import json
import logging
import re

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from datetime import datetime, time, timedelta

from apps.core.models import Paquete, Envio, PaqueteEnvio
from apps.remesas.models import Remesa
from apps.core.permissions.roles import (
    ROLES_DESTINO,
    ROLES_LECTURA_PAQUETES,
    ROLES_MIAMI,
    roles_de,
    requiere_rol,
)
from apps.tracking.models import EventoTracking
from django.contrib.auth import get_user_model


def _hora_am_pm(valor):
    """Hora local en formato 12 h con a. m./p. m. (misma grafía que la UI).

    El feed de Registros (cambios de estado / entregas del día) muestra la
    hora en am/pm como el resto de la aplicación.
    """
    texto = timezone.localtime(valor).strftime('%I:%M %p').lower()
    texto = texto.replace('am', 'a. m.').replace('pm', 'p. m.')
    return texto.lstrip('0')

User = get_user_model()
from services.codigo_service import CodigoService
from services.marca_agua_service import estampar_constancia

logger = logging.getLogger(__name__)

# Peso recomendado por bulto para las frecuencias aéreas semanales
PESO_OBJETIVO_BULTO_KG = 50


def _entrega_estimada_desde(envio, momento_recepcion, paquete):
    """
    Fecha estimada de entrega de un paquete del bulto, según la regla del
    negocio:
      llegada a la sede = salida del vuelo + duración del vuelo (min)
                          + 3 h (aeropuerto y carretera hasta Holguín)
    y desde esa llegada: hasta 2 días naturales si el destinatario es de
    Holguín, o hasta 10 días si es de otra provincia.
    """
    llegada = envio.calcular_entrega_estimada() if envio.fecha_hora_salida else None
    if llegada and momento_recepcion and llegada < momento_recepcion:
        # Recepción manual más tardía que la estimada: se cuenta desde la real
        llegada = momento_recepcion
    if not llegada:
        llegada = momento_recepcion or timezone.now()
    es_holguin = (not paquete or not paquete.destinatario
                  or paquete.destinatario.provincia == 'HOL')
    dias = Envio.DIAS_ENTREGA_HOLGUIN if es_holguin else Envio.DIAS_ENTREGA_OTRAS
    return (llegada + timezone.timedelta(days=dias)).date()


def _separar_articulos(texto):
    """Divide una cadena de artículos separados por ';' en una lista limpia."""
    if not texto:
        return []
    return [p.strip() for p in re.split(r'\s*;\s*', texto) if p.strip()]


def _productos_del_paquete(paquete, categorias=None):
    """
    Artículos del paquete con su categoría (implementación compartida con el
    detalle de la Gestión de Paquetes): servicios/productos_service.py.
    """
    from services.productos_service import productos_del_paquete
    return productos_del_paquete(paquete, categorias)


def _paquete_json(paquete):
    """Serializador liviano y consistente para las pantallas operativas."""
    from services.productos_service import categorias_desglose
    dest = paquete.destinatario
    categorias = categorias_desglose(paquete)
    return {
        'id': paquete.id,
        'codigo_seguimiento': paquete.codigo_seguimiento,
        'descripcion': paquete.descripcion,
        'descripcion_corta': (paquete.descripcion or '')[:200],
        # Productos individuales para el modal de detalle (Clasificación)
        'productos': _productos_del_paquete(paquete, categorias),
        'peso_total_kg': float(paquete.peso_total_kg or 0),
        'tarifa': float(paquete.tarifa or 0),
        'fecha_entrega_estimada': paquete.fecha_entrega_estimada.isoformat() if paquete.fecha_entrega_estimada else None,
        # Desglose de artículos por categoría (modal de entrega en destino)
        'categorias_desglose': categorias,
        'estado': paquete.estado,
        'estado_display': paquete.get_estado_display(),
        'fecha_recepcion': paquete.fecha_recepcion.isoformat() if paquete.fecha_recepcion else None,
        'cliente': {
            'id': paquete.cliente_id,
            'nombre_completo': paquete.cliente.nombre_completo if paquete.cliente else None,
            'telefono': paquete.cliente.telefono if paquete.cliente else None,
        },
        'destinatario': {
            'id': dest.id,
            'nombre_completo': dest.nombre_completo,
            'ci': dest.ci,
            'domicilio_exacto': dest.domicilio_exacto,
            'referencias': dest.referencias,
            'provincia': dest.provincia,
            'provincia_display': dest.get_provincia_display(),
            'municipio': dest.municipio,
            'municipio_display': dest.get_municipio_display(),
            'reparto': dest.reparto,
            'reparto_display': dest.get_reparto_display(),
            'telefono': dest.telefono,
            'telefono2': dest.telefono2,
            'latitud': float(dest.latitud) if dest.latitud is not None else None,
            'longitud': float(dest.longitud) if dest.longitud is not None else None,
        } if dest else None,
    }


# ==========================================
# 1. CONFECCIÓN DE BULTOS (SEDE MIAMI)
# ==========================================

@requiere_rol(*ROLES_MIAMI)
def crear_bulto(request):
    """
    Consolida paquetes 'recibidos' en un bulto con código único e imprimible.

    multipart/form-data:
        paquete_ids[]: ids de paquetes
        aerolinea, numero_vuelo, observaciones, fecha_salida (opcionales)
        duracion_vuelo_min: duración estimada del vuelo en minutos (opcional)
        foto_bulto: imagen documental del maletín (opcional)
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    paquete_ids = request.POST.getlist('paquete_ids') or request.POST.getlist('paquete_ids[]')
    if not paquete_ids:
        return JsonResponse({'error': 'Debe seleccionar al menos un paquete'}, status=400)

    try:
        paquete_ids = [int(pid) for pid in paquete_ids]
    except (TypeError, ValueError):
        return JsonResponse({'error': 'IDs de paquetes inválidos'}, status=400)

    try:
        with transaction.atomic():
            # Bloquear los paquetes recibidos solicitados
            paquetes = list(
                Paquete.objects.select_for_update().filter(
                    id__in=paquete_ids, estado='recibido'
                )
            )
            if len(paquetes) != len(set(paquete_ids)):
                faltantes = set(paquete_ids) - {p.id for p in paquetes}
                return JsonResponse({
                    'error': f'Paquetes no disponibles o ya consolidados: {sorted(faltantes)}'
                }, status=400)

            peso_total = sum(p.peso_total_kg or 0 for p in paquetes)

            # Fecha + hora de salida programada del vuelo (para el paso
            # automático a En tránsito, corrección #10)
            fecha_salida = request.POST.get('fecha_salida') or None
            hora_salida = request.POST.get('hora_salida') or None
            # Duración estimada del vuelo en minutos (nueva: cálculo de la
            # entrega estimada = salida + vuelo + 3 h aeropuerto/carretera)
            duracion_vuelo_min = None
            if request.POST.get('duracion_vuelo_min'):
                try:
                    duracion_vuelo_min = max(0, int(float(request.POST['duracion_vuelo_min'])))
                except (TypeError, ValueError):
                    duracion_vuelo_min = None
            fecha_hora_salida = None
            if fecha_salida:
                try:
                    hh, mm = (hora_salida.split(':')[:2] if hora_salida else ('00', '00'))
                    from datetime import datetime as _dt
                    from datetime import date as _date
                    fecha_salida = _dt.strptime(fecha_salida, '%Y-%m-%d').date()
                    fecha_hora_salida = timezone.make_aware(
                        _dt.strptime(f'{fecha_salida} {hh}:{mm}', '%Y-%m-%d %H:%M')
                    )
                except (ValueError, TypeError):
                    fecha_salida = None
                    fecha_hora_salida = None

            codigo_service = CodigoService()
            envio = Envio.objects.create(
                codigo_bulto=codigo_service.generar_codigo_bulto(),
                aerolinea=request.POST.get('aerolinea', ''),
                numero_vuelo=request.POST.get('numero_vuelo', ''),
                numero_guia_aerea=request.POST.get('numero_guia_aerea', ''),
                fecha_salida=fecha_salida,
                fecha_hora_salida=fecha_hora_salida,
                duracion_vuelo_min=duracion_vuelo_min,
                peso_total=peso_total,
                cantidad_paquetes=len(paquetes),
                estado='consolidado',
                creado_por=(request.user if getattr(request.user, 'is_authenticated', False) else None) or User.objects.get_or_create(
                    username='sistema', defaults={'first_name': 'Sistema', 'rol': 'empleado'}
                )[0],
                observaciones=request.POST.get('observaciones', ''),
            )

            if request.FILES.get('foto_bulto'):
                envio.foto_bulto = request.FILES['foto_bulto']
                envio.save(update_fields=['foto_bulto'])

            for idx, paquete in enumerate(paquetes, 1):
                # Cada paquete hereda el código del bulto en su observación
                # y queda registrado en la tabla intermedia (auditoría).
                PaqueteEnvio.objects.create(
                    paquete=paquete,
                    envio=envio,
                    numero_orden=idx,
                )
                paquete.actualizar_estado(
                    'consolidado', request.user,
                    f'Consolidado en bulto {envio.codigo_bulto} '
                    f'(peso bulto: {peso_total:.2f} kg)'
                )
                EventoTracking.objects.create(
                    paquete=paquete,
                    tipo='consolidado',
                    descripcion=f'Consolidado en bulto {envio.codigo_bulto}',
                    ubicacion='Sede Miami',
                    usuario=request.user if request.user.is_authenticated else None,
                )

        return JsonResponse({
            'id': envio.id,
            'codigo_bulto': envio.codigo_bulto,
            'cantidad_paquetes': envio.cantidad_paquetes,
            'peso_total': float(envio.peso_total),
            'aerolinea': envio.aerolinea,
            'numero_vuelo': envio.numero_vuelo,
            'fecha_salida': envio.fecha_salida.isoformat() if envio.fecha_salida else None,
            'fecha_hora_salida': envio.fecha_hora_salida.isoformat() if envio.fecha_hora_salida else None,
            'duracion_vuelo_min': envio.duracion_vuelo_min,
            'estado': envio.estado,
            'estado_display': envio.get_estado_display(),
            'foto_bulto': envio.foto_bulto.url if envio.foto_bulto else None,
            'paquetes': [_paquete_json(p) for p in paquetes],
        }, status=201)

    except Exception as e:
        logger.error(f'Error al crear bulto: {e}', exc_info=True)
        return JsonResponse({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def paquetes_para_bulto(request):
    """Paquetes 'recibidos' listos para consolidar (Sede Miami)."""
    paquetes = (
        Paquete.objects
        .filter(estado='recibido')
        .select_related('cliente', 'destinatario')
        .order_by('fecha_recepcion')
    )
    return Response([_paquete_json(p) for p in paquetes])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def etiqueta_bulto(request, envio_id):
    """
    Devuelve el detalle imprimible de la etiqueta del bulto, incluida la
    lista de paquetes que heredan su código.
    """
    try:
        envio = Envio.objects.prefetch_related('paquetes__cliente', 'paquetes__destinatario').get(id=envio_id)
    except Envio.DoesNotExist:
        return Response({'error': 'Bulto no encontrado'}, status=404)

    llegada_estimada = envio.calcular_entrega_estimada()
    return Response({
        'id': envio.id,
        'codigo_bulto': envio.codigo_bulto,
        'aerolinea': envio.aerolinea,
        'numero_vuelo': envio.numero_vuelo,
        'fecha_creacion': envio.fecha_creacion.isoformat(),
        'fecha_salida': envio.fecha_salida.isoformat() if envio.fecha_salida else None,
        'fecha_hora_salida': envio.fecha_hora_salida.isoformat() if envio.fecha_hora_salida else None,
        'duracion_vuelo_min': envio.duracion_vuelo_min,
        'llegada_estimada': llegada_estimada.isoformat() if llegada_estimada else None,
        'cantidad_paquetes': envio.cantidad_paquetes,
        'peso_total': float(envio.peso_total),
        'estado': envio.estado,
        'estado_display': envio.get_estado_display(),
        'foto_bulto': envio.foto_bulto.url if envio.foto_bulto else None,
        'paquetes': [_paquete_json(p) for p in envio.paquetes.all()],
    })


# ==========================================
# 2. RECEPCIÓN DEL VUELO (SEDE HOLGUÍN)
# ==========================================

@requiere_rol(*ROLES_DESTINO)
def recibir_bulto(request):
    """
    Lee el código del bulto llegado del aeropuerto, marca su recepción en la
    sede de Holguín y desembala los paquetes (estado 'en_cuba').

    POST JSON o form-data: { codigo_bulto: 'BUL-2026-0001', hora_llegada?: ISO }
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    codigo = request.POST.get('codigo_bulto')
    if not codigo and request.body:
        try:
            codigo = json.loads(request.body).get('codigo_bulto')
        except (json.JSONDecodeError, AttributeError):
            codigo = None
    if not codigo:
        return JsonResponse({'error': 'Debe escanear o escribir el código del bulto'}, status=400)

    try:
        envio = Envio.objects.get(codigo_bulto=codigo.strip())
    except Envio.DoesNotExist:
        return JsonResponse({'error': f'No existe un bulto con código {codigo}'}, status=404)

    usuario = request.user if request.user.is_authenticated else None

    with transaction.atomic():
        envio.estado = 'completado'
        envio.fecha_llegada_cuba = timezone.now().date()
        envio.fecha_hora_llegada = timezone.now()
        envio.save()

        ahora = timezone.now()
        fecha_entrega_estimada = ahora.date()
        desembalados = 0
        for paquete in envio.paquetes.all():
            if paquete.estado in ('consolidado', 'en_transito'):
                # Entrega estimada por regla del negocio: llegada estimada del
                # vuelo (salida + duración + 3 h aeropuerto/carretera) y desde
                # ahí hasta 2 días naturales en Holguín (10 otras provincias)
                fecha_entrega_estimada = _entrega_estimada_desde(envio, ahora, paquete)
                paquete.fecha_entrega_estimada = fecha_entrega_estimada
                paquete.save(update_fields=['fecha_entrega_estimada'])
                paquete.actualizar_estado('en_cuba', usuario, f'Recibido en sede Holguín (bulto {envio.codigo_bulto}). Entrega estimada: {fecha_entrega_estimada.strftime("%d/%m/%Y")}')
                EventoTracking.objects.create(
                    paquete=paquete,
                    tipo='llegada_cuba',
                    descripcion=f'Bulto {envio.codigo_bulto} recibido en sede Holguín',
                    ubicacion='Holguín, Cuba',
                    usuario=usuario,
                )
                desembalados += 1

    return JsonResponse({
        'message': (f'Bulto {envio.codigo_bulto} recibido y desembalado: '
                    f'{desembalados} paquetes en la Clasificación por Reparto'),
        'codigo_bulto': envio.codigo_bulto,
        'fecha_hora_llegada': envio.fecha_hora_llegada.isoformat(),
        'fecha_entrega_estimada': fecha_entrega_estimada.isoformat(),
        'cantidad_paquetes': envio.cantidad_paquetes,
    })


# ==========================================
# 2.b SALIDA AUTOMÁTICA Y CANCELACIÓN DEL BULTO
# ==========================================

@requiere_rol(*ROLES_MIAMI)
def salir_vuelo(request, envio_id):
    """
    Pone el bulto En tránsito manualmente (p. ej. el vuelo despegó antes
    de la hora programada). Propaga 'en_transito' a todos sus paquetes.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    try:
        envio = Envio.objects.get(id=envio_id)
    except Envio.DoesNotExist:
        return JsonResponse({'error': 'Bulto no encontrado'}, status=404)

    usuario = request.user if request.user.is_authenticated else None
    actualizados = envio.marcar_en_transito(usuario=usuario, automatico=False)
    return JsonResponse({
        'message': f'Bulto {envio.codigo_bulto} En tránsito: {actualizados} paquetes actualizados',
        'estado': envio.estado,
        'paquetes_actualizados': actualizados,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cambiar_estado_bulto(request, envio_id):
    """
    Cambia manualmente el estado de un bulto desde Operaciones Destino,
    p. ej. confirmar en el mostrador que el vuelo ya despegó ANTES de
    escanear el bulto. Estados permitidos y su efecto:
      - 'en_curso'    : marca la salida (propaga 'en_transito' a los paquetes).
      - 'completado'  : marca la llegada a Holguín (el bulto queda recibido;
                        los paquetes NO se desembalan aquí: pasan a 'en_cuba'
                        solo con "Desembalar y Clasificar" en Lectura y Escaneo).
    Cualquier otro estado se rechaza para no romper el flujo.
    """
    nuevo_estado = (request.data or {}).get('estado', '').strip()
    if nuevo_estado not in ('en_curso', 'completado'):
        return Response({
            'error': "Estado no permitido; use 'en_curso' (salida del vuelo) o 'completado' (recibido en Holguín)"
        }, status=400)

    try:
        envio = Envio.objects.get(id=envio_id)
    except Envio.DoesNotExist:
        return Response({'error': 'Bulto no encontrado'}, status=404)

    usuario = request.user if request.user.is_authenticated else None
    if envio.estado == 'completado':
        return Response({'error': 'El bulto ya está completado (recibido en Holguín)'}, status=400)

    if nuevo_estado == 'en_curso':
        if envio.estado == 'en_curso':
            return Response({'error': 'El bulto ya está en tránsito'}, status=400)
        ok = envio.marcar_en_transito(usuario=usuario, automatico=False)
        mensaje = (
            f'Bulto {envio.codigo_bulto} marcado EN TRÁNSITO: '
            f'{envio.cantidad_paquetes} paquetes actualizados'
            if ok else f'Bulto {envio.codigo_bulto} marcado EN TRÁNSITO'
        )
    else:  # completado -> recepción directa en sede (sin escaneo)
        if envio.estado == 'consolidado':
            return Response({
                'error': 'El bulto aún no salió de Miami; márcalo En tránsito primero'
            }, status=400)
        # El bulto queda completado (recibido) pero los paquetes NO se
        # desembalan aquí: pasan a 'en_cuba' solo con "Desembalar y Clasificar"
        # en la sección Lectura y Escaneo (acción humana y auditable).
        with transaction.atomic():
            envio.estado = 'completado'
            envio.fecha_llegada_cuba = timezone.now().date()
            if not envio.fecha_hora_llegada:
                envio.fecha_hora_llegada = timezone.now()
            envio.save()
        mensaje = (f'Bulto {envio.codigo_bulto} RECIBIDO en Holguín. '
                   f'Desembale los paquetes en Lectura y Escaneo para clasificarlos')

    return Response({
        'message': mensaje,
        'estado': envio.estado,
        'estado_display': envio.get_estado_display(),
    })


@requiere_rol(*ROLES_MIAMI)
def cancelar_bulto(request, envio_id):
    """
    Cancela manualmente el envío de un bulto antes de la salida: los paquetes
    vuelven a 'recibido' para poder reconsolidarlos en otro vuelo.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    try:
        envio = Envio.objects.get(id=envio_id)
    except Envio.DoesNotExist:
        return JsonResponse({'error': 'Bulto no encontrado'}, status=404)

    if envio.estado in ('en_curso', 'completado'):
        return JsonResponse({
            'error': f'No se puede cancelar: el bulto ya está {envio.get_estado_display()}'
        }, status=400)

    liberados = envio.cancelar()
    return JsonResponse({
        'message': f'Bulto {envio.codigo_bulto} cancelado: {liberados} paquetes devueltos a Recibido',
        'estado': envio.estado,
        'paquetes_liberados': liberados,
    })


# ==========================================
# 2.c LISTA DE BULTOS (SEGUIMIENTO #15)
# ==========================================

def _horas_recibido(envio, ahora=None):
    """
    Horas transcurridas desde la recepción del bulto en Holguín.
    Devuelve None si el bulto aún no se ha recibido (estado != 'completado').
    Para datos antiguos sin fecha_hora_llegada se cuenta desde el inicio del
    día de fecha_llegada_cuba (aproximación conservadora: nunca marca rojo
    antes de que haya pasado al menos un día completo).
    """
    if (envio.estado or '') != 'completado':
        return None
    ahora = ahora or timezone.now()
    ref = envio.fecha_hora_llegada
    if ref is None and envio.fecha_llegada_cuba:
        ref = timezone.make_aware(datetime.combine(envio.fecha_llegada_cuba, time.min))
    if ref is None:
        return None
    return max(0.0, (ahora - ref).total_seconds() / 3600)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def bultos_list(request):
    """
    Lista de bultos para la página Seguimiento de Bultos.
    Filtros opcionales: ?estado=consolidado|en_curso|completado|cancelado
    """
    qs = Envio.objects.order_by('-fecha_creacion')
    estado = request.GET.get('estado')
    if estado:
        qs = qs.filter(estado=estado)
    ahora = timezone.now()
    salida = []
    for e in qs:
        pendientes = e.paquetes.filter(estado__in=['consolidado', 'en_transito']).count()
        horas = _horas_recibido(e, ahora)
        salida.append({
            'id': e.id,
            'codigo_bulto': e.codigo_bulto,
            'estado': e.estado,
            'estado_display': e.get_estado_display(),
            'aerolinea': e.aerolinea,
            'numero_vuelo': e.numero_vuelo,
            'numero_guia_aerea': e.numero_guia_aerea,
            'fecha_creacion': e.fecha_creacion.isoformat(),
            'fecha_salida': e.fecha_salida.isoformat() if e.fecha_salida else None,
            'fecha_hora_salida': e.fecha_hora_salida.isoformat() if e.fecha_hora_salida else None,
            'duracion_vuelo_min': e.duracion_vuelo_min,
            'llegada_estimada': e.calcular_entrega_estimada().isoformat() if e.calcular_entrega_estimada() else None,
            'fecha_llegada_cuba': e.fecha_llegada_cuba.isoformat() if e.fecha_llegada_cuba else None,
            'cantidad_paquetes': e.cantidad_paquetes,
            'peso_total': float(e.peso_total or 0),
            # Cuántos paquetes del bulto siguen sin desembalar (en el bulto):
            # la sección Lectura y Escaneo muestra el bulto mientras existan
            'paquetes_sin_desembalar': pendientes,
            # Horas desde que se recibió en Holguín (None si no ha llegado)
            'horas_recibido': round(horas, 1) if horas is not None else None,
            # El contador se pinta en rojo cuando el bulto fue recibido hace
            # más de 24 h y todavía tiene paquetes sin desembalar.
            'sin_desembalar_24h': horas is not None and horas > 24 and pendientes > 0,
        })
    return Response(salida)


# ==========================================
# 3. CLASIFICACIÓN POR REPARTO (SEDE HOLGUÍN)
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def paquetes_por_reparto(request):
    """
    Agrupa los paquetes recibidos en Cuba (pendientes de entrega) por reparto
    para planificar rutas de entrega más rápidas.
    """
    qs = (
        Paquete.objects
        .filter(estado='en_cuba')
        .select_related('cliente', 'destinatario')
        .order_by('destinatario__reparto', 'fecha_recepcion')
    )

    # Filtros opcionales por fecha y reparto (para el mapa Android/GPX)
    fecha = request.GET.get('fecha')
    if fecha:
        qs = qs.filter(fecha_recepcion__date=fecha)
    reparto = request.GET.get('reparto')
    if reparto:
        qs = qs.filter(destinatario__reparto=reparto)

    grupos = {}
    for paquete in qs:
        dest = paquete.destinatario
        codigo_reparto = dest.reparto if dest and dest.reparto else 'SIN_REPARTO'
        nombre_reparto = dest.get_reparto_display() if dest and dest.reparto else 'Sin reparto asignado'
        grupos.setdefault(
            codigo_reparto,
            {'codigo_reparto': codigo_reparto, 'nombre_reparto': nombre_reparto, 'paquetes': []}
        )['paquetes'].append(_paquete_json(paquete))

    resultado = []
    for grupo in grupos.values():
        grupo['total_paquetes'] = len(grupo['paquetes'])
        grupo['peso_total_kg'] = sum(p['peso_total_kg'] for p in grupo['paquetes'])
        resultado.append(grupo)

    resultado.sort(key=lambda g: -g['total_paquetes'])
    return Response(resultado)


# ==========================================
# 2. ENTREGAS POR REPARTO (TODOS LOS MÓDULOS)
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def entregas_por_reparto(request):
    """
    Clasificación Ordenada de Entregas por Reparto UNIFICANDO los tres
    módulos de negocio: paquetes ('en_cuba'), remesas ('pagada') y combos
    ya COMPRADOS, listos para entregar ('consolidada'/'entregada_parcial');
    los combos «Pendiente de Compra» ('pagada') NO aparecen aquí. Cada
    entrega viaja con la
    clave `modulo` ('paquete'|'remesa'|'combo') para que la interfaz la
    identifique con un icono/etiqueta.
    Filtros: ?fecha=YYYY-MM-DD y ?reparto=COD.
    """
    from apps.combos.views import (
        ESTADOS_PENDIENTES_ENTREGA,
        _orden_json as _combo_json,
        _precios_promedio_por_producto,
    )
    from apps.combos.models import OrdenCombo
    from apps.remesas.views import _remesa_json

    fecha = request.GET.get('fecha')
    reparto_filtro = request.GET.get('reparto')

    grupos = {}

    def _grupo(codigo, nombre):
        return grupos.setdefault(
            codigo,
            {'codigo_reparto': codigo, 'nombre_reparto': nombre,
             'paquetes': [], 'remesas': [], 'combos': [],
             'total_paquetes': 0})

    def _clave(dest):
        if dest and dest.reparto:
            return dest.reparto, dest.get_reparto_display()
        return 'SIN_REPARTO', 'Sin reparto asignado'

    # --- Paquetes en Cuba (por entregar) ---------------------------------
    qs_p = (
        Paquete.objects.filter(estado='en_cuba')
        .select_related('cliente', 'destinatario')
        .order_by('destinatario__reparto', 'fecha_recepcion'))
    if fecha:
        qs_p = qs_p.filter(fecha_recepcion__date=fecha)
    if reparto_filtro:
        qs_p = qs_p.filter(destinatario__reparto=reparto_filtro)
    for paquete in qs_p:
        codigo, nombre = _clave(paquete.destinatario)
        _grupo(codigo, nombre)['paquetes'].append(_paquete_json(paquete))

    # --- Remesas pagadas (por entregar, entrega en destino) --------------
    qs_r = (
        Remesa.objects.filter(estado='pagada')
        .select_related('cliente', 'destinatario')
        .order_by('destinatario__reparto', 'fecha_creacion'))
    if fecha:
        qs_r = qs_r.filter(fecha_creacion__date=fecha)
    if reparto_filtro:
        qs_r = qs_r.filter(destinatario__reparto=reparto_filtro)
    for remesa in qs_r:
        codigo, nombre = _clave(remesa.destinatario)
        _grupo(codigo, nombre)['remesas'].append(_remesa_json(remesa))

    # --- Combos COMPRADOS, listos para entregar -------------------------
    # (los «Pendiente de Compra» ('pagada') no cuentan: aún no se compraron)
    qs_c = (
        OrdenCombo.objects.filter(estado__in=ESTADOS_PENDIENTES_ENTREGA)
        .select_related('cliente', 'destinatario', 'combo')
        .prefetch_related('combo__items')
        .order_by('destinatario__reparto', 'fecha_creacion'))
    if fecha:
        qs_c = qs_c.filter(fecha_creacion__date=fecha)
    if reparto_filtro:
        qs_c = qs_c.filter(destinatario__reparto=reparto_filtro)
    precios_combo = _precios_promedio_por_producto()
    for orden in qs_c:
        codigo, nombre = _clave(orden.destinatario)
        _grupo(codigo, nombre)['combos'].append(
            _combo_json(orden, precios_promedio=precios_combo))

    resultado = []
    for grupo in grupos.values():
        grupo['total_paquetes'] = (len(grupo['paquetes']) + len(grupo['remesas'])
                                   + len(grupo['combos']))
        grupo['peso_total_kg'] = sum(
            p['peso_total_kg'] for p in grupo['paquetes'])
        resultado.append(grupo)

    resultado.sort(key=lambda g: -g['total_paquetes'])
    return Response(resultado)


# ==========================================
# 3. ENTREGA CON CONSTANCIA FOTOGRÁFICA
# ==========================================

# Entrega con constancia: personal de destino y mensajeros ejecutan;
# Miami (admin/supervisor) también puede registrarla.
@requiere_rol(*ROLES_DESTINO)
def registrar_entrega(request, paquete_id):
    """
    Registra la entrega de un paquete en la puerta del destinatario.
    La foto obligatoria se estampa con "ENTREGADO + día + fecha + hora" y se
    almacena como evidencia inalterable (constancia de entrega).

    multipart/form-data: { foto_entrega: File, observacion?: str,
                           latitud?: float, longitud?: float }
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        paquete = Paquete.objects.select_related('cliente', 'destinatario').get(id=paquete_id)
    except Paquete.DoesNotExist:
        return JsonResponse({'error': 'Paquete no encontrado'}, status=404)

    foto = request.FILES.get('foto_entrega')
    if not foto:
        return JsonResponse({'error': 'La foto de constancia de entrega es obligatoria'}, status=400)

    usuario = request.user if request.user.is_authenticated else None

    try:
        # 1. Estampar la constancia con la fecha/hora exacta de la entrega
        momento_entrega = timezone.now()
        imagen_bytes = foto.read()
        imagen_estampada = estampar_constancia(
            imagen_bytes,
            momento=momento_entrega,
            codigo_paquete=paquete.codigo_seguimiento,
            destinatario_nombre=(paquete.destinatario.nombre_completo
                                 if paquete.destinatario else ''),
        )

        # 2. Cambiar estado del paquete (registra historial + fecha_entrega_real)
        paquete.actualizar_estado(
            'entregado', usuario,
            request.POST.get('observacion', 'Entregado al destinatario con constancia fotográfica')
        )

        # 3. Guardar la evidencia en el evento de tracking
        evento = EventoTracking.objects.create(
            paquete=paquete,
            tipo='entregado',
            descripcion=request.POST.get('observacion', 'Entrega realizada y verificada con foto estampada'),
            ubicacion=f"{paquete.destinatario.get_reparto_display()}, {paquete.destinatario.get_municipio_display()}",
            usuario=usuario,
            latitud=request.POST.get('latitud') or None,
            longitud=request.POST.get('longitud') or None,
        )
        evento.foto_entrega.save(
            f"entrega_{paquete.codigo_seguimiento}_{momento_entrega.strftime('%Y%m%d_%H%M%S')}.jpg",
            ContentFile(imagen_estampada),
            save=True,
        )

        return JsonResponse({
            'message': f'Paquete {paquete.codigo_seguimiento} entregado. Constancia fotográfica estampada y almacenada.',
            'paquete': _paquete_json(paquete),
            'evento_id': evento.id,
            'foto_entrega': evento.foto_entrega.url if evento.foto_entrega else None,
        })

    except Exception as e:
        logger.error(f'Error al registrar entrega del paquete {paquete_id}: {e}', exc_info=True)
        return JsonResponse({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def resumen_holguin(request):
    """Panel resumen de la operación en Holguín (entregas del día, pendientes)."""
    hoy = timezone.now().date()
    entregados_hoy = Paquete.objects.filter(estado='entregado', fecha_entrega_real__date=hoy).count()
    pendientes = Paquete.objects.filter(estado='en_cuba').count()
    bultos_recientes = Envio.objects.order_by('-fecha_creacion')[:5].values(
        'id', 'codigo_bulto', 'estado', 'cantidad_paquetes', 'peso_total', 'fecha_hora_llegada'
    )
    return Response({
        'entregados_hoy': entregados_hoy,
        'pendientes_entrega': pendientes,
        'bultos_recientes': list(bultos_recientes),
    })


# ==========================================
# 5. REGISTROS (BITÁCORA #15)
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def registros_view(request):
    """
    Bitácora de cambios de estado de los paquetes (HistorialEstado).
    Filtros: ?fecha=YYYY-MM-DD & ?desde=YYYY-MM-DD&?hasta=YYYY-MM-DD (rango)
              &estado=<clave>
    """
    from apps.core.models.historial import HistorialEstado

    qs = (HistorialEstado.objects
          .select_related('paquete__cliente', 'paquete__destinatario', 'usuario')
          .order_by('-fecha_cambio'))
    fecha = request.GET.get('fecha')
    if fecha:
        qs = qs.filter(fecha_cambio__date=fecha)
    desde, hasta = request.GET.get('desde'), request.GET.get('hasta')
    if desde:
        qs = qs.filter(fecha_cambio__date__gte=desde)
    if hasta:
        qs = qs.filter(fecha_cambio__date__lte=hasta)
    estado = request.GET.get('estado')
    if estado:
        qs = qs.filter(estado_nuevo=estado)

    return Response([{
        'id': h.id,
        'fecha': h.fecha_cambio.isoformat(),
        'paquete': {
            'id': h.paquete_id,
            'codigo_seguimiento': h.paquete.codigo_seguimiento,
            # Para el tooltip unificado de la tabla (cliente · destinatario / estado)
            'cliente': (h.paquete.cliente.nombre_completo
                        if h.paquete.cliente else None),
            'destinatario': (h.paquete.destinatario.nombre_completo
                             if h.paquete.destinatario else None),
            'estado_display': h.paquete.get_estado_display(),
        },
        'estado_anterior': h.estado_anterior,
        'estado_nuevo': h.estado_nuevo,
        'usuario': {'username': h.usuario.username} if h.usuario else None,
        'observacion': h.observacion,
    } for h in qs[:500]])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def registros_entregas_view(request):
    """
    Entregas realizadas (eventos de tracking tipo 'entregado').
    Filtros: ?fecha=YYYY-MM-DD, ?usuario=<username> (Entregado por) y rango
             ?desde=YYYY-MM-DD&?hasta=YYYY-MM-DD.
    """
    qs = EventoTracking.objects.filter(
        tipo='entregado'
    ).select_related('paquete__cliente', 'paquete__destinatario',
                     'usuario').order_by('-fecha_hora')

    # "Entregado por" (quien registra la entrega): dato operativo del personal
    # de destino. Visible solo para holguin, mensajeros y superusuario; al
    # resto del personal de Miami se le oculta la identidad del entregador.
    roles = roles_de(request.user)
    ver_entregador = request.user.is_superuser or bool(roles & {'holguin', 'mensajero'})

    fecha = request.GET.get('fecha')
    if fecha:
        qs = qs.filter(fecha_hora__date=fecha)
    desde, hasta = request.GET.get('desde'), request.GET.get('hasta')
    if desde:
        qs = qs.filter(fecha_hora__date__gte=desde)
    if hasta:
        qs = qs.filter(fecha_hora__date__lte=hasta)
    # Filtro por "Entregado por" (username del mensajero/personal): solo se
    # aplica a quien puede ver ese dato
    usuario = request.GET.get('usuario')
    if usuario and ver_entregador:
        qs = qs.filter(usuario__username__iexact=usuario)

    # Lista de usuarios que han entregado (para el Select del frontend);
    # vacía para quien no puede ver "Entregado por"
    entregadores = (
        EventoTracking.objects.filter(tipo='entregado', usuario__isnull=False)
        .values_list('usuario__username', flat=True)
        .distinct()
        .order_by('usuario__username')
    ) if ver_entregador else []

    return Response([
        {
            'id': ev.id,
            'fecha': ev.fecha_hora.isoformat(),
            'paquete': {
                'id': ev.paquete_id,
                'codigo_seguimiento': ev.paquete.codigo_seguimiento,
                # Para el tooltip unificado de la tabla
                'cliente': (ev.paquete.cliente.nombre_completo
                            if ev.paquete.cliente else None),
                'destinatario': (ev.paquete.destinatario.nombre_completo
                                 if ev.paquete.destinatario else None),
                'estado_display': ev.paquete.get_estado_display(),
            },
            'destinatario': {
                'nombre_completo': ev.paquete.destinatario.nombre_completo,
                'reparto_display': ev.paquete.destinatario.get_reparto_display(),
            } if ev.paquete.destinatario else None,
            'usuario': ({'username': ev.usuario.username} if ev.usuario else None) if ver_entregador else None,
            'foto_entrega': ev.foto_entrega.url if ev.foto_entrega else None,
        } for ev in qs[:500]
    ] + ([{'entregadores': sorted(set(entregadores))}] if entregadores else []))


# ==========================================
# 6. ESTADÍSTICAS DE MENSAJEROS (dashboard)
# ==========================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def estadisticas_mensajeros(request):
    """
    Resumen tipo dashboard del desempeño de los mensajeros (y del personal
    que registra entregas). Filtros de rango: ?desde=YYYY-MM-DD&?hasta=YYYY-MM-DD

    Visible para: mensajeros y personal de destino (holguin) — los
    protagonistas de las estadísticas — y el superusuario admin. El resto
    del personal de Miami recibe 403.

    Devuelve:
      - total_entregas, entregas_hoy, mensajeros_activos, promedio_por_mensajero
      - ranking: entregas por mensajero (con repartos que cubre)
      - por_reparto: entregas por reparto (top)
      - por_dia: entregas de los últimos 14 días (para la serie), con el
        desglose por mensajero de cada día (para su tooltip)
      - ruta_preferida de cada mensajero = reparto donde más entregó
      - comparativa_mes: acumulado del mes en curso frente al mismo
        periodo (día 1 → hoy) del mes anterior
    """
    roles = roles_de(request.user)
    if not (request.user.is_superuser
            or roles & {'mensajero', 'holguin'}):
        return Response(
            {'error': 'Estadísticas solo para mensajeros, personal de destino '
                      'y administración.'},
            status=403,
        )
    desde, hasta = request.GET.get('desde'), request.GET.get('hasta')
    mes_param = request.GET.get('mes')
    fecha_param = request.GET.get('fecha')

    # ---- Entregas de REMESAS (suman al total y al ranking de cada persona) ----
    from apps.remesas.models import Remesa
    remesas_qs = Remesa.objects.filter(
        estado='entregada', entregada_por__isnull=False,
    ).select_related('entregada_por', 'destinatario')
    if desde:
        remesas_qs = remesas_qs.filter(fecha_entrega__date__gte=desde)
    if hasta:
        remesas_qs = remesas_qs.filter(fecha_entrega__date__lte=hasta)

    # ---- Entregas de COMBOS (suman igual que las remesas) ----
    from apps.combos.models import OrdenCombo
    combos_qs = OrdenCombo.objects.filter(
        estado='entregada', entregada_por__isnull=False,
    ).select_related('entregada_por', 'destinatario')
    if desde:
        combos_qs = combos_qs.filter(fecha_entrega__date__gte=desde)
    if hasta:
        combos_qs = combos_qs.filter(fecha_entrega__date__lte=hasta)

    base = EventoTracking.objects.filter(
        tipo='entregado',
        usuario__isnull=False,
    ).select_related('paquete__destinatario', 'usuario')

    if desde:
        base = base.filter(fecha_hora__date__gte=desde)
    if hasta:
        base = base.filter(fecha_hora__date__lte=hasta)

    total = base.count()
    hoy = timezone.localdate()
    entregas_hoy = base.filter(fecha_hora__date=hoy).count()

    total_remesas = remesas_qs.count()
    entregas_hoy_remesas = remesas_qs.filter(fecha_entrega__date=hoy).count()
    total += total_remesas
    entregas_hoy += entregas_hoy_remesas

    total_combos = combos_qs.count()
    entregas_hoy_combos = combos_qs.filter(fecha_entrega__date=hoy).count()
    total += total_combos
    entregas_hoy += entregas_hoy_combos

    # ---- Ranking por mensajero ----
    por_usuario = {}
    for ev in base:
        u = ev.usuario
        if u.id not in por_usuario:
            por_usuario[u.id] = {
                'id': u.id,
                'username': u.username,
                'nombre': (f"{u.first_name} {u.last_name}".strip() or u.username),
                'rol': getattr(u, 'rol', ''),
                'total': 0,
                'repartos': {},       # código -> cantidad
                'ultima_entrega': None,
            }
        datos = por_usuario[u.id]
        datos['total'] += 1
        dest = ev.paquete.destinatario
        # La entrega de una remesa también puede asignarse a un reparto
        clave = (dest.reparto or 'SIN_REPARTO') if dest else 'SIN_REPARTO'
        nombre_reparto = dest.get_reparto_display() if dest and dest.reparto else 'Sin reparto'
        datos['repartos'].setdefault(clave, {'codigo': clave, 'nombre': nombre_reparto, 'cantidad': 0})
        datos['repartos'][clave]['cantidad'] += 1
        fecha_ev = ev.fecha_hora
        if not datos['ultima_entrega'] or fecha_ev > datos['ultima_entrega']:
            datos['ultima_entrega'] = fecha_ev

    # Sumar las remesas entregadas al ranking (por usuario y reparto)
    for rem in remesas_qs:
        u = rem.entregada_por
        if u.id not in por_usuario:
            por_usuario[u.id] = {
                'id': u.id,
                'username': u.username,
                'nombre': (f"{u.first_name} {u.last_name}".strip() or u.username),
                'rol': getattr(u, 'rol', ''),
                'total': 0,
                'repartos': {},
                'ultima_entrega': None,
            }
        datos = por_usuario[u.id]
        datos['total'] += 1
        clave = (rem.destinatario.reparto or 'SIN_REPARTO') if rem.destinatario else 'SIN_REPARTO'
        nombre_reparto = (rem.destinatario.get_reparto_display()
                          if rem.destinatario and rem.destinatario.reparto else 'Sin reparto')
        datos['repartos'].setdefault(clave, {'codigo': clave, 'nombre': nombre_reparto, 'cantidad': 0})
        datos['repartos'][clave]['cantidad'] += 1
        if not datos['ultima_entrega'] or rem.fecha_entrega > datos['ultima_entrega']:
            datos['ultima_entrega'] = rem.fecha_entrega

    # Sumar los combos entregados al ranking (por usuario y reparto)
    for orden in combos_qs:
        u = orden.entregada_por
        if u.id not in por_usuario:
            por_usuario[u.id] = {
                'id': u.id,
                'username': u.username,
                'nombre': (f"{u.first_name} {u.last_name}".strip() or u.username),
                'rol': getattr(u, 'rol', ''),
                'total': 0,
                'repartos': {},
                'ultima_entrega': None,
            }
        datos = por_usuario[u.id]
        datos['total'] += 1
        dest = orden.destinatario
        clave = (dest.reparto or 'SIN_REPARTO') if dest else 'SIN_REPARTO'
        nombre_reparto = (dest.get_reparto_display()
                          if dest and dest.reparto else 'Sin reparto')
        datos['repartos'].setdefault(clave, {'codigo': clave, 'nombre': nombre_reparto, 'cantidad': 0})
        datos['repartos'][clave]['cantidad'] += 1
        if not datos['ultima_entrega'] or orden.fecha_entrega > datos['ultima_entrega']:
            datos['ultima_entrega'] = orden.fecha_entrega

    ranking = []
    for datos in por_usuario.values():
        repartos = sorted(datos['repartos'].values(), key=lambda r: -r['cantidad'])
        preferido = repartos[0] if repartos else None
        ranking.append({
            'id': datos['id'],
            'username': datos['username'],
            'nombre': datos['nombre'],
            'rol': datos['rol'],
            'total': datos['total'],
            'ultima_entrega': datos['ultima_entrega'].isoformat() if datos['ultima_entrega'] else None,
            'cantidad_repartos': len(repartos),
            'ruta_preferida': preferido['nombre'] if preferido else '—',
            'ruta_preferida_cantidad': preferido['cantidad'] if preferido else 0,
            'repartos': repartos,
        })
    ranking.sort(key=lambda r: -r['total'])

    # ---- Entregas por reparto (global: paquetes + remesas) ----
    por_reparto = {}
    for ev in base:
        dest = ev.paquete.destinatario
        clave = (dest.reparto or 'SIN_REPARTO') if dest else 'SIN_REPARTO'
        nombre = dest.get_reparto_display() if dest and dest.reparto else 'Sin reparto'
        por_reparto.setdefault(clave, {'codigo': clave, 'nombre': nombre, 'total': 0})
        por_reparto[clave]['total'] += 1
    for rem in remesas_qs:
        dest = rem.destinatario
        clave = (dest.reparto or 'SIN_REPARTO') if dest else 'SIN_REPARTO'
        nombre = dest.get_reparto_display() if dest and dest.reparto else 'Sin reparto'
        por_reparto.setdefault(clave, {'codigo': clave, 'nombre': nombre, 'total': 0})
        por_reparto[clave]['total'] += 1
    for orden in combos_qs:
        dest = orden.destinatario
        clave = (dest.reparto or 'SIN_REPARTO') if dest else 'SIN_REPARTO'
        nombre = dest.get_reparto_display() if dest and dest.reparto else 'Sin reparto'
        por_reparto.setdefault(clave, {'codigo': clave, 'nombre': nombre, 'total': 0})
        por_reparto[clave]['total'] += 1
    repartos_top = sorted(por_reparto.values(), key=lambda r: -r['total'])

    # ---- Serie diaria (últimos 15 días dentro del rango consultado) ----
    # Una sola pasada por los tres módulos que rellena el total de cada día
    # Y su desglose por mensajero (por_mensajero, de mayor a menor),
    # sustituyendo a un count por día y módulo.
    limite = hasta or hoy.isoformat()
    try:
        fin = timezone.datetime.fromisoformat(limite).date()
    except (ValueError, TypeError):
        fin = hoy
    dias_serie = [fin - timezone.timedelta(days=i) for i in range(14, -1, -1)]
    set_serie = set(dias_serie)
    detalle_dia = {d.isoformat(): {} for d in dias_serie}

    def _sumar_dia(fecha, u):
        if fecha is None or fecha not in set_serie or u is None:
            return
        filas = detalle_dia[fecha.isoformat()]
        fila = filas.setdefault(u.id, {
            'id': u.id,
            'username': u.username,
            'nombre': (f"{u.first_name} {u.last_name}".strip() or u.username),
            'total': 0,
        })
        fila['total'] += 1

    # Fechas LOCALES (timezone.localtime): con .date() directo se usa el día
    # UTC y, después de las 20:00 hora local, las entregas del día caen en
    # "mañana" y desaparecen de la serie (hoy = localdate).
    for ev in base:
        _sumar_dia(timezone.localtime(ev.fecha_hora).date(), ev.usuario)
    for rem in remesas_qs:
        _sumar_dia(timezone.localtime(rem.fecha_entrega).date()
                   if rem.fecha_entrega else None,
                   rem.entregada_por)
    for orden in combos_qs:
        _sumar_dia(timezone.localtime(orden.fecha_entrega).date()
                   if orden.fecha_entrega else None,
                   orden.entregada_por)

    serie = []
    for dia in dias_serie:
        filas = sorted(detalle_dia[dia.isoformat()].values(),
                       key=lambda f: (-f['total'], f['nombre']))
        serie.append({
            'fecha': dia.isoformat(),
            'total': sum(f['total'] for f in filas),
            'por_mensajero': filas,
        })

    # ---- Resumen mensual día por día (por mensajero) para el modal ----
    # Mes consultado: ?mes=YYYY-MM; por defecto el mes en curso. No puede
    # ser futuro (se fija al actual).
    try:
        anio, mes_n = (mes_param or '').split('-')
        anio, mes_n = int(anio), int(mes_n)
        if not (1 <= mes_n <= 12):
            raise ValueError
        mes_consultado = timezone.datetime(anio, mes_n, 1).date()
    except (ValueError, TypeError):
        mes_consultado = hoy.replace(day=1)
    if mes_consultado > hoy.replace(day=1):
        mes_consultado = hoy.replace(day=1)
    # Último día del mes consultado: el mes actual termina HOY; los
    # anteriores, en su último día natural.
    if mes_consultado.month == 12:
        siguiente = mes_consultado.replace(year=mes_consultado.year + 1, month=1)
    else:
        siguiente = mes_consultado.replace(month=mes_consultado.month + 1)
    fin_mes = min(siguiente - timezone.timedelta(days=1), hoy)
    dias_mes = []
    dia = mes_consultado
    while dia <= fin_mes:
        dias_mes.append(dia.isoformat())
        dia += timezone.timedelta(days=1)
    resumen_mensual = []
    for u_id, datos in por_usuario.items():
        serie_usuario = []
        for dia_iso in dias_mes:
            total_dia = (base.filter(
                usuario_id=u_id, fecha_hora__date=dia_iso
            ).count() + remesas_qs.filter(
                entregada_por_id=u_id, fecha_entrega__date=dia_iso,
            ).count() + combos_qs.filter(
                entregada_por_id=u_id, fecha_entrega__date=dia_iso,
            ).count())
            serie_usuario.append({'fecha': dia_iso, 'total': total_dia})
        resumen_mensual.append({
            'id': u_id,
            'username': datos['username'],
            'nombre': datos['nombre'],
            'total_mes': sum(d['total'] for d in serie_usuario),
            'por_dia': serie_usuario,
        })
    resumen_mensual = [r for r in resumen_mensual if r['total_mes'] > 0]
    resumen_mensual.sort(key=lambda r: -r['total_mes'])

    # ---- Meses con registros (para el selector del modal) ----
    # Unión de los meses con entregas en cualquiera de los tres módulos,
    # ordenados del más reciente al más viejo.
    def _meses(qs, campo):
        from django.db.models.functions import TruncMonth
        return set(qs.annotate(m=TruncMonth(campo))
                   .values_list('m', flat=True))

    meses = set()
    meses |= {d.strftime('%Y-%m') for d in _meses(base, 'fecha_hora') if d}
    meses |= {d.strftime('%Y-%m') for d in _meses(remesas_qs, 'fecha_entrega') if d}
    meses |= {d.strftime('%Y-%m') for d in _meses(combos_qs, 'fecha_entrega') if d}
    meses_con_registros = sorted(meses, reverse=True)

    # ---- Entregas de un día concreto: ?fecha=YYYY-MM-DD (modal de la serie)
    entregas_del_dia = []
    if fecha_param:
        try:
            dia_sel = timezone.datetime.fromisoformat(fecha_param).date()
        except (ValueError, TypeError):
            dia_sel = None
        if dia_sel:
            for ev in base.filter(fecha_hora__date=dia_sel):
                entregas_del_dia.append({
                    'modulo': 'paquete',
                    'codigo': ev.paquete.codigo_seguimiento if ev.paquete else '—',
                    'destinatario': (ev.paquete.destinatario.nombre_completo
                                     if ev.paquete and ev.paquete.destinatario else '—'),
                    'mensajero': ev.usuario.get_full_name() or ev.usuario.username,
                    'hora': _hora_am_pm(ev.fecha_hora),
                    '_orden_hora': timezone.localtime(ev.fecha_hora).strftime('%H:%M'),
                })
            for rem in remesas_qs.filter(fecha_entrega__date=dia_sel):
                entregas_del_dia.append({
                    'modulo': 'remesa',
                    'codigo': rem.codigo,
                    'destinatario': (rem.destinatario.nombre_completo
                                     if rem.destinatario else '—'),
                    'mensajero': (rem.entregada_por.get_full_name()
                                  or rem.entregada_por.username),
                    'hora': (_hora_am_pm(rem.fecha_entrega)
                             if rem.fecha_entrega else ''),
                    '_orden_hora': (timezone.localtime(rem.fecha_entrega).strftime('%H:%M')
                                    if rem.fecha_entrega else ''),
                })
            for orden in combos_qs.filter(fecha_entrega__date=dia_sel):
                entregas_del_dia.append({
                    'modulo': 'combo',
                    'codigo': orden.codigo,
                    'destinatario': (orden.destinatario.nombre_completo
                                     if orden.destinatario else '—'),
                    'mensajero': (orden.entregada_por.get_full_name()
                                  or orden.entregada_por.username),
                    'hora': (_hora_am_pm(orden.fecha_entrega)
                             if orden.fecha_entrega else ''),
                    '_orden_hora': (timezone.localtime(orden.fecha_entrega).strftime('%H:%M')
                                    if orden.fecha_entrega else ''),
                })
            # Orden descendente por la HORA REAL (24 h): la cadena visible ya
            # está en a. m./p. m. y no sirve como clave de orden.
            entregas_del_dia.sort(
                key=lambda e: e.get('_orden_hora') or '', reverse=True)
            for e in entregas_del_dia:
                e.pop('_orden_hora', None)

    # ---- Comparativa: mes en curso vs mes anterior (mismo periodo) ----
    # Día 1 → HOY en el mes en curso, frente a día 1 → mismo día del mes
    # anterior (recortado al último día de ese mes). Son meses de calendario:
    # el filtro de rango (desde/hasta) no afecta a esta comparación.
    inicio_curso = hoy.replace(day=1)
    if inicio_curso.month == 1:
        inicio_anterior = inicio_curso.replace(
            year=inicio_curso.year - 1, month=12)
    else:
        inicio_anterior = inicio_curso.replace(month=inicio_curso.month - 1)
    if inicio_anterior.month == 12:
        sig_anterior = inicio_anterior.replace(
            year=inicio_anterior.year + 1, month=1)
    else:
        sig_anterior = inicio_anterior.replace(month=inicio_anterior.month + 1)
    ultimo_anterior = sig_anterior - timezone.timedelta(days=1)
    fin_anterior = inicio_anterior.replace(
        day=min(hoy.day, ultimo_anterior.day))

    base_mes = EventoTracking.objects.filter(
        tipo='entregado', usuario__isnull=False)
    remesas_mes = Remesa.objects.filter(
        estado='entregada', entregada_por__isnull=False)
    combos_mes = OrdenCombo.objects.filter(
        estado='entregada', entregada_por__isnull=False)

    def _total_periodo(ini, fin):
        return (
            base_mes.filter(fecha_hora__date__gte=ini,
                            fecha_hora__date__lte=fin).count()
            + remesas_mes.filter(fecha_entrega__date__gte=ini,
                                 fecha_entrega__date__lte=fin).count()
            + combos_mes.filter(fecha_entrega__date__gte=ini,
                                fecha_entrega__date__lte=fin).count()
        )

    total_mes_curso = _total_periodo(inicio_curso, hoy)
    total_mes_anterior = _total_periodo(inicio_anterior, fin_anterior)
    diferencia_mes = total_mes_curso - total_mes_anterior
    porcentaje_mes = (round(diferencia_mes * 100 / total_mes_anterior, 1)
                      if total_mes_anterior else None)

    activos = len(ranking)
    return Response({
        'total_entregas': total,
        'entregas_hoy': entregas_hoy,
        'entregas_paquetes': total - total_remesas - total_combos,
        'entregas_remesas': total_remesas,
        'entregas_combos': total_combos,
        'mensajeros_activos': activos,
        'promedio_por_mensajero': round(total / activos, 1) if activos else 0,
        'ranking': ranking,
        'por_reparto': repartos_top,
        'por_dia': serie,
        'dias_serie': 15,
        'fecha_param': fecha_param or None,
        'entregas_del_dia': entregas_del_dia,
        'mes_actual': hoy.isoformat()[:7],
        'mes_consultado': mes_consultado.isoformat()[:7],
        'meses_con_registros': meses_con_registros,
        'resumen_mensual': resumen_mensual,
        'comparativa_mes': {
            'mes_curso': inicio_curso.isoformat()[:7],
            'mes_anterior': inicio_anterior.isoformat()[:7],
            'fin_periodo_anterior': fin_anterior.isoformat(),
            'total_mes_curso': total_mes_curso,
            'total_mes_anterior': total_mes_anterior,
            'diferencia': diferencia_mes,
            'porcentaje': porcentaje_mes,
        },
    })
