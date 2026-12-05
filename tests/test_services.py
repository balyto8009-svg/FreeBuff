"""
tests/test_services.py
Ubicación: Miami305/tests/test_services.py

DESCRIPCIÓN:
Pruebas unitarias para los servicios del sistema.
Verifica el cálculo de tarifas, la generación de códigos y la consolidación
de paquetes en un bulto.

Notas sobre la API actual:
  - `TarifaService.calcular(paquete)` recibe un Paquete (no un peso Decimal) y
    tarifa según `pesos_categoria`, `Categoria.precio_por_kg` y el costo de
    envío de la provincia del destinatario.
  - Ya no existen `calcular_volumetrico` ni sobrecargos por peso.
"""
import re
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.models import (
    Categoria, Cliente, Destinatario, Factura, Paquete, Provincia,
)
from services.codigo_service import CodigoService
from services.consolidacion_service import ConsolidacionService
from services.tarifa_service import TarifaService

User = get_user_model()


class _BaseDatos(TestCase):
    """Datos mínimos compartidos (cliente, destinatario y usuario)."""

    def setUp(self):
        self.usuario = User.objects.create_user(
            username='admin', password='admin123', rol='admin')
        self.cliente = Cliente.objects.create(
            nombre_completo='Test Cliente Uno',
            domicilio='123 Test St',
            telefono='3055550000',
        )
        self.destinatario = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Test Destinatario Uno',
            domicilio_exacto='Calle Test #10',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556789',
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )
        # Costo de envío explícito para Holguín (si no, se usa el default)
        Provincia.objects.create(codigo='HOL', costo_envio=Decimal('2.00'))

    def crear_paquete(self, numero, categoria_id, peso_kg, estado='recibido'):
        return Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento=f'PKG-2026-{numero:04d}',
            descripcion='Paquete de prueba',
            pesos_categoria={str(categoria_id): float(peso_kg)},
            peso_total_kg=Decimal(str(peso_kg)),
            tarifa=Decimal('0.00'),
            estado=estado,
            creado_por=self.usuario,
        )


class TarifaServiceTest(_BaseDatos):
    """Pruebas para el servicio de tarifas"""

    def test_calcular_tarifa_una_categoria(self):
        categoria = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        paquete = self.crear_paquete(1, categoria.id, '2.5')

        resultado = TarifaService.calcular(paquete)

        self.assertEqual(resultado['base'], Decimal('15.00'))  # 2.5 * 6.00
        self.assertEqual(resultado['costo_envio'], Decimal('2.00'))
        self.assertEqual(resultado['total'], Decimal('17.00'))

    def test_calcular_tarifa_varias_categorias(self):
        ropa = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        alimentos = Categoria.objects.create(
            nombre='Alimentos', precio_por_kg=Decimal('8.00'))
        paquete = Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento='PKG-2026-0002',
            descripcion='Mixto',
            pesos_categoria={str(ropa.id): 2.0, str(alimentos.id): 1.0},
            peso_total_kg=Decimal('3.00'),
            tarifa=Decimal('0.00'),
            estado='recibido',
            creado_por=self.usuario,
        )

        resultado = TarifaService.calcular(paquete)

        # (2 * 6.00) + (1 * 8.00) = 20.00 de base + 2.00 de envío
        self.assertEqual(resultado['base'], Decimal('20.00'))
        self.assertEqual(resultado['total'], Decimal('22.00'))

    def test_precio_categoria_por_defecto_si_no_existe(self):
        paquete = self.crear_paquete(3, 999999, '1.0')
        # Sin categoría con ese id, no hay peso facturable
        self.assertEqual(TarifaService.calcular(paquete)['base'], Decimal('0.00'))


class CodigoServiceTest(_BaseDatos):
    """Pruebas para la generación de códigos"""

    def setUp(self):
        super().setUp()
        self.codigo_service = CodigoService()

    def test_generar_codigo_seguimiento(self):
        codigo = self.codigo_service.generar_codigo_seguimiento()
        self.assertTrue(re.match(r'^PKG-\d{4}-\d{4}$', codigo))

    def test_generar_codigo_bulto(self):
        codigo = self.codigo_service.generar_codigo_bulto()
        self.assertTrue(re.match(r'^BUL-\d{4}-\d{4}$', codigo))

    def test_generar_numero_factura(self):
        categoria = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        paquete = self.crear_paquete(1, categoria.id, '1.0')

        factura = Factura.objects.create(
            paquete=paquete,
            numero_factura=self.codigo_service.generar_numero_factura(),
            subtotal=Decimal('15.00'),
            impuesto=Decimal('0.00'),
            total=Decimal('15.00'),
        )
        self.assertTrue(re.match(r'^FAC-\d{4}-\d{4}$', factura.numero_factura))


class ConsolidacionServiceTest(_BaseDatos):
    """Pruebas para el servicio de consolidación"""

    def setUp(self):
        super().setUp()
        self.categoria = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        self.consolidacion = ConsolidacionService()

    def test_consolidar_paquetes(self):
        paquete1 = self.crear_paquete(1, self.categoria.id, '1.0')
        paquete2 = self.crear_paquete(2, self.categoria.id, '2.0')

        envio = self.consolidacion.consolidar(
            paquete_ids=[paquete1.id, paquete2.id],
            usuario=self.usuario,
            datos_envio={'aerolinea': 'Test Air'},
        )

        self.assertIsNotNone(envio)
        self.assertEqual(envio.cantidad_paquetes, 2)
        self.assertEqual(envio.peso_total, Decimal('3.00'))
        self.assertEqual(envio.estado, 'consolidado')

        paquete1.refresh_from_db()
        paquete2.refresh_from_db()
        self.assertEqual(paquete1.estado, 'consolidado')
        self.assertEqual(paquete2.estado, 'consolidado')

    def test_no_consolidar_paquetes_ya_consolidados(self):
        paquete = self.crear_paquete(
            3, self.categoria.id, '1.0', estado='consolidado')

        with self.assertRaises(ValidationError):
            self.consolidacion.consolidar(
                paquete_ids=[paquete.id],
                usuario=self.usuario,
                datos_envio={},
            )
