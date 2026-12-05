"""
tests/test_productos_paquete.py
Ubicación: Miami305/tests/test_productos_paquete.py

DESCRIPCIÓN:
Pruebas de la agrupación de los productos de un paquete por categoría
(detalle que se muestra en Operaciones Destino · Holguín). Verifica que la
descripción se traduzca a artículos CON categoría, para que no aparezcan
todos en «Sin categoría».
"""
from types import SimpleNamespace

from django.test import TestCase

from apps.core.views.holguin_views import _productos_del_paquete


class ProductosDelPaqueteTest(TestCase):
    @staticmethod
    def _paquete(descripcion):
        return SimpleNamespace(descripcion=descripcion)

    def test_encabezados_entre_corchetes(self):
        """El formato «[Categoría - X Lb]: artículos» hereda su categoría."""
        paquete = self._paquete(
            '[Alimentos - 5.00 Lb]: arroz\nfrijoles\n'
            '[Ropa - 2.00 Lb]: camisetas'
        )
        productos = _productos_del_paquete(paquete, [
            {'nombre': 'Alimentos', 'peso_kg': 5.0},
            {'nombre': 'Ropa', 'peso_kg': 2.0},
        ])

        categoria_por_nombre = {p['nombre']: p['categoria'] for p in productos}
        self.assertEqual(categoria_por_nombre['arroz'], 'Alimentos')
        self.assertEqual(categoria_por_nombre['frijoles'], 'Alimentos')
        self.assertEqual(categoria_por_nombre['camisetas'], 'Ropa')

    def test_lista_plana_se_clasifica(self):
        """La lista plana (facturas viejas) se clasifica por palabras clave."""
        paquete = self._paquete('2 CAFE; 3 ARROZ; 1 CAMISETA')
        productos = _productos_del_paquete(paquete, [
            {'nombre': 'Alimentos', 'peso_kg': 5.0},
        ])

        self.assertEqual(
            [p['nombre'] for p in productos],
            ['2 CAFE', '3 ARROZ', '1 CAMISETA'],
        )
        # Ningún artículo debe quedar en «Sin categoría»
        self.assertTrue(all(p['categoria'] for p in productos))
        self.assertEqual(productos[0]['categoria'], 'Alimentos')

    def test_sin_descripcion_usa_las_categorias(self):
        """Sin descripción, cada categoría con peso es una entrada."""
        productos = _productos_del_paquete(self._paquete(''), [
            {'nombre': 'Alimentos', 'peso_kg': 5.0},
        ])
        self.assertEqual(productos, [
            {'nombre': 'Alimentos', 'peso_kg': 5.0, 'categoria': 'Alimentos'},
        ])
