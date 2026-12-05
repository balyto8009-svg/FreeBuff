"""
apps/core/views/destinatario_views.py
Ubicación: Miami305/apps/core/views/destinatario_views.py

DESCRIPCIÓN:
CRUD de destinatarios para el frontend (React) y el admin.
Los destinatarios se vinculan siempre a un cliente remitente.
"""
import json
import logging
from decimal import Decimal, InvalidOperation
from xml.sax.saxutils import escape

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone

from apps.core.models import Cliente, Destinatario, Paquete
from ..permissions.roles import (
    tiene_rol, requiere_rol, ROLES_ADMIN, ROLES_LECTURA_PAQUETES,
    ROLES_MIAMI, ROLES_TODOS,
)

logger = logging.getLogger(__name__)

REPARTOS_VALIDOS = dict(Destinatario.REPARTOS_HOLGUIN)
MUNICIPIOS_VALIDOS = dict(Destinatario.MUNICIPIOS_HOLGUIN)


def _a_decimal(valor):
    """Convierte un valor numérico/str a Decimal sin artefactos de flotantes."""
    if valor in (None, ''):
        return None
    try:
        return Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _destinatario_json(d):
    return {
        'id': d.id,
        'cliente_id': d.cliente_id,
        'cliente_nombre': d.cliente.nombre_completo if d.cliente else None,
        'nombre_completo': d.nombre_completo,
        'ci': d.ci,
        'domicilio_exacto': d.domicilio_exacto,
        'referencias': d.referencias,
        'provincia': d.provincia,
        'provincia_display': d.get_provincia_display(),
        'municipio': d.municipio,
        'municipio_display': d.get_municipio_display(),
        'reparto': d.reparto,
        'reparto_display': d.get_reparto_display(),
        'telefono': d.telefono,
        'telefono2': d.telefono2,
        'latitud': float(d.latitud) if d.latitud is not None else None,
        'longitud': float(d.longitud) if d.longitud is not None else None,
        'coordenadas': d.coordenadas,
        'enlace_openstreetmap': d.enlace_openstreetmap,
        'fecha_creacion': d.fecha_creacion.isoformat() if d.fecha_creacion else None,
        # Módulos con pendientes para este destinatario (paquetes/remesas/
        # combos): lo calcula la vista del mapa; vacío por defecto
        'modulos': [],
        'paquetes_pendientes': 0,
        'remesas_pendientes': 0,
    }


def _historial_entregas(ids, maximo=3):
    """
    Historial de las últimas ENTREGAS por módulo de cada destinatario para
    la ficha del mapa (?con_historial=1): {dest_id: {'paquete': [...],
    'remesa': [...], 'combo': [...]}} con los `maximo` entregados más
    recientes de cada módulo (el primero es el más nuevo). Cada entrada
    lleva id, código y fecha dd/mm/aaaa lista para mostrar en el popup.
    Solo 3 consultas en total (una por módulo), sin N+1.
    """
    from apps.remesas.models import Remesa
    from apps.combos.models import OrdenCombo

    def _fecha(valor):
        return valor.strftime('%d/%m/%Y') if valor else ''

    historial = {}

    entregas_modulo = (
        ('paquete',
         Paquete.objects.filter(destinatario_id__in=ids, estado='entregado')
         .order_by('destinatario_id', '-fecha_entrega_real')
         .values('destinatario_id', 'id', 'codigo_seguimiento',
                 'fecha_entrega_real'),
         'codigo_seguimiento', 'fecha_entrega_real'),
        ('remesa',
         Remesa.objects.filter(destinatario_id__in=ids, estado='entregada')
         .order_by('destinatario_id', '-fecha_entrega')
         .values('destinatario_id', 'id', 'codigo', 'fecha_entrega'),
         'codigo', 'fecha_entrega'),
        ('combo',
         OrdenCombo.objects.filter(destinatario_id__in=ids, estado='entregada')
         .order_by('destinatario_id', '-fecha_entrega')
         .values('destinatario_id', 'id', 'codigo', 'fecha_entrega'),
         'codigo', 'fecha_entrega'),
    )
    for modulo, qs_mod, campo_codigo, campo_fecha in entregas_modulo:
        for fila in qs_mod:
            lista = (historial.setdefault(fila['destinatario_id'], {})
                     .setdefault(modulo, []))
            if len(lista) >= maximo:
                continue
            lista.append({'id': fila['id'],
                          'codigo': fila[campo_codigo],
                          'fecha': _fecha(fila[campo_fecha])})
    return historial


@requiere_rol(*ROLES_TODOS)
def destinatarios_list_create(request):
    """
    GET  /api/destinatarios/?cliente=<id>&search=<texto>&reparto=<codigo>
         &con_coordenadas=1 → todo el personal (mapa de reparto, filtros)
    POST /api/destinatarios/  (JSON) → solo Miami (guard por método)
    """
    if request.method == 'GET':
        # Listado siempre alfabético por nombre (clientes y destinatarios se
        # revisan por nombre en todas las pantallas).
        qs = Destinatario.objects.select_related('cliente').all().order_by('nombre_completo')

        # Historial de últimas entregas para la ficha del mapa
        # (?con_historial=1: fecha + código de los últimos entregados)
        con_historial = bool(request.GET.get('con_historial'))

        cliente_id = request.GET.get('cliente')
        if cliente_id:
            qs = qs.filter(cliente_id=cliente_id)

        reparto = request.GET.get('reparto')
        if reparto:
            qs = qs.filter(reparto=reparto)

        # Para el mapa: solo los que tienen ubicación GPS marcada
        if request.GET.get('con_coordenadas'):
            qs = qs.filter(latitud__isnull=False, longitud__isnull=False)

        # Para las rutas de reparto y el mapa: destinatarios con PENDIENTES
        # de cualquiera de los módulos (paquetes en_cuba o remesas pagadas).
        # El parámetro ?modulos=remesa,paquete filtra por módulo.
        if request.GET.get('con_pendientes'):
            modulos = {
                m.strip() for m in (request.GET.get('modulos') or '').split(',')
                if m.strip()
            } or {'paquete', 'remesa', 'combo'}
            condicion = Q()
            if 'paquete' in modulos:
                condicion |= Q(paquetes__estado='en_cuba')
            if 'remesa' in modulos:
                condicion |= Q(remesas__estado='pagada')
            if 'combo' in modulos:
                condicion |= Q(ordenes_combo__estado__in=['pagada', 'consolidada',
                                                          'entregada_parcial'])
            qs = qs.filter(
                condicion,
                latitud__isnull=False,
                longitud__isnull=False,
            ).distinct()

        search = request.GET.get('search')
        if search:
            qs = qs.filter(
                Q(nombre_completo__icontains=search) |
                Q(ci__icontains=search) |
                Q(telefono__icontains=search) |
                Q(telefono2__icontains=search) |
                Q(domicilio_exacto__icontains=search)
            )

        # Anotar los módulos con pendientes de cada destinatario cuando se
        # pidió la lista de pendientes (el mapa usa ?con_pendientes=1)
        if request.GET.get('con_pendientes'):
            ids_paquete = set(Destinatario.objects.filter(
                paquetes__estado='en_cuba').values_list('id', flat=True))
            try:
                from apps.remesas.models import Remesa
                ids_remesa = set(Destinatario.objects.filter(
                    remesas__estado='pagada').values_list('id', flat=True))
            except Exception:
                ids_remesa = set()
            try:
                from apps.combos.models import OrdenCombo
                ids_combo = set(Destinatario.objects.filter(
                    ordenes_combo__estado__in=['pagada', 'consolidada',
                                               'entregada_parcial'])
                    .values_list('id', flat=True))
            except Exception:
                ids_combo = set()

            salida = []
            # Con ?con_codigos=1 se adjuntan además los códigos (e ids) de los
            # pendientes de cada módulo, para hacerlos clicables en el mapa.
            con_codigos = bool(request.GET.get('con_codigos'))
            historial_mapa = _historial_entregas([d.id for d in qs]) \
                if con_historial else None
            for d in qs:
                item = _destinatario_json(d)
                modulos = []
                if d.id in ids_paquete:
                    modulos.append('paquete')
                    pend_pq = list(d.paquetes.filter(estado='en_cuba')
                                   .select_related('cliente'))
                    item['paquetes_pendientes'] = len(pend_pq)
                    if con_codigos:
                        item['paquetes'] = [
                            {'id': p.id,
                             'codigo_seguimiento': p.codigo_seguimiento,
                             # Para el tooltip unificado del mapa
                             # (cliente · destinatario / estado)
                             'cliente': (p.cliente.nombre_completo
                                         if p.cliente else None),
                             'estado_display': p.get_estado_display()}
                            for p in pend_pq]
                if d.id in ids_remesa:
                    modulos.append('remesa')
                    pend_rm = list(d.remesas.filter(estado='pagada')
                                   .select_related('cliente'))
                    item['remesas_pendientes'] = len(pend_rm)
                    if con_codigos:
                        item['remesas'] = [
                            {'id': r.id, 'codigo': r.codigo,
                             'cliente': (r.cliente.nombre_completo
                                         if r.cliente else None),
                             'estado_display': r.get_estado_display()}
                            for r in pend_rm]
                if d.id in ids_combo:
                    modulos.append('combo')
                    pend_cb = list(d.ordenes_combo.filter(
                        estado__in=['pagada', 'consolidada',
                                    'entregada_parcial'])
                        .select_related('cliente'))
                    item['combos_pendientes'] = len(pend_cb)
                    if con_codigos:
                        item['combos'] = [
                            {'id': o.id, 'codigo': o.codigo,
                             'cliente': (o.cliente.nombre_completo
                                         if o.cliente else None),
                             'estado_display': o.get_estado_display()}
                            for o in pend_cb]
                item['modulos'] = modulos
                if con_historial:
                    item['historial_entregas'] = historial_mapa.get(d.id) or {}
                salida.append(item)
            return JsonResponse(salida, safe=False)

        salida = [_destinatario_json(d) for d in qs]
        if con_historial:
            historial_mapa = _historial_entregas([item['id'] for item in salida])
            for item in salida:
                item['historial_entregas'] = historial_mapa.get(item['id']) or {}
        return JsonResponse(salida, safe=False)

    if request.method == 'POST':
        # Miami crea destinatarios; Holguín solo edita. El decorador solo
        # exige sesión (ROLES_TODOS); la regla por método se aplica aquí.
        user = getattr(request, 'user', None)
        if not (user.is_superuser or tiene_rol(user, *ROLES_MIAMI)):
            return JsonResponse({'error': 'No tienes permisos para crear destinatarios'}, status=403)

        try:
            data = json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)

        cliente_id = data.get('cliente_id') or data.get('cliente')
        if not cliente_id:
            return JsonResponse({'error': 'Debe indicar el cliente asociado'}, status=400)

        try:
            cliente = Cliente.objects.get(id=cliente_id)
        except Cliente.DoesNotExist:
            return JsonResponse({'error': 'Cliente no encontrado'}, status=404)

        try:
            d = Destinatario(
                cliente=cliente,
                nombre_completo=data.get('nombre_completo', '').strip(),
                ci=data.get('ci') or None,
                domicilio_exacto=data.get('domicilio_exacto', '').strip(),
                referencias=data.get('referencias', ''),
                provincia=data.get('provincia', 'HOL'),
                municipio=data.get('municipio', ''),
                reparto=data.get('reparto', ''),
                telefono=data.get('telefono', ''),
                telefono2=data.get('telefono2') or None,
                latitud=_a_decimal(data.get('latitud')),
                longitud=_a_decimal(data.get('longitud')),
            )
            d.full_clean()
            d.save()
        except ValidationError as e:
            return JsonResponse({'error': 'Datos inválidos', 'detalle': e.message_dict}, status=400)
        except Exception as e:
            logger.error(f'Error al crear destinatario: {e}', exc_info=True)
            return JsonResponse({'error': str(e)}, status=500)

        return JsonResponse(_destinatario_json(d), status=201)

    return JsonResponse({'error': 'Método no permitido'}, status=405)


@requiere_rol(*ROLES_LECTURA_PAQUETES)
def destinatarios_gpx(request):
    """
    GET /api/destinatarios/gpx/?reparto=<codigo>&fecha=YYYY-MM-DD

    Exporta todos los destinatarios (con su domicilio, reparto, teléfonos y
    referencias) como archivo GPX 1.1 compatible con Locus Map / OsmAnd para
    mapeo offline en Android.
    """
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    qs = Destinatario.objects.select_related('cliente').filter(
        latitud__isnull=False, longitud__isnull=False
    )

    reparto = request.GET.get('reparto')
    if reparto:
        qs = qs.filter(reparto=reparto)

    fecha = request.GET.get('fecha')
    if fecha:
        # Solo destinatarios con paquetes recibidos en esa fecha
        qs = qs.filter(
            paquetes__fecha_recepcion__date=fecha,
            paquetes__estado__in=['en_cuba', 'entregado'],
        ).distinct()

    waypoints = []
    for d in qs:
        # Teléfonos visibles directamente en el nombre del punto (Locus/OsmAnd
        # muestran el <name> bajo el pin sin necesidad de abrir el waypoint)
        telefonos = ', '.join([t for t in (d.telefono, d.telefono2) if t])
        nombre = f"{d.get_reparto_display()} - {d.nombre_completo}"
        if telefonos:
            nombre += f" ☎ {telefonos}"
        cmt = (
            f"ID: {d.id} | {d.nombre_completo} | {d.domicilio_exacto} | "
            f"Reparto: {d.get_reparto_display()} | Tel: {telefonos or 'sin teléfono'}"
        )
        if d.referencias:
            cmt += f" | Ref: {d.referencias}"
        if d.ci:
            cmt += f" | CI: {d.ci}"

        desc = (
            f"📞 Teléfonos: {telefonos or 'sin teléfono'}\n"
            f"📍 {d.domicilio_exacto}\n"
            f"🏘️ Reparto: {d.get_reparto_display()}, {d.get_municipio_display()}"
        )
        if d.referencias:
            desc += f"\n📝 Ref: {d.referencias}"

        waypoints.append(
            f'  <wpt lat="{d.latitud}" lon="{d.longitud}">\n'
            f'    <name>{escape(nombre)}</name>\n'
            f'    <cmt>{escape(cmt)}</cmt>\n'
            f'    <desc>{escape(desc)}</desc>\n'
            f'  </wpt>'
        )

    ahora = timezone.now().strftime('%Y-%m-%dT%H:%M:%SZ')
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="Miami305 Travel" '
        'xmlns="http://www.topografix.com/GPX/1/1">\n'
        f'  <metadata><name>Destinatarios Miami305</name>'
        f'<time>{ahora}</time></metadata>\n'
        + '\n'.join(waypoints) +
        '\n</gpx>'
    )

    respuesta = HttpResponse(gpx, content_type='application/gpx+xml')
    respuesta['Content-Disposition'] = 'attachment; filename="destinatarios_miami305.gpx"'
    return respuesta


@requiere_rol(*ROLES_LECTURA_PAQUETES)
def destinatario_detail(request, destinatario_id):
    """
    GET    /api/destinatarios/<id>/
    PUT    /api/destinatarios/<id>/  (JSON)
    DELETE /api/destinatarios/<id>/
    """
    try:
        d = Destinatario.objects.select_related('cliente').get(id=destinatario_id)
    except Destinatario.DoesNotExist:
        return JsonResponse({'error': 'Destinatario no encontrado'}, status=404)

    # El decorador exige sesión (ROLES_LECTURA_PAQUETES ≡ ROLES_TODOS:
    # lectura y edición para todo el personal); eliminar solo admin.
    if request.method == 'DELETE' and not (
            request.user.is_superuser or tiene_rol(request.user, *ROLES_ADMIN)):
        return JsonResponse(
            {'error': 'Solo un administrador puede eliminar destinatarios'},
            status=403,
        )

    if request.method == 'GET':
        return JsonResponse(_destinatario_json(d))

    if request.method in ('PUT', 'PATCH'):
        try:
            data = json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)

        campos_simples = [
            'nombre_completo', 'ci', 'domicilio_exacto', 'referencias',
            'provincia', 'municipio', 'reparto', 'telefono', 'telefono2',
        ]
        for campo in campos_simples:
            if campo in data:
                setattr(d, campo, data[campo] or None if campo in ('ci', 'telefono2') else data[campo])

        if 'latitud' in data:
            d.latitud = _a_decimal(data['latitud'])
        if 'longitud' in data:
            d.longitud = _a_decimal(data['longitud'])

        try:
            d.full_clean()
            d.save()
        except ValidationError as e:
            return JsonResponse({'error': 'Datos inválidos', 'detalle': e.message_dict}, status=400)
        except Exception as e:
            logger.error(f'Error al actualizar destinatario: {e}', exc_info=True)
            return JsonResponse({'error': str(e)}, status=500)

        return JsonResponse(_destinatario_json(d))

    if request.method == 'DELETE':
        # Un destinatario con paquetes no debe borrarse (PROTECT)
        if d.paquetes.exists():
            return JsonResponse(
                {'error': 'No se puede eliminar: el destinatario tiene paquetes asociados'},
                status=400
            )
        d.delete()
        return JsonResponse({'success': True})

    return JsonResponse({'error': 'Método no permitido'}, status=405)
