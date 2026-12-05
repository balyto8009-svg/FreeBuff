"""
tests/test_importador_ubicacion_bd.py
Ubicación: Miami305/tests/test_importador_ubicacion_bd.py

DESCRIPCIÓN:
Al abrir una factura en la web de revisión, si el destinatario ya existe en
la BD el endpoint de detalle devuelve su ubicación guardada (fuente 'bd')
para que el mapa del formulario arranque en ese punto. Si el destinatario es
nuevo, coords viene de la geolocalización automática (reparto como base +
Nominatim), que la interfaz puede apagar con ?nominatim=0. El interruptor
usar_nominatim del confirmar llega hasta importar_factura.

Al CONFIRMAR con el marcador movido sobre un destinatario existente, la
ubicación elegida a mano se guarda también en la BD del destinatario (antes
solo las recibía el EventoTracking del paquete importado). Sin movimiento
manual la geolocalización no sobrescribe lo que ya está guardado.
"""
import json
import tempfile
import os
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.core.models import Cliente, Destinatario, Paquete
from apps.tracking.models import EventoTracking
from apps.core.views import importador_views
from importador import revisiones_store as store
from importador.importador import (ubicacion_destinatario_existente,
                                   _obtener_o_crear_destinatario)

User = get_user_model()
PASSWORD = 'testpass123'

DATOS = {
    'fecha': '2026-09-15',
    'peso_kg': 2.5,
    'precio': 10.0,
    'remitente': {'nombre': 'Remitente Ubicacion BD',
                  'domicilio': '1 Calle Miami', 'telefono': '3055550000'},
    'destinatario': {'nombre': 'Destinatario Ubicacion BD',
                     'ci': '92031512345',
                     'domicilio': 'Calle 9 #10, Rpto Peralta',
                     'provincia': 'HOL', 'municipio': 'HLG', 'reparto': 'PER'},
}


class UbicacionDestinatarioExistenteTests(TestCase):
    """El detalle de la factura precarga la ubicación del destinatario en BD."""

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_user(
            username='ubi_bd_admin', password=PASSWORD, rol='admin',
            is_superuser=True)

    def setUp(self):
        # Aislar el store de revisiones (JSON en disco, fuera de la BD)
        fd, self.ruta_store = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        patcher = mock.patch('importador.revisiones_store._RUTA',
                             self.ruta_store)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Geolocalizador del endpoint aislado: sin peticiones a Nominatim
        # ni escrituras de la caché durante los tests.
        geo = mock.patch('apps.core.views.importador_views.geolocalizar',
                         return_value=(20.8910, -76.2460, 'reparto'))
        self.geo = geo.start()
        self.addCleanup(geo.stop)
        # Registro de idempotencia aislado: una importación REAL desde el
        # endpoint no debe escribir en importador/importaciones.json.
        fd_reg, self.ruta_registro = tempfile.mkstemp(suffix='.json')
        os.close(fd_reg)
        reg = mock.patch('importador.registro.RUTA', self.ruta_registro)
        reg.start()
        self.addCleanup(reg.stop)
        self._hash = None

    def tearDown(self):
        for ruta in (self.ruta_store, self.ruta_registro):
            if ruta and os.path.exists(ruta):
                os.remove(ruta)

    def _encolar_listo(self):
        """Deja una factura 'listo' en el store y devuelve su hash."""
        self._hash = 'hash-ubicacion-test'
        store.crear_pendiente(self._hash, 'factura_ubi.jpg', 'x/factura_ubi.jpg')
        store.marcar_listo(self._hash, DATOS)
        return self._hash

    def _encolar_listo_con_archivo(self, hash_archivo):
        """Como _encolar_listo pero con un archivo real en disco (lo exige
        el endpoint de confirmar)."""
        fd, ruta = tempfile.mkstemp(suffix='.jpg')
        with os.fdopen(fd, 'wb') as f:
            f.write(b'factura-confirm')
        self.addCleanup(lambda: os.path.exists(ruta) and os.remove(ruta))
        store.crear_pendiente(hash_archivo, os.path.basename(ruta), ruta)
        store.marcar_listo(hash_archivo, DATOS)
        return hash_archivo

    # ------------------------------------------------------------------
    # Función pura (importador)
    # ------------------------------------------------------------------
    def test_ubicacion_del_destinatario_existente(self):
        cliente = Cliente.objects.create(
            nombre_completo='Remitente Ubicacion BD',
            domicilio='1 Calle Miami', telefono='3055550000')
        Destinatario.objects.create(
            cliente=cliente,
            nombre_completo='Destinatario Ubicacion BD',
            ci='92031512345',
            domicilio_exacto='Calle Vieja #1',
            provincia='HOL', municipio='HLG', reparto='PER',
            telefono='53556701',
            latitud=Decimal('20.90123456'),
            longitud=Decimal('-76.25876543'),
        )
        ubi = ubicacion_destinatario_existente(DATOS)
        self.assertIsNotNone(ubi)
        self.assertEqual(ubi['fuente'], 'bd')
        self.assertAlmostEqual(ubi['lat'], 20.90123456, places=6)
        self.assertAlmostEqual(ubi['lon'], -76.25876543, places=6)
        self.assertEqual(ubi['destinatario'], 'Destinatario Ubicacion BD')

    def test_destinatario_nuevo_sin_ubicacion(self):
        self.assertIsNone(ubicacion_destinatario_existente(DATOS))

    def test_coincide_por_primer_nombre_mismo_cliente(self):
        cliente = Cliente.objects.create(
            nombre_completo='Remitente Ubicacion BD',
            domicilio='1 Calle Miami', telefono='3055550000')
        Destinatario.objects.create(
            cliente=cliente,
            nombre_completo='Reyna Perez APELLIDO',
            domicilio_exacto='Calle Vieja #1',
            provincia='HOL', municipio='HLG', reparto='PER',
            telefono='53556701',
            latitud=Decimal('20.88123456'),
            longitud=Decimal('-76.26876543'),
        )
        datos_pila = {
            **DATOS,
            'destinatario': {**DATOS['destinatario'], 'nombre': 'Reyna',
                             'ci': ''},
        }
        ubi = ubicacion_destinatario_existente(datos_pila)
        self.assertIsNotNone(ubi)
        self.assertEqual(ubi['destinatario'], 'Reyna Perez APELLIDO')

    # ------------------------------------------------------------------
    # Endpoint de detalle (web de revisión)
    # ------------------------------------------------------------------
    def test_detalle_devuelve_ubicacion_bd_del_destinatario_existente(self):
        hash_archivo = self._encolar_listo()
        cliente = Cliente.objects.create(
            nombre_completo='Remitente Ubicacion BD',
            domicilio='1 Calle Miami', telefono='3055550000')
        Destinatario.objects.create(
            cliente=cliente,
            nombre_completo='Destinatario Ubicacion BD',
            ci='92031512345',
            domicilio_exacto='Calle Vieja #1',
            provincia='HOL', municipio='HLG', reparto='PER',
            telefono='53556701',
            latitud=Decimal('20.90123456'),
            longitud=Decimal('-76.25876543'),
        )

        self.client.force_login(self.superuser)
        r = self.client.get(f'/api/importador/facturas/{hash_archivo}/')
        self.assertEqual(r.status_code, 200)
        cuerpo = json.loads(r.content)
        self.assertEqual(cuerpo['coords']['fuente'], 'bd')
        self.assertAlmostEqual(cuerpo['coords']['lat'], 20.90123456, places=6)
        self.assertAlmostEqual(cuerpo['coords']['lon'], -76.25876543, places=6)
        self.assertEqual(cuerpo['coords']['destinatario'],
                         'Destinatario Ubicacion BD')
        # La ubicación de la BD tiene prioridad: el geocoder ni se consulta.
        self.geo.assert_not_called()

    def test_detalle_destinatario_nuevo_geolocaliza_desde_reparto(self):
        """Sin destinatario en BD el detalle devuelve las coordenadas
        geocodificadas (reparto como base) y sin nombre de destinatario."""
        hash_archivo = self._encolar_listo()
        self.client.force_login(self.superuser)
        r = self.client.get(f'/api/importador/facturas/{hash_archivo}/')
        self.assertEqual(r.status_code, 200)
        cuerpo = json.loads(r.content)
        self.assertEqual(cuerpo['coords']['fuente'], 'reparto')
        self.assertAlmostEqual(cuerpo['coords']['lat'], 20.8910, places=4)
        self.assertAlmostEqual(cuerpo['coords']['lon'], -76.2460, places=4)
        self.assertIsNone(cuerpo['coords']['destinatario'])

    # ------------------------------------------------------------------
    # Interruptor de Nominatim: llega al geocoder en detalle y confirmar
    # ------------------------------------------------------------------
    def test_detalle_activa_nominatim_por_defecto(self):
        hash_archivo = self._encolar_listo()
        self.client.force_login(self.superuser)
        r = self.client.get(f'/api/importador/facturas/{hash_archivo}/')
        self.assertEqual(r.status_code, 200)
        self.geo.assert_called_once()
        self.assertIs(self.geo.call_args.kwargs['usar_nominatim'], True)

    def test_detalle_con_nominatim_desactivado(self):
        """?nominatim=0 desactiva la consulta a Nominatim en el detalle."""
        hash_archivo = self._encolar_listo()
        self.client.force_login(self.superuser)
        r = self.client.get(
            f'/api/importador/facturas/{hash_archivo}/?nominatim=0')
        self.assertEqual(r.status_code, 200)
        self.geo.assert_called_once()
        self.assertIs(self.geo.call_args.kwargs['usar_nominatim'], False)

    def _confirmar(self, payload, hash_archivo=None):
        """POST al endpoint de confirmar con un importar_factura mockeado."""
        h = self._encolar_listo_con_archivo(
            hash_archivo or 'hash-confirmar-test')
        self.client.force_login(self.superuser)
        with mock.patch.object(importador_views, 'importar_factura',
                               return_value={'paquete': 'PKG-TEST123',
                                             'mensaje': 'ok'}) as imp:
            r = self.client.post(f'/api/importador/facturas/{h}/confirmar/',
                                 data=json.dumps(payload),
                                 content_type='application/json')
        return r, imp

    def test_confirmar_pasa_usar_nominatim_al_importador(self):
        """El interruptor de la interfaz (encendido) llega hasta
        importar_factura(usar_nominatim=True)."""
        r, imp = self._confirmar({'usar_nominatim': True, 'datos': {}})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(json.loads(r.content)['success'])
        imp.assert_called_once()
        self.assertIs(imp.call_args.kwargs['usar_nominatim'], True)

    def test_confirmar_sin_flag_desactiva_nominatim(self):
        """Sin usar_nominatim en el payload la geolocalización queda
        desactivada (por defecto no se hace ninguna petición de red)."""
        r, imp = self._confirmar({'datos': {}},
                                 hash_archivo='hash-confirmar-sinflag')
        self.assertEqual(r.status_code, 200)
        imp.assert_called_once()
        self.assertIs(imp.call_args.kwargs['usar_nominatim'], False)

    def test_confirmar_pasa_el_estado_elegido_al_importador(self):
        """El «Estado al importar» del modal de revisión llega hasta
        importar_factura(estado=...) con el valor elegido."""
        r, imp = self._confirmar({'datos': {}, 'estado': 'en_cuba'},
                                 hash_archivo='hash-confirmar-estado')
        self.assertEqual(r.status_code, 200)
        cuerpo = json.loads(r.content)
        self.assertTrue(cuerpo['success'])
        self.assertEqual(cuerpo['estado'], 'en_cuba')
        imp.assert_called_once()
        self.assertEqual(imp.call_args.kwargs['estado'], 'en_cuba')

    def test_confirmar_sin_estado_usa_recibido(self):
        """Sin estado en el payload se importa como 'recibido' (el valor
        por defecto del selector)."""
        r, imp = self._confirmar({'datos': {}},
                                 hash_archivo='hash-confirmar-sin-estado')
        self.assertEqual(r.status_code, 200)
        imp.assert_called_once()
        self.assertEqual(imp.call_args.kwargs['estado'], 'recibido')

    # ------------------------------------------------------------------
    # Confirmar con el marcador movido: la ubicación también se guarda
    # en el destinatario de la BD (antes solo en el paquete importado)
    # ------------------------------------------------------------------
    def _destinatario_existente(self):
        """Crea el destinatario en BD con una dirección DISTINTA a la de la
        factura (para que la verificación anti-duplicados no bloquee) y con
        una ubicación guardada que el marcador movido debe sobrescribir."""
        cliente = Cliente.objects.create(
            nombre_completo='Remitente Ubicacion BD',
            domicilio='1 Calle Miami', telefono='3055550000')
        return cliente, Destinatario.objects.create(
            cliente=cliente,
            nombre_completo='Destinatario Ubicacion BD',
            ci='92031512345',
            domicilio_exacto='Calle Vieja #1',
            provincia='HOL', municipio='HLG', reparto='PER',
            telefono='53556701',
            latitud=Decimal('20.90123456'),
            longitud=Decimal('-76.25876543'))

    def _confirmar_real(self, payload, hash_archivo):
        """POST a confirmar SIN mockear importar_factura (importación real)
        y con el geocoder del importador aislado."""
        self._encolar_listo_con_archivo(hash_archivo)
        self.client.force_login(self.superuser)
        with mock.patch('importador.importador.geolocalizar',
                        return_value=(20.8910, -76.2460, 'reparto')) as geo:
            r = self.client.post(
                f'/api/importador/facturas/{hash_archivo}/confirmar/',
                data=json.dumps(payload),
                content_type='application/json')
        return r, geo

    def test_marcador_movido_actualiza_ubicacion_del_destinatario(self):
        """Confirmar con coordenadas manuales sobre un destinatario existente
        guarda esas coordenadas en la BD del destinatario Y en el paquete."""
        _, dest = self._destinatario_existente()

        r, geo = self._confirmar_real(
            {'datos': {'coords': {'lat': 21.12345678, 'lon': -77.87654321}},
             'usar_nominatim': False},
            hash_archivo='hash-marcador-movido')

        self.assertEqual(r.status_code, 200)
        cuerpo = json.loads(r.content)
        self.assertFalse(cuerpo.get('omitido'))
        self.assertTrue(cuerpo.get('paquete', '').startswith('PKG-'))
        # Con coordenadas manuales no se geolocaliza
        geo.assert_not_called()

        # La ubicación del destinatario en la BD queda actualizada
        dest.refresh_from_db()
        self.assertEqual(dest.latitud, Decimal('21.12345678'))
        self.assertEqual(dest.longitud, Decimal('-77.87654321'))
        self.assertEqual(Destinatario.objects.count(), 1)

        # Y el paquete importado conserva esas mismas coordenadas
        paquete = Paquete.objects.get(codigo_seguimiento=cuerpo['paquete'])
        evento = EventoTracking.objects.filter(paquete=paquete).first()
        self.assertIsNotNone(evento)
        self.assertEqual(evento.latitud, Decimal('21.12345678'))
        self.assertEqual(evento.longitud, Decimal('-77.87654321'))

    def test_sin_mover_el_marcador_no_sobrescribe_la_ubicacion_bd(self):
        """Sin coordenadas manuales la geolocalización automática NO toca la
        ubicación que el destinatario ya tiene guardada en la BD."""
        _, dest = self._destinatario_existente()
        lat_antes, lon_antes = dest.latitud, dest.longitud

        r, geo = self._confirmar_real(
            {'datos': {}, 'usar_nominatim': True},
            hash_archivo='hash-sin-mover-marcador')

        self.assertEqual(r.status_code, 200)
        cuerpo = json.loads(r.content)
        self.assertFalse(cuerpo.get('omitido'))
        # El paquete SÍ se geolocaliza…
        geo.assert_called_once()
        paquete = Paquete.objects.get(codigo_seguimiento=cuerpo['paquete'])
        evento = EventoTracking.objects.filter(paquete=paquete).first()
        self.assertEqual(evento.latitud, Decimal('20.89100000'))

        # …pero la ubicación guardada del destinatario queda intacta
        dest.refresh_from_db()
        self.assertEqual(dest.latitud, lat_antes)
        self.assertEqual(dest.longitud, lon_antes)

    def test_geocoder_rellena_coordenadas_que_faltan_en_el_destinatario(self):
        """Sin marcador movido, las coordenadas automáticas solo completan al
        destinatario si no tiene (nunca sobrescriben)."""
        cliente = Cliente.objects.create(
            nombre_completo='Remitente Ubicacion BD',
            domicilio='1 Calle Miami', telefono='3055550000')
        dest = Destinatario.objects.create(
            cliente=cliente,
            nombre_completo='Destinatario Sin Coordenadas',
            ci='92031599988', domicilio_exacto='Calle 1 #2',
            provincia='HOL', municipio='HLG', reparto='PER',
            telefono='53556701',
            latitud=None, longitud=None)

        nuevo, creado = _obtener_o_crear_destinatario(
            cliente, {**DATOS['destinatario'],
                      'nombre': 'Destinatario Sin Coordenadas',
                      'ci': '92031599988'},
            (21.00000001, -77.00000009))

        self.assertFalse(creado)
        self.assertEqual(nuevo.id, dest.id)
        self.assertEqual(nuevo.latitud, Decimal('21.00000001'))
        self.assertEqual(nuevo.longitud, Decimal('-77.00000009'))
