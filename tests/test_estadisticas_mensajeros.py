"""
Pruebas del endpoint /api/estadisticas/mensajeros/ (holguin_views).

Cubre:
  - ?mes=YYYY-MM: resumen_mensual del mes pedido, lista meses_con_registros
    y mes futuro rechazado (se fija al mes actual).
  - ?fecha=YYYY-MM-DD: entregas_del_dia con los tres módulos (paquete,
    remesa y combo), su código, destinatario, mensajero y hora.
  - comparativa_mes: acumulado del mes en curso vs mismo periodo
    (día 1 → hoy) del mes anterior, independiente del filtro de rango.
"""
from datetime import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.combos.models import Combo, OrdenCombo
from apps.core.models import Cliente, Destinatario, Paquete
from apps.remesas.models import Remesa
from apps.tracking.models import EventoTracking

User = get_user_model()
PASSWORD = 'testpass123'


class EstadisticasMensajerosMesYDiaTests(APITestCase):
    """?mes= y ?fecha= del endpoint de estadísticas de mensajeros."""

    @classmethod
    def setUpTestData(cls):
        cls.holguin = User.objects.create_user(
            username='est_holguin', password=PASSWORD, rol='holguin')
        cls.mensajero = User.objects.create_user(
            username='est_mensajero', password=PASSWORD, rol='mensajero')

        cls.cliente = Cliente.objects.create(
            nombre_completo='Cliente Estadisticas',
            domicilio='Calle 1 #234',
            telefono='3055551234',
        )
        cls.destinatario = Destinatario.objects.create(
            cliente=cls.cliente,
            nombre_completo='Destinatario Estadisticas',
            domicilio_exacto='Calle 2 #345',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556701',
        )

        hoy = timezone.localdate()
        # Día 1 del mes ANTERIOR (siempre distinto del mes en curso)
        cls.dia_mes_pasado = hoy.replace(day=1) - timezone.timedelta(days=1)
        cls.mes_pasado = cls.dia_mes_pasado.isoformat()[:7]

        # --- Paquete entregado HOY por el mensajero --------------------
        cls.paquete = Paquete.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            codigo_seguimiento='PKG-EST-0001',
            descripcion='1 Cereal',
            peso_total_kg=Decimal('2.00'),
            tarifa=Decimal('10.00'),
            estado='entregado',
            creado_por=cls.holguin,
        )
        evento = EventoTracking.objects.create(
            paquete=cls.paquete,
            tipo='entregado',
            descripcion='Entregado en reparto',
            usuario=cls.mensajero,
        )
        # auto_now_add impide fijar la fecha al crear; se actualiza aparte
        EventoTracking.objects.filter(pk=evento.pk).update(
            fecha_hora=timezone.now())

        # --- Combo entregado HOY por el mensajero ----------------------
        cls.combo = Combo.objects.create(
            nombre='Combo Estadisticas',
            descripcion='Combo para tests de estadísticas',
            precio_usd=Decimal('30.00'),
        )
        cls.orden = OrdenCombo.objects.create(
            combo=cls.combo,
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            precio_usd=Decimal('30.00'),
            estado='entregada',
            solicitada_por=cls.mensajero,
            entregada_por=cls.mensajero,
            fecha_entrega=timezone.now(),
        )

        # --- Remesa entregada el MES PASADO por el mensajero -----------
        cls.remesa = Remesa.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            monto_usd=Decimal('300.00'),
            porcentaje_envio=Decimal('0.00'),
            costo_envio_usd=Decimal('0.00'),
            total_cobrado_usd=Decimal('300.00'),
            moneda_entrega='mn',
            tasa_toque=Decimal('720.00'),
            monto_entregado_mn=Decimal('216000.00'),
            estado='entregada',
            solicitada_por=cls.mensajero,
            entregada_por=cls.mensajero,
            fecha_entrega=timezone.make_aware(
                datetime.combine(cls.dia_mes_pasado, datetime.min.time())),
        )

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def como(self, user):
        self.client.force_authenticate(user=user)
        return self.client

    # ------------------------------------------------------------------
    # Resumen mensual: ?mes=
    # ------------------------------------------------------------------
    def test_por_defecto_muestra_el_mes_actual(self):
        r = self.como(self.holguin).get('/api/estadisticas/mensajeros/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = r.data

        mes_actual = timezone.localdate().isoformat()[:7]
        self.assertEqual(d['mes_actual'], mes_actual)
        self.assertEqual(d['mes_consultado'], mes_actual)

        # Meses con registros: el actual y el anterior (ordenados del
        # más reciente al más viejo)
        self.assertEqual(d['meses_con_registros'][0], mes_actual)
        self.assertIn(self.mes_pasado, d['meses_con_registros'])

        # En el mes actual hay 2 entregas (paquete + combo), ambas del
        # mensajero; la remesa es del mes pasado y no debe aparecer.
        self.assertEqual(len(d['resumen_mensual']), 1)
        fila = d['resumen_mensual'][0]
        self.assertEqual(fila['username'], self.mensajero.username)
        self.assertEqual(fila['total_mes'], 2)

    def test_mes_anterior_con_registros(self):
        r = self.como(self.holguin).get(
            f'/api/estadisticas/mensajeros/?mes={self.mes_pasado}')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = r.data

        self.assertEqual(d['mes_consultado'], self.mes_pasado)
        self.assertEqual(len(d['resumen_mensual']), 1)
        fila = d['resumen_mensual'][0]
        self.assertEqual(fila['total_mes'], 1)   # solo la remesa
        for punto in fila['por_dia']:
            self.assertTrue(punto['fecha'].startswith(self.mes_pasado))

    def test_mes_futuro_se_fija_al_actual(self):
        mes_futuro = (timezone.localdate().replace(day=1)
                      + timezone.timedelta(days=32)).replace(day=1)
        r = self.como(self.holguin).get(
            f'/api/estadisticas/mensajeros/?mes={mes_futuro.isoformat()[:7]}')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(
            r.data['mes_consultado'],
            timezone.localdate().isoformat()[:7])

    # ------------------------------------------------------------------
    # Entregas de un día: ?fecha=
    # ------------------------------------------------------------------
    def test_entregas_del_dia_hoy_paquete_y_combo(self):
        hoy = timezone.localdate().isoformat()
        r = self.como(self.holguin).get(
            f'/api/estadisticas/mensajeros/?fecha={hoy}')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        entregas = r.data['entregas_del_dia']
        self.assertEqual(len(entregas), 2)
        modulos = {e['modulo'] for e in entregas}
        self.assertEqual(modulos, {'paquete', 'combo'})
        codigos = {e['codigo'] for e in entregas}
        self.assertEqual(codigos, {self.paquete.codigo_seguimiento,
                                   self.orden.codigo})
        for e in entregas:
            self.assertEqual(e['destinatario'],
                             self.destinatario.nombre_completo)
            self.assertIn(self.mensajero.username, e['mensajero'])

    def test_entregas_del_dia_remesa_del_mes_pasado(self):
        r = self.como(self.holguin).get(
            f'/api/estadisticas/mensajeros/'
            f'?fecha={self.dia_mes_pasado.isoformat()}')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        entregas = r.data['entregas_del_dia']
        self.assertEqual(len(entregas), 1)
        entrega = entregas[0]
        self.assertEqual(entrega['modulo'], 'remesa')
        self.assertEqual(entrega['codigo'], self.remesa.codigo)
        self.assertEqual(entrega['destinatario'],
                         self.destinatario.nombre_completo)

    def test_entregas_del_dia_sin_fecha_devuelve_lista_vacia(self):
        r = self.como(self.holguin).get('/api/estadisticas/mensajeros/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['entregas_del_dia'], [])

    # ------------------------------------------------------------------
    # Comparativa: mes en curso vs mismo periodo del mes anterior
    # ------------------------------------------------------------------
    def _remesa_al_dia_1_del_mes_anterior(self):
        """Fija la remesa al día 1 del mes natural anterior, que siempre
        cae dentro del periodo comparable (día 1 → min(hoy, fin de mes))."""
        dia_1_previo = (timezone.localdate().replace(day=1)
                        - timezone.timedelta(days=1)).replace(day=1)
        Remesa.objects.filter(pk=self.remesa.pk).update(
            fecha_entrega=timezone.make_aware(
                datetime.combine(dia_1_previo, datetime.min.time())))
        return dia_1_previo

    def test_comparativa_mes_mismo_periodo(self):
        dia_1_previo = self._remesa_al_dia_1_del_mes_anterior()
        hoy = timezone.localdate()
        inicio_curso = hoy.replace(day=1)

        r = self.como(self.holguin).get('/api/estadisticas/mensajeros/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        c = r.data['comparativa_mes']

        # Meses identificados correctamente
        self.assertEqual(c['mes_curso'], inicio_curso.isoformat()[:7])
        self.assertEqual(c['mes_anterior'], dia_1_previo.isoformat()[:7])
        self.assertTrue(
            c['fin_periodo_anterior'].startswith(c['mes_anterior']))
        # El periodo anterior nunca va más allá de hoy
        fin = timezone.datetime.fromisoformat(
            c['fin_periodo_anterior']).date()
        self.assertLessEqual(fin.day, hoy.day)

        # Mes en curso: paquete + combo entregados HOY (2)
        self.assertEqual(c['total_mes_curso'], 2)
        # Mismo periodo del mes anterior: solo la remesa del día 1 (1)
        self.assertEqual(c['total_mes_anterior'], 1)
        self.assertEqual(c['diferencia'], 1)
        self.assertEqual(c['porcentaje'], 100.0)

    def test_comparativa_mes_sin_entregas_previas_porcentaje_nulo(self):
        # Fuera de cualquier periodo comparable
        Remesa.objects.filter(pk=self.remesa.pk).update(
            fecha_entrega=timezone.make_aware(
                datetime(2000, 1, 1, 12, 0)))

        r = self.como(self.holguin).get('/api/estadisticas/mensajeros/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        c = r.data['comparativa_mes']

        self.assertEqual(c['total_mes_anterior'], 0)
        self.assertEqual(c['total_mes_curso'], 2)
        self.assertEqual(c['diferencia'], 2)
        self.assertIsNone(c['porcentaje'])

    def test_comparativa_mes_ignora_el_filtro_de_rango(self):
        # El rango solo afecta al resto del dashboard; la comparativa
        # trabaja con meses de calendario completos.
        dia_1_previo = self._remesa_al_dia_1_del_mes_anterior()
        hoy = timezone.localdate()

        r = self.como(self.holguin).get(
            f'/api/estadisticas/mensajeros/?desde={hoy.isoformat()}')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        # Con el rango de hoy, la remesa anterior queda fuera del total…
        self.assertEqual(r.data['total_entregas'], 2)
        # …pero la comparativa sigue viendo el mes anterior completo
        c = r.data['comparativa_mes']
        self.assertEqual(c['mes_anterior'], dia_1_previo.isoformat()[:7])
        self.assertEqual(c['total_mes_anterior'], 1)
        self.assertEqual(c['total_mes_curso'], 2)

    # ------------------------------------------------------------------
    # Serie de 15 días: desglose por mensajero (tooltip de la card)
    # ------------------------------------------------------------------
    def test_serie_diaria_con_desglose_por_mensajero(self):
        r = self.como(self.holguin).get('/api/estadisticas/mensajeros/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        serie = r.data['por_dia']

        self.assertEqual(len(serie), 15)
        # El último punto es HOY: paquete + combo, ambos del mensajero
        hoy = timezone.localdate().isoformat()
        punto = next(p for p in serie if p['fecha'] == hoy)
        self.assertEqual(punto['total'], 2)
        self.assertEqual(len(punto['por_mensajero']), 1)
        fila = punto['por_mensajero'][0]
        self.assertEqual(fila['username'], self.mensajero.username)
        self.assertEqual(fila['nombre'],
                         self.mensajero.get_full_name()
                         or self.mensajero.username)
        self.assertEqual(fila['total'], 2)

        # Cada día: el total es la suma del desglose, las filas van de
        # mayor a menor y todas traen id, nombre y username
        for p in serie:
            self.assertEqual(
                p['total'], sum(f['total'] for f in p['por_mensajero']))
            totales = [f['total'] for f in p['por_mensajero']]
            self.assertEqual(totales, sorted(totales, reverse=True))
            for f in p['por_mensajero']:
                self.assertIn('id', f)
                self.assertTrue(f['nombre'])
                self.assertTrue(f['username'])
