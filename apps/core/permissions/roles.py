"""
apps/core/permissions/roles.py
Ubicación: Miami305/apps/core/permissions/roles.py

DESCRIPCIÓN:
Control de acceso por rol para toda la API.

MATRIZ DE PERMISOS:
| Acción                        | admin/supervisor | empleado (Miami) | holguin |
|-------------------------------|------------------|------------------|---------|
| Categorías y tarifas (CRUD)   | ✅               | ❌               | ❌      |
| Crear cliente                 | ✅               | ✅               | ❌      |
| Editar cliente                | ✅               | ✅               | ❌      |
| Eliminar cliente              | ✅               | ❌               | ❌      |
| Crear destinatario            | ✅               | ✅               | ❌      |
| Editar destinatario           | ✅               | ✅               | ✅      |
| Eliminar destinatario         | ✅               | ❌               | ❌      |
"""
from functools import wraps

from django.http import JsonResponse

ROLES_ADMIN = ('admin', 'supervisor')
ROLES_MIAMI = ('admin', 'supervisor', 'empleado')
ROLES_TODOS = ('admin', 'supervisor', 'empleado', 'holguin', 'mensajero')
ROLES_DESTINO = ('admin', 'supervisor', 'holguin', 'mensajero')
# Personal de destino (holguin y mensajeros) puede VER la Gestión de Paquetes
# (solo lectura + factura) pero no crear ni modificar nada en Miami.
ROLES_LECTURA_PAQUETES = ('admin', 'supervisor', 'empleado', 'holguin', 'mensajero')


def roles_de(user):
    """
    Conjunto de roles efectivos del usuario: rol principal + roles adicionales
    (un usuario puede desempeñar varios, p. ej. holguin + mensajero).
    """
    if user is None:
        return set()
    if getattr(user, 'roles_efectivos', None):
        try:
            return set(user.roles_efectivos())
        except Exception:
            pass
    return {getattr(user, 'rol', '') or ''}


def _rol_de(user):
    """Rol principal (compatibilidad con el código existente)."""
    return getattr(user, 'rol', '') or ''


def tiene_rol(user, *roles):
    """True si CUALQUIERA de los roles está entre los roles del usuario."""
    return bool(roles_de(user) & set(roles))


def es_admin(user):
    """True para administradores y supervisores/gerentes."""
    return tiene_rol(user, *ROLES_ADMIN)


def es_personal_miami(user):
    """True para quien puede gestionar clientes y paquetes en Miami."""
    return tiene_rol(user, *ROLES_MIAMI)


def puede_editar_destinatarios(user):
    """Miami y Holguín pueden editar destinatarios."""
    return tiene_rol(user, *ROLES_TODOS)


def es_mensajero(user):
    """True si el usuario desempeña el rol 'mensajero' (entregas en la calle)."""
    return 'mensajero' in roles_de(user)


def requiere_rol(*roles):
    """
    Decorador para vistas function-based: permite el acceso solo a los roles
    indicados (siempre autenticados). Devuelve 403 con un mensaje claro.

    Uso:
        @requiere_rol(*ROLES_ADMIN)
        def mi_vista(request): ...
    """
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            user = getattr(request, 'user', None)
            if user is None or not getattr(user, 'is_authenticated', False):
                return JsonResponse({'error': 'Debes iniciar sesión'}, status=403)
            if user.is_superuser or (roles_de(user) & set(roles)):
                return vista(request, *args, **kwargs)
            return JsonResponse({
                'error': 'No tienes permisos para esta acción',
                'detalle': f'Requiere rol: {", ".join(roles)}',
            }, status=403)
        return envoltura
    return decorador
