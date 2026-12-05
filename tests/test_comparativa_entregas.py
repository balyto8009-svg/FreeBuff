"""
tests/test_comparativa_entregas.py

Pruebas de `comparativa_entregas`, la comparativa de ENTREGAS del mes en
curso frente al mismo periodo (día 1 → hoy) del mes anterior que devuelve
el endpoint del Panel Principal /api/paquetes/stats/ y que la pestaña
General del Dashboard muestra en sus tres tarjetas de entregas.

Cubre:
  - Conteos por módulo (paquetes, remesas y combos) y total.
  - Criterio de fecha: paquetes por `fecha_entrega_real`; remesas y combos
    por `fecha_entrega`; los entregados sin fecha (o en otro estado) no se
    asignan a ningún periodo.
  - Porcentaje nulo cuando el mes anterior no tuvo entregas en el periodo.
  - Metadatos: mes en curso, mes anterior y fin del periodo anterior.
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

User = get_user_model()
PASSWORD = 'testpass123'


class ComparativaEntregasStatsTests(APITestCase):
    """`comparativa_entregas` en /api/paquetes/stats/."""

    @classmethod
    def setUpTestData(cls):
        cls.empleado = User.objects.create_user(
            username='cmp_empleado', password=PASSWORD, rol='empleado')

        cls.cliente = Cliente.objects.create(
            nombre_completo='Cliente Comparativa',
            domicilio='Calle 1 #234',
            telefono='3055551234',
        )
        cls.destinatario = Destinatario.objects.create(
            cliente=cls.cliente,
            nombre_completo='Destinatario Comparativa',
            domicilio_exacto='Calle 2 #345',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556701',
        )

        hoy = timezone.localdate()
        cls.hoy = hoy
        cls.inicio_mes = hoy.replace(day=1)
        # Día 1 del mes natural anterior: siempre cae dentro del periodo
        # comparable (día 1 → min(hoy, último día de ese mes)).
        cls.dia_1_previo = (cls.inicio_mes
                            - timezone.timedelta(days=1)).replace(day=1)

        def _instante(dia):
            return timezone.make_aware(
                datetime.combine(dia, datetime.min.time()))

        cls._instante = staticmethod(_instante)

        # --- PAQUETES ---------------------------------------------------
        # Entregado HOY (cuenta en el mes en curso)
        cls.paquete_hoy = Paquete.objects.create(
            cliente=cls.cliente, destinatario=cls.destinatario,
            codigo_seguimiento='PKG-CMP-0001', descripcion='Caja 1',
            peso_total_kg=Decimal('2.00'), tarifa=Decimal('10.00'),
            estado='entregado', creado_por=cls.empleado,
            fecha_entrega_real=timezone.now())
        # Entregado el día 1 del mes anterior (cuenta en el periodo previo)
        cls.paquete_previo = Paquete.objects.create(
            cliente=cls.cliente, destinatario=cls.destinatario,
            codigo_seguimiento='PKG-CMP-0002', descripcion='Caja 2',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('10.00'),
            estado='entregado', creado_por=cls.empleado,
            fecha_entrega_real=_instante(cls.dia_1_previo))
        # Entregado SIN fecha de entrega: no se asigna a ningún periodo
        cls.paquete_sin_fecha = Paquete.objects.create(
            cliente=cls.cliente, destinatario=cls.destinatario,
            codigo_seguimiento='PKG-CMP-0003', descripcion='Caja 3',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('10.00'),
            estado='entregado', creado_por=cls.empleado)
        # Con fecha pero todavía NO entregado: no cuenta
        cls.paquete_pendiente = Paquete.objects.create(
            cliente=cls.cliente, destinatario=cls.destinatario,
            codigo_seguimiento='PKG-CMP-0004', descripcion='Caja 4',
            peso_total_kg=Decimal('1.00'), tarifa=Decimal('10.00'),
            estado='en_cuba', creado_por=cls.empleado,
            fecha_entrega_real=timezone.now())

        # --- REMESAS ----------------------------------------------------
        cls.remesa_hoy = Remesa.objects.create(
            cliente=cls.cliente, destinatario=cls.destinatario,
            monto_usd=Decimal('100.00'), porcentaje_envio=Decimal('0.00'),
            costo_envio_usd=Decimal('0.00'),
            total_cobrado_usd=Decimal('100.00'), moneda_entrega='mn',
            tasa_toque=Decimal('720.00'), estado='entregada',
            fecha_entrega=timezone.now())
        cls.remesa_previa = Remesa.objects.create(
            cliente=cls.cliente, destinatario=cls.destinatario,
            monto_usd=Decimal('50.00'), porcentaje_envio=Decimal('0.00'),
            costo_envio_usd=Decimal('0.00'),
            total_cobrado_usd=Decimal('50.00'), moneda_entrega='usd',
            estado='entregada',
            fecha_entrega=_instante(cls.dia_1_previo))

        # --- COMBOS -----------------------------------------------------
        combo = Combo.objects.create(
            nombre='Combo Comparativa', precio_usd=Decimal('30.00'))
        cls.orden_hoy = OrdenCombo.objects.create(
            combo=combo, cliente=cls.cliente, destinatario=cls.destinatario,
            precio_usd=Decimal('30.00'), estado='entregada',
            fecha_entrega=timezone.now())
        cls.orden_previa = OrdenCombo.objects.create(
            combo=combo, cliente=cls.cliente, destinatario=cls.destinatario,
            precio_usd=Decimal('30.00'), estado='entregada',
            fecha_entrega=_instante(cls.dia_1_previo))

    def _stats(self):
        # stats_view es una vista Django clásica (no DRF): la autenticación
        # tiene que venir de la sesión, no de force_authenticate.
        self.client.force_login(self.empleado)
        r = self.client.get('/api/paquetes/stats/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        return r.json()

    # ------------------------------------------------------------------
    # Conteos por módulo y total
    # ------------------------------------------------------------------
    def test_conteos_por_modulo_y_total(self):
        c = self._stats()['comparativa_entregas']

        # Mes en curso: un entregado de cada módulo HOY; los paquetes sin
        # fecha y los no entregados no cuentan.
        self.assertEqual(c['paquetes']['mes_curso'], 1)
        self.assertEqual(c['remesas']['mes_curso'], 1)
        self.assertEqual(c['combos']['mes_curso'], 1)
        self.assertEqual(c['total']['mes_curso'], 3)

        # Mismo periodo del mes anterior: solo el día 1 de cada módulo
        self.assertEqual(c['paquetes']['mes_anterior'], 1)
        self.assertEqual(c['remesas']['mes_anterior'], 1)
        self.assertEqual(c['combos']['mes_anterior'], 1)
        self.assertEqual(c['total']['mes_anterior'], 3)

        for clave in ('paquetes', 'remesas', 'combos', 'total'):
            self.assertEqual(c[clave]['diferencia'], 0, clave)
            self.assertEqual(c[clave]['porcentaje'], 0.0, clave)

    # ------------------------------------------------------------------
    # Sparkline: serie diaria del mes en curso
    # ------------------------------------------------------------------
    def test_serie_diaria_del_mes_en_curso(self):
        hoy = timezone.localdate()
        c = self._stats()['comparativa_entregas']

        for clave in ('paquetes', 'remesas', 'combos'):
            serie = c[clave]['serie_diaria']
            # Un punto por día transcurrido del mes (índice 0 = día 1)
            self.assertEqual(len(serie), hoy.day, clave)
            # En el escenario solo hay entregas de este módulo HOY
            self.assertEqual(serie[-1], 1, clave)
            self.assertTrue(all(v == 0 for v in serie[:-1]), clave)
            # El total del mes coincide con la suma de la serie
            self.assertEqual(sum(serie), c[clave]['mes_curso'], clave)

        # El total diario es la suma de los tres módulos día a día
        self.assertEqual(
            c['total']['serie_diaria'],
            [p + r + k for p, r, k in zip(c['paquetes']['serie_diaria'],
                                          c['remesas']['serie_diaria'],
                                          c['combos']['serie_diaria'])])
        self.assertEqual(c['total']['serie_diaria'][-1], 3)
        self.assertEqual(sum(c['total']['serie_diaria']),
                         c['total']['mes_curso'])

    def test_serie_diaria_de_varios_dias_con_hoy_simulado(self):
        """Con el «hoy» del backend simulado a mitad de mes la serie tiene
        un punto por día transcurrido y refleja cada entrega en su día."""
        from unittest.mock import patch

        import django.utils.timezone as tz

        # Reparte las entregas de ESTE mes en días fijos (los del mes
        # anterior quedan fuera de la serie): remesa día 1, combo día 3 y
        # paquete día 10.
        def _dia(d):
            return timezone.make_aware(datetime.combine(
                self.inicio_mes + timezone.timedelta(days=d - 1),
                datetime.min.time()))

        Remesa.objects.filter(pk=self.remesa_hoy.pk).update(
            fecha_entrega=_dia(1))
        OrdenCombo.objects.filter(pk=self.orden_hoy.pk).update(
            fecha_entrega=_dia(3))
        Paquete.objects.filter(pk=self.paquete_hoy.pk).update(
            fecha_entrega_real=_dia(10))

        # «Hoy» del backend simulado el día 15 del mes en curso
        simulado = _dia(15)
        with patch.object(tz, 'now', return_value=simulado):
            c = self._stats()['comparativa_entregas']

        for clave, dia_entrega in (('paquetes', 10), ('remesas', 1),
                                   ('combos', 3)):
            serie = c[clave]['serie_diaria']
            self.assertEqual(len(serie), 15, clave)   # día 1 → 15
            self.assertEqual(serie[dia_entrega - 1], 1, clave)
            self.assertEqual(sum(serie), 1, clave)
            self.assertTrue(all(v == 0 for i, v in enumerate(serie)
                                if i != dia_entrega - 1), clave)
            self.assertEqual(c[clave]['mes_curso'], 1, clave)

        # Total diario = suma de los módulos día a día
        total = c['total']['serie_diaria']
        self.assertEqual(len(total), 15)
        self.assertEqual(total[0], 1)                # remesa, día 1
        self.assertEqual(total[2], 1)                # combo, día 3
        self.assertEqual(total[9], 1)                # paquete, día 10
        self.assertEqual(sum(total), 3)
        self.assertEqual(c['total']['mes_curso'], 3)

    # ------------------------------------------------------------------
    # Metadatos del periodo
    # ------------------------------------------------------------------
    def test_metadatos_del_periodo(self):
        c = self._stats()['comparativa_entregas']

        self.assertEqual(c['mes_curso'], self.inicio_mes.isoformat()[:7])
        self.assertEqual(c['mes_anterior'], self.dia_1_previo.isoformat()[:7])

        # El periodo anterior va del día 1 al día min(hoy, último día de
        # ese mes): empieza en el mes anterior y nunca pasa de hoy.
        fin = timezone.datetime.fromisoformat(
            c['fin_periodo_anterior']).date()
        self.assertEqual(fin.month, self.dia_1_previo.month)
        self.assertEqual(fin.year, self.dia_1_previo.year)
        self.assertGreaterEqual(fin, self.dia_1_previo)
        self.assertLessEqual(fin.day, self.hoy.day)

    # ------------------------------------------------------------------
    # Porcentaje nulo sin entregas previas
    # ------------------------------------------------------------------
    def test_sin_entregas_previas_porcentaje_nulo(self):
        # Fuera de cualquier periodo comparable
        Remesa.objects.filter(pk=self.remesa_previa.pk).update(
            fecha_entrega=timezone.make_aware(
                datetime(2000, 1, 1, 12, 0)))
        OrdenCombo.objects.filter(pk=self.orden_previa.pk).update(
            fecha_entrega=timezone.make_aware(
                datetime(2000, 1, 1, 12, 0)))
        Paquete.objects.filter(pk=self.paquete_previo.pk).update(
            fecha_entrega_real=timezone.make_aware(
                datetime(2000, 1, 1, 12, 0)))

        c = self._stats()['comparativa_entregas']

        for clave in ('paquetes', 'remesas', 'combos'):
            self.assertEqual(c[clave]['mes_anterior'], 0, clave)
            self.assertEqual(c[clave]['mes_curso'], 1, clave)
            self.assertEqual(c[clave]['diferencia'], 1, clave)
            self.assertIsNone(c[clave]['porcentaje'], clave)

        self.assertEqual(c['total']['mes_anterior'], 0)
        self.assertEqual(c['total']['mes_curso'], 3)
        self.assertEqual(c['total']['diferencia'], 3)
        self.assertIsNone(c['total']['porcentaje'])

    # ------------------------------------------------------------------
    # Diferencia y porcentaje con más entregas en el mes en curso
    # ------------------------------------------------------------------
    def test_diferencia_y_porcentaje(self):
        # El mes anterior solo conserva la remesa del día 1
        Paquete.objects.filter(pk=self.paquete_previo.pk).update(
            fecha_entrega_real=timezone.make_aware(
                datetime(2000, 1, 1, 12, 0)))
        OrdenCombo.objects.filter(pk=self.orden_previa.pk).update(
            fecha_entrega=timezone.make_aware(
                datetime(2000, 1, 1, 12, 0)))

        c = self._stats()['comparativa_entregas']

        self.assertEqual(c['remesas']['mes_curso'], 1)
        self.assertEqual(c['remesas']['mes_anterior'], 1)
        self.assertEqual(c['remesas']['diferencia'], 0)
        self.assertEqual(c['remesas']['porcentaje'], 0.0)

        # Total: 3 en curso frente a 1 del mes anterior
        self.assertEqual(c['total']['mes_curso'], 3)
        self.assertEqual(c['total']['mes_anterior'], 1)
        self.assertEqual(c['total']['diferencia'], 2)
        self.assertEqual(c['total']['porcentaje'], 200.0)
