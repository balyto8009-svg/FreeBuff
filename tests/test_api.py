"""
tests/test_api.py
Ubicación: Miami305/tests/test_api.py

DESCRIPCIÓN:
Pruebas de integración para la API REST de paquetes.
Verifica la creación (con tarifa y código automáticos), el listado, la
consolidación en bulto y el cambio de estado.

Notas sobre el modelo actual:
  - El peso se guarda en `peso_total_kg` y en el JSON `pesos_categoria`
    (clave = id de Categoria, valor = kg en esa categoría). Ya no existe
    el campo `peso_kg`.
  - `codigo_seguimiento`, `tarifa` y `peso_total_kg` son de solo lectura:
    los calcula el serializador a partir de `pesos_categoria`.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import Categoria, Cliente, Destinatario, Envio, Paquete

User = get_user_model()


class PaqueteAPITest(APITestCase):
    """Pruebas para la API de paquetes"""

    def setUp(self):
        self.user = User.objects.create_user(
            username='empleado',
            password='testpass123',
            rol='empleado',
        )
        self.client.force_login(self.user)

        self.cliente = Cliente.objects.create(
            nombre_completo='Juan Pérez Pérez',
            domicilio='123 Main St',
            telefono='3055551234',
        )
        self.categoria = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        self.destinatario = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='María García García',
            domicilio_exacto='Calle 123 #45',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556701',
            # Explícitas: el default flotante del modelo no supera la
            # validación de decimales de full_clean().
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )

    def _crear_paquete(self, numero, descripcion='Paquete'):
        return Paquete.objects.create(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento=f'PKG-2026-{numero:04d}',
            descripcion=descripcion,
            pesos_categoria={str(self.categoria.id): '1.0'},
            peso_total_kg=Decimal('1.00'),
            tarifa=Decimal('15.00'),
            estado='recibido',
            creado_por=self.user,
        )

    def test_crear_paquete_api(self):
        """La creación genera código de seguimiento y tarifa automáticos"""
        data = {
            'cliente_id': self.cliente.id,
            'destinatario_id': self.destinatario.id,
            'descripcion': 'Ropa y zapatos',
            'pesos_categoria': {str(self.categoria.id): '2.5'},
        }

        response = self.client.post('/api/paquetes/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        paquete = Paquete.objects.get()
        self.assertTrue(paquete.codigo_seguimiento)
        self.assertGreater(paquete.tarifa, Decimal('0'))
        self.assertEqual(paquete.peso_total_kg, Decimal('2.50'))
        self.assertEqual(paquete.creado_por, self.user)

    def test_listar_paquetes(self):
        """El listado devuelve los paquetes paginados"""
        for i in range(3):
            self._crear_paquete(i + 1, f'Paquete {i + 1}')

        response = self.client.get('/api/paquetes/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 3)

    def test_consolidar_paquetes_api(self):
        """Consolidar varios paquetes crea un envío y cambia su estado"""
        paquete1 = self._crear_paquete(1, 'Paquete 1')
        paquete2 = self._crear_paquete(2, 'Paquete 2')

        data = {
            'paquete_ids': [paquete1.id, paquete2.id],
            'datos_envio': {
                'aerolinea': 'American Airlines',
                'observaciones': 'Envío consolidado de prueba',
            },
        }
        response = self.client.post('/api/paquetes/consolidar/', data,
                                    format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        paquete1.refresh_from_db()
        paquete2.refresh_from_db()
        self.assertEqual(paquete1.estado, 'consolidado')
        self.assertEqual(paquete2.estado, 'consolidado')

        envio = Envio.objects.first()
        self.assertIsNotNone(envio)
        self.assertEqual(envio.cantidad_paquetes, 2)
        self.assertEqual(envio.peso_total, Decimal('2.00'))

    def test_cambiar_estado_paquete(self):
        """Cambiar el estado de un paquete registra la fecha de entrega"""
        paquete = self._crear_paquete(3, 'Paquete de prueba')

        data = {
            'estado': 'entregado',
            'observacion': 'Entregado al destinatario',
        }
        response = self.client.post(
            f'/api/paquetes/{paquete.id}/cambiar-estado/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        paquete.refresh_from_db()
        self.assertEqual(paquete.estado, 'entregado')
        self.assertIsNotNone(paquete.fecha_entrega_real)

    def test_paquete_entregado_no_se_puede_editar(self):
        """Los paquetes ENTREGADOS quedan congelados: la API rechaza el PUT."""
        paquete = self._crear_paquete(4, 'Paquete entregado')
        paquete.estado = 'entregado'
        paquete.save()

        data = {
            'cliente_id': self.cliente.id,
            'destinatario_id': self.destinatario.id,
            'descripcion': 'Intento de edición tras entrega',
            'pesos_categoria': {str(self.categoria.id): '1.0'},
        }
        response = self.client.put(
            f'/api/paquetes/{paquete.id}/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn('entregado', response.data.get('error', '').lower())

        paquete.refresh_from_db()
        self.assertEqual(paquete.descripcion, 'Paquete entregado')

    def test_paquete_recibido_si_se_puede_editar(self):
        """Un paquete NO entregado se sigue editando con normalidad."""
        paquete = self._crear_paquete(5, 'Original')
        data = {
            'cliente_id': self.cliente.id,
            'destinatario_id': self.destinatario.id,
            'descripcion': 'Editado',
            'pesos_categoria': {str(self.categoria.id): '1.0'},
        }
        response = self.client.put(
            f'/api/paquetes/{paquete.id}/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        paquete.refresh_from_db()
        self.assertEqual(paquete.descripcion, 'Editado')
