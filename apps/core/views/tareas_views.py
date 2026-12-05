"""
apps/core/views/tareas_views.py
Ubicación: Miami305/apps/core/views/tareas_views.py

DESCRIPCIÓN:
Ejecución de las tareas periódicas por HTTP.

En el servidor propio las lanza Celery Beat (config/settings/base.py,
CELERY_BEAT_SCHEDULE). Render Free no ofrece workers ni cron, así que el
mismo trabajo se dispara desde GitHub Actions:

    POST /api/tareas/ejecutar/
    X-Tareas-Token: <TAREAS_API_TOKEN>
    {"tarea": "sincronizar_tasa_toque"}

Las tareas son idempotentes: repetirlas no duplica datos ni notificaciones
(la de combos limita a una notificación por orden y día).
"""
import hmac
import json
import logging

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)


def _ejecutar_sincronizar_tasa_toque():
    """Misma lógica que Celery Beat y el command sincronizar_tasa."""
    from services.tasa_toque_service import sincronizar_tasa

    return sincronizar_tasa(usuario=None)


def _ejecutar_notificar_combos_pendientes():
    """Misma lógica que el command notificar_combos_pendientes."""
    from apps.combos.services import notificar_productos_pendientes

    return {'notificaciones': notificar_productos_pendientes()}


# Nombre público -> función. Para añadir una tarea periódica basta con
# registrarla aquí y en el workflow que la dispara.
TAREAS = {
    'sincronizar_tasa_toque': _ejecutar_sincronizar_tasa_toque,
    'notificar_combos_pendientes': _ejecutar_notificar_combos_pendientes,
}


@csrf_exempt
@require_POST
def ejecutar_tarea(request):
    """Ejecuta una tarea registrada en TAREAS. Solo para sistemas externos."""
    token = getattr(settings, 'TAREAS_API_TOKEN', '') or ''
    if not token:
        # Sin token configurado el endpoint queda cerrado, nunca abierto.
        return JsonResponse(
            {'error': 'TAREAS_API_TOKEN no está configurado en el servidor'},
            status=503,
        )

    recibido = request.headers.get('X-Tareas-Token', '')
    if not hmac.compare_digest(recibido, token):
        logger.warning('ejecutar_tarea: token inválido desde %s',
                       request.META.get('REMOTE_ADDR'))
        return JsonResponse({'error': 'Token inválido'}, status=403)

    try:
        datos = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON inválido'}, status=400)

    nombre = datos.get('tarea')
    ejecutor = TAREAS.get(nombre)
    if ejecutor is None:
        return JsonResponse(
            {'error': f'Tarea desconocida: {nombre!r}', 'tareas': sorted(TAREAS)},
            status=400,
        )

    try:
        resultado = ejecutor()
    except Exception:
        logger.exception('ejecutar_tarea: falló %s', nombre)
        return JsonResponse({'error': f'La tarea {nombre} falló'}, status=500)

    logger.info('ejecutar_tarea: %s ejecutada', nombre)
    return JsonResponse(
        {'tarea': nombre, 'resultado': resultado},
        encoder=DjangoJSONEncoder,
    )
