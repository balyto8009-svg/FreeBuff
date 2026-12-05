"""
tests/test_remesas_config.py
Ubicación: Miami305/tests/test_remesas_config.py

DESCRIPCIÓN:
Pruebas del endpoint de configuración de remesas (/api/remesas/config/):
  - GET: autenticado cualquiera del personal (la usa RemesasPage para el
    preview y ConfiguracionPage para precargar el editor).
  - PUT: solo administración (admin/supervisor/superusuario) puede cambiar
    el porcentaje; empleado/mensajero/holguín reciben 403.
  - Validación del valor (0 a 100).
"""
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from django.contrib.auth import get_user_model

from apps.remesas.models import ConfigRemesas

User = get_user_model()

PASSWORD = 'testpass123'


class RemesasConfigTestCase(APITestCase):
    """GET/PUT de /api/remesas/config/ con permisos de administración."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='cfg_admin', password=PASSWORD, rol='admin')
        cls.supervisor = User.objects.create_user(
            username='cfg_supervisor', password=PASSWORD, rol='supervisor')
        cls.empleado = User.objects.create_user(
            username='cfg_empleado', password=PASSWORD, rol='empleado')
        cls.holguin = User.objects.create_user(
            username='cfg_holguin', password=PASSWORD, rol='holguin')

    def setUp(self):
        # Estado limpio y conocido en cada prueba
        config = ConfigRemesas.obtener()
        config.porcentaje_envio = Decimal('15')
        config.save()

    def como(self, user):
        self.client.force_authenticate(user=user)
        return self.client

    # ------------------------------------------------------------------
    # GET
    # ------------------------------------------------------------------
    def test_get_requiere_autenticacion(self):
        r = self.client.get('/api/remesas/config/')
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_get_devuelve_porcentaje_y_tasa(self):
        r = self.como(self.empleado).get('/api/remesas/config/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(r.data['porcentaje_envio']), Decimal('15'))
        # La tasa elToque viaja junto al porcentaje (la usa RemesasPage)
        self.assertIn('tasa_toque', r.data)

    # ------------------------------------------------------------------
    # PUT: solo administración
    # ------------------------------------------------------------------
    def test_put_admin_actualiza_porcentaje(self):
        r = self.como(self.admin).put(
            '/api/remesas/config/', {'porcentaje_envio': '12.5'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(
            ConfigRemesas.obtener().porcentaje_envio, Decimal('12.50'))

    def test_put_supervisor_actualiza_porcentaje(self):
        r = self.como(self.supervisor).put(
            '/api/remesas/config/', {'porcentaje_envio': '10'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(
            ConfigRemesas.obtener().porcentaje_envio, Decimal('10.00'))

    def test_put_empleado_prohibido(self):
        r = self.como(self.empleado).put(
            '/api/remesas/config/', {'porcentaje_envio': '20'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            ConfigRemesas.obtener().porcentaje_envio, Decimal('15'))

    def test_put_holguin_prohibido(self):
        r = self.como(self.holguin).put(
            '/api/remesas/config/', {'porcentaje_envio': '20'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_put_sin_autenticar_prohibido(self):
        r = self.client.put(
            '/api/remesas/config/', {'porcentaje_envio': '20'}, format='json')
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertEqual(
            ConfigRemesas.obtener().porcentaje_envio, Decimal('15'))

    # ------------------------------------------------------------------
    # PUT: validación del valor
    # ------------------------------------------------------------------
    def test_put_valor_fuera_de_rango_rechazado(self):
        for malo in ('-1', '100.01', 'abc'):
            r = self.como(self.admin).put(
                '/api/remesas/config/', {'porcentaje_envio': malo}, format='json')
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, malo)
        self.assertEqual(
            ConfigRemesas.obtener().porcentaje_envio, Decimal('15'))

    def test_put_limites_validos_aceptados(self):
        for bueno in ('0', '100', '7.25'):
            r = self.como(self.admin).put(
                '/api/remesas/config/', {'porcentaje_envio': bueno}, format='json')
            self.assertEqual(r.status_code, status.HTTP_200_OK, bueno)
            self.assertEqual(
                ConfigRemesas.obtener().porcentaje_envio, Decimal(bueno))
