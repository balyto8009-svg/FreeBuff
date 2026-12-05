"""
apps/notificaciones/services.py
Ubicación: Miami305/apps/notificaciones/services.py

DESCRIPCIÓN:
Servicio central para crear notificaciones. Lo usan los demás módulos
(remesas, combos, paquetes) para avisar a usuarios por rol o directamente.
Los fallos de notificación NUNCA deben interrumpir la operación principal:
se registran en el log y se ignoran.
"""
import logging

from apps.users.models import Usuario

from .models import Notificacion

logger = logging.getLogger(__name__)


def notificar(usuario, titulo, mensaje='', tipo='info', url='', datos=None):
    """Crea una notificación a UN usuario. Nunca lanza excepciones."""
    try:
        return Notificacion.objects.create(
            usuario=usuario,
            titulo=titulo[:150],
            mensaje=mensaje or '',
            tipo=tipo,
            url=url or '',
            datos=datos,
        )
    except Exception:
        logger.exception('No se pudo notificar a %s: %s', usuario, titulo)
        return None


def notificar_a_roles(roles, titulo, mensaje='', tipo='info', url='', datos=None):
    """
    Crea la misma notificación a todos los usuarios activos con alguno de los
    roles indicados (rol principal o adicional). Devuelve la cantidad creada.
    """
    try:
        usuarios = [
            u for u in Usuario.objects.filter(is_active=True)
            if u.is_superuser or (set(u.roles_efectivos()) & set(roles))
        ]
        for u in usuarios:
            notificar(u, titulo, mensaje, tipo, url, datos)
        return len(usuarios)
    except Exception:
        logger.exception('No se pudo notificar a roles %s: %s', roles, titulo)
        return 0


def mis_notificaciones(usuario, solo_no_leidas=False, limite=50):
    qs = Notificacion.objects.filter(usuario=usuario)
    if solo_no_leidas:
        qs = qs.filter(leida=False)
    return list(qs[:limite])
