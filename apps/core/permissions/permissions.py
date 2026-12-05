from rest_framework import permissions

def _roles(user):
    """Roles efectivos del usuario (rol principal + roles_extra)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return set()
    try:
        return set(user.roles_efectivos())
    except Exception:
        return {getattr(user, 'rol', '') or ''}

class IsAdminOrEmployee(permissions.BasePermission):
    """
    Permiso para usuarios con rol admin, supervisor o empleado (personal de
    Miami). Considera también los roles adicionales (roles_extra).
    """
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.is_superuser or bool(_roles(request.user) & {'admin', 'empleado', 'supervisor'})

class IsAdmin(permissions.BasePermission):
    """
    Permiso solo para administradores (admin y superusuario).
    """
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.is_superuser or ('admin' in _roles(request.user))

class IsPublicTracking(permissions.BasePermission):
    """
    Permiso para acceso público al seguimiento
    """
    def has_permission(self, request, view):
        # Endpoint de seguimiento es público
        return True


class IsMiamiOrReadOnly(permissions.BasePermission):
    """
    Gestión de Paquetes: TODO el personal autenticado (Miami, Holguín y
    mensajeros) puede LEER los paquetes y su factura, pero solo el personal de
    Miami (admin/supervisor/empleado) o el superusuario puede crear, editar,
    eliminar o consolidar.

    Antes se usaba IsAdminOrEmployee, que excluía a holguin/mensajero y les
    devolvía 403 al abrir Gestión de Paquetes.
    """
    ROLES_MIAMI = {'admin', 'supervisor', 'empleado'}

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user.is_superuser:
            return True
        # Respetar los roles adicionales (roles_extra), no solo el principal
        try:
            roles = set(request.user.roles_efectivos())
        except Exception:
            roles = {getattr(request.user, 'rol', '') or ''}
        return bool(roles & self.ROLES_MIAMI)