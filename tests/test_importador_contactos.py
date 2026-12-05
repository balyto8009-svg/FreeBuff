"""
tests/test_importador_contactos.py
Ubicación: Miami305/tests/test_importador_contactos.py

DESCRIPCIÓN:
Pruebas de la importación de facturas en su modo actual (solo clientes y
destinatarios, sin crear paquetes):

  - Los apellidos ausentes se completan con «APELLIDO» (el modelo exige al
    menos un nombre y dos apellidos).
  - El CI ausente se completa con 10000000000.
  - Dos facturas del mismo cliente al mismo destinatario NO lo duplican: solo
    se rellenan los datos que faltaban en el registro existente.
  - La provincia se puede cambiar y el municipio/reparto solo se guardan en
    Holguín (validaciones de `Destinatario.save()`).
"""
from django.test import TestCase

from apps.core.models import Cliente, Destinatario
from importador.importador import (
    APELLIDO_POR_DEFECTO,
    CI_POR_DEFECTO,
    _destinatario_por_norm,
    _destinatario_ya_existe_por_nombre_y_direccion,
    _obtener_o_crear_cliente,
    _obtener_o_crear_destinatario,
    ubicacion_destinatario_existente,
)


class ContactosImportadorTest(TestCase):
    def _remitente(self, nombre='Liliam Rodriguez Rodriguez', **extra):
        datos = {'nombre': nombre, 'domicilio': '123 SW 1st St, Miami', 'telefono': '3055551234'}
        datos.update(extra)
        return datos

    def _destinatario(self, nombre='Reyna Perez', **extra):
        datos = {
            'nombre': nombre,
            'domicilio': 'Calle 1 #2, Rpto Peralta',
            'provincia': 'HOL',
            'municipio': 'HLG',
            'reparto': 'PER',
            'telefono': '53556701',
        }
        datos.update(extra)
        return datos

    def test_cliente_se_crea_y_luego_se_completa(self):
        """El cliente no se duplica: solo se rellenan los datos que faltan."""
        datos = self._remitente(domicilio='', telefono='')
        cliente, creado = _obtener_o_crear_cliente(datos)
        self.assertTrue(creado)

        # Segunda factura del mismo remitente, ahora con domicilio y teléfono
        datos2 = self._remitente(domicilio='4801 NW 22 Ct, Lauder Hill', telefono='7861112222')
        mismo, creado2 = _obtener_o_crear_cliente(datos2)

        self.assertFalse(creado2)
        self.assertEqual(mismo.id, cliente.id)
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(mismo.domicilio, '4801 Nw 22 Ct, Lauder Hill')
        self.assertEqual(mismo.telefono, '7861112222')

    def test_apellido_y_ci_por_defecto(self):
        """Nombre de pila solo -> APELLIDO; sin CI -> 10000000000."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        destinatario, creado = _obtener_o_crear_destinatario(
            cliente, self._destinatario(nombre='Xiomara', ci=None), (None, None))

        self.assertTrue(creado)
        self.assertEqual(destinatario.nombre_completo,
                         f'Xiomara {APELLIDO_POR_DEFECTO} {APELLIDO_POR_DEFECTO}')
        self.assertEqual(destinatario.ci, CI_POR_DEFECTO)

    def test_destinatario_no_se_duplica(self):
        """Mismo cliente + mismo destino en dos facturas -> un solo registro."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        primero, creado1 = _obtener_o_crear_destinatario(
            cliente, self._destinatario(), (None, None))
        # Segunda factura: mismo destino, pero ahora con CI y segundo teléfono
        segundo, creado2 = _obtener_o_crear_destinatario(
            cliente,
            self._destinatario(ci='53021807414', telefono2='53556702'),
            (None, None))

        self.assertTrue(creado1)
        self.assertFalse(creado2)
        self.assertEqual(segundo.id, primero.id)
        self.assertEqual(Destinatario.objects.count(), 1)
        # El CI real de la segunda factura corrige el valor de relleno
        self.assertEqual(segundo.ci, '53021807414')
        self.assertEqual(segundo.telefono2, '53556702')

    def test_provincia_distinta_limpia_municipio_y_reparto(self):
        """Fuera de Holguín no se guardan municipio ni reparto."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        destinatario, creado = _obtener_o_crear_destinatario(
            cliente,
            self._destinatario(nombre='Ana Iris Leiva Tamayo',
                               provincia='GRM', municipio='HLG', reparto='VAL'),
            (None, None))

        self.assertTrue(creado)
        self.assertEqual(destinatario.provincia, 'GRM')
        self.assertEqual(destinatario.municipio, '')
        self.assertEqual(destinatario.reparto, '')

    def test_reparto_por_defecto_en_holguin(self):
        """En Holguín sin reparto se usa uno válido (el modelo lo exige)."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        destinatario, _ = _obtener_o_crear_destinatario(
            cliente,
            self._destinatario(nombre='Abelardo Torres Rodriguez', reparto=''),
            (None, None))
        self.assertTrue(destinatario.reparto)

    # ------------------------------------------------------------------
    # Verificación anti-duplicados: nombre + dirección (antes de importar)
    # ------------------------------------------------------------------
    def test_existe_con_mismo_nombre_y_direccion(self):
        """Mismo cliente + nombre + dirección exacta → ya existe (no importar)."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        _obtener_o_crear_destinatario(
            cliente, self._destinatario(), (None, None))

        # Misma factura con variantes de escritura (acentos/mayúsculas)
        factura = self._destinatario(
            nombre='REYNA PÉREZ APELLIDO',
            domicilio='CALLE 1 #2, RPTO PERALTA')
        self.assertTrue(
            _destinatario_ya_existe_por_nombre_y_direccion(cliente, factura))

    def test_no_existe_con_direccion_distinta(self):
        """Mismo nombre pero OTRA dirección → es otro destinatario (sí importar)."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        _obtener_o_crear_destinatario(
            cliente, self._destinatario(), (None, None))

        factura_otra_casa = self._destinatario(
            domicilio='Calle 99 #10, Rpto Peralta')
        self.assertFalse(
            _destinatario_ya_existe_por_nombre_y_direccion(cliente, factura_otra_casa))

    def test_no_existe_otro_cliente_con_mismo_destino(self):
        """El destinatario de OTRO cliente con igual nombre/dirección NO bloquea."""
        cliente1, _ = _obtener_o_crear_cliente(self._remitente('Otro Remitente Uno'))
        cliente2, _ = _obtener_o_crear_cliente(self._remitente('Otro Remitente Dos'))
        _obtener_o_crear_destinatario(cliente1, self._destinatario(), (None, None))

        self.assertFalse(
            _destinatario_ya_existe_por_nombre_y_direccion(cliente2, self._destinatario()))

    def test_factura_sin_direccion_coincide_solo_por_nombre(self):
        """Factura sin dirección legible: vale la coincidencia por nombre."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        _obtener_o_crear_destinatario(
            cliente, self._destinatario(), (None, None))

        factura_sin_dir = self._destinatario(domicilio='')
        self.assertTrue(
            _destinatario_ya_existe_por_nombre_y_direccion(cliente, factura_sin_dir))

    # ------------------------------------------------------------------
    # Fallback de coincidencia SIN ACENTOS (estilo _norm de los clientes)
    # ------------------------------------------------------------------
    def test_variantes_de_acentos_no_duplican(self):
        """«José María Pérez» y «JOSE MARIA PEREZ» son la misma persona:
        la 2ª factura reutiliza el registro y no crea un duplicado."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        primero, creado1 = _obtener_o_crear_destinatario(
            cliente, self._destinatario(nombre='José María Pérez'), (None, None))
        segundo, creado2 = _obtener_o_crear_destinatario(
            cliente, self._destinatario(nombre='JOSE MARIA PEREZ'), (None, None))

        self.assertTrue(creado1)
        self.assertFalse(creado2)
        self.assertEqual(segundo.id, primero.id)
        self.assertEqual(Destinatario.objects.count(), 1)

    def test_variante_de_acentos_de_otro_cliente_no_fusiona(self):
        """El fallback sin acentos sigue limitado al MISMO cliente."""
        cliente1, _ = _obtener_o_crear_cliente(self._remitente('Otro Remitente Uno'))
        cliente2, _ = _obtener_o_crear_cliente(self._remitente('Otro Remitente Dos'))
        d1, _ = _obtener_o_crear_destinatario(
            cliente1, self._destinatario(nombre='José María Pérez'), (None, None))
        d2, creado2 = _obtener_o_crear_destinatario(
            cliente2, self._destinatario(nombre='JOSE MARIA PEREZ'), (None, None))

        self.assertTrue(creado2)
        self.assertNotEqual(d1.id, d2.id)
        self.assertEqual(Destinatario.objects.count(), 2)

    def test_fallback_de_primer_nombre_tambien_sin_acentos(self):
        """Factura que solo trae el nombre de pila sin acento («Jose») contra
        un registro acentuado («José María Pérez»): debe coincidir por el
        fallback 2b con _norm y no duplicar."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        primero, _ = _obtener_o_crear_destinatario(
            cliente, self._destinatario(nombre='José María Pérez'), (None, None))

        segundo, creado = _obtener_o_crear_destinatario(
            cliente, self._destinatario(nombre='jose'), (None, None))

        self.assertFalse(creado)
        self.assertEqual(segundo.id, primero.id)
        self.assertEqual(Destinatario.objects.count(), 1)
        # (La fusión preexistente _mejor_texto puede completar el nombre con
        # el relleno «APELLIDO» de la factura de 1 palabra; aquí importa que
        # NO se cree un duplicado.)

    def test_fallback_prefiere_el_mismo_reparto(self):
        """Con varios homónimos sin acentos se prefiere el del MISMO reparto
        de la factura (el primero de la lista solo como último recurso)."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        # Se crea PRIMERO el que está fuera de Holguín (sin reparto)
        fuera = Destinatario.objects.create(
            cliente=cliente, nombre_completo='Ana Iris Leiva Tamayo',
            provincia='GRM', ci='53021807415',
            domicilio_exacto='Calle 1 #2', telefono='53556701')
        en_per = Destinatario.objects.create(
            cliente=cliente, nombre_completo='Ana Iris Leiva Tamayo',
            provincia='HOL', municipio='HLG', reparto='PER',
            ci=CI_POR_DEFECTO,
            domicilio_exacto='Calle 1 #2', telefono='53556701')

        elegido = _destinatario_por_norm(
            cliente, 'ANA IRIS LEIVA TAMAYO', 'PER')
        self.assertEqual(elegido.id, en_per.id)

        # Sin reparto en la factura: vale el primero de la lista
        primero = _destinatario_por_norm(cliente, 'ANA IRIS LEIVA TAMAYO', '')
        self.assertEqual(primero.id, fuera.id)

    def test_revision_del_mapa_coincide_sin_acentos(self):
        """La web de revisión (ubicacion_destinatario_existente) usa las
        mismas reglas: pre-carga la ubicación del registro existente aunque
        el nombre de la factura venga sin acentos y en mayúsculas."""
        cliente, _ = _obtener_o_crear_cliente(self._remitente())
        _obtener_o_crear_destinatario(
            cliente, self._destinatario(nombre='José María Pérez'),
            (20.88, -76.26))

        ubi = ubicacion_destinatario_existente({
            'remitente': self._remitente(),
            'destinatario': self._destinatario(nombre='JOSE MARIA PEREZ'),
        })
        self.assertIsNotNone(ubi, 'No coincide la variante sin acentos')
        self.assertEqual(ubi['fuente'], 'bd')
        self.assertEqual(ubi['destinatario'], 'José María Pérez')
        self.assertEqual(ubi['lat'], 20.88)
        self.assertEqual(ubi['lon'], -76.26)
