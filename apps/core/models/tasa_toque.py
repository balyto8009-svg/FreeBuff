"""
apps/core/models/tasa_toque.py
Ubicación: Miami305/apps/core/models/tasa_toque.py

DESCRIPCIÓN:
Tasa informal de cambio USD -> Moneda Nacional (MN) publicada por la
plataforma elToque. Con ella se calcula el monto en MN que se entrega en Cuba.

  - ConfigTasaToque: fila única (id=1) con la tasa VIGENTE.
  - HistorialTasaToque: cada cambio se registra con fecha, usuario y la
    variación respecto a la tasa anterior; alimenta la gráfica de variación
    de la configuración de remesas.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models


class ConfigTasaToque(models.Model):
    """Tasa USD→MN de elToque (fila única, id=1)."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    tasa = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('720.00'),
        verbose_name='Tasa elToque (MN por USD)',
        help_text='Cuántos pesos cubanos (MN) se entregan por cada dólar, '
                  'según la compra/venta informal de elToque.',
    )
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tasa elToque'
        verbose_name_plural = 'Tasa elToque'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obtener(cls):
        obj, _ = cls.objects.get_or_create(id=1)
        return obj

    def __str__(self):
        return f'1 USD = {self.tasa} MN (elToque)'


class HistorialTasaToque(models.Model):
    """Registro histórico de cada tasa elToque utilizada por el sistema."""
    FUENTES = [
        ('manual', 'Manual'),
        ('eltoque', 'elToque (automática)'),
    ]
    tasa = models.DecimalField(max_digits=10, decimal_places=2)
    variacion = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True,
        help_text='Diferencia (MN por USD) respecto a la tasa anterior.')
    fuente = models.CharField(
        max_length=10, choices=FUENTES, default='manual',
        help_text='Origen del dato: edición manual o sincronización '
                  'automática desde elToque.')
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='tasas_toque_registradas')
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Histórico de tasa elToque'
        verbose_name_plural = 'Histórico de tasas elToque'
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.tasa} MN/USD — {self.fecha:%d/%m/%Y %H:%M}'
