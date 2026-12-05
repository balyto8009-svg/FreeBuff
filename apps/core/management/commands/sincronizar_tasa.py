"""
apps/core/management/commands/sincronizar_tasa.py
Ubicación: Miami305/apps/core/management/commands/sincronizar_tasa.py

DESCRIPCIÓN:
Sincroniza la tasa informal USD→MN publicada por elToque
(https://eltoque.com/tasas-de-cambio-cuba) con la configuración del
sistema (ConfigTasaToque + HistorialTasaToque).

La lógica vive en services/tasa_toque_service.py, la misma que usa la
vista tasa_toque_sincronizar de remesas; este comando es la vía de
consola y la tarea Celery sincronizar_tasa_toque_task (apps/core/tasks.py,
programada en CELERY_BEAT_SCHEDULE varias veces al día) es la vía
automática.

Uso:
    python manage.py sincronizar_tasa

Comportamiento:
    - Tasa nueva: la marca como vigente y registra el historial con
      fuente='eltoque' -> "Tasa elToque sincronizada: 1 USD = X MN."
    - Misma tasa que la última registrada: no duplica el historial.
    - elToque inaccesible o con su HTML cambiado: la tasa vigente queda
      como está y el comando termina en error (útil para detectarlo desde
      cron/Programador de tareas).
"""
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = ('Sincroniza la tasa elToque (USD a MN) desde eltoque.com y '
            'registra el historial si cambió.')

    def handle(self, *args, **options):
        from services.tasa_toque_service import sincronizar_tasa

        resultado = sincronizar_tasa(usuario=None)

        if resultado.get('ok'):
            if resultado.get('cambio'):
                self.stdout.write(self.style.SUCCESS(resultado['message']))
            else:
                self.stdout.write(resultado['message'])
            return

        # Sin tasa: no se toca la vigente y se sale con error (exit code 1).
        raise CommandError(resultado.get(
            'error', 'No se pudo sincronizar la tasa elToque.'))
