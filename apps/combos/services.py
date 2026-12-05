"""
apps/combos/services.py
Ubicación: Miami305/apps/combos/services.py

DESCRIPCIÓN:
Servicios del módulo Combos que no son vistas. Hoy solo hay uno:
`notificar_productos_pendientes`, la NOTIFICACIÓN DIARIA de los combos con
productos pendientes de compra (órdenes «Pendiente de Compra»), que incluye
las órdenes HEREDADAS creadas al pasar a entrega con entrega parcial
(COM-2026-0009-1). Avisa a Holguín (compra) y a los mensajeros (entrega).

La llaman dos vías:
  - El command `manage.py notificar_combos_pendientes` (consola/cron).
  - La tarea Celery `notificar_combos_pendientes_task` (Celery Beat, a diario).
"""
from django.utils import timezone

from apps.notificaciones.models import Notificacion
from apps.notificaciones.services import notificar_a_roles

from .models import OrdenCombo


def _faltantes_de_orden(orden):
    """Nombres de los productos aún SIN marcar de la orden (ni en almacén ni
    comprados): del checklist de combo, o de la lista de pendientes si es
    HEREDADA."""
    if orden.heredada_de_id:
        return [p.get('nombre') or '' for p in (orden.productos_pendientes or [])
                if not (p.get('en_almacen') or p.get('comprado'))]
    return [i.nombre for i in orden.combo.items.all() if not i.listo]


def notificar_productos_pendientes():
    """
    Notifica a destino los combos con productos pendientes de compra
    (estado «Pendiente de Compra», incluidas las herederas). CREA COMO
    MÁXIMO UNA NOTIFICACIÓN POR ORDEN AL DÍA (el título es determinista y se
    comprueba si ya se creó hoy antes de volver a avisar). Devuelve la
    cantidad de notificaciones creadas.
    """
    hoy = timezone.localdate()
    creadas = 0
    pendientes = (OrdenCombo.objects
                  .filter(estado='pagada')
                  .select_related('combo', 'destinatario', 'heredada_de')
                  .prefetch_related('combo__items'))
    for orden in pendientes:
        faltantes = [n for n in _faltantes_de_orden(orden) if n]
        if not faltantes:
            continue
        titulo = (f'🛒 Faltan {len(faltantes)} productos por comprar '
                  f'({orden.codigo})')
        if Notificacion.objects.filter(titulo=titulo, fecha_creacion__date=hoy).exists():
            continue  # Ya se avisó HOY de esta orden: no duplicar
        lista = ', '.join(faltantes)
        mensaje = (
            f'{orden.combo.nombre} para {orden.destinatario.nombre_completo}: '
            f'faltan por comprar {lista}. Cómprelos y entregue con constancia.')
        if orden.heredada_de_id:
            mensaje += (f' (Hereda de {orden.heredada_de.codigo}: entrega '
                        f'parcial pendiente de completar.)')
        creadas += notificar_a_roles(
            {'holguin', 'mensajero'}, titulo, mensaje,
            tipo='combo', url='/holguin', datos={'orden_id': orden.id},
        )
    return creadas
