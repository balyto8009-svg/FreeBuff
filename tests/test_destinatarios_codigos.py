"""
Pruebas de ?con_codigos=1 y ?con_historial=1 en el listado de destinatarios
con pendientes (el mapa usa estos parámetros para mostrar códigos clicables
y el historial de últimas entregas en la ficha).
"""
import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.combos.models import Combo, OrdenCombo
from apps.core.models import Cliente, Destinatario, Paquete
from apps.remesas.models import Remesa

User = get_user_model()
PASSWORD = 'testpass123'


class DestinatariosConCodigosTests(APITestCase):
    """?con_pendientes=1&con_codigos=1 adjunta los códigos de los pendientes."""

    @classmethod
    def setUpTestData(cls):
        cls.empleado = User.objects.create_user(
            username='cod_empleado', password=PASSWORD, rol='empleado')
        cls.cliente = Cliente.objects.create(
            nombre_completo='Cliente Codigos',
            domicilio='Calle 1 #234',
            telefono='3055551234',
        )
        cls.destinatario = Destinatario.objects.create(
            cliente=cls.cliente,
            nombre_completo='Destinatario Codigos',
            domicilio_exacto='Calle 2 #345',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556701',
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )
        cls.paquete = Paquete.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            codigo_seguimiento='PKG-COD-0001',
            descripcion='1 Cereal',
            peso_total_kg=Decimal('2.00'),
            tarifa=Decimal('10.00'),
            estado='en_cuba',
            creado_por=cls.empleado,
        )
        cls.remesa = Remesa.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            monto_usd=Decimal('300.00'),
            porcentaje_envio=Decimal('0.00'),
            costo_envio_usd=Decimal('0.00'),
            total_cobrado_usd=Decimal('300.00'),
            estado='pagada',
            solicitada_por=cls.empleado,
        )

        # --- Historial de entregas (para ?con_historial=1) -----------
        # Cuatro paquetes entregados con fechas conocidas: el historial
        # debe traer solo los 3 más recientes, del más nuevo al más viejo.
        fechas_pq = {
            'PKG-COD-H1': datetime.datetime(2026, 5, 10, 12, 0),
            'PKG-COD-H2': datetime.datetime(2026, 8, 3, 9, 30),
            'PKG-COD-H3': datetime.datetime(2026, 3, 2, 8, 0),
            'PKG-COD-H4': datetime.datetime(2026, 1, 15, 16, 45),
        }
        cls.pq_historial = {}
        for i, (codigo, fe) in enumerate(sorted(fechas_pq.items())):
            cls.pq_historial[codigo] = Paquete.objects.create(
                cliente=cls.cliente,
                destinatario=cls.destinatario,
                codigo_seguimiento=codigo,
                descripcion='1 Frijol',
                peso_total_kg=Decimal('1.00'),
                tarifa=Decimal('5.00'),
                estado='entregado',
                creado_por=cls.empleado,
                fecha_entrega_real=timezone.make_aware(fe),
            )
            cls.pq_historial[codigo]._fe = fe
        cls.remesa_entregada = Remesa.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            monto_usd=Decimal('50.00'),
            porcentaje_envio=Decimal('0.00'),
            costo_envio_usd=Decimal('0.00'),
            total_cobrado_usd=Decimal('50.00'),
            estado='entregada',
            solicitada_por=cls.empleado,
            fecha_entrega=timezone.make_aware(datetime.datetime(2026, 7, 1, 10, 0)),
        )
        cls.combo_prueba = Combo.objects.create(
            nombre='Combo Historial',
            precio_usd=Decimal('20.00'),
        )
        cls.orden_entregada = OrdenCombo.objects.create(
            combo=cls.combo_prueba,
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            precio_usd=Decimal('20.00'),
            estado='entregada',
            solicitada_por=cls.empleado,
            fecha_entrega=timezone.make_aware(datetime.datetime(2026, 6, 15, 11, 0)),
        )

    def test_con_codigos_adjunta_paquetes_y_remesas(self):
        # Vista Django pura (requiere_rol): autenticación por sesión
        self.client.force_login(self.empleado)
        r = self.client.get('/api/destinatarios/', {
            'con_pendientes': '1', 'con_coordenadas': '1', 'con_codigos': '1'})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        datos = [d for d in r.json() if d['id'] == self.destinatario.id]
        self.assertEqual(len(datos), 1)
        d = datos[0]
        self.assertEqual(
            d['paquetes'],
            [{'id': self.paquete.id, 'codigo_seguimiento': 'PKG-COD-0001',
              'cliente': 'Cliente Codigos', 'estado_display': 'Llegó a Cuba'}])
        self.assertEqual(
            d['remesas'],
            [{'id': self.remesa.id, 'codigo': self.remesa.codigo,
              'cliente': 'Cliente Codigos', 'estado_display': 'Por Entregar'}])

    def test_sin_con_codigos_no_adjunta_codigos(self):
        self.client.force_login(self.empleado)
        r = self.client.get('/api/destinatarios/', {
            'con_pendientes': '1', 'con_coordenadas': '1'})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = [x for x in r.json() if x['id'] == self.destinatario.id][0]
        self.assertNotIn('paquetes', d)
        self.assertNotIn('remesas', d)
        # Los conteos siguen presentes (compatibilidad)
        self.assertEqual(d['paquetes_pendientes'], 1)
        self.assertEqual(d['remesas_pendientes'], 1)

    def test_con_historial_adjunta_ultimas_entregas(self):
        """?con_historial=1: la ficha del mapa recibe las últimas entregas
        por módulo (código + fecha dd/mm/aaaa), sin incluir pendientes."""
        self.client.force_login(self.empleado)
        r = self.client.get('/api/destinatarios/', {
            'con_pendientes': '1', 'con_coordenadas': '1',
            'con_codigos': '1', 'con_historial': '1'})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = [x for x in r.json() if x['id'] == self.destinatario.id][0]
        hist = d['historial_entregas']

        # Paquetes entregados: solo los 3 MÁS RECIENTES, del más nuevo al
        # más viejo (PKG-COD-H4 queda fuera por el tope de 3).
        self.assertEqual([p['codigo'] for p in hist['paquete']],
                         ['PKG-COD-H2', 'PKG-COD-H1', 'PKG-COD-H3'])
        self.assertEqual(hist['paquete'][0]['id'], self.pq_historial['PKG-COD-H2'].id)
        self.assertEqual(hist['paquete'][0]['fecha'], '03/08/2026')
        self.assertEqual(hist['paquete'][1]['fecha'], '10/05/2026')
        self.assertEqual(hist['paquete'][2]['fecha'], '02/03/2026')
        # El paquete PENDIENTE del fixture no va al historial
        self.assertNotIn('PKG-COD-0001', [p['codigo'] for p in hist['paquete']])

        # Remesa entregada con fecha; la remesa pagada (pendiente) no aparece
        self.assertEqual([x['codigo'] for x in hist['remesa']],
                         [self.remesa_entregada.codigo])
        self.assertNotIn(self.remesa.codigo,
                         [x['codigo'] for x in hist['remesa']])
        self.assertEqual(hist['remesa'][0]['fecha'], '01/07/2026')

        # Combo entregado con fecha
        self.assertEqual([x['codigo'] for x in hist['combo']],
                         [self.orden_entregada.codigo])
        self.assertEqual(hist['combo'][0]['fecha'], '15/06/2026')

    def test_con_historial_en_listado_simple(self):
        """El historial también llega sin con_pendientes (popups del modo
        «Mostrar todos los destinatarios»)."""
        self.client.force_login(self.empleado)
        r = self.client.get('/api/destinatarios/', {
            'con_coordenadas': '1', 'con_historial': '1'})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = [x for x in r.json() if x['id'] == self.destinatario.id][0]
        self.assertIn('PKG-COD-H2',
                      [p['codigo'] for p in d['historial_entregas']['paquete']])
        self.assertEqual(d['historial_entregas']['remesa'][0]['fecha'],
                         '01/07/2026')

    def test_sin_con_historial_no_adjunta_historial(self):
        """Compatibilidad: sin el parámetro la respuesta no cambia."""
        self.client.force_login(self.empleado)
        r = self.client.get('/api/destinatarios/', {
            'con_pendientes': '1', 'con_coordenadas': '1', 'con_codigos': '1'})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = [x for x in r.json() if x['id'] == self.destinatario.id][0]
        self.assertNotIn('historial_entregas', d)
