"""
tests/test_remesas_tasa.py
Ubicación: Miami305/tests/test_remesas_tasa.py

DESCRIPCIÓN:
Pruebas de la tasa informal elToque (USD→MN) y de su historial:
  - GET/PUT de la tasa vigente (/api/remesas/config/tasa-toque/)
  - Historial de cambios con fecha, usuario y variación
    (/api/remesas/config/tasa-toque/historial/)
  - Sincronización automática (tarea Celery + command sincronizar_tasa),
    con elToque mockeado: no se toca la red en los tests.
"""
import io
from decimal import Decimal
from unittest.mock import patch

from rest_framework import status
from rest_framework.test import APITestCase

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.core.models import ConfigTasaToque, HistorialTasaToque
from apps.core.tasks import sincronizar_tasa_toque_task

User = get_user_model()

PASSWORD = 'testpass123'


class TasaToqueHistorialTestCase(APITestCase):
    """Tasa elToque vigente + historial de cambios."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='tasa_admin', password=PASSWORD, rol='admin')
        cls.empleado = User.objects.create_user(
            username='tasa_empleado', password=PASSWORD, rol='empleado')
        cls.holguin = User.objects.create_user(
            username='tasa_holguin', password=PASSWORD, rol='holguin')

    def setUp(self):
        # Estado limpio y conocido en cada prueba
        HistorialTasaToque.objects.all().delete()
        config = ConfigTasaToque.obtener()
        config.tasa = 720
        config.save()

    def como(self, user):
        self.client.force_authenticate(user=user)
        return self.client

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def test_get_tasa_requiere_autenticacion(self):
        r = self.client.get('/api/remesas/config/tasa-toque/')
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_get_tasa_para_todo_el_personal(self):
        for user in (self.admin, self.empleado, self.holguin):
            r = self.como(user).get('/api/remesas/config/tasa-toque/')
            self.assertEqual(r.status_code, 200)
            self.assertIn('tasa', r.data)
            self.assertIn('actualizado', r.data)
            self.assertIn('historial', r.data)

    # ------------------------------------------------------------------
    # Cambio de tasa + registro en historial
    # ------------------------------------------------------------------
    def test_put_solo_administracion(self):
        r = self.como(self.empleado).put(
            '/api/remesas/config/tasa-toque/', {'tasa': '730'},
            format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(HistorialTasaToque.objects.count(), 0)

        r = self.como(self.holguin).put(
            '/api/remesas/config/tasa-toque/', {'tasa': '730'},
            format='json')
        self.assertEqual(r.status_code, 403)

    def test_put_admin_registra_historial_con_variacion(self):
        r = self.como(self.admin).put(
            '/api/remesas/config/tasa-toque/', {'tasa': '725'},
            format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ConfigTasaToque.obtener().tasa, 725)

        registros = list(HistorialTasaToque.objects.all())
        self.assertEqual(len(registros), 1)
        self.assertEqual(registros[0].tasa, 725)
        self.assertIsNone(registros[0].variacion)  # primer registro
        self.assertEqual(registros[0].registrado_por, self.admin)

        # Segundo cambio: la variación es respecto al anterior (725 → 718.5)
        r2 = self.como(self.admin).put(
            '/api/remesas/config/tasa-toque/', {'tasa': '718.5'},
            format='json')
        self.assertEqual(r2.status_code, 200)
        registros = list(HistorialTasaToque.objects.order_by('-fecha'))
        self.assertEqual(len(registros), 2)
        self.assertEqual(registros[0].tasa, 718.5)
        self.assertEqual(float(registros[0].variacion), -6.5)

    def test_put_tasa_invalida_rechazada(self):
        for valor in ('0', '-5', 'abc', None):
            r = self.como(self.admin).put(
                '/api/remesas/config/tasa-toque/', {'tasa': valor},
                format='json')
            self.assertEqual(r.status_code, 400)
        self.assertEqual(HistorialTasaToque.objects.count(), 0)
        self.assertEqual(ConfigTasaToque.obtener().tasa, 720)

    # ------------------------------------------------------------------
    # Endpoint de historial
    # ------------------------------------------------------------------
    def test_historial_ordenado_y_formato(self):
        self.como(self.admin).put(
            '/api/remesas/config/tasa-toque/', {'tasa': '730'}, format='json')
        self.como(self.admin).put(
            '/api/remesas/config/tasa-toque/', {'tasa': '710'}, format='json')

        r = self.como(self.holguin).get(
            '/api/remesas/config/tasa-toque/historial/')
        self.assertEqual(r.status_code, 200)
        datos = r.data
        self.assertEqual(len(datos), 2)
        # Más reciente primero
        self.assertEqual(float(datos[0]['tasa']), 710.0)
        self.assertEqual(float(datos[0]['variacion']), -20.0)
        self.assertEqual(float(datos[1]['tasa']), 730.0)
        self.assertIn('fecha', datos[0])
        self.assertEqual(datos[0]['registrado_por'], 'tasa_admin')


class SincronizarTasaAutomaticaTestCase(APITestCase):
    """Sincronización automática de la tasa elToque (tarea Celery + command).

    Se mockea obtener_tasa_eltoque para no depender de la red; lo que se
    prueba es la lógica de guardado (ConfigTasaToque + HistorialTasaToque)
    y el comportamiento del command ante fallo.
    """

    def setUp(self):
        HistorialTasaToque.objects.all().delete()
        config = ConfigTasaToque.obtener()
        config.tasa = 720
        config.save()

    def test_task_registra_tasa_nueva(self):
        with patch('services.tasa_toque_service.obtener_tasa_eltoque',
                   return_value=745.0):
            resultado = sincronizar_tasa_toque_task.apply().get()

        self.assertTrue(resultado['ok'])
        self.assertTrue(resultado['cambio'])
        self.assertEqual(resultado['tasa'], '745.00')
        self.assertEqual(ConfigTasaToque.obtener().tasa, 745)
        historial = HistorialTasaToque.objects.get()
        self.assertEqual(str(historial.tasa), '745.00')
        self.assertEqual(historial.fuente, 'eltoque')
        self.assertIsNone(historial.registrado_por)

    def test_task_misma_tasa_no_duplica_historial(self):
        with patch('services.tasa_toque_service.obtener_tasa_eltoque',
                   return_value=720.0):
            sincronizar_tasa_toque_task.apply().get()
            r2 = sincronizar_tasa_toque_task.apply().get()

        # Con historial vacío la primera pasada siembra el registro
        # (fuente eltoque); la segunda detecta la misma tasa y no duplica.
        self.assertEqual(HistorialTasaToque.objects.count(), 1)
        self.assertTrue(r2['ok'])
        self.assertFalse(r2['cambio'])
        self.assertEqual(ConfigTasaToque.obtener().tasa, 720)

    def test_task_sin_tasa_no_rompe_y_avisa(self):
        with patch('services.tasa_toque_service.obtener_tasa_eltoque',
                   return_value=None):
            resultado = sincronizar_tasa_toque_task.apply().get()

        self.assertFalse(resultado['ok'])
        self.assertIn('elToque', resultado['error'])
        self.assertEqual(ConfigTasaToque.obtener().tasa, 720)
        self.assertEqual(HistorialTasaToque.objects.count(), 0)

    def test_command_registra_nueva_tasa(self):
        with patch('services.tasa_toque_service.obtener_tasa_eltoque',
                   return_value=738.5):
            salida = io.StringIO()
            call_command('sincronizar_tasa', stdout=salida)

        self.assertIn('sincronizada', salida.getvalue())
        self.assertIn('738.50', salida.getvalue())
        self.assertEqual(ConfigTasaToque.obtener().tasa, Decimal('738.50'))
        self.assertEqual(HistorialTasaToque.objects.get().fuente, 'eltoque')

    def test_command_sin_tasa_termina_en_error(self):
        with patch('services.tasa_toque_service.obtener_tasa_eltoque',
                   return_value=None):
            with self.assertRaises(CommandError):
                call_command('sincronizar_tasa')

        self.assertEqual(ConfigTasaToque.obtener().tasa, 720)
        self.assertEqual(HistorialTasaToque.objects.count(), 0)
