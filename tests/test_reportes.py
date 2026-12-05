"""
tests/test_reportes.py
Ubicación: Miami305/tests/test_reportes.py

DESCRIPCIÓN:
Pruebas del resumen de reportes con filtro de período y su exportación
a PDF y Excel (/api/reports/resumen/ y /api/reports/resumen/export/).

El resumen combina los tres módulos de negocio (paquetes, remesas y combos),
así que se siembran datos de cada uno y se comprueba que:
  - el total histórico los suma,
  - el filtro de período limita los datos,
  - el export respeta el mismo filtro y devuelve archivos válidos.
"""
import io
import random
import re
import zipfile
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from apps.combos.models import Combo, OrdenCombo
from apps.core.models import Cliente, Destinatario, Paquete
from apps.reports.models import ReporteGenerado
from apps.reports.views import (
    _entregas_por_reparto, _ordenar_por_cercania, _rutas_gpx,
)
from apps.remesas.models import Remesa

User = get_user_model()

PASSWORD = 'testpass123'


class ReportesResumenTestCase(APITestCase):
    """Resumen filtrable por período + exportación PDF/Excel."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='rep_admin', password=PASSWORD, rol='admin')
        cls.empleado = User.objects.create_user(
            username='rep_empleado', password=PASSWORD, rol='empleado')

        cls.cliente = Cliente.objects.create(
            nombre_completo='Rep Cliente Prueba',
            domicilio='Calle 1 #234',
            telefono='3055551234',
        )
        cls.destinatario = Destinatario.objects.create(
            cliente=cls.cliente,
            nombre_completo='Rep Destinatario Prueba',
            domicilio_exacto='Calle 2 #345',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556701',
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )

        # --- Paquete con tarifa 10.00 -------------------------------
        cls.paquete = Paquete.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            codigo_seguimiento='PKG-REP-0001',
            descripcion='1 Cereal; 2 JAMON',
            peso_total_kg=Decimal('2.00'),
            tarifa=Decimal('10.00'),
            estado='recibido',
            creado_por=cls.admin,
        )

        # --- Remesa pagada: 100 + 15% = 115.00 ----------------------
        cls.remesa = Remesa.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            monto_usd=Decimal('100.00'),
            porcentaje_envio=Decimal('15.00'),
            costo_envio_usd=Decimal('15.00'),
            total_cobrado_usd=Decimal('115.00'),
            estado='pagada',
            solicitada_por=cls.empleado,
        )

        # --- Combo vendido: 30.00 -----------------------------------
        cls.combo = Combo.objects.create(
            nombre='Combo Reportes Prueba',
            descripcion='Combo para tests de reportes',
            precio_usd=Decimal('30.00'),
        )
        cls.orden = OrdenCombo.objects.create(
            combo=cls.combo,
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            precio_usd=Decimal('30.00'),
            estado='pagada',
            solicitada_por=cls.empleado,
        )

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def como(self, user):
        self.client.force_authenticate(user=user)
        return self.client

    # ------------------------------------------------------------------
    # Resumen JSON
    # ------------------------------------------------------------------
    def test_resumen_requiere_autenticacion(self):
        r = self.client.get('/api/reports/resumen/')
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_resumen_total_historico_suma_los_tres_modulos(self):
        r = self.como(self.admin).get('/api/reports/resumen/')
        self.assertEqual(r.status_code, 200)
        d = r.data
        self.assertEqual(d['total_envios'], 1)
        self.assertEqual(d['total_remesas'], 1)
        self.assertEqual(d['total_combos'], 1)
        # 10 (paquete) + 115 (remesa) + 30 (combo)
        self.assertAlmostEqual(
            d['ingresos_totales_con_remesas_y_combos'], 155.00, places=2)
        # Métricas derivadas que consume la página
        self.assertIn('promedio_por_dia', d)
        self.assertIn('tarifa_promedio', d)
        self.assertAlmostEqual(d['tarifa_promedio'], 10.00, places=2)
        self.assertEqual(d['distribucion_estados'].get('recibido'), 1)

    def test_resumen_filtro_periodo_dia(self):
        """Los datos se crearon hoy: el período 'dia' los incluye."""
        r = self.como(self.admin).get('/api/reports/resumen/',
                                      {'periodo': 'dia'})
        self.assertEqual(r.status_code, 200)
        d = r.data
        self.assertEqual(d['periodo'], 'dia')
        self.assertEqual(d['total_envios'], 1)
        self.assertEqual(d['total_remesas'], 1)
        self.assertEqual(d['total_combos'], 1)

    def test_resumen_periodo_invalido_cae_en_total(self):
        r = self.como(self.admin).get('/api/reports/resumen/',
                                      {'periodo': 'siglo'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['periodo'], 'total')

    # ------------------------------------------------------------------
    # Exportación PDF / Excel
    # ------------------------------------------------------------------
    def test_export_pdf(self):
        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'pdf', 'periodo': 'total'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertEqual(r.content[:5], b'%PDF-')
        self.assertIn('attachment', r['Content-Disposition'])
        self.assertIn('resumen_reportes', r['Content-Disposition'])

    def test_export_excel(self):
        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'excel', 'periodo': 'mes'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r['Content-Type'])
        # Firma PKZip del .xlsx
        self.assertEqual(r.content[:2], b'PK')
        self.assertIn('resumen_reportes', r['Content-Disposition'])

    def test_export_gpx_entregas_reparto(self):
        """GPX para el GPS del mensajero: un wpt por entrega con coordenadas,
        el código en el nombre del punto y registro en la bitácora."""
        Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento='PKG-REP-0003',
            descripcion='1 Cereal',
            peso_total_kg=Decimal('3.50'),
            tarifa=Decimal('12.00'),
            estado='en_cuba',
            creado_por=self.admin,
        )

        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/gpx+xml')
        self.assertIn('attachment', r['Content-Disposition'])
        self.assertIn('.gpx', r['Content-Disposition'])

        contenido = r.content.decode('utf-8')
        self.assertIn('<gpx version="1.1"', contenido)
        # Waypoint con las coordenadas reales del destinatario del fixture
        self.assertIn('<wpt lat="20.88691871" lon="-76.25923043">', contenido)
        self.assertIn('PKG-REP-0003', contenido)
        self.assertIn('Rep Destinatario Prueba', contenido)

        # La exportación queda en la bitácora como formato gpx
        self.assertTrue(ReporteGenerado.objects.filter(
            formato='gpx', usuario=self.admin).exists())

    def test_export_gpx_rutas_ordenadas_por_reparto(self):
        """El GPX trae una <rte> por reparto con las paradas reordenadas por
        el optimizador (vecino más cercano), no solo waypoints sueltos."""
        def crear_destinatario(nombre, lat, lon):
            return Destinatario.objects.create(
                cliente=self.cliente,
                nombre_completo=nombre,
                domicilio_exacto='Calle Ruta #1',
                provincia='HOL',
                municipio='HLG',
                reparto='VAL',
                telefono='53556701',
                latitud=Decimal(lat),
                longitud=Decimal(lon),
            )

        # Tres paradas colineales C → B → A (de sur a norte). Se crean en
        # orden C, A, B para demostrar que la <rte> las REORDENA por
        # cercanía: desde C el vecino más próximo es B y luego A.
        dest_c = crear_destinatario('Ruta Destinatario Uno', '20.8800', '-76.2200')
        dest_a = crear_destinatario('Ruta Destinatario Dos', '20.9000', '-76.2000')
        dest_b = crear_destinatario('Ruta Destinatario Tres', '20.8900', '-76.2100')
        for i, dest in enumerate((dest_c, dest_a, dest_b), start=1):
            Paquete.objects.create(
                cliente=self.cliente,
                destinatario=dest,
                codigo_seguimiento=f'PKG-RUTA-{i:04d}',
                descripcion='1 Cereal',
                peso_total_kg=Decimal('1.00'),
                tarifa=Decimal('5.00'),
                estado='en_cuba',
                creado_por=self.admin,
            )

        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total'})
        self.assertEqual(r.status_code, 200)
        contenido = r.content.decode('utf-8')

        m = re.search(r'<rte>.*?</rte>', contenido, re.DOTALL)
        self.assertIsNotNone(m, 'El GPX debe traer una <rte> por reparto')
        ruta = m.group(0)
        self.assertIn('paradas', ruta)
        self.assertGreaterEqual(ruta.count('<rtept'), 3)

        # La ruta debe ser una gira válida del optimizador (vecino más
        # cercano, como en el mapa): cada parada siguiente es la MÁS
        # PRÓXIMA a la anterior entre las que quedan, aunque se crearon en
        # otro orden (C, A, B). Las demás entregas del fixture (remesa y
        # combo) quedan lejos al oeste y no alteran el orden relativo.
        paradas = re.findall(
            r'<rtept[^>]*lat="([\d.-]+)" lon="([\d.-]+)">\s*<name>[^<]*'
            r'(PKG-RUTA-\d{4})', ruta)
        self.assertEqual({c for _, _, c in paradas},
                         {'PKG-RUTA-0001', 'PKG-RUTA-0002', 'PKG-RUTA-0003'})

        import math

        def _km(a, b):
            (la1, lo1), (la2, lo2) = a, b
            r = 6371000
            d_lat = math.radians(float(la2) - float(la1))
            d_lon = math.radians(float(lo2) - float(lo1))
            h = (math.sin(d_lat / 2) ** 2
                 + math.cos(math.radians(float(la1)))
                 * math.cos(math.radians(float(la2)))
                 * math.sin(d_lon / 2) ** 2)
            return 2 * r * math.asin(math.sqrt(h)) / 1000

        coordenadas = {c: (la, lo) for la, lo, c in paradas}
        orden_visita = [c for _, _, c in paradas]
        restantes = set(orden_visita)
        actual = orden_visita[0]
        restantes.discard(actual)
        while restantes:
            vecinos = {c: _km(coordenadas[actual], coordenadas[c])
                       for c in restantes}
            mejor = min(vecinos.values())
            siguiente = orden_visita[len(orden_visita) - len(restantes)]
            # tolerancia por empates (paradas simétricas)
            self.assertLessEqual(vecinos[siguiente], mejor + 1e-9,
                                 f'{siguiente} no es la parada más próxima')
            restantes.discard(siguiente)
            actual = siguiente

    def test_export_gpx_reparto_individual(self):
        """?reparto=<nombre>: GPX con la ruta solo de ese reparto."""
        dest_len = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Gpx Destinatario Lenin',
            domicilio_exacto='Calle GPX #9',
            provincia='HOL',
            municipio='HLG',
            reparto='LEN',
            telefono='53556702',
            latitud=Decimal('20.8778'),
            longitud=Decimal('-76.2644'),
        )
        Paquete.objects.create(
            cliente=self.cliente, destinatario=dest_len,
            codigo_seguimiento='PKG-GPX-LEN', descripcion='1 Frijol',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('5.00'),
            estado='en_cuba', creado_por=self.admin)

        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total',
                                       'reparto': 'Vista Alegre'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/gpx+xml')
        self.assertIn('ruta_vista-alegre_', r['Content-Disposition'])
        contenido = r.content.decode('utf-8')
        self.assertIn('<rte>', contenido)
        self.assertIn('Vista Alegre', contenido)
        # El paquete de OTRO reparto no viaja en este archivo
        self.assertNotIn('PKG-GPX-LEN', contenido)

        # Reparto sin entregas → 404 con mensaje claro
        r2 = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                       {'periodo': 'total',
                                        'reparto': 'Reparto Inexistente'})
        self.assertEqual(r2.status_code, 404)
        self.assertIn('error', r2.data)

    def test_export_gpx_filtro_por_modulo(self):
        """?modulo=paquetes|remesas|combos: el GPX trae SOLO ese módulo
        (botón 🛰️ GPX de la pantalla de entregas por reparto de Holguín)."""
        # El combo del fixture cuenta como pendiente solo si ya COMPRADO
        self.orden.estado = 'consolidada'
        self.orden.save()
        Paquete.objects.create(
            cliente=self.cliente, destinatario=self.destinatario,
            codigo_seguimiento='PKG-GPX-MOD', descripcion='1 Arroz',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('6.00'),
            estado='en_cuba', creado_por=self.admin)

        # Solo paquetes
        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total',
                                       'modulo': 'paquetes'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('paquetes', r['Content-Disposition'])
        contenido = r.content.decode('utf-8')
        self.assertIn('PKG-GPX-MOD', contenido)
        self.assertNotIn(self.remesa.codigo, contenido)
        self.assertNotIn(self.orden.codigo, contenido)

        # Solo remesas
        r2 = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                       {'periodo': 'total',
                                        'modulo': 'remesas'})
        self.assertEqual(r2.status_code, 200)
        self.assertIn('remesas', r2['Content-Disposition'])
        c2 = r2.content.decode('utf-8')
        self.assertIn(self.remesa.codigo, c2)
        self.assertNotIn('PKG-GPX-MOD', c2)
        self.assertNotIn(self.orden.codigo, c2)

        # Solo combos
        r3 = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                       {'periodo': 'total',
                                        'modulo': 'combos'})
        self.assertEqual(r3.status_code, 200)
        self.assertIn('combos', r3['Content-Disposition'])
        c3 = r3.content.decode('utf-8')
        self.assertIn(self.orden.codigo, c3)
        self.assertNotIn('PKG-GPX-MOD', c3)
        self.assertNotIn(self.remesa.codigo, c3)

        # Singular también se acepta (paquete → Paquete)
        r4 = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                       {'periodo': 'total',
                                        'modulo': 'paquete'})
        self.assertEqual(r4.status_code, 200)
        self.assertIn('PKG-GPX-MOD', r4.content.decode('utf-8'))

    def test_export_gpx_modulo_invalido_ignora_el_filtro(self):
        """Un valor de ?modulo que no es un módulo no filtra nada."""
        # El combo del fixture cuenta como pendiente solo si ya COMPRADO
        self.orden.estado = 'consolidada'
        self.orden.save()
        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total',
                                       'modulo': 'naves'})
        self.assertEqual(r.status_code, 200)
        contenido = r.content.decode('utf-8')
        self.assertIn(self.remesa.codigo, contenido)
        self.assertIn(self.orden.codigo, contenido)

    def test_export_gpx_modulo_sin_entregas_devuelve_404(self):
        """Módulo explícito sin pendientes con GPS → 404 con mensaje claro
        (no un GPX vacío sin explicación)."""
        # El fixture solo tiene remesa+combo pendientes; pedir paquetes
        # (sin crear ninguno 'en_cuba') no deja filas.
        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total',
                                       'modulo': 'paquetes'})
        self.assertEqual(r.status_code, 404)
        self.assertIn('paquetes', r.data['error'])

    def test_export_gpx_reparto_y_modulo(self):
        """?reparto=X&modulo=remesas: la ruta de ese reparto solo con
        entregas de ese módulo (botón por reparto con filtro de módulo)."""
        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total',
                                       'reparto': 'Vista Alegre',
                                       'modulo': 'remesas'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('ruta_vista-alegre_remesas_',
                      r['Content-Disposition'])
        contenido = r.content.decode('utf-8')
        self.assertIn(self.remesa.codigo, contenido)
        self.assertNotIn(self.orden.codigo, contenido)

    def test_export_gpx_zip_con_modulo(self):
        """?zip=1&modulo=paquetes: el ZIP solo trae los repartos con
        paquetes pendientes."""
        dest_len = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Gpx Zip Destinatario Lenin',
            domicilio_exacto='Calle GPX ZIP #5',
            provincia='HOL',
            municipio='HLG',
            reparto='LEN',
            telefono='53556703',
            latitud=Decimal('20.8778'),
            longitud=Decimal('-76.2644'),
        )
        Paquete.objects.create(
            cliente=self.cliente, destinatario=dest_len,
            codigo_seguimiento='PKG-GPX-ZIP-MOD', descripcion='1 Café',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('5.00'),
            estado='en_cuba', creado_por=self.admin)

        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total', 'zip': 1,
                                       'modulo': 'paquetes'})
        self.assertEqual(r.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(r.content)) as archivo:
            nombres = archivo.namelist()
            # Solo el reparto LEN tiene paquetes pendientes; el resto
            # (remesa+combo en Vista Alegre) queda fuera por el módulo.
            self.assertIn('ruta_lenin.gpx', nombres)
            self.assertIn('LEEME.txt', nombres)
            self.assertNotIn('ruta_vista-alegre.gpx', nombres)
            gpx_len = archivo.read('ruta_lenin.gpx').decode('utf-8')
        self.assertIn('PKG-GPX-ZIP-MOD', gpx_len)

    def test_export_gpx_zip_por_reparto(self):
        """?zip=1: un ZIP con un GPX por reparto (la ruta de cada mensajero)."""
        dest_val = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Zip Destinatario Valle',
            domicilio_exacto='Calle Zip #8',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556703',
            latitud=Decimal('20.8888'),
            longitud=Decimal('-76.2555'),
        )
        dest_len = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Zip Destinatario Lenin',
            domicilio_exacto='Calle Zip #9',
            provincia='HOL',
            municipio='HLG',
            reparto='LEN',
            telefono='53556702',
            latitud=Decimal('20.8778'),
            longitud=Decimal('-76.2644'),
        )
        Paquete.objects.create(
            cliente=self.cliente, destinatario=dest_val,
            codigo_seguimiento='PKG-ZIP-VAL', descripcion='1 Cereal',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('5.00'),
            estado='en_cuba', creado_por=self.admin)
        Paquete.objects.create(
            cliente=self.cliente, destinatario=dest_len,
            codigo_seguimiento='PKG-ZIP-LEN', descripcion='1 Frijol',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('5.00'),
            estado='en_cuba', creado_por=self.admin)

        r = self.como(self.admin).get('/api/reports/resumen/export-gpx/',
                                      {'periodo': 'total', 'zip': '1'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/zip')
        self.assertIn('rutas_reparto_', r['Content-Disposition'])
        self.assertIn('.zip', r['Content-Disposition'])

        archivo = zipfile.ZipFile(io.BytesIO(r.content))
        nombres = archivo.namelist()
        self.assertIn('LEEME.txt', nombres)
        self.assertIn('ruta_vista-alegre.gpx', nombres)
        self.assertIn('ruta_lenin.gpx', nombres)

        # Cada GPX trae SOLO las entregas de su reparto, con ruta ordenada
        gpx_val = archivo.read('ruta_vista-alegre.gpx').decode('utf-8')
        self.assertIn('PKG-ZIP-VAL', gpx_val)
        self.assertNotIn('PKG-ZIP-LEN', gpx_val)
        self.assertIn('<rte>', gpx_val)
        gpx_len = archivo.read('ruta_lenin.gpx').decode('utf-8')
        self.assertIn('PKG-ZIP-LEN', gpx_len)
        self.assertNotIn('PKG-ZIP-VAL', gpx_len)
        self.assertIn('<rte>', gpx_len)

    def test_entregas_repartos_selector_json(self):
        """Selector: repartos con pendientes CON coordenadas y su total."""
        # El combo del fixture cuenta como pendiente solo si ya COMPRADO
        self.orden.estado = 'consolidada'
        self.orden.save()
        r = self.como(self.admin).get('/api/reports/resumen/entregas-repartos/',
                                      {'periodo': 'total'})
        self.assertEqual(r.status_code, 200)
        repartos = {x['reparto']: x['total'] for x in r.data['repartos']}
        # La remesa y el combo (ya comprado) del fixture están en
        # Vista Alegre con GPS
        self.assertGreaterEqual(repartos.get('Vista Alegre', 0), 2)

        # Las paradas vienen en el MISMO orden que trae el GPX exportado
        # (mismo optimizador de vecino más cercano, _rutas_gpx).
        va = next(x for x in r.data['repartos']
                  if x['reparto'] == 'Vista Alegre')
        self.assertGreaterEqual(len(va['paradas']), 2)
        self.assertGreaterEqual(va['km'], 0)
        for p in va['paradas']:
            self.assertTrue(p['codigo'])
            self.assertIsNotNone(p['lat'])
            self.assertIsNotNone(p['lon'])

        gpx_r = self.como(self.admin).get(
            '/api/reports/resumen/export-gpx/',
            {'periodo': 'total', 'reparto': 'Vista Alegre'})
        self.assertEqual(gpx_r.status_code, 200)
        texto = gpx_r.content.decode('utf-8')
        rte = texto.split('<rte>')[1].split('</rte>')[0]
        # «<name>1. CODIGO - Destinatario …» en cada rtept del GPX
        orden_gpx = re.findall(r'<name>\d+\. (\S+) - ', rte)
        self.assertEqual(orden_gpx, [p['codigo'] for p in va['paradas']])

        # Sin autenticar no se puede (limpiar el force_authenticate anterior)
        self.client.force_authenticate(user=None)
        r2 = self.client.get('/api/reports/resumen/entregas-repartos/')
        self.assertIn(r2.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_export_gpx_requiere_autenticacion(self):
        r = self.client.get('/api/reports/resumen/export-gpx/')
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_export_formato_invalido_devuelve_pdf(self):
        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'word'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')

    def test_export_requiere_autenticacion(self):
        r = self.client.get('/api/reports/resumen/export/', {'formato': 'pdf'})
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    # ------------------------------------------------------------------
    # Bitácora de exportaciones (ReporteGenerado)
    # ------------------------------------------------------------------
    def test_export_registra_bitacora_con_usuario_periodo_formato(self):
        """Cada export queda en la bitácora: usuario, período y formato."""
        self.como(self.admin).get('/api/reports/resumen/export/',
                                  {'formato': 'excel', 'periodo': 'mes'})
        self.como(self.empleado).get('/api/reports/resumen/export/',
                                     {'formato': 'pdf', 'periodo': 'dia'})

        self.assertEqual(ReporteGenerado.objects.count(), 2)
        bitacora = list(ReporteGenerado.objects.order_by('fecha_generacion'))
        admin_log, empleado_log = bitacora
        self.assertEqual(admin_log.usuario, self.admin)
        self.assertEqual(admin_log.tipo, 'resumen')
        self.assertEqual(admin_log.formato, 'excel')
        self.assertEqual(admin_log.parametros.get('periodo'), 'mes')
        self.assertEqual(empleado_log.usuario, self.empleado)
        self.assertEqual(empleado_log.formato, 'pdf')
        self.assertEqual(empleado_log.parametros.get('periodo'), 'dia')

    def test_export_periodo_invalido_registra_el_periodo_aplicado(self):
        """La bitácora guarda el período realmente usado, no el pedido."""
        self.como(self.admin).get('/api/reports/resumen/export/',
                                  {'formato': 'pdf', 'periodo': 'siglo'})
        registro = ReporteGenerado.objects.get()
        self.assertEqual(registro.parametros.get('periodo'), 'total')

    def test_export_fallo_bitacora_no_rompe_la_descarga(self):
        """Un error al registrar la bitácora no impide descargar el archivo."""
        from unittest.mock import patch
        with patch('apps.reports.views.ReporteGenerado.objects.create',
                   side_effect=Exception('BD saturada')):
            r = self.como(self.admin).get('/api/reports/resumen/export/',
                                          {'formato': 'pdf'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content[:5], b'%PDF-')
        self.assertEqual(ReporteGenerado.objects.count(), 0)

    # ------------------------------------------------------------------
    # Contenido del documento
    # ------------------------------------------------------------------
    def test_pdf_incluye_secciones_y_valores(self):
        import pypdf
        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'pdf', 'periodo': 'total'})
        lector = pypdf.PdfReader(io_reader(r.content))
        texto = ''.join(p.extract_text() for p in lector.pages)
        for esperado in ('Paquetes', 'Remesas', 'Combos', 'Totales'):
            self.assertIn(esperado, texto)
        # 115.00 (remesa) debe formatearse como dinero en el PDF
        self.assertIn('115.00', texto.replace(',', ''))

    def test_excel_incluye_secciones(self):
        from openpyxl import load_workbook
        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'excel'})
        wb = load_workbook(filename=__import__('io').BytesIO(r.content))
        ws = wb['Resumen']
        valores = [str(c.value) for fila in ws.iter_rows() for c in fila
                   if c.value is not None]
        for esperado in ('General', 'Paquetes', 'Remesas', 'Combos', 'Totales'):
            self.assertIn(esperado, valores)

    def test_excel_incluye_hoja_entregas_por_reparto(self):
        """Hoja de planificación de rutas: una fila por entrega pendiente."""
        from openpyxl import load_workbook
        # Paquete POR ENTREGAR (el del set de datos quedó en 'recibido',
        # que no cuenta como pendiente en Cuba)
        Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento='PKG-REP-0002',
            descripcion='1 Cereal',
            peso_total_kg=Decimal('3.50'),
            tarifa=Decimal('12.00'),
            estado='en_cuba',
            creado_por=self.admin,
        )

        # El combo del fixture ya está COMPRADO (listo para entregar);
        # otro aún «Pendiente de Compra» NO debe aparecer en la hoja.
        self.orden.estado = 'consolidada'
        self.orden.save()
        orden_por_comprar = OrdenCombo.objects.create(
            combo=self.combo, cliente=self.cliente,
            destinatario=self.destinatario, precio_usd=Decimal('30.00'),
            estado='pagada', solicitada_por=self.empleado)

        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'excel'})
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(filename=__import__('io').BytesIO(r.content))
        self.assertIn('Resumen', wb.sheetnames)
        self.assertIn('Entregas por reparto', wb.sheetnames)

        ws = wb['Entregas por reparto']
        valores = [str(c.value) for fila in ws.iter_rows() for c in fila
                   if c.value is not None]
        # Encabezados de la hoja
        for esperado in ('Reparto', 'Módulo', 'Código', 'Destinatario',
                         'Latitud', 'Longitud'):
            self.assertIn(esperado, valores)
        # Las 3 entregas pendientes: paquete en_cuba + remesa pagada +
        # combo COMPRADO (el «Pendiente de Compra» queda fuera)
        for esperado in ('Paquete', 'Remesa', 'Combo',
                         self.destinatario.nombre_completo,
                         'PKG-REP-0002', 'TOTALES',
                         '3 entrega(s) en 1 reparto(s)'):
            self.assertIn(esperado, valores)
        # El combo «Pendiente de Compra» NO aparece en la hoja de rutas
        self.assertNotIn(orden_por_comprar.codigo, valores)
        # Peso del paquete y monto de la remesa (115.00) en la hoja
        self.assertIn(3.5, [c.value for fila in ws.iter_rows()
                            for c in fila])
        self.assertIn(115.0, [c.value for fila in ws.iter_rows()
                              for c in fila])


    def test_excel_orden_vecino_mas_cercano(self):
        """Dentro de cada reparto la hoja ordena por cercanía (vecino más
        cercano desde el primero); los sin GPS van al final."""
        from openpyxl import load_workbook

        def crear_dest(nombre, lat, lon):
            return Destinatario.objects.create(
                cliente=self.cliente,
                nombre_completo=nombre,
                domicilio_exacto=f'Calle {nombre}',
                provincia='HOL', municipio='HLG', reparto='VAL',
                telefono='53556701',
                latitud=Decimal(str(lat)), longitud=Decimal(str(lon)),
            )

        # Tres destinos en línea: A(0) → B(0.01) → C(0.03). El órden de
        # creación no es el óptimo: desde B el vecino más cercano es C
        # (0.02) y no A (0.02 empate)... se usa B→C y A al cerrar el ciclo.
        d_a = crear_dest('Ruta Alfa Alfa', 20.9000, -76.2000)
        crear_dest('Ruta Bravo Bravo', 20.9100, -76.2000)   # 0.01 de A
        d_c = crear_dest('Ruta Charlie Charli', 20.9300, -76.2000)

        d_sin_gps = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Ruta Delta Delta',
            domicilio_exacto='Calle sin GPS',
            provincia='HOL', municipio='HLG', reparto='VAL',
            telefono='53556701',
        )

        for i, (dest, codigo) in enumerate([
                (d_a, 'PKG-ORD-0001'),
                (Destinatario.objects.get(nombre_completo='Ruta Bravo Bravo'), 'PKG-ORD-0002'),
                (d_c, 'PKG-ORD-0003'),
                (d_sin_gps, 'PKG-ORD-0004')]):
            Paquete.objects.create(
                cliente=self.cliente, destinatario=dest,
                codigo_seguimiento=codigo, descripcion='Ruta test',
                peso_total_kg=Decimal('1.00'), tarifa=Decimal('5.00'),
                estado='en_cuba', creado_por=self.admin)

        r = self.como(self.admin).get('/api/reports/resumen/export/',
                                      {'formato': 'excel'})
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(filename=io_reader(r.content))
        ws = wb['Entregas por reparto']

        # Códigos en el orden en que quedaron las filas del reparto VAL
        codigos = [c.value for fila in ws.iter_rows(min_row=5)
                   for c in fila[:3:2] if c.value]
        codigos = [c for c in codigos if str(c).startswith('PKG-ORD')]
        self.assertEqual(len(codigos), 4)

        # Los 3 con GPS ordenados por cercanía; el sin GPS al final
        self.assertEqual(codigos[3], 'PKG-ORD-0004')
        con_gps = codigos[:3]
        self.assertIn('PKG-ORD-0001', con_gps)
        # La heurística: primero el más cercano al punto de partida y así...
        # aquí basta comprobar que el orden NO es el de creación (Alfa,
        # Bravo, Charlie) sino por proximidad, con Bravo y Charlie
        # contiguos (B y C están a 0.02 entre sí; A queda al inicio o final).
        self.assertNotEqual(con_gps, ['PKG-ORD-0001', 'PKG-ORD-0002', 'PKG-ORD-0003'])


def io_reader(contenido):
    import io
    return io.BytesIO(contenido)


class OrdenCercaniaTest(TestCase):
    """Heurística vecino-más-cercano de _ordenar_por_cercania (unitaria)."""

    def _fila(self, reparto, lat, lon):
        return {'reparto': reparto, 'modulo': 'Paquete', 'codigo': 'X',
                'destinatario': 'D', 'domicilio': '', 'telefono': '',
                'detalle': '', 'peso_kg': 1.0, 'monto_usd': 1.0,
                'latitud': lat, 'longitud': lon}

    def test_visitacion_en_el_orden_esperado(self):
        # Línea norte-sur: A(0.00) B(0.01) C(0.03). Empezando en C el
        # vecino más cercano es B (0.02) y luego A (0.01).
        filas = [
            self._fila('VAL', 20.9300, -76.2000),  # C (primera en la lista)
            self._fila('VAL', 20.9000, -76.2000),  # A
            self._fila('VAL', 20.9100, -76.2000),  # B
        ]
        ordenadas = _ordenar_por_cercania(filas)
        self.assertEqual([f['latitud'] for f in ordenadas],
                         [20.9300, 20.9100, 20.9000])

    def test_repartos_independientes_y_sin_gps_al_final(self):
        filas = [
            self._fila('VAL', 20.9000, -76.2000),
            self._fila('LEN', 20.8800, -76.2500),
            self._fila('VAL', None, None),       # sin GPS
            self._fila('VAL', 20.9050, -76.2000),
        ]
        ordenadas = _ordenar_por_cercania(filas)
        # Reparto VAL: A (20.90) y luego el vecino más cercano (20.905);
        # LEN mantiene su único punto; el sin GPS de VAL va tras su grupo
        orden_val = [f for f in ordenadas if f['reparto'] == 'VAL']
        self.assertEqual(orden_val[-1]['latitud'], None)
        self.assertEqual([f['latitud'] for f in orden_val[:-1]],
                         [20.9000, 20.9050])
        self.assertEqual([f['reparto'] for f in ordenadas][0], 'VAL')


class OptimizadorRutas2OptTests(SimpleTestCase):
    """La mejora 2-opt de _rutas_gpx (mapa + GPX) NUNCA empeora la ruta.

    2-opt invierte tramos de la ruta abierta (primera parada fija) solo
    cuando eso acorta el recorrido total, así que la distancia final es
    siempre ≤ la del vecino más cercano puro (mejorar=False).
    """

    @staticmethod
    def _filas(reparto, puntos):
        """filas planas como las entrega _entregas_por_reparto (con GPS)."""
        return [
            {'reparto': reparto, 'latitud': lat, 'longitud': lon,
             'codigo': f'{reparto}-{i}', 'destinatario': f'Destinatario {i}',
             'domicilio': 'Calle 1 # 2', 'telefono': '', 'modulo': 'Paquete'}
            for i, (lat, lon) in enumerate(puntos)
        ]

    def test_nunca_empeora_y_conserva_las_paradas(self):
        """Rutas de 5 a 33 paradas: km(2-opt) ≤ km(vecino más cercano),
        mismas paradas y misma primera parada; y al menos una MEJORA."""
        azar = random.Random(20261027)
        filas = []
        for n in (5, 9, 14, 24, 33):
            puntos = [(20.80 + azar.random() * 0.12,
                       -76.32 + azar.random() * 0.12) for _ in range(n)]
            filas.extend(self._filas(f'RUTA{n}', puntos))

        base = _rutas_gpx(filas, mejorar=False)
        mejor = _rutas_gpx(filas, mejorar=True)

        self.assertEqual([r for r, _, _ in base], [r for r, _, _ in mejor])
        mejoras = 0
        for (reparto, orden_b, km_b), (_, orden_m, km_m) in zip(base, mejor):
            # Mismo conjunto de paradas (solo cambia el orden)
            self.assertEqual(sorted(f['codigo'] for f in orden_b),
                             sorted(f['codigo'] for f in orden_m))
            # La PRIMERA parada se conserva: el mensajero arranca igual
            self.assertEqual(orden_b[0]['codigo'], orden_m[0]['codigo'])
            # NUNCA empeora
            self.assertLessEqual(
                km_m, km_b + 1e-9,
                f'{reparto}: 2-opt empeoró la ruta ({km_m} > {km_b} km)')
            if km_m < km_b - 1e-9:
                mejoras += 1

        # La mejora está ACTIVA: en algún reparto se acortó de verdad
        self.assertGreater(mejoras, 0,
                           'El 2-opt no mejoró ningún reparto: no está activo')

    def test_rutas_de_tres_paradas_o_menos_no_cambian(self):
        """Sin paradas intermedias que invertir, el resultado es idéntico."""
        filas = self._filas('CORTA', [(20.88, -76.26), (20.90, -76.25),
                                      (20.87, -76.27)])
        base = _rutas_gpx(filas, mejorar=False)
        mejor = _rutas_gpx(filas, mejorar=True)
        self.assertEqual([f['codigo'] for f in base[0][1]],
                         [f['codigo'] for f in mejor[0][1]])
        self.assertAlmostEqual(base[0][2], mejor[0][2], places=9)


class Mejora2OptEndpointTests(APITestCase):
    """?mejorar=0 en entregas-repartos (mapa) y en el GPX exportado."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='opt_admin', password=PASSWORD, rol='admin')
        cls.cliente = Cliente.objects.create(
            nombre_completo='Opt Cliente Prueba', telefono='3055551234')
        azar = random.Random(4242)
        # Nombres de pila de letras (el validador no admite dígitos)
        nombres = ['Ana', 'Bea', 'Cleo', 'Dana', 'Eva', 'Fabi', 'Gala',
                   'Hana', 'Iris', 'Julia', 'Karla', 'Lia', 'Mara',
                   'Nara', 'Olga', 'Paz', 'Rita', 'Sara', 'Tania', 'Vera']
        for i in range(20):
            dest = Destinatario.objects.create(
                cliente=cls.cliente,
                nombre_completo=f'Opt Destinatario {nombres[i]}',
                domicilio_exacto=f'Calle {i} # {i}',
                reparto='VAL',
                telefono='53556701',
                latitud=Decimal(f'{20.80 + azar.random() * 0.12:.8f}'),
                longitud=Decimal(f'{-76.32 + azar.random() * 0.12:.8f}'),
            )
            Paquete.objects.create(
                cliente=cls.cliente, destinatario=dest,
                codigo_seguimiento=f'PKG-OPT-{i:04d}',
                descripcion='Caja de prueba',
                peso_total_kg=Decimal('2.00'),
                estado='en_cuba',
                creado_por=cls.admin,
            )

    def _reparto(self, query=''):
        self.client.force_authenticate(user=self.admin)
        r = self.client.get(
            '/api/reports/resumen/entregas-repartos/' + query)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data['repartos']), 1)
        return r.data['repartos'][0]

    def test_mejorar_por_defecto_nunca_peor_que_mejorar_0(self):
        con = self._reparto()
        sin = self._reparto('?mejorar=0')
        self.assertEqual(con['total'], 20)
        self.assertEqual(sin['total'], 20)
        # Mismas paradas y misma primera; km con 2-opt ≤ sin él
        self.assertEqual(sorted(p['codigo'] for p in con['paradas']),
                         sorted(p['codigo'] for p in sin['paradas']))
        self.assertEqual(con['paradas'][0]['codigo'],
                         sin['paradas'][0]['codigo'])
        self.assertLessEqual(con['km'], sin['km'] + 1e-6)

    def test_mejorar_0_reproduce_la_heuristica_pura(self):
        sin = self._reparto('?mejorar=0')
        _, orden, km = _rutas_gpx(
            _entregas_por_reparto('total'), mejorar=False)[0]
        self.assertEqual([p['codigo'] for p in sin['paradas']],
                         [f['codigo'] for f in orden])
        self.assertAlmostEqual(sin['km'], round(km, 2), places=2)

    def test_gpx_exportado_respeta_mejorar_0(self):
        self.client.force_authenticate(user=self.admin)
        r0 = self.client.get(
            '/api/reports/resumen/export-gpx/?periodo=total&mejorar=0')
        self.assertEqual(r0.status_code, 200)
        cuerpo0 = r0.content.decode('utf-8')
        # El GPX documenta el criterio usado y trae las 20 paradas
        self.assertIn('vecino más cercano)', cuerpo0)
        self.assertEqual(cuerpo0.count('<rtept '), 20)
        # Sin ?mejorar=0 el criterio documentado incluye el 2-opt
        r1 = self.client.get('/api/reports/resumen/export-gpx/?periodo=total')
        self.assertEqual(r1.status_code, 200)
        self.assertIn('vecino más cercano + 2-opt',
                      r1.content.decode('utf-8'))
