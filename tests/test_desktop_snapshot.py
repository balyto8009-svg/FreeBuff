"""
tests/test_desktop_snapshot.py
Ubicación: Miami305/tests/test_desktop_snapshot.py

DESCRIPCIÓN:
Pruebas del endpoint de instantánea que consume la app de escritorio
(GET /api/desktop/snapshot/): requiere sesión, devuelve todas las colecciones
y los conteos coinciden con la base.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.core.models import Categoria, Cliente, Destinatario, Paquete

User = get_user_model()
URL = '/api/desktop/snapshot/'


class SnapshotDesktopTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='ops', password='testpass123', rol='empleado')
        self.cliente = Cliente.objects.create(
            nombre_completo='Ana Pérez', domicilio='Calle 1', telefono='3055551111')
        self.categoria = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        self.destinatario = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Luis Pérez',
            domicilio_exacto='Calle 8 #12',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53550011',
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )
        Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento='PKG-2026-9001',
            descripcion='Caja',
            pesos_categoria={str(self.categoria.id): '2.0'},
            peso_total_kg=Decimal('2.00'),
            tarifa=Decimal('12.00'),
            estado='recibido',
            creado_por=self.user,
        )

    def test_anonimo_no_puede_leer_la_instantanea(self):
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 403)

    def test_devuelve_todas_las_colecciones(self):
        self.client.force_login(self.user)
        response = self.client.get(URL)

        self.assertEqual(response.status_code, 200)
        datos = response.json()
        for clave in ('generado_en', 'usuario', 'stats', 'categorias', 'clientes',
                      'destinatarios', 'paquetes', 'bultos', 'remesas', 'combos'):
            self.assertIn(clave, datos)

        self.assertEqual(len(datos['paquetes']), 1)
        paquete = datos['paquetes'][0]
        self.assertEqual(paquete['codigo'], 'PKG-2026-9001')
        self.assertEqual(paquete['cliente'], 'Ana Pérez')
        self.assertEqual(paquete['municipio'], 'Holguin')

        self.assertEqual(len(datos['clientes']), 1)
        self.assertEqual(len(datos['destinatarios']), 1)
        self.assertEqual(datos['destinatarios'][0]['reparto'], 'Vista Alegre')

        self.assertEqual(datos['stats']['paquetes_total'], 1)
        self.assertEqual(datos['stats']['paquetes_por_estado'].get('recibido'), 1)
        self.assertEqual(datos['stats']['clientes_total'], 1)

        self.assertEqual(datos['usuario']['username'], 'ops')
        self.assertFalse(datos['usuario']['is_admin'])
        self.assertIn('empleado', datos['usuario']['roles'])
