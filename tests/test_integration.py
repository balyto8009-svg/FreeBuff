"""
tests/test_integration.py
Ubicación: Miami305/tests/test_integration.py

DESCRIPCIÓN:
Prueba de integración del flujo completo de un paquete:
crear → consolidar en un bulto → entregar.

El peso se expresa con los campos actuales: `peso_total_kg` y el JSON
`pesos_categoria`. `ConsolidacionService.consolidar` deja el bulto en
estado 'consolidado' y propaga ese estado a los paquetes.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.core.models import (
    Categoria, Cliente, Destinatario, Envio, Paquete, PaqueteEnvio,
)
from services.consolidacion_service import ConsolidacionService

User = get_user_model()


class IntegrationTest(TestCase):
    """Pruebas de integración del flujo completo"""

    def setUp(self):
        self.usuario = User.objects.create_user(
            username='admin',
            password='admin123',
            rol='admin',
        )
        self.cliente = Cliente.objects.create(
            nombre_completo='Test Cliente Uno',
            domicilio='123 Test St',
            telefono='3055550000',
        )
        self.categoria = Categoria.objects.create(
            nombre='Alimentos', precio_por_kg=Decimal('8.00'))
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

    def test_flujo_completo(self):
        """Crear paquete → consolidar → entregar"""
        # 1. Crear paquete
        paquete = Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento='PKG-2026-0001',
            descripcion='Test package',
            pesos_categoria={str(self.categoria.id): '2.5'},
            peso_total_kg=Decimal('2.50'),
            tarifa=Decimal('22.50'),
            estado='recibido',
            creado_por=self.usuario,
        )
        self.assertEqual(paquete.estado, 'recibido')

        # 2. Consolidar en un bulto
        envio = ConsolidacionService().consolidar(
            paquete_ids=[paquete.id],
            usuario=self.usuario,
            datos_envio={'observaciones': 'Test consolidation'},
        )
        paquete.refresh_from_db()
        self.assertEqual(paquete.estado, 'consolidado')
        self.assertTrue(envio.codigo_bulto)
        self.assertEqual(envio.estado, 'consolidado')
        self.assertEqual(envio.cantidad_paquetes, 1)

        # 3. Marcar como entregado
        paquete.actualizar_estado('entregado', self.usuario, 'Entregado')
        paquete.refresh_from_db()
        self.assertEqual(paquete.estado, 'entregado')
        self.assertIsNotNone(paquete.fecha_entrega_real)
        self.assertEqual(paquete.historial.count(), 2)


class BultoSinDesembalar24hTest(TestCase):
    """Contador «Sin desembalar» en rojo: bulto recibido hace más de 24 h.

    El JSON de /api/bultos/ expone `sin_desembalar_24h` (y `horas_recibido`);
    el frontend pinta el contador en rojo con ese flag.
    """

    def setUp(self):
        self.usuario = User.objects.create_user(
            username='holguin',
            password='holguin123',
            rol='admin',
        )
        self.client.force_login(self.usuario)
        self.cliente = Cliente.objects.create(
            nombre_completo='Cliente Bulto Test',
            domicilio='456 Test St',
            telefono='3055550001',
        )
        self.categoria = Categoria.objects.create(
            nombre='Aseo', precio_por_kg=Decimal('7.00'))
        self.destinatario = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Destinatario Bulto Test',
            domicilio_exacto='Calle Test #20',
            provincia='HOL', municipio='HLG', reparto='VAL',
            telefono='53556790',
        )

    def _crear_bulto(self, codigo, estado='completado',
                     fecha_hora_llegada=None, fecha_llegada_cuba=None):
        """Bulto con un paquete aún sin desembalar (estado consolidado)."""
        paquete = Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento=f'PKG-2026-{codigo}',
            descripcion='Test bulto',
            pesos_categoria={str(self.categoria.id): '2.5'},
            peso_total_kg=Decimal('2.50'),
            tarifa=Decimal('22.50'),
            estado='consolidado',
            creado_por=self.usuario,
        )
        envio = Envio.objects.create(
            codigo_bulto=f'BUL-2026-{codigo}',
            creado_por=self.usuario,
            peso_total=Decimal('2.50'),
            cantidad_paquetes=1,
            estado=estado,
            fecha_hora_llegada=fecha_hora_llegada,
            fecha_llegada_cuba=fecha_llegada_cuba,
        )
        PaqueteEnvio.objects.create(envio=envio, paquete=paquete)
        return envio

    def _json_de(self, envio):
        response = self.client.get('/api/bultos/')
        self.assertEqual(response.status_code, 200)
        por_codigo = {b['codigo_bulto']: b for b in response.data}
        return por_codigo[envio.codigo_bulto]

    def test_recibido_hace_25h_marca_atraso(self):
        """Recibido hace 25 h con paquetes sin desembalar → sin_desembalar_24h."""
        envio = self._crear_bulto(
            '0001',
            fecha_hora_llegada=timezone.now() - timedelta(hours=25),
        )
        datos = self._json_de(envio)
        self.assertTrue(datos['sin_desembalar_24h'])
        self.assertGreater(datos['horas_recibido'], 24)
        self.assertEqual(datos['paquetes_sin_desembalar'], 1)

    def test_recibido_hace_2h_no_marca_atraso(self):
        """Recibido hace 2 h → contador normal, sin atraso."""
        envio = self._crear_bulto(
            '0002',
            fecha_hora_llegada=timezone.now() - timedelta(hours=2),
        )
        datos = self._json_de(envio)
        self.assertFalse(datos['sin_desembalar_24h'])
        self.assertLessEqual(datos['horas_recibido'], 24)

    def test_en_vuelo_no_marca_atraso(self):
        """Bulto en vuelo (sin recepción) nunca marca atraso."""
        envio = self._crear_bulto('0003', estado='en_curso')
        datos = self._json_de(envio)
        self.assertFalse(datos['sin_desembalar_24h'])
        self.assertIsNone(datos['horas_recibido'])

    def test_desembalado_completo_no_marca_atraso(self):
        """Recibido hace 30 h pero ya sin paquetes pendientes → sin rojo."""
        envio = self._crear_bulto(
            '0004',
            fecha_hora_llegada=timezone.now() - timedelta(hours=30),
        )
        paquete = envio.paquetes.first()
        paquete.actualizar_estado('en_cuba', self.usuario, 'Desembalado')
        datos = self._json_de(envio)
        self.assertEqual(datos['paquetes_sin_desembalar'], 0)
        self.assertFalse(datos['sin_desembalar_24h'])

    def test_fallback_fecha_llegada_sin_hora(self):
        """Datos antiguos sin fecha_hora_llegada: usa el día de llegada
        (conservador → ayer o antes marca rojo, hoy no)."""
        ayer = self._crear_bulto(
            '0005', fecha_llegada_cuba=timezone.localdate() - timedelta(days=1))
        self.assertTrue(self._json_de(ayer)['sin_desembalar_24h'])

        hoy = self._crear_bulto('0006', fecha_llegada_cuba=timezone.localdate())
        self.assertFalse(self._json_de(hoy)['sin_desembalar_24h'])
