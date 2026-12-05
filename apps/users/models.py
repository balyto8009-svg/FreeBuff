"""
Modelo de Usuario personalizado para Miami305
"""
from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Modelo de usuario extendido con roles"""
    
    ROLES = [
        ('admin', 'Administrador'),
        ('supervisor', 'Supervisor/Gerente'),
        ('empleado', 'Empleado Miami'),
        ('holguin', 'Personal Holguín'),
        ('mensajero', 'Mensajero'),
        ('cliente', 'Cliente'),
    ]
    
    rol = models.CharField(
        max_length=20,
        choices=ROLES,
        default='cliente',
        verbose_name='Rol'
    )
    # Un usuario puede desempeñar VARIOS roles (p. ej. personal de Holguín
    # que también actúa como mensajero). El campo 'rol' sigue siendo el rol
    # principal (compatibilidad y display); los permisos suman todos.
    roles_extra = models.JSONField(
        default=list,
        blank=True,
        verbose_name='Roles adicionales',
        help_text='Lista de roles adicionales que desempeña el usuario, ej: ["mensajero"]',
    )
    telefono = models.CharField(
        max_length=20,
        blank=True,
        verbose_name='Teléfono'
    )
    activo = models.BooleanField(
        default=True,
        verbose_name='Activo'
    )
    fecha_contratacion = models.DateField(
        auto_now_add=True,
        verbose_name='Fecha de contratación'
    )
    
    class Meta:
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
        ordering = ['-date_joined']
    
    def __str__(self):
        return f"{self.username} - {self.get_rol_display()}"

    def roles_efectivos(self):
        """
        Conjunto de roles que el usuario desempeña: el principal + los
        adicionales (roles_extra). Los superusuarios lo hacen todo.
        """
        roles = {self.rol}
        try:
            for r in (self.roles_extra or []):
                if r:
                    roles.add(r)
        except Exception:
            pass
        return roles