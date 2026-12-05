"""
apps/combos/models.py
Ubicación: Miami305/apps/combos/models.py

DESCRIPCIÓN:
Módulo Combos de Alimentos: la agencia publica combos (cestas de productos
con fotos y precio en USD); el cliente elige uno, da sus datos (remitente y
destinatario) y paga; al CONFIRMARSE EL PAGO se crea la orden de entrega que
entra en "Operaciones Destino" (Holguín). El personal de destino compra los
productos, registra los costos reales y, cuando el combo está completo,
entrega con constancia fotográfica estampada (igual que paquetes y remesas).
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import Cliente, Destinatario


class Combo(models.Model):
    """
    Combo publicado por la agencia (catálogo). Items = composición del combo
    (lo que debe recibir el destinatario). activo=False lo retira de la venta.
    """
    nombre = models.CharField(max_length=120, unique=True)
    descripcion = models.TextField(blank=True)
    precio_usd = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    foto = models.ImageField(
        upload_to='combos/catalogo/%Y/%m/', null=True, blank=True,
        help_text='Foto publicitaria del combo',
    )
    activo = models.BooleanField(default=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='combos_creados',
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    # Copia PERSONALIZADA creada al editar el combo desde una orden
    # concreta («Familiar Personalizado»). Las copias NO se muestran en el
    # catálogo: solo el original; la copia vive ligada a su orden/cliente.
    combo_padre = models.ForeignKey(
        'self', null=True, blank=True, related_name='variantes',
        on_delete=models.SET_NULL,
        help_text='Combo original del catálogo del que derivó esta copia '
                  'personalizada (null = es el combo original)')

    class Meta:
        verbose_name = 'Combo'
        verbose_name_plural = 'Catálogo de combos'
        ordering = ['-activo', 'nombre']

    def __str__(self):
        return f'{self.nombre} (${self.precio_usd})'

    @property
    def items_texto(self):
        """Composición como texto plano (para listados rápidos)."""
        partes = []
        for i in self.items.all():
            if i.unidad == 'u':
                partes.append(f'{i.cantidad} x {i.nombre}')
            else:
                partes.append(
                    f'{i.cantidad} {i.get_unidad_display().split(" (")[0]} de {i.nombre}')
        return ' ; '.join(partes)


class ComboItem(models.Model):
    """
    Producto que compone un combo (composición publicada).
    Sigue la compra en destino: «en almacén» (ya estaba disponible) o
    «comprado» (con su precio real); un producto queda LISTO cuando alguna
    de las dos casillas está marcada.
    """
    UNIDADES = [
        ('u', 'Unidad'),
        ('lb', 'Libra (lb)'),
        ('kg', 'Kilogramo (kg)'),
        ('paquete', 'Paquete'),
        ('bolsa', 'Bolsa'),
        ('caja', 'Caja'),
        ('lata', 'Lata'),
        ('botella', 'Botella'),
        ('litro', 'Litro'),
        ('gallon', 'Galón'),
        ('docena', 'Docena'),
        ('sobre', 'Sobre'),
        ('bulto', 'Bulto'),
        ('saco', 'Saco'),
    ]

    combo = models.ForeignKey(
        Combo, on_delete=models.CASCADE, related_name='items')
    nombre = models.CharField(max_length=150)
    cantidad = models.PositiveIntegerField(default=1)
    unidad = models.CharField(max_length=10, choices=UNIDADES, default='u')
    nota = models.CharField(max_length=200, blank=True)

    # Checklist de la compra en Operaciones Destino
    en_almacen = models.BooleanField(
        default=False,
        help_text='El producto ya está en el almacén de destino')
    comprado = models.BooleanField(
        default=False,
        help_text='El producto fue comprado (registrar precio)')
    precio_compra_usd = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text='Precio real pagado por este producto')
    # La compra en destino se registra en CUP (moneda local); el campo USD
    # se mantiene por compatibilidad con reportes/facturas antiguos.
    precio_compra_cup = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Precio real pagado por este producto en CUP')
    comprado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='combo_items_comprados')
    fecha_compra = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Producto del combo'
        verbose_name_plural = 'Productos del combo'
        ordering = ['id']

    def __str__(self):
        return f'{self.cantidad} {self.get_unidad_display()} de {self.nombre}'

    @property
    def listo(self):
        """Producto LISTO: en almacén O comprado (con cualquiera basta)."""
        return self.en_almacen or self.comprado


class OrdenCombo(models.Model):
    """
    Orden de compra/entrega de un combo. Estados espejo de Remesa:
      solicitada  -> el cliente la pidió (pendiente de pago)
      pagada      -> pago confirmado: entra en Operaciones Destino
      comprada    -> Holguín ya compró los productos (opcional, trazabilidad)
      entregada   -> entregada al destinatario con foto estampada
      cancelada   -> cancelada (por el cliente o la agencia)
    """
    # Display unificado en todo el sistema (Gestión, Registros, Dashboard,
    # Operaciones Destino): Solicitado / Pagado / Por Entregar / Entrega
    # Parcial / Entregado / Cancelado. Las keys NO cambian (compatibilidad).
    ESTADOS = [
        ('solicitada', 'Solicitado'),
        # 'pagada' = pagada en Miami y AÚN SIN COMPRAR en Holguín: en
        # Operaciones Destino aparece en la pestaña «Combos por Comprar».
        ('pagada', 'Pendiente de Compra'),
        # 'consolidada' = checklist de compra COMPLETO, falta entregar:
        # en Operaciones Destino aparece en la pestaña «Combos».
        ('consolidada', 'Pendiente de Entrega'),
        ('entregada_parcial', 'Entrega Parcial'),
        ('entregada', 'Entregado'),
        ('cancelada', 'Cancelado'),
    ]

    METODOS_PAGO = [
        ('efectivo', 'Efectivo en la agencia'),
        ('zelle', 'Zelle'),
        ('transferencia', 'Transferencia bancaria'),
        ('tarjeta', 'Tarjeta'),
    ]

    codigo = models.CharField(max_length=20, unique=True, editable=False)
    combo = models.ForeignKey(
        Combo, on_delete=models.PROTECT, related_name='ordenes')
    cliente = models.ForeignKey(
        Cliente, on_delete=models.PROTECT, related_name='ordenes_combo',
        verbose_name='Cliente (remitente)')
    destinatario = models.ForeignKey(
        Destinatario, on_delete=models.PROTECT, related_name='ordenes_combo',
        verbose_name='Destinatario')

    precio_usd = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=20, choices=ESTADOS, default='solicitada')

    # Costos reales de la compra en Holguín (gestión de destino)
    costo_compra_usd = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text='Costo real de los productos comprados en Cuba')
    costo_compra_cup = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Costo real de la compra en CUP (moneda local)')
    nota_compra = models.TextField(
        blank=True, help_text='Notas de la compra (dónde, precios, faltantes…)')

    metodo_pago = models.CharField(max_length=15, choices=METODOS_PAGO, blank=True)
    referencia_pago = models.CharField(max_length=100, blank=True)

    solicitada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='combos_solicitados')
    confirmada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='combos_confirmados')
    comprada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='combos_comprados')
    entregada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='combos_entregados')

    fecha_confirmacion = models.DateTimeField(null=True, blank=True)
    fecha_compra = models.DateTimeField(null=True, blank=True)
    fecha_entrega = models.DateTimeField(null=True, blank=True)

    foto_entrega = models.ImageField(
        upload_to='combos/entregas/%Y/%m/', null=True, blank=True,
        help_text='Constancia fotográfica estampada de la entrega')
    # Entrega PARCIAL: se admite una SEGUNDA foto — la primera documenta lo
    # entregado parcialmente y esta segunda la COMPLETACIÓN de la entrega.
    foto_entrega_parcial = models.ImageField(
        upload_to='combos/entregas/%Y/%m/', null=True, blank=True,
        help_text='Segunda constancia: completación de una entrega parcial')
    observacion_entrega = models.TextField(blank=True)

    # Combo PERSONALIZADO: el catálogo se editó DESPUÉS de crear esta orden,
    # por lo que la composición entregada difiere de la publicada. Se muestra
    # como «Familiar Personalizado» (nombre del combo + «Personalizado»). Se
    # fija automáticamente al editar un combo usado por esta orden.
    combo_personalizado = models.BooleanField(
        default=False,
        help_text='El combo fue editado tras crearse esta orden (personalizado)')

    # Entrega PARCIAL: si al «Pasar a Entrega» quedan productos sin comprar y
    # la casilla «Entrega parcial» está activada, la orden pasa a «Combos»
    # (se entrega lo comprado) y ADEMÁS queda en «Combos por Comprar» como
    # orden HEREDADA (COM-2026-0009-1) que solo arrastra los productos
    # pendientes, con notificación diaria hasta comprarlos.
    heredada_de = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='herederas', verbose_name='Heredada de',
        help_text='Orden original de la que heredó los productos pendientes')
    productos_pendientes = models.JSONField(
        default=list, blank=True,
        help_text='Solo en la orden heredada: los productos que quedaron '
                  'por comprar de la orden original, hasta completarlos')

    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Orden de combo'
        verbose_name_plural = 'Órdenes de combos'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f'{self.codigo} · {self.combo.nombre} -> {self.destinatario}'

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = self._generar_codigo()
        super().save(*args, **kwargs)

    def _generar_codigo(self):
        year = timezone.now().year
        # Solo los códigos BASE (COM-2026-0009): las heredadas
        # (COM-2026-0009-1) llevan sufijo y no deben alterar la secuencia.
        numeros = []
        for codigo in OrdenCombo.objects.filter(
                codigo__startswith=f'COM-{year}-').values_list('codigo', flat=True):
            partes = codigo.split('-')
            if len(partes) == 3 and partes[2].isdigit():
                numeros.append(int(partes[2]))
        numero = max(numeros) + 1 if numeros else 1
        return f'COM-{year}-{numero:04d}'


class ProductCombo(models.Model):
    """
    Producto disponible para confeccionar combos de alimentos. Sirve de
    autocompletado al publicar combos; si el operador escribe uno nuevo que
    no existe, se agrega automáticamente a la lista.
    """
    nombre = models.CharField(max_length=150, unique=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='productos_combo_creados')
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Producto de combo'
        verbose_name_plural = 'Productos de combos'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre
