"""
tests/test_paquete_serializer_bulto.py
Ubicación: Miami305/tests/test_paquete_serializer_bulto.py

DESCRIPCIÓN:
Pruebas del PaqueteSerializer para los campos `bulto_id` y `codigo_bulto`:

  - Paquete NO consolidado (sin Envio asociado): ambos campos son None, para
    que la columna «Bulto» de PaquetesPage no ofrezca un enlace inválido.
  - Paquete consolidado (dentro de un Envio/bulto): `codigo_bulto` expone el
    código del bulto y `bulto_id` el id del Envio, permitiendo abrir el
    detalle del bulto desde el frontend.

Se verifica tanto la serialización directa como la respuesta de la API
(GET /api/paquetes/), que es la que consume el frontend.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import (
    Categoria, Cliente, Destinatario, Envio, Paquete, PaqueteEnvio,
)
from apps.core.serializers.paquete_serializer import PaqueteSerializer
from services.consolidacion_service import ConsolidacionService

User = get_user_model()


class PaqueteSerializerBultoTest(APITestCase):
    """`bulto_id` y `codigo_bulto` según el estado de consolidación."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='empleado_serializer',
            password='testpass123',
            rol='empleado',
        )
        self.client.force_login(self.user)

        self.cliente = Cliente.objects.create(
            nombre_completo='Cliente Serializer Test',
            domicilio='789 Test Ave',
            telefono='3055559999',
        )
        self.categoria = Categoria.objects.create(
            nombre='Electrónica', precio_por_kg=Decimal('8.00'))
        self.destinatario = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='Destinatario Serializer Test',
            domicilio_exacto='Calle Test #30',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556791',
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )

    def _crear_paquete(self, numero, estado='recibido'):
        return Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento=f'PKG-2026-{numero:04d}',
            descripcion=f'Paquete serializer {numero}',
            pesos_categoria={str(self.categoria.id): '1.5'},
            peso_total_kg=Decimal('1.50'),
            tarifa=Decimal('18.00'),
            estado=estado,
            creado_por=self.user,
        )

    # ------------------------------------------------------------------
    # Serialización directa
    # ------------------------------------------------------------------
    def test_paquete_no_consolidado_sin_bulto(self):
        """Sin Envio asociado: bulto_id y codigo_bulto deben ser None."""
        paquete = self._crear_paquete(1, estado='recibido')

        data = PaqueteSerializer(paquete).data

        self.assertIn('bulto_id', data)
        self.assertIn('codigo_bulto', data)
        self.assertIsNone(data['bulto_id'])
        self.assertIsNone(data['codigo_bulto'])

    def test_paquete_consolidado_expone_bulto(self):
        """Dentro de un Envio: expone id y código del bulto actual."""
        paquete = self._crear_paquete(2, estado='recibido')
        envio = ConsolidacionService().consolidar(
            paquete_ids=[paquete.id],
            usuario=self.user,
            datos_envio={'observaciones': 'Consolidación para serializer'},
        )
        paquete.refresh_from_db()

        data = PaqueteSerializer(paquete).data

        self.assertEqual(data['bulto_id'], envio.id)
        self.assertEqual(data['codigo_bulto'], envio.codigo_bulto)
        # Coherencia entre ambos campos (el frontend abre el bulto con bulto_id
        # y muestra codigo_bulto).
        self.assertIsNotNone(data['bulto_id'])
        self.assertTrue(data['codigo_bulto'])

    def test_bulto_actual_es_el_mas_reciente(self):
        """Si el paquete pasa a otro bulto, se exige el más reciente."""
        paquete = self._crear_paquete(3, estado='recibido')
        envio_viejo = Envio.objects.create(
            codigo_bulto='BUL-2026-0900',
            creado_por=self.user,
            peso_total=Decimal('1.50'),
            cantidad_paquetes=1,
            estado='cancelado',
        )
        PaqueteEnvio.objects.create(envio=envio_viejo, paquete=paquete)
        envio_nuevo = Envio.objects.create(
            codigo_bulto='BUL-2026-0901',
            creado_por=self.user,
            peso_total=Decimal('1.50'),
            cantidad_paquetes=1,
            estado='consolidado',
        )
        PaqueteEnvio.objects.create(envio=envio_nuevo, paquete=paquete)

        data = PaqueteSerializer(paquete).data

        self.assertEqual(data['bulto_id'], envio_nuevo.id)
        self.assertEqual(data['codigo_bulto'], envio_nuevo.codigo_bulto)

    # ------------------------------------------------------------------
    # Respuesta de la API (la que consume el frontend)
    # ------------------------------------------------------------------
    def test_api_listado_incluye_bulto_id_y_codigo_bulto(self):
        """GET /api/paquetes/ expone ambos campos en consolidado y no."""
        sin_bulto = self._crear_paquete(4, estado='recibido')
        con_bulto = self._crear_paquete(5, estado='recibido')
        envio = ConsolidacionService().consolidar(
            paquete_ids=[con_bulto.id],
            usuario=self.user,
            datos_envio={'observaciones': 'API serializer test'},
        )

        response = self.client.get('/api/paquetes/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        por_codigo = {
            p['codigo_seguimiento']: p for p in response.data['results']
        }
        sin = por_codigo[sin_bulto.codigo_seguimiento]
        con = por_codigo[con_bulto.codigo_seguimiento]

        # No consolidado
        self.assertIn('bulto_id', sin)
        self.assertIn('codigo_bulto', sin)
        self.assertIsNone(sin['bulto_id'])
        self.assertIsNone(sin['codigo_bulto'])

        # Consolidado
        self.assertEqual(con['bulto_id'], envio.id)
        self.assertEqual(con['codigo_bulto'], envio.codigo_bulto)
