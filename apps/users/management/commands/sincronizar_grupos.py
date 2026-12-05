"""
apps/users/management/commands/sincronizar_grupos.py
Ubicación: Miami305/apps/users/management/commands/sincronizar_grupos.py

DESCRIPCIÓN:
Alinea los GRUPOS de Django con la matriz de roles del sistema y asigna a
cada usuario a los grupos que corresponden a sus roles efectivos
(`rol` + `roles_extra`). Así el panel de administración de Django y cualquier
comprobación basada en grupos (`user.has_perm`, `user.groups`) quedan
coherentes con los permisos que la API ya aplica por rol.

Uso:
    python manage.py sincronizar_grupos

Es idempotente: puede ejecutarse las veces que haga falta.

Matriz de grupos → acciones sobre los modelos de apps core/tracking/reports/users:
    Administrador     : ver, crear, editar, eliminar
    Supervisor        : ver, crear, editar, eliminar
    Personal Miami    : ver, crear, editar
    Personal Holguín  : ver, editar   (solo lectura operativa + editar datos)
    Mensajero         : ver
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand

Usuario = get_user_model()

# rol interno → nombre del grupo de Django
ROLES_GRUPO = {
    'admin': 'Administrador',
    'supervisor': 'Supervisor',
    'empleado': 'Personal Miami',
    'holguin': 'Personal Holguín',
    'mensajero': 'Mensajero',
}

# acciones (codenames) permitidas por rol sobre cada modelo
ACCIONES_POR_ROL = {
    'admin': ('view', 'add', 'change', 'delete'),
    'supervisor': ('view', 'add', 'change', 'delete'),
    'empleado': ('view', 'add', 'change'),
    'holguin': ('view', 'change'),
    'mensajero': ('view',),
}

# aplicaciones cuyos modelos entran en la matriz
APPS = ('core', 'tracking', 'reports', 'users')


class Command(BaseCommand):
    help = 'Sincroniza los grupos de Django con los roles (rol + roles_extra) de los usuarios.'

    def handle(self, *args, **options):
        grupos = {rol: self._crear_grupo(nombre) for rol, nombre in ROLES_GRUPO.items()}
        for rol, grupo in grupos.items():
            asignados = self._sincronizar_permisos(grupo, ACCIONES_POR_ROL[rol])
            self.stdout.write(
                f'  • {grupo.name}: {asignados} permisos asignados'
            )

        # Sincronizar la pertenencia a grupos de cada usuario
        sincronizados = 0
        for usuario in Usuario.objects.all():
            try:
                roles = set(usuario.roles_efectivos())
            except Exception:
                roles = {usuario.rol}
            esperados = {grupos[r] for r in roles if r in grupos}
            if usuario.is_superuser:
                esperados = set(grupos.values())
            actuales = set(usuario.groups.all())
            if actuales != esperados:
                usuario.groups.set(esperados)
                sincronizados += 1

        self.stdout.write(self.style.SUCCESS(
            f'Grupos sincronizados. Usuarios actualizados: {sincronizados}.'
        ))

    def _crear_grupo(self, nombre):
        grupo, _ = Group.objects.get_or_create(name=nombre)
        return grupo

    def _sincronizar_permisos(self, grupo, acciones):
        """Deja en el grupo exactamente los permisos de la matriz."""
        esperados = set()
        ct_ids = ContentType.objects.filter(app_label__in=APPS).values_list('id', flat=True)
        for ct_id in ct_ids:
            for accion in acciones:
                # codename = acción + nombre del modelo (igual que Django)
                for permiso in Permission.objects.filter(
                    content_type_id=ct_id, codename__startswith=f'{accion}_'
                ):
                    esperados.add(permiso)

        grupo.permissions.set(esperados)
        return len(esperados)
