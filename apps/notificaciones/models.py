"""
apps/notificaciones/models.py
Ubicación: Miami305/apps/notificaciones/models.py

DESCRIPCIÓN:
Notificación IN-APP persistente, por usuario. Sirve a la campana de la web
(y futuro push Android vía FCM). No reemplaza el email/WhatsApp: es el
registro interno que cada usuario consulta y marca como leído.
"""
from django.conf import settings
from django.db import models


class Notificacion(models.Model):
    TIPOS = [
        ('info', 'Información'),
        ('success', 'Éxito'),
        ('warning', 'Advertencia'),
        ('danger', 'Urgente'),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notificaciones',
        verbose_name='Usuario',
    )
    titulo = models.CharField(max_length=150)
    mensaje = models.TextField()
    tipo = models.CharField(max_length=10, choices=TIPOS, default='info')
    url = models.CharField(
        max_length=200, blank=True,
        help_text='Ruta del frontend a la que lleva la notificación (p. ej. /holguin)',
    )
    leida = models.BooleanField(default=False, db_index=True)
    leida_en = models.DateTimeField(null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_index=True)
    datos = models.JSONField(null=True, blank=True)

    class Meta:
        verbose_name = 'Notificación'
        verbose_name_plural = 'Notificaciones'
        ordering = ['-fecha_creacion']
        indexes = [models.Index(fields=['usuario', 'leida'])]

    def __str__(self):
        return f'{self.usuario} · {self.titulo}'
