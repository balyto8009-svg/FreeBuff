"""
apps/core/views/desktop_views.py
Ubicación: Miami305/apps/core/views/desktop_views.py

DESCRIPCIÓN:
Instantánea única para la app de escritorio (Electron).

La app guarda esta foto en su SQLite local, así que puede abrirse y operar
sin internet. Las ESCRITURAS nunca van directas a la base: se encolan en la
app y se envían a los endpoints normales de la API (este módulo es de solo
lectura), de modo que Django sigue siendo la única fuente de verdad y se
respetan validaciones, tarifas, códigos y permisos.

GET /api/desktop/snapshot/
"""
import logging
from datetime import timedelta

from django.db.models import Count, Sum
from django.http import JsonResponse
from django.utils import timezone

from apps.combos.models import OrdenCombo
from apps.core.models import Categoria, Cliente, Destinatario, Envio, Paquete
from apps.notificaciones.models import Notificacion
from apps.remesas.models import Remesa

from ..permissions.roles import ROLES_TODOS, es_admin, requiere_rol, roles_de

logger = logging.getLogger(__name__)

# Tope de filas por entidad: la app es de uso operativo, no un archivo
# histórico. Con los volúmenes actuales (decenas de filas) sobra de largo.
MAX_FILAS = 5000


def _iso(valor):
    return valor.isoformat() if valor else None


def _num(valor):
    return float(valor or 0)


@requiere_rol(*ROLES_TODOS)
def snapshot_view(request):
    """Foto completa del estado operativo para sincronizar la app local."""
    try:
        generado = timezone.now()
        usuario = request.user

        paquetes = (
            Paquete.objects.select_related('cliente', 'destinatario')
            .order_by('-fecha_recepcion')[:MAX_FILAS]
        )
        datos_paquetes = []
        for p in paquetes:
            bulto = None
            try:
                bulto = p.bulto_actual
            except Exception:
                bulto = None
            datos_paquetes.append({
                'id': p.id,
                'codigo': p.codigo_seguimiento,
                'cliente_id': p.cliente_id,
                'cliente': p.cliente.nombre_completo if p.cliente else '',
                'cliente_telefono': p.cliente.telefono if p.cliente else '',
                'destinatario_id': p.destinatario_id,
                'destinatario': p.destinatario.nombre_completo if p.destinatario else '',
                'destinatario_telefono': p.destinatario.telefono if p.destinatario else '',
                'municipio': p.destinatario.get_municipio_display() if p.destinatario else '',
                'reparto': p.destinatario.get_reparto_display() if p.destinatario else '',
                'estado': p.estado,
                'estado_display': p.get_estado_display(),
                'peso': _num(p.peso_total_kg),
                'tarifa': _num(p.tarifa),
                'descripcion': p.descripcion,
                'fecha_recepcion': _iso(p.fecha_recepcion),
                'fecha_entrega_real': _iso(p.fecha_entrega_real),
                'bulto_id': bulto.id if bulto else None,
                'bulto_codigo': bulto.codigo_bulto if bulto else None,
            })

        clientes = Cliente.objects.order_by('nombre_completo')[:MAX_FILAS]
        datos_clientes = [{
            'id': c.id,
            'nombre': c.nombre_completo,
            'domicilio': c.domicilio,
            'telefono': c.telefono,
            'email': c.email,
            'activo': bool(c.activo),
            'fecha_registro': _iso(c.fecha_registro),
        } for c in clientes]

        destinatarios = (
            Destinatario.objects.select_related('cliente')
            .order_by('nombre_completo')[:MAX_FILAS]
        )
        datos_destinatarios = [{
            'id': d.id,
            'cliente_id': d.cliente_id,
            'cliente': d.cliente.nombre_completo if d.cliente else '',
            'nombre': d.nombre_completo,
            'telefono': d.telefono,
            'domicilio': d.domicilio_exacto,
            'provincia': d.get_provincia_display(),
            'municipio': d.get_municipio_display(),
            'reparto': d.get_reparto_display(),
            'lat': _num(d.latitud) or None,
            'lng': _num(d.longitud) or None,
        } for d in destinatarios]

        bultos = (
            Envio.objects.select_related('creado_por')
            .order_by('-fecha_creacion')[:MAX_FILAS]
        )
        datos_bultos = [{
            'id': b.id,
            'codigo': b.codigo_bulto,
            'estado': b.estado,
            'estado_display': b.get_estado_display(),
            'cantidad_paquetes': b.cantidad_paquetes,
            'peso_total': _num(b.peso_total),
            'aerolinea': b.aerolinea,
            'numero_vuelo': b.numero_vuelo,
            'fecha_creacion': _iso(b.fecha_creacion),
            'fecha_salida': _iso(b.fecha_hora_salida or b.fecha_salida),
            'fecha_llegada': _iso(b.fecha_hora_llegada or b.fecha_llegada_cuba),
        } for b in bultos]

        remesas = Remesa.objects.select_related('cliente', 'destinatario').order_by(
            '-fecha_creacion')[:MAX_FILAS]
        datos_remesas = [{
            'id': r.id,
            'codigo': r.codigo,
            'cliente': r.cliente.nombre_completo if r.cliente else '',
            'destinatario': r.destinatario.nombre_completo if r.destinatario else '',
            'monto_usd': _num(r.monto_usd),
            'total_cobrado_usd': _num(r.total_cobrado_usd),
            'monto_entregado_mn': _num(r.monto_entregado_mn),
            'moneda_entrega': r.moneda_entrega,
            'estado': r.estado,
            'estado_display': r.get_estado_display(),
            'fecha_creacion': _iso(r.fecha_creacion),
        } for r in remesas]

        ordenes = OrdenCombo.objects.select_related('combo', 'cliente').order_by(
            '-fecha_creacion')[:MAX_FILAS]
        datos_combos = [{
            'id': o.id,
            'codigo': o.codigo,
            'combo': o.combo.nombre if o.combo else '',
            'cliente': o.cliente.nombre_completo if o.cliente else '',
            'precio_usd': _num(o.precio_usd),
            'estado': o.estado,
            'estado_display': o.get_estado_display(),
            'productos_pendientes': getattr(o, 'productos_pendientes', None),
            'fecha_creacion': _iso(o.fecha_creacion),
        } for o in ordenes]

        categorias = [{
            'id': c.id,
            'nombre': c.nombre,
            'precio_por_kg': _num(c.precio_por_kg),
        } for c in Categoria.objects.filter(activo=True).order_by('nombre')]

        por_estado = {
            fila['estado']: fila['total']
            for fila in Paquete.objects.values('estado').annotate(total=Count('id'))
        }

        ahora = timezone.now()
        inicio_mes = ahora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        hace_30 = ahora - timedelta(days=30)
        admin = es_admin(usuario)

        stats = {
            'paquetes_total': Paquete.objects.count(),
            'paquetes_por_estado': por_estado,
            'paquetes_ultimos_30': Paquete.objects.filter(
                fecha_recepcion__gte=hace_30).count(),
            'clientes_total': Cliente.objects.count(),
            'destinatarios_total': Destinatario.objects.count(),
            'bultos_activos': Envio.objects.exclude(
                estado__in=['completado', 'cancelado']).count(),
            'remesas_por_entregar': Remesa.objects.filter(estado='pagada').count(),
            'combos_por_comprar': OrdenCombo.objects.filter(estado='pagada').count(),
            'combos_por_entregar': OrdenCombo.objects.filter(
                estado__in=['consolidada', 'entregada_parcial']).count(),
            'ingresos_mes': _num(Paquete.objects.filter(
                fecha_recepcion__gte=inicio_mes).aggregate(t=Sum('tarifa'))['t']),
        }

        return JsonResponse({
            'generado_en': generado.isoformat(),
            'usuario': {
                'id': usuario.id,
                'username': usuario.username,
                'nombre': (f'{usuario.first_name} {usuario.last_name}').strip()
                          or usuario.username,
                'rol': getattr(usuario, 'rol', ''),
                'roles': sorted(roles_de(usuario)),
                'is_admin': admin,
            },
            'stats': stats,
            'categorias': categorias,
            'clientes': datos_clientes,
            'destinatarios': datos_destinatarios,
            'paquetes': datos_paquetes,
            'bultos': datos_bultos,
            'remesas': datos_remesas,
            'combos': datos_combos,
            'notificaciones_no_leidas': Notificacion.objects.filter(
                usuario=usuario, leida=False).count(),
        })
    except Exception as exc:  # pragma: no cover - salvaguarda de diagnóstico
        logger.exception('snapshot_view: %s', exc)
        return JsonResponse({'error': 'No se pudo generar la instantánea'}, status=500)
