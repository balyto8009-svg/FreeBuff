"""
tests/test_facturas_pdf.py

Lo que las facturas PDF (services/factura_service.py) ya NO deben mostrar:
  - Paquete: la Tarifa.
  - Remesa: Monto a enviar, Costo de envío, Total cobrado (en la agencia)
    y cualquier referencia a la tasa elToque; en su lugar, la cantidad a
    entregar (CUP o USD según la moneda) va bajo «ENVÍO DE DINERO».
  - Combo: Precio, Costo de la compra y Precio del combo.

Cada test comprueba además que el PDF SÍ contiene texto identificatorio
(extracción de texto verificada), para no dar un falso positivo por un
PDF ilegible.
"""
import base64
import re
import unicodedata
import zlib
from decimal import Decimal

from django.test import TestCase

from apps.combos.models import Combo, ComboItem, OrdenCombo
from apps.core.models import Cliente, Destinatario, Paquete
from apps.remesas.models import Remesa
from services.factura_service import FacturaService


def _descomprimir(datos):
    """Descomprime un stream de reportlab (ASCII85 + Flate)."""
    datos = datos.strip()
    if datos.endswith(b'~>'):
        datos = base64.a85decode(datos[:-2], adobe=False)
    try:
        return zlib.decompress(datos)
    except zlib.error:
        return datos


def _texto_pdf(pdf_bytes):
    """Extrae el texto de un PDF de reportlab (streams comprimidos)."""
    fragmentos = []
    for m in re.finditer(rb'stream\r?\n(.*?)endstream', pdf_bytes, re.S):
        datos = _descomprimir(m.group(1))
        # Solo los streams de PÁGINA son texto casi todo imprimible; las
        # fuentes embebidas y otros objetos binarios introducirían ruido.
        imprimibles = sum(1 for b in datos if 32 <= b < 127 or b in (10, 13))
        if len(datos) == 0 or imprimibles < 0.9 * len(datos):
            continue
        for cadena in re.finditer(rb'\(((?:\\.|[^()\\])*)\)', datos):
            fragmentos.append(cadena.group(1))
    crudo = b' '.join(fragmentos).decode('latin-1')
    # reportlab escribe los acentos como octales WinAnsi (\351 = é)
    crudo = re.sub(r'\\([0-7]{1,3})', lambda m: chr(int(m.group(1), 8)), crudo)
    crudo = (crudo.replace('\\(', '(').replace('\\)', ')')
                  .replace('\\\\', '\\'))
    return crudo


def _plano(texto):
    """Minúsculas, sin acentos y sin espacios: clave de búsqueda estable
    aunque el texto del PDF parta una palabra al cambiar de línea."""
    sin_acentos = unicodedata.normalize('NFD', texto.lower())
    sin_acentos = ''.join(c for c in sin_acentos
                          if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', '', sin_acentos)


class FacturasPdfSinImportesTests(TestCase):
    """Las facturas entregadas al cliente no muestran importes ni elToque."""

    @classmethod
    def setUpTestData(cls):
        cls.cliente = Cliente.objects.create(
            nombre_completo='Maria Test Perez',
            domicilio='Calle Test 1', telefono='55511122')
        cls.destinatario = Destinatario.objects.create(
            cliente=cls.cliente, nombre_completo='Juan Destinatario Test',
            domicilio_exacto='Calle 2 # 3', reparto='CCS', telefono='55522233')

    def test_paquete_sin_tarifa(self):
        """La factura del paquete no muestra la Tarifa."""
        paquete = Paquete.objects.create(
            cliente=self.cliente, destinatario=self.destinatario,
            codigo_seguimiento='PKG-TEST-0001',
            descripcion='2 cajas de ropa y alimentos',
            peso_total_kg=Decimal('5.00'),
            tarifa=Decimal('45.00'), tarifa_original=Decimal('50.00'))

        texto = _plano(_texto_pdf(FacturaService().generar_factura(paquete)))

        # El PDF sí se generó con contenido (no es un PDF ilegible)
        self.assertIn('pesototal', texto)
        self.assertIn('remitente', texto)
        # Importes retirados
        self.assertNotIn('tarifa', texto)
        self.assertNotIn('$', texto)

    def test_remesa_sin_montos_sin_eltoque(self):
        """La factura de la remesa no muestra Monto a enviar, Costo de
        envío, Total cobrado en la agencia ni la tasa elToque; debajo de
        «ENVÍO DE DINERO» va la cantidad a entregar (CUP en MN)."""
        remesa = Remesa.objects.create(
            cliente=self.cliente, destinatario=self.destinatario,
            monto_usd=Decimal('100.00'), porcentaje_envio=Decimal('10.00'),
            costo_envio_usd=Decimal('10.00'),
            total_cobrado_usd=Decimal('110.00'),
            moneda_entrega='mn', tasa_toque=Decimal('720.00'))

        texto = _plano(_texto_pdf(
            FacturaService().generar_factura_remesa(remesa)))

        self.assertIn('remesano', texto)
        self.assertIn('enviodedinero', texto)
        # La cantidad a entregar va DEBAJO del concepto, en la moneda de
        # entrega (MN: los 100 × 720 calculados al confirmar, sin tasa)
        self.assertIn('cantidadaentregar', texto)
        self.assertIn('72000.00cup', texto)
        # El importe ya NO vive en los metadatos del encabezado
        self.assertNotIn('entregaenmn', texto)
        for prohibido in ('montoaenviar', 'costodeenvio', 'totalcobrado',
                          'eltoque', '$'):
            self.assertNotIn(prohibido, texto)

    def test_remesa_usd_muestra_dolares(self):
        """Con moneda de entrega USD la cantidad va en dólares ($100.00),
        sin CUP ni referencia a la tasa."""
        remesa = Remesa.objects.create(
            cliente=self.cliente, destinatario=self.destinatario,
            monto_usd=Decimal('100.00'), porcentaje_envio=Decimal('10.00'),
            costo_envio_usd=Decimal('10.00'),
            total_cobrado_usd=Decimal('110.00'),
            moneda_entrega='usd')

        texto = _plano(_texto_pdf(
            FacturaService().generar_factura_remesa(remesa)))

        self.assertIn('enviodedinero', texto)
        self.assertIn('cantidadaentregar', texto)
        self.assertIn('$100.00', texto)
        self.assertNotIn('cup', texto)
        for prohibido in ('eltoque', 'costodeenvio', 'totalcobrado'):
            self.assertNotIn(prohibido, texto)

    def test_combo_sin_precios_ni_costos(self):
        """La factura de la orden de combo no muestra Precio, Costo de la
        compra ni Precio del combo."""
        combo = Combo.objects.create(
            nombre='Combo Test Familia', precio_usd=Decimal('30.00'))
        ComboItem.objects.create(combo=combo, nombre='Arroz', cantidad=1,
                                 unidad='u', en_almacen=False, comprado=False)
        ComboItem.objects.create(combo=combo, nombre='Aceite', cantidad=2,
                                 unidad='u', en_almacen=False, comprado=False)
        orden = OrdenCombo.objects.create(
            combo=combo, cliente=self.cliente, destinatario=self.destinatario,
            precio_usd=Decimal('30.00'), costo_compra_usd=Decimal('18.00'))

        texto = _plano(_texto_pdf(
            FacturaService().generar_factura_combo(orden)))

        self.assertIn('combotestfamilia', texto)
        self.assertIn('aceite', texto)
        for prohibido in ('precio', 'costodelacompra', 'costoreal',
                          '$', '30.00', '18.00'):
            self.assertNotIn(prohibido, texto)
