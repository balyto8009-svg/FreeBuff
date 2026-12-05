"""
tests/test_models.py
Ubicación: Miami305/tests/test_models.py

DESCRIPCIÓN:
Pruebas unitarias para los modelos de la aplicación core.
Verifica la creación, el desglose de peso por categoría y el historial de
estados de un Paquete.

Notas:
  - El peso total vive en `peso_total_kg`; el desglose por categoría en el
    JSON `pesos_categoria` (clave = id de Categoria).
  - Los métodos `calcular_volumen` y los campos `alto_cm/ancho_cm/largo_cm`
    ya no existen en el modelo.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.models import Categoria, Cliente, Destinatario, Paquete

User = get_user_model()


class PaqueteModelTest(TestCase):
    """Pruebas para el modelo Paquete"""

    def setUp(self):
        self.usuario = User.objects.create_user(
            username='testuser',
            password='testpass123',
            rol='admin',
        )
        self.cliente = Cliente.objects.create(
            nombre_completo='Juan Pérez Pérez',
            domicilio='123 Main St, Miami',
            telefono='3055551234',
            email='juan@test.com',
        )
        self.categoria = Categoria.objects.create(
            nombre='Ropa', precio_por_kg=Decimal('6.00'))
        self.destinatario = Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo='María García García',
            domicilio_exacto='Calle 123 #45, entre A y B',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556789',
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )

    def _crear_paquete(self, numero, **extra):
        datos = dict(
            cliente=self.cliente,
            destinatario=self.destinatario,
            codigo_seguimiento=f'PKG-2026-{numero:04d}',
            descripcion='Ropa y zapatos',
            pesos_categoria={str(self.categoria.id): '2.5'},
            peso_total_kg=Decimal('2.50'),
            tarifa=Decimal('22.50'),
            estado='recibido',
            creado_por=self.usuario,
        )
        datos.update(extra)
        return Paquete.objects.create(**datos)

    def test_crear_paquete(self):
        """Prueba la creación de un paquete"""
        paquete = self._crear_paquete(1)

        self.assertEqual(paquete.cliente.nombre_completo, 'Juan Pérez Pérez')
        self.assertEqual(paquete.peso_total_kg, Decimal('2.50'))
        self.assertEqual(paquete.estado, 'recibido')
        self.assertEqual(str(paquete), 'PKG-2026-0001 - Juan Pérez Pérez')

    def test_peso_desglosado_por_categoria(self):
        """`peso_desglosado` traduce las claves JSON a nombres de categoría"""
        paquete = self._crear_paquete(2)
        self.assertEqual(paquete.peso_desglosado, {'Ropa': 2.5})

    def test_actualizar_estado_con_historial(self):
        """Cambiar de estado deja registro en el historial"""
        paquete = self._crear_paquete(3)

        historial = paquete.actualizar_estado(
            'consolidado', self.usuario, 'Prueba de consolidación')

        self.assertEqual(paquete.historial.count(), 1)
        self.assertIsNotNone(historial)
        self.assertEqual(historial.estado_anterior, 'recibido')
        self.assertEqual(historial.estado_nuevo, 'consolidado')
        self.assertEqual(historial.usuario, self.usuario)

    def test_estado_no_valido(self):
        """Un estado fuera de las opciones falla en full_clean()"""
        paquete = self._crear_paquete(4)

        paquete.estado = 'estado_invalido'
        with self.assertRaises(ValidationError):
            paquete.full_clean()


class DestinatarioCoordenadasTest(TestCase):
    """Coordenadas de Destinatario: sin GPS marcado quedan en None.

    Regresión del bug latente: los campos tenían defaults float
    (20.88691871) que, al instanciar por código, producían un Decimal con
    más de 8 decimales y hacían fallar full_clean() al guardar.
    """

    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre_completo='Juan Pérez Pérez',
            domicilio='123 Main St, Miami',
            telefono='3055551234',
            email='juan@test.com',
        )

    def _datos_base(self, nombre, telefono):
        return dict(
            cliente=self.cliente,
            nombre_completo=nombre,
            domicilio_exacto='Calle 9 #12, entre M y N',
            provincia='HOL', municipio='HLG', reparto='VAL',
            telefono=telefono,
        )

    def test_crear_sin_coordenadas_pasa_full_clean(self):
        """Crear por código SIN lat/long ya no lanza ValidationError."""
        d = Destinatario(**self._datos_base('Pedro Pérez Pérez', '53556701'))
        d.full_clean()  # antes: ValidationError por el default float
        d.save()
        d.refresh_from_db()
        self.assertIsNone(d.latitud)
        self.assertIsNone(d.longitud)
        self.assertIsNone(d.coordenadas)
        self.assertIsNone(d.enlace_openstreetmap)

    def test_sin_coordenadas_queda_fuera_del_mapa(self):
        """El filtro con_coordenadas (latitud__isnull) excluye los sin GPS."""
        con_gps = Destinatario.objects.create(
            **self._datos_base('Ana López López', '53556702'),
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )
        sin_gps = Destinatario.objects.create(
            **self._datos_base('Luis Díaz Díaz', '53556703'),
        )
        ids_con_coords = set(Destinatario.objects.filter(
            latitud__isnull=False, longitud__isnull=False
        ).values_list('id', flat=True))
        self.assertIn(con_gps.id, ids_con_coords)
        self.assertNotIn(sin_gps.id, ids_con_coords)
