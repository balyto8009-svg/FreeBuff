"""
tests/test_tareas.py
Ubicación: Miami305/tests/test_tareas.py

DESCRIPCIÓN:
Pruebas del endpoint POST /api/tareas/ejecutar/, que dispara las tareas
periódicas en despliegues sin Celery (Render Free + cron de GitHub Actions).

Cubre: token ausente o incorrecto, endpoint deshabilitado sin token
configurado, tarea desconocida y ejecución correcta.
"""
import json
from unittest.mock import patch

from django.test import TestCase, override_settings

URL = '/api/tareas/ejecutar/'
TOKEN = 'token-de-prueba-123'


@override_settings(TAREAS_API_TOKEN=TOKEN)
class EjecutarTareaTests(TestCase):

    def _post(self, payload, token=TOKEN):
        extra = {'HTTP_X_TAREAS_TOKEN': token} if token is not None else {}
        return self.client.post(
            URL,
            data=json.dumps(payload),
            content_type='application/json',
            **extra,
        )

    def test_sin_token_es_rechazado(self):
        response = self._post({'tarea': 'sincronizar_tasa_toque'}, token=None)
        self.assertEqual(response.status_code, 403)

    def test_token_incorrecto_es_rechazado(self):
        response = self._post({'tarea': 'sincronizar_tasa_toque'},
                              token='otro-token')
        self.assertEqual(response.status_code, 403)

    @override_settings(TAREAS_API_TOKEN='')
    def test_sin_token_configurado_queda_cerrado(self):
        response = self._post({'tarea': 'sincronizar_tasa_toque'})
        self.assertEqual(response.status_code, 503)

    def test_solo_acepta_post(self):
        response = self.client.get(URL, HTTP_X_TAREAS_TOKEN=TOKEN)
        self.assertEqual(response.status_code, 405)

    def test_tarea_desconocida(self):
        response = self._post({'tarea': 'no_existe'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('tareas', response.json())

    @patch('services.tasa_toque_service.sincronizar_tasa',
           return_value={'ok': True, 'tasa': '450.0000'})
    def test_sincronizar_tasa(self, sincronizar_mock):
        response = self._post({'tarea': 'sincronizar_tasa_toque'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['tarea'], 'sincronizar_tasa_toque')
        self.assertTrue(response.json()['resultado']['ok'])
        sincronizar_mock.assert_called_once_with(usuario=None)

    @patch('apps.combos.services.notificar_productos_pendientes',
           return_value=3)
    def test_notificar_combos(self, notificar_mock):
        response = self._post({'tarea': 'notificar_combos_pendientes'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['resultado']['notificaciones'], 3)
        notificar_mock.assert_called_once_with()

    @patch('services.tasa_toque_service.sincronizar_tasa',
           side_effect=RuntimeError('elToque caído'))
    def test_fallo_de_la_tarea_devuelve_500(self, _mock):
        response = self._post({'tarea': 'sincronizar_tasa_toque'})
        self.assertEqual(response.status_code, 500)
