"""
apps/combos/management/commands/notificar_combos_pendientes.py
Ubicación: Miami305/apps/combos/management/commands/notificar_combos_pendientes.py

DESCRIPCIÓN:
Notificación DIARIA de los combos con productos pendientes de compra
(órdenes «Pendiente de Compra», incluidas las heredadas de una entrega
parcial: COM-2026-0009-1). Avisa a Holguín (compra) y mensajeros (entrega),
máximo una notificación por orden al día.

La lógica vive en apps/combos/services.py; este command es la vía de
consola/cron y la tarea Celery notificar_combos_pendientes_task
(apps/core/tasks.py, programada en CELERY_BEAT_SCHEDULE) es la vía
periódica. Ambas usan la misma función y respetan el tope de una por día.
"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = ('Notifica a destino los combos con productos pendientes de compra '
            '(incluye herederas); máximo una notificación por orden al día.')

    def handle(self, *args, **options):
        from apps.combos.services import notificar_productos_pendientes

        creadas = notificar_productos_pendientes()
        self.stdout.write(self.style.SUCCESS(
            f'Notificaciones de combos pendientes creadas: {creadas}'))
