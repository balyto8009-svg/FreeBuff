"""
tests/test_importador_paquetes.py
Ubicación: Miami305/tests/test_importador_paquetes.py

DESCRIPCIÓN:
Pruebas de la importación COMPLETA de facturas viejas (importador.importador
con la creación de paquetes reactivada):

  - Cada factura genera un paquete (PKG) con su EventoTracking acorde al
    estado elegido y su Factura histórica pagada.
  - La fecha de recepción se toma de la fecha de la factura.
  - La idempotencia se conserva: reimportar el mismo archivo se omite.
"""
import tempfile
import json
import os
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.core.models import Cliente, Destinatario, Factura, Paquete
from apps.tracking.models import EventoTracking
from importador import importador as mod
from importador.importador import importar_factura

User = get_user_model()

DATOS = {
    'fecha': '2026-09-15',
    'numero_envio': '12345',
    'peso_kg': 2.5,
    'precio': 10.0,
    'descripcion_completa': '1 Cereal; 2 JAMON',
    'productos': [{'nombre': 'Cereal', 'peso_lb': 2.2}],
    'remitente': {'nombre': 'Remitente Imp Paquete',
                  'domicilio': '1 Calle Miami', 'telefono': '3055550000'},
    'destinatario': {'nombre': 'Destinatario Imp Paquete',
                     'domicilio': 'Calle 9 #10, Rpto Peralta',
                     'provincia': 'HOL', 'municipio': 'HLG', 'reparto': 'PER'},
}


class ImportacionCompletaTests(TestCase):
    """La importación crea paquete + tracking + factura histórica."""

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_user(
            username='imp_completo', password='testpass123', rol='admin',
            is_superuser=True)

    def setUp(self):
        # Imagen falsa: al importador solo le importa su hash de contenido
        fd, self.ruta = tempfile.mkstemp(suffix='.jpg')
        with os.fdopen(fd, 'wb') as f:
            f.write(b'factura-prueba')
        # Aislar el registro de idempotencia (importaciones.json vive en
        # disco, fuera de la BD de pruebas): cada test usa el suyo.
        fd2, self.ruta_registro = tempfile.mkstemp(suffix='.json')
        os.close(fd2)
        patcher = mock.patch('importador.registro.RUTA', self.ruta_registro)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Geolocalizador aislado: sin peticiones a Nominatim ni escrituras
        # de la caché (importador/cache_geocoder.json) durante los tests.
        geo = mock.patch('importador.importador.geolocalizar',
                         return_value=(20.8910, -76.2460, 'reparto'))
        self.geo = geo.start()
        self.addCleanup(geo.stop)

    def tearDown(self):
        for ruta in (self.ruta, self.ruta_registro):
            if os.path.exists(ruta):
                os.remove(ruta)

    def test_crea_paquete_evento_y_factura(self):
        r = importar_factura(DATOS, self.ruta, usuario=self.superuser,
                             estado='recibido')
        self.assertFalse(r.get('omitido'))
        self.assertTrue(r.get('paquete', '').startswith('PKG-'))

        paquete = Paquete.objects.get(codigo_seguimiento=r['paquete'])
        self.assertEqual(paquete.estado, 'recibido')
        self.assertEqual(paquete.peso_total_kg, Decimal('2.50'))
        self.assertEqual(paquete.tarifa, Decimal('10.00'))
        self.assertEqual(paquete.tarifa_original, Decimal('10.00'))
        self.assertEqual(paquete.creado_por, self.superuser)
        self.assertIn(os.path.basename(self.ruta), paquete.observaciones)
        self.assertEqual(paquete.fecha_recepcion.year, 2026)
        self.assertEqual(paquete.fecha_recepcion.month, 9)

        evento = EventoTracking.objects.filter(paquete=paquete).first()
        self.assertIsNotNone(evento)
        self.assertEqual(evento.tipo, 'recibido')
        self.assertEqual(evento.usuario, self.superuser)

        factura = Factura.objects.filter(paquete=paquete).first()
        self.assertIsNotNone(factura)
        self.assertEqual(factura.total, Decimal('10.00'))
        self.assertEqual(factura.estado, 'pagada')
        self.assertTrue(factura.numero_factura.startswith('FAC-'))

    def test_estado_en_cuba_genera_evento_llegada(self):
        r = importar_factura(DATOS, self.ruta, usuario=self.superuser,
                             estado='en_cuba')
        paquete = Paquete.objects.get(codigo_seguimiento=r['paquete'])
        evento = EventoTracking.objects.filter(paquete=paquete).first()
        self.assertEqual(evento.tipo, 'llegada_cuba')
        self.assertEqual(evento.ubicacion, 'Holguín, Cuba')

    def test_reimportar_el_mismo_archivo_se_omite(self):
        r1 = importar_factura(DATOS, self.ruta, usuario=self.superuser)
        r2 = importar_factura(DATOS, self.ruta, usuario=self.superuser)
        self.assertTrue(r2.get('omitido'))
        self.assertEqual(r1['paquete'], r2['previa']['paquete'])
        self.assertEqual(Paquete.objects.count(), 1)

    def _importar_archivo_distinto(self, datos=None):
        """Importa DATOS (o una variante) desde un 2º archivo con hash distinto."""
        fd, otra = tempfile.mkstemp(suffix='.jpg')
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(b'factura-distinta')
            return importar_factura(datos or DATOS, otra, usuario=self.superuser)
        finally:
            os.remove(otra)

    def test_destinatario_existente_bloquea_segunda_factura(self):
        """La 2ª factura del mismo cliente con el mismo destinatario (nombre +
        dirección) NO se importa y se informa que el destinatario existe."""
        r1 = importar_factura(DATOS, self.ruta, usuario=self.superuser)
        self.assertFalse(r1.get('omitido'))
        r2 = self._importar_archivo_distinto()
        self.assertTrue(r2.get('omitido'))
        self.assertTrue(r2.get('destinatario_existe'))
        self.assertIn('ya existe', r2.get('error', ''))
        self.assertEqual(r2.get('destinatario'), 'Destinatario Imp Paquete')
        # Nada se duplicó en la BD
        self.assertEqual(Paquete.objects.count(), 1)
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(Destinatario.objects.count(), 1)

    def test_destinatario_mismo_nombre_direccion_distinta_si_importa(self):
        """Mismo cliente y nombre del destinatario pero con dirección distinta:
        la factura SÍ se importa (el bloqueo solo aplica con misma dirección).
        El destinatario existente se reutiliza por nombre y conserva su
        dirección original (no se sobrescribe)."""
        importar_factura(DATOS, self.ruta, usuario=self.superuser)
        datos2 = dict(DATOS)
        datos2['destinatario'] = dict(DATOS['destinatario'],
                                      domicilio='Calle 23 #45, Rpto Nuevo')
        r2 = self._importar_archivo_distinto(datos2)
        self.assertFalse(r2.get('omitido'))
        self.assertTrue(r2.get('paquete', '').startswith('PKG-'))
        self.assertEqual(Paquete.objects.count(), 2)
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(Destinatario.objects.count(), 1)
        self.assertEqual(Destinatario.objects.first().domicilio_exacto,
                         'Calle 9 #10, Rpto Peralta')

    # ------------------------------------------------------------------
    # Interruptor de geolocalización (Nominatim)
    # ------------------------------------------------------------------
    def test_geolocalizacion_activada_por_defecto(self):
        """Sin indicar nada importar_factura usa Nominatim (flag True)."""
        r = importar_factura(DATOS, self.ruta, usuario=self.superuser)
        self.assertFalse(r.get('omitido'))
        self.geo.assert_called_once()
        self.assertIs(self.geo.call_args.kwargs['usar_nominatim'], True)
        self.assertEqual(r['coords'], (20.8910, -76.2460, 'reparto'))

    def test_geolocalizacion_desactivada_pasa_el_flag(self):
        """usar_nominatim=False llega al geocoder (solo base del reparto)."""
        r = importar_factura(DATOS, self.ruta, usuario=self.superuser,
                             usar_nominatim=False)
        self.assertFalse(r.get('omitido'))
        self.geo.assert_called_once()
        self.assertIs(self.geo.call_args.kwargs['usar_nominatim'], False)
        self.assertEqual(r['coords'], (20.8910, -76.2460, 'reparto'))

    def test_coordenadas_manuales_omiten_geolocalizar(self):
        """Si la revisión fijó lat/lon a mano no se consulta el geocoder."""
        datos_manual = dict(DATOS)
        datos_manual['destinatario'] = dict(DATOS['destinatario'],
                                            lat=21.5, lon=-77.25)
        r = importar_factura(datos_manual, self.ruta, usuario=self.superuser)
        self.assertFalse(r.get('omitido'))
        self.geo.assert_not_called()
        self.assertEqual(r['coords'], (21.5, -77.25, 'manual'))

    # ------------------------------------------------------------------
    # Contador de paquetes importados (endpoint de estado de la página)
    # ------------------------------------------------------------------
    def _estado_revision(self):
        """GET al listado de la web del importador, con el store de
        revisiones aislado (disco) y sin arrancar el hilo de OCR."""
        fd, ruta_store = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        with open(ruta_store, 'w', encoding='utf-8') as f:
            f.write('{}')
        try:
            with mock.patch('importador.revisiones_store._RUTA', ruta_store), \
                 mock.patch('importador.analisis.asegurar_hilo'):
                self.client.force_login(self.superuser)
                return self.client.get('/api/importador/facturas/')
        finally:
            os.remove(ruta_store)

    def test_estado_informa_paquetes_importados_y_ultimo(self):
        r = importar_factura(DATOS, self.ruta, usuario=self.superuser)
        paquete = Paquete.objects.get(codigo_seguimiento=r['paquete'])

        resp = self._estado_revision()
        self.assertEqual(resp.status_code, 200)
        cuerpo = json.loads(resp.content)
        self.assertEqual(cuerpo['paquetes_importados'], 1)
        self.assertEqual(cuerpo['ultimo_paquete']['id'], paquete.id)
        self.assertEqual(cuerpo['ultimo_paquete']['codigo_seguimiento'],
                         r['paquete'])
        self.assertEqual(cuerpo['ultimo_paquete']['cliente'],
                         'Remitente Imp Paquete')
        self.assertEqual(cuerpo['ultimo_paquete']['destinatario'],
                         'Destinatario Imp Paquete')

    def test_estado_sin_paquetes_importados(self):
        resp = self._estado_revision()
        self.assertEqual(resp.status_code, 200)
        cuerpo = json.loads(resp.content)
        self.assertEqual(cuerpo['paquetes_importados'], 0)
        self.assertIsNone(cuerpo['ultimo_paquete'])
