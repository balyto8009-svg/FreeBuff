"""
tests/test_geocoder.py
Ubicación: Miami305/tests/test_geocoder.py

DESCRIPCIÓN:
La caché del geocoder separa la entrada «base» (solo centro del reparto, sin
petición de red) de la «nom» (refinada por Nominatim). Aquí se comprueba que:

  - Con usar_nominatim=False NO se consulta Nominatim (solo reparto/municipio).
  - Activar Nominatim después de una búsqueda base vuelve a consultar
    (el sufijo |base| no satisface la clave |nom|, y viceversa).
  - Las claves antiguas de la caché (sin sufijo) se ignoran y se regeneran.
  - Todo ocurre sin escribir importador/cache_geocoder.json ni salir a la red.
"""
from unittest import mock

from django.test import SimpleTestCase

from importador import geocoder


class GeocoderCacheTests(SimpleTestCase):
    """Aislamiento de la caché por flag y ausencia de red/disco en tests."""

    def setUp(self):
        # Caché en memoria: ni lectura ni escritura del JSON real.
        cache = mock.patch.object(geocoder, '_cache', {})
        cache.start()
        self.addCleanup(cache.stop)
        guardar = mock.patch.object(geocoder, '_guardar_cache')
        self.guardar = guardar.start()
        self.addCleanup(guardar.stop)
        # Nominatim simulado: responde algo «mejor» que el centro del reparto.
        nom = mock.patch.object(geocoder, '_peticion_nominatim',
                                return_value=(20.9001, -76.2401))
        self.nom = nom.start()
        self.addCleanup(nom.stop)

    def test_sin_nominatim_no_hay_peticion_de_red(self):
        lat, lon, fuente = geocoder.geolocalizar('Calle 9 #10', 'PER',
                                                 usar_nominatim=False)
        self.nom.assert_not_called()
        self.assertEqual(fuente, 'reparto')
        self.assertEqual((lat, lon), geocoder.CENTROS_REPARTO['PER'])
        self.guardar.assert_called_once()

    def test_activar_nominatim_tras_base_vuelve_a_consultar(self):
        """La clave |base| no satisface la búsqueda con Nominatim activado."""
        geocoder.geolocalizar('Calle 9 #10', 'PER', usar_nominatim=False)
        lat, lon, fuente = geocoder.geolocalizar('Calle 9 #10', 'PER',
                                                 usar_nominatim=True)
        self.nom.assert_called_once()
        self.assertEqual(fuente, 'nominatim')
        self.assertEqual((lat, lon), (20.9001, -76.2401))

    def test_desactivar_nominatim_tras_nom_usa_la_base_cacheada(self):
        """La clave |nom| no satisface la búsqueda con Nominatim apagado."""
        geocoder.geolocalizar('Calle 9 #10', 'PER', usar_nominatim=True)
        lat, lon, fuente = geocoder.geolocalizar('Calle 9 #10', 'PER',
                                                 usar_nominatim=False)
        self.nom.assert_called_once()  # solo la primera vez
        self.assertEqual(fuente, 'reparto')
        self.assertEqual((lat, lon), geocoder.CENTROS_REPARTO['PER'])

    def test_reparto_desconocido_cae_al_municipio_sin_red(self):
        lat, lon, fuente = geocoder.geolocalizar('Calle sin reparto', 'ZZZ',
                                                 usar_nominatim=False)
        self.nom.assert_not_called()
        self.assertEqual(fuente, 'municipio')
        self.assertEqual((lat, lon), geocoder.CENTRO_HOLGUIN)

    def test_claves_antiguas_de_la_cache_se_ignoran(self):
        """Las entradas con el formato anterior (sin sufijo |nom|/|base|)
        no se usan: se regeneran con el nuevo formato."""
        geocoder._cache['Calle 9 #10|PER'] = {
            'lat': 1.0, 'lon': 2.0, 'fuente': 'antigua'}
        lat, lon, fuente = geocoder.geolocalizar('Calle 9 #10', 'PER',
                                                 usar_nominatim=False)
        self.assertEqual(fuente, 'reparto')
        self.assertEqual((lat, lon), geocoder.CENTROS_REPARTO['PER'])
