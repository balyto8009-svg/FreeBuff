"""
apps/remesas/models.py
Ubicación: Miami305/apps/remesas/models.py

DESCRIPCIÓN:
Módulo Remesas: envío de dinero Miami -> Holguín.
  - El cliente (ya registrado o nuevo) solicita la remesa en la agencia o
    por teléfono y deposita el monto en Miami.
  - La agencia cobra un % de envío configurable por el administrador
    (por defecto 15%).
  - Al CONFIRMARSE EL PAGO se crea la remesa lista para entrega: entra en
    "Operaciones Destino" y se notifica a holguin + mensajeros, quienes
    entregan con foto de evidencia.
"""
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import Cliente, Destinatario


class ConfigRemesas(models.Model):
    """
    Configuración del módulo (fila única, id=1): porcentaje de envío que
    puede cambiar el administrador desde la propia página de Remesas.
    """
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    porcentaje_envio = models.DecimalField(
        max_digits=5, decimal_places=2, default=15,
        verbose_name='Costo de envío (%)',
        help_text='Porcentaje que se cobra sobre el monto a enviar.',
    )
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuración de remesas'
        verbose_name_plural = 'Configuración de remesas'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obtener(cls):
        obj, _ = cls.objects.get_or_create(id=1)
        return obj

    def __str__(self):
        return f'Costo de envío: {self.porcentaje_envio}%'


class Remesa(models.Model):
    # Display unificado en todo el sistema (Gestión, Registros, Dashboard,
    # Operaciones Destino): Solicitada / Pagada / Por Entregar / Entregada /
    # Cancelada. Las keys NO cambian (compatibilidad de datos).
    ESTADOS = [
        ('solicitada', 'Solicitada'),
        ('pagada', 'Por Entregar'),
        ('entregada', 'Entregada'),
        ('cancelada', 'Cancelada'),
    ]

    METODOS_PAGO = [
        ('efectivo', 'Efectivo en la agencia'),
        ('zelle', 'Zelle'),
        ('transferencia', 'Transferencia bancaria'),
        ('tarjeta', 'Tarjeta'),
    ]

    # Moneda en la que se ENTREGA al destinatario en Cuba:
    #  - USD: entrega en dólares.
    #  - MN: moneda nacional; se entrega monto_usd x tasa delToque.
    MONEDAS_ENTREGA = [
        ('usd', 'Dólares (USD)'),
        ('mn', 'Moneda Nacional (MN) — tasa elToque'),
    ]

    codigo = models.CharField(max_length=20, unique=True, editable=False)
    cliente = models.ForeignKey(
        Cliente, on_delete=models.PROTECT, related_name='remesas',
        verbose_name='Cliente (remitente)',
    )
    destinatario = models.ForeignKey(
        Destinatario, on_delete=models.PROTECT, related_name='remesas',
        verbose_name='Destinatario',
    )
    monto_usd = models.DecimalField(max_digits=10, decimal_places=2)
    porcentaje_envio = models.DecimalField(max_digits=5, decimal_places=2)
    costo_envio_usd = models.DecimalField(max_digits=10, decimal_places=2)
    total_cobrado_usd = models.DecimalField(max_digits=10, decimal_places=2)

    estado = models.CharField(max_length=12, choices=ESTADOS, default='solicitada')
    metodo_pago = models.CharField(max_length=15, choices=METODOS_PAGO, blank=True)
    referencia_pago = models.CharField(max_length=100, blank=True)

    # Entrega en Moneda Nacional (MN): la agencia cobra en USD en Miami y
    # entrega MN en Cuba usando la TASA INFORMAL de elToque (elToque).
    moneda_entrega = models.CharField(
        max_length=3, choices=MONEDAS_ENTREGA, default='usd',
        help_text='Moneda en que se entrega al destinatario en Cuba.')
    tasa_toque = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text='Tasa informal USD/MN de elToque fijada al confirmar el pago.')
    monto_entregado_mn = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
        help_text='MN a entregar: monto_usd × tasa elToque.')

    solicitada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='remesas_solicitadas',
    )
    confirmada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='remesas_confirmadas',
    )
    entregada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='remesas_entregadas',
    )
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)
    fecha_entrega = models.DateTimeField(null=True, blank=True)

    foto_entrega = models.ImageField(
        upload_to='remesas/entregas/%Y/%m/',
        null=True, blank=True,
        help_text='Constancia fotográfica estampada de la entrega',
    )
    observacion_entrega = models.TextField(blank=True)

    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Remesa'
        verbose_name_plural = 'Remesas'
        ordering = ['-fecha_creacion']

    @classmethod
    def tasa_toque_actual(cls):
        """Tasa informal USD→MN de elToque vigente (config del sistema)."""
        try:
            from apps.core.models import ConfigTasaToque
            return ConfigTasaToque.obtener().tasa
        except Exception:
            return Decimal('720.00')

    def __str__(self):
        return f'{self.codigo} · {self.monto_usd}$ -> {self.destinatario}'

    def clean(self):
        if self.monto_usd is not None and self.monto_usd <= 0:
            raise ValidationError({'monto_usd': 'El monto debe ser mayor que cero.'})

    def calcular(self):
        """Recalcula comisión y total según el % vigente."""
        self.porcentaje_envio = ConfigRemesas.obtener().porcentaje_envio
        monto = self.monto_usd or Decimal('0')
        self.costo_envio_usd = (
            monto * self.porcentaje_envio / Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self.total_cobrado_usd = monto + self.costo_envio_usd
        if self.moneda_entrega == 'mn' and self.tasa_toque:
            self.monto_entregado_mn = (
                monto * self.tasa_toque
            ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        else:
            self.monto_entregado_mn = None

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = self._generar_codigo()
        self.calcular()
        super().save(*args, **kwargs)

    def _generar_codigo(self):
        year = timezone.now().year
        ultimo = Remesa.objects.filter(
            codigo__startswith=f'REM-{year}'
        ).order_by('codigo').last()
        numero = int(ultimo.codigo.split('-')[-1]) + 1 if ultimo else 1
        return f'REM-{year}-{numero:04d}'
