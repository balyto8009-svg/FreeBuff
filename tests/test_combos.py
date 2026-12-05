"""
tests/test_combos.py
Ubicación: Miami305/tests/test_combos.py

DESCRIPCIÓN:
Pruebas automatizadas del módulo COMBOS DE ALIMENTOS (patrón Remesas):

  - Catálogo: todo el personal lee; publicar/editar/retirar solo admin/supervisor.
  - Órdenes: crear solo personal de Miami (admin/supervisor/empleado).
  - Cola y operaciones de destino: holguin/mensajero y administración.
  - Ciclo completo E2E: crear en Miami -> confirmar pago (notifica a destino)
    -> pendientes de destino -> registrar compra con costos reales -> entrega
    con constancia fotográfica estampada -> aviso a quien confirmó el pago.
  - Cancelación y reglas de estado.
  - Endpoint del mapa de combos y páginas integradas (stats, estadísticas de
    mensajeros, reportes generales).

NOTA TÉCNICA (igual que test_permisos_roles.py):
Las vistas son function-based de Django, así que se usa
`client.force_login()` (autenticación por sesión) en lugar de
force_authenticate() de DRF.
"""
import io
import json
import os
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from apps.combos.models import Combo, ComboItem, OrdenCombo
from apps.notificaciones.models import Notificacion

from tests.test_permisos_roles import BasePermisosTestCase, nombre_valido


def foto_jpeg(nombre='evidencia.jpg'):
    """Genera una imagen JPEG válida en memoria (para la foto de entrega)."""
    imagen = Image.new('RGB', (60, 40), color=(200, 30, 30))
    buffer = io.BytesIO()
    imagen.save(buffer, format='JPEG')
    buffer.seek(0)
    return SimpleUploadedFile(nombre, buffer.read(), content_type='image/jpeg')


def foto_constancia(nombre='constancia.jpg'):
    """Foto GRANDE (320×240) para verificar el sello: la banda de constancia
    ocupa el 26% inferior (mín. 80 px) y el texto ENTREGADO va en verde."""
    imagen = Image.new('RGB', (320, 240), color=(200, 30, 30))
    buffer = io.BytesIO()
    imagen.save(buffer, format='JPEG')
    buffer.seek(0)
    return SimpleUploadedFile(nombre, buffer.read(), content_type='image/jpeg')


class BaseCombosTestCase(BasePermisosTestCase):
    """Usuarios por rol (reutilizados de test_permisos_roles) + catálogo base."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        cls.combo = Combo.objects.create(
            nombre='Cesta Familiar',
            descripcion='Arroz, frijoles, pollo, aceite y dulces',
            precio_usd=Decimal('45.00'),
            creado_por=cls.admin,
        )
        ComboItem.objects.create(combo=cls.combo, nombre='Arroz', cantidad=5,
                                 unidad='lb')
        ComboItem.objects.create(combo=cls.combo, nombre='Aceite vegetal',
                                 cantidad=1, unidad='botella')

    def tearDown(self):
        # Las imágenes subidas en las pruebas quedan en MEDIA_ROOT aunque la
        # BD haga rollback: se eliminan como en la vista de borrado real.
        for orden in OrdenCombo.objects.all():
            for campo in (orden.foto_entrega, orden.foto_entrega_parcial):
                if campo:
                    try:
                        ruta = campo.path
                        if os.path.isfile(ruta):
                            os.remove(ruta)
                    except Exception:
                        pass

    def _assert_foto_estampada(self, campo_foto, tamano=(320, 240)):
        """La constancia guardada debe traer el sello ENTREGADO: banda oscura
        en la base y el texto verde del sello (COLOR_VERDE 82,196,26).
        Requiere una foto del tamaño `tamano` (default 320×240): con fotos
        muy bajas la banda (mín. 80 px) desborda y el sello queda recortado."""
        self.assertTrue(bool(campo_foto), 'La constancia no fue guardada')
        self.assertTrue(campo_foto.storage.exists(campo_foto.name))
        with campo_foto.open() as f:
            img = Image.open(f).convert('RGB')
        self.assertEqual(img.size, tamano,
                         'El sello no debe cambiar el tamaño de la foto')
        ancho, alto = img.size
        y_banda = max(0, alto - max(80, int(alto * 0.26)))
        banda = list(img.crop((0, y_banda, ancho, alto)).getdata())
        # 1) La banda oscura semitransparente oscurece la foto roja de fondo
        promedio_r = sum(p[0] for p in banda) / len(banda)
        self.assertLess(
            promedio_r, 120,
            'La banda de constancia no aparece en la base de la foto')
        # 2) El sello ENTREGADO se dibuja en verde: algún píxel de la banda
        #    debe ser claramente verde (no lo genera la foto roja de fondo)
        self.assertTrue(
            any(g > 120 and g > r + 30 and g > b + 30 for (r, g, b) in banda),
            'No se encontró el sello verde ENTREGADO en la constancia')

    # ------------------------------------------------------------------
    # Utilidades propias del módulo
    # ------------------------------------------------------------------
    def crear_orden(self, combo=None, destinatario=None):
        """POST /api/combos/ordenes/ con el usuario autenticado actualmente."""
        return self.client.post('/api/combos/ordenes/', {
            'combo_id': (combo or self.combo).id,
            'cliente_id': self.cliente.id,
            'destinatario_id': (destinatario or self.destinatario).id,
            'metodo_pago': 'zelle',
            'referencia_pago': 'REF-TEST-001',
        }, format='json')

    def orden_en_destino(self):
        """Orden 'pagada': la crea el empleado y se confirma el pago."""
        self.como(self.empleado)
        r = self.crear_orden()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        orden = OrdenCombo.objects.get(id=r.data['orden']['id'])

        r = self.client.post(f'/api/combos/ordenes/{orden.id}/confirmar-pago/',
                             {'metodo_pago': 'zelle'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        orden.refresh_from_db()
        return orden


# ======================================================================
# CATÁLOGO
# ======================================================================
class CatalogoCombosTests(BaseCombosTestCase):
    URL = '/api/combos/'

    def test_leer_permite_a_todo_el_personal(self):
        for user in (self.admin, self.supervisor, self.empleado,
                     self.holguin, self.mensajero, self.superuser):
            with self.subTest(usuario=user.username):
                self.como(user)
                r = self.client.get(self.URL)
                self.assertEqual(r.status_code, status.HTTP_200_OK)
                nombres = [c['nombre'] for c in r.data['resultados']]
                self.assertIn('Cesta Familiar', nombres)

    def test_publicar_solo_admin_supervisor(self):
        for user in (self.empleado, self.holguin, self.mensajero,
                     self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(self.URL, {'nombre': 'Combo Prohibido',
                                                'precio_usd': '20.00'}, format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
                self.assertFalse(Combo.objects.filter(nombre='Combo Prohibido').exists())

        for user in (self.admin, self.supervisor, self.mensajero_admin,
                     self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    self.URL,
                    {'nombre': f'Combo {nombre_valido(user)}',
                     'precio_usd': '20.00',
                     'items': [{'nombre': 'Arroz', 'cantidad': 2}]},
                    format='json')
                self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_publicar_requiere_nombre_y_precio_valido(self):
        self.como(self.admin)
        r = self.client.post(self.URL, {'nombre': '', 'precio_usd': '10'},
                             format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

        r = self.client.post(self.URL, {'nombre': 'Sin precio'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

        r = self.client.post(self.URL, {'nombre': 'Precio malo',
                                        'precio_usd': '-5'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_publicar_guarda_items_y_creado_por(self):
        self.como(self.admin)
        r = self.client.post(self.URL, {
            'nombre': 'Combo con Items',
            'precio_usd': '30.50',
            'items': [{'nombre': 'Arroz', 'cantidad': 5},
                      {'nombre': 'Frijol negro', 'cantidad': 2, 'nota': '1 lb'}],
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

        combo = Combo.objects.get(nombre='Combo con Items')
        self.assertEqual(combo.creado_por, self.admin)
        self.assertEqual(combo.items.count(), 2)
        self.assertIn('5 x Arroz', r.data['combo']['items_texto'])

    def test_editar_solo_admin_supervisor(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.patch(f'{self.URL}{self.combo.id}/',
                                      {'precio_usd': '99'}, format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.supervisor)
        r = self.client.patch(f'{self.URL}{self.combo.id}/',
                              {'precio_usd': '49.90'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.combo.refresh_from_db()
        self.assertEqual(self.combo.precio_usd, Decimal('49.90'))

    def test_retirar_con_ordenes_desactiva_y_no_borra(self):
        self.orden_en_destino()  # el combo pasa a tener una orden asociada

        self.como(self.admin)
        r = self.client.delete(f'{self.URL}{self.combo.id}/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(Combo.objects.filter(id=self.combo.id).exists())
        self.combo.refresh_from_db()
        self.assertFalse(self.combo.activo)

    def test_combo_inactivo_no_acepta_nuevas_ordenes(self):
        self.como(self.admin)
        self.client.delete(f'{self.URL}{self.combo.id}/')  # lo desactiva

        self.como(self.empleado)
        r = self.crear_orden()
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('no está activo', r.data['error'])

    def test_anonimo_no_lee_catalogo(self):
        self.anonimo()
        r = self.client.get(self.URL)
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))


# ======================================================================
# ÓRDENES: PERMISOS Y VALIDACIONES
# ======================================================================
class OrdenesCombosPermisosTests(BaseCombosTestCase):

    def test_crear_orden_solo_miami(self):
        for user in (self.holguin, self.mensajero, self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.crear_orden()
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in (self.admin, self.supervisor, self.empleado,
                     self.mensajero_admin, self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.crear_orden()
                self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_crear_orden_requiere_datos_completos(self):
        self.como(self.empleado)
        r = self.client.post('/api/combos/ordenes/',
                             {'combo_id': self.combo.id}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_codigo_se_genera_con_prefijo_com(self):
        self.como(self.empleado)
        r = self.crear_orden()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertTrue(r.data['orden']['codigo'].startswith('COM-'))
        self.assertEqual(r.data['orden']['estado'], 'solicitada')
        self.assertEqual(Decimal(r.data['orden']['precio_usd']),
                         Decimal('45.00'))

    def test_confirmar_pago_notifica_a_destino(self):
        self.como(self.empleado)
        r = self.crear_orden()
        orden_id = r.data['orden']['id']

        r = self.client.post(f'/api/combos/ordenes/{orden_id}/confirmar-pago/',
                             {'metodo_pago': 'efectivo'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'pagada')

        avisos = Notificacion.objects.filter(datos__orden_id=orden_id)
        self.assertTrue(avisos.exists())
        self.assertEqual({n.tipo for n in avisos}, {'combo'})
        avisados = {n.usuario.username for n in avisos}
        self.assertIn(self.holguin.username, avisados)
        self.assertIn(self.mensajero.username, avisados)

    def test_confirmar_pago_dos_veces_da_409(self):
        orden = self.orden_en_destino()
        self.como(self.empleado)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/confirmar-pago/', {}, format='json')
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)

    def test_pendientes_solo_destino(self):
        self.orden_en_destino()

        # Miami (empleado) no ve la cola de Operaciones Destino
        self.como(self.empleado)
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        # Destino y administración sí
        for user in (self.holguin, self.mensajero, self.holguin_mensajero,
                     self.admin, self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.get('/api/combos/ordenes/pendientes/')
                self.assertEqual(r.status_code, status.HTTP_200_OK)
                # 'pagada' = Pendiente de Compra: va en su pestaña propia
                self.assertEqual(r.data['total_por_comprar'], 1)
                self.assertEqual(r.data['por_comprar'][0]['destinatario']['id'],
                                 self.destinatario.id)
                self.assertEqual(r.data['total_por_entregar'], 0)

    def test_registrar_compra_solo_personal_holguin(self):
        """La compra es EXCLUSIVA del personal de Holguín (y administración):
        los mensajeros ven las tarjetas pero no compran (403)."""
        orden = self.orden_en_destino()
        datos = {'costo_compra_usd': '32.50', 'nota_compra': 'Comprado en la plaza'}

        # Miami no registra compras
        self.como(self.empleado)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/registrar-compra/',
            datos, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        # Los mensajeros tampoco (solo ven las tarjetas)
        self.como(self.mensajero)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/registrar-compra/',
            datos, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in (self.holguin, self.holguin_mensajero,
                     self.admin, self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    f'/api/combos/ordenes/{orden.id}/registrar-compra/',
                    datos, format='json')
                self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_checklist_solo_personal_holguin(self):
        """El checklist de compra (el «botón de compra») también está vedado
        a los mensajeros: solo personal de Holguín y administración."""
        orden = self.orden_en_destino()
        item = orden.combo.items.first()
        datos = {'item_id': item.id, 'comprado': True, 'precio_compra_usd': '10'}

        for user in (self.empleado, self.mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    f'/api/combos/ordenes/{orden.id}/checklist/',
                    datos, format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in (self.holguin, self.holguin_mensajero, self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    f'/api/combos/ordenes/{orden.id}/checklist/',
                    datos, format='json')
                self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_registrar_compra_valida_costo_y_estado(self):
        orden = self.orden_en_destino()

        self.como(self.holguin)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/registrar-compra/',
            {'costo_compra_usd': 'abc'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/registrar-compra/',
            {'costo_compra_usd': '35.00'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'consolidada')
        self.assertEqual(Decimal(r.data['orden']['costo_compra_usd']),
                         Decimal('35.00'))

    def test_entregar_exige_foto_y_solo_destino(self):
        orden = self.orden_en_destino()

        # Miami no puede entregar
        self.como(self.empleado)
        r = self.client.post(f'/api/combos/ordenes/{orden.id}/entregar/',
                             {'foto': foto_jpeg()}, format='multipart')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        # Destino sin foto -> 400
        self.como(self.holguin)
        r = self.client.post(f'/api/combos/ordenes/{orden.id}/entregar/',
                             {'observacion': 'sin foto'}, format='multipart')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('foto', r.data['error'].lower())


# ======================================================================
# CICLO COMPLETO E2E (Miami -> Holguín -> entrega con foto estampada)
# ======================================================================
class CicloCompletoComboTests(BaseCombosTestCase):

    def test_ciclo_completo_con_foto_estampada(self):
        # 1. Miami registra la orden (combo + cliente + destinatario)
        self.como(self.empleado)
        r = self.crear_orden()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        orden_id = r.data['orden']['id']
        codigo = r.data['orden']['codigo']
        self.assertEqual(r.data['orden']['estado'], 'solicitada')

        # 3b. (la nota de la compra se envía al marcar el checklist)
        nota_compra = 'Arroz y pollo en la plaza; faltó aceite'

        # 2. Se confirma el pago -> pasa a Operaciones Destino
        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/confirmar-pago/',
            {'metodo_pago': 'zelle', 'referencia_pago': 'ZL-777'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'pagada')

        # 3. Holguín la ve en su cola de COMPRAR (pagada = Pendiente de Compra)
        self.como(self.holguin)
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn(codigo, [o['codigo'] for o in r.data['por_comprar']])
        self.assertEqual(r.data['total_por_entregar'], 0)

        # 4. Se registra la compra vía CHECKLIST: cada producto se marca
        #    como "en almacén" o "comprado" (con su precio). Al completar
        #    todos, la orden NO se consolida automáticamente: pasa a
        #    'consolidada' solo al pulsar «Pasar a Entrega».
        items = r.data['por_comprar'][0]['combo']['items']
        self.assertEqual(len(items), 2)
        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/checklist/',
            {'item_id': items[0]['id'], 'en_almacen': True}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'pagada')  # falta el otro

        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/checklist/',
            {'item_id': items[1]['id'], 'comprado': True,
             'precio_compra_usd': '32.75'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'pagada')  # queda en por_comprar hasta «Pasar a Entrega»
        self.assertTrue(r.data['orden']['checklist_completo'])
        # Los totales por producto se calculan en pasar_a_entrega; con checklist
        # el costo global puede no guardarse aún. No exigimos costo aquí.

        # 4b. Pasar a Entrega consolida la orden (flujo correcto). También
        #     podría usarse registrar-compra (compat), pero el nuevo flujo usa
        #     /pasar-a-entrega/.
        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/pasar-a-entrega/',
            {}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'consolidada')
        self.assertEqual(Decimal(r.data['orden']['costo_compra_usd']),
                         Decimal('32.75'))

        # La nota de compra se guarda después si se desea (compat opcional)
        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/registrar-compra/',
            {'costo_compra_usd': '32.75', 'nota_compra': nota_compra},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'consolidada')

        # 5. Entrega con foto de constancia (se estampa y se guarda)
        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/entregar/',
            {'foto': foto_jpeg(), 'observacion': 'Recibido por el destinatario'},
            format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        orden = OrdenCombo.objects.get(id=orden_id)
        self.assertEqual(orden.estado, 'entregada')
        self.assertTrue(bool(orden.foto_entrega))
        self.assertTrue(orden.foto_entrega.storage.exists(orden.foto_entrega.name))
        self.assertEqual(orden.entregada_por, self.holguin)
        self.assertIn('Recibido por el destinatario', orden.observacion_entrega)

        # 6. Aviso a quien confirmó el pago (Miami) y avisos previos a destino
        self.assertTrue(Notificacion.objects.filter(
            usuario=self.empleado,
            datos__orden_id=orden_id,
            titulo__icontains='entregado',
        ).exists())
        self.assertFalse(Notificacion.objects.filter(
            usuario=self.empleado,
            datos__orden_id=orden_id,
            titulo__icontains='por entregar',
        ).exists())

        # 7. Sale de pendientes y pasa a las entregadas del día
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertEqual(r.data['total_por_entregar'], 0)
        self.assertEqual([o['codigo'] for o in r.data['entregadas_hoy']],
                         [codigo])

        # 8. El detalle conserva el costo real y la nota de la compra
        r = self.client.get(f'/api/combos/ordenes/{orden_id}/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(r.data['costo_compra_usd']), Decimal('32.75'))
        self.assertIn('faltó aceite', r.data['nota_compra'])

    def test_no_se_entrega_orden_solicitada(self):
        self.como(self.empleado)
        r = self.crear_orden()
        orden_id = r.data['orden']['id']

        self.como(self.holguin)
        r = self.client.post(f'/api/combos/ordenes/{orden_id}/entregar/',
                             {'foto': foto_jpeg()}, format='multipart')
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)

    def test_entrega_parcial_con_faltantes(self):
        orden = self.orden_en_destino()
        self.como(self.holguin)
        items = orden.combo.items.all()

        # Se marca solo UN producto; el otro queda pendiente
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': items[0].id, 'comprado': True, 'precio_compra_usd': '10'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        # Entrega PARCIAL SIN observación escrita: PERMITIDA (los faltantes
        # NO se anotan en las observaciones; los llevan los listados del
        # modal y la orden heredada) (foto grande para verificar el sello)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/entregar/',
            {'foto': foto_constancia()}, format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'entregada_parcial')
        orden.refresh_from_db()
        # Observaciones limpias: ni el bloque automático ni los faltantes
        self.assertNotIn('ENTREGA PARCIAL', orden.observacion_entrega)
        self.assertNotIn('Productos pendientes', orden.observacion_entrega)
        self.assertNotIn(items[1].nombre, orden.observacion_entrega)
        self.assertIn('Entregado al destinatario', orden.observacion_entrega)
        # La PRIMERA constancia también queda estampada con el sello
        self._assert_foto_estampada(orden.foto_entrega)

        # Sigue visible en la cola de destino (por entregar)
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertEqual(r.data['total_por_entregar'], 1)

    def test_entrega_parcial_con_observacion_del_operador(self):
        """Lo que escribe el operador se guarda TAL CUAL, sin el bloque
        automático de productos pendientes (ya no se mezclan ahí)."""
        orden = self.orden_en_destino()
        self.como(self.holguin)
        items = orden.combo.items.all()
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': items[0].id, 'comprado': True, 'precio_compra_usd': '10'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/entregar/',
            {'foto': foto_constancia(),
             'observacion': 'Entregado al hijo; el resto llega mañana'},
            format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'entregada_parcial')
        orden.refresh_from_db()
        self.assertIn('Entregado al hijo', orden.observacion_entrega)
        self.assertNotIn('ENTREGA PARCIAL', orden.observacion_entrega)
        self.assertNotIn('Productos pendientes', orden.observacion_entrega)

    def test_completar_entrega_parcial_estampa_constancia(self):
        """La SEGUNDA constancia (completación de una entrega PARCIAL)
        también queda estampada con el sello ENTREGADO en foto_entrega_parcial."""
        orden = self.orden_en_destino()
        self.como(self.holguin)
        items = list(orden.combo.items.all())

        # Deja un producto sin verificar -> entrega PARCIAL
        self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': items[0].id, 'comprado': True, 'precio_compra_usd': '10'},
            format='json')
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/entregar/',
            {'foto': foto_jpeg(), 'observacion': f'Falta {items[1].nombre}'},
            format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        # COMPLETACIÓN con la segunda constancia (foto grande para el sello)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/completar/',
            {'foto': foto_constancia(),
             'observacion': 'Entregado el producto que faltaba'},
            format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'entregada')

        orden.refresh_from_db()
        self.assertEqual(orden.estado, 'entregada')
        self.assertEqual(orden.entregada_por, self.holguin)
        # La observación enviada se guarda (si no se envía, el backend pone
        # el texto por defecto 'Entrega COMPLETADA con segunda constancia…')
        self.assertIn('Entregado el producto que faltaba', orden.observacion_entrega)
        # Los productos faltantes quedan verificados
        self.assertTrue(all(i.listo for i in orden.combo.items.all()))
        # La constancia de la completación ESTÁ ESTAMPADA (sello ENTREGADO)
        self._assert_foto_estampada(orden.foto_entrega_parcial)

        # Ya no aparece en la cola de destino
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertEqual(r.data['total_por_entregar'], 0)

    def test_productos_sugerencias(self):
        # Lista base sembrada + creación de un producto nuevo (idempotente)
        self.como(self.admin)
        r = self.client.get('/api/combos/productos/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(len(r.data['resultados']) > 50)

        r = self.client.post('/api/combos/productos/',
                             {'nombre': 'Malvaviscos'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(r.data['creado'])

        r = self.client.post('/api/combos/productos/',
                             {'nombre': 'malvaviscos'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertFalse(r.data['creado'])  # ya existía (no duplica)


# ======================================================================
# CANCELACIÓN
# ======================================================================
class CancelacionCombosTests(BaseCombosTestCase):

    def test_cancelar_orden_solicitada(self):
        self.como(self.empleado)
        r = self.crear_orden()
        orden_id = r.data['orden']['id']

        r = self.client.post(f'/api/combos/ordenes/{orden_id}/cancelar/', {},
                             format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'cancelada')

    def test_no_se_cancela_orden_entregada(self):
        orden = self.orden_en_destino()
        self.como(self.holguin)
        # Entrega PARCIAL: marca un producto e indica el faltante
        items = list(orden.combo.items.all())
        self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': items[0].id, 'comprado': True, 'precio_compra_usd': '10'},
            format='json')
        self.client.post(
            f'/api/combos/ordenes/{orden.id}/entregar/',
            {'foto': foto_jpeg(), 'observacion': f'Falta {items[1].nombre}'},
            format='multipart')

        r = self.client.post(f'/api/combos/ordenes/{orden.id}/cancelar/', {},
                             format='json')
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, 'entregada_parcial')

    def test_cancelada_puede_reconfirmarse(self):
        self.como(self.empleado)
        r = self.crear_orden()
        orden_id = r.data['orden']['id']
        self.client.post(f'/api/combos/ordenes/{orden_id}/cancelar/', {},
                         format='json')

        # El cliente se arrepiente y paga: la orden vuelve a activarse
        r = self.client.post(
            f'/api/combos/ordenes/{orden_id}/confirmar-pago/',
            {'metodo_pago': 'efectivo'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['orden']['estado'], 'pagada')


# ======================================================================
# MAPA DE COMBOS
# ======================================================================
class MapaCombosTests(BaseCombosTestCase):

    def test_mapa_solo_destino(self):
        self.orden_en_destino()

        self.como(self.empleado)
        r = self.client.get('/api/combos/ordenes/mapa/')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_mapa_devuelve_destinatarios_con_combos_pendientes(self):
        self.orden_en_destino()

        self.como(self.holguin)
        r = self.client.get('/api/combos/ordenes/mapa/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        puntos = [p for p in r.data if p['id'] == self.destinatario.id]
        self.assertEqual(len(puntos), 1)
        self.assertEqual(puntos[0]['modulos'], ['combo'])
        self.assertEqual(puntos[0]['combos_pendientes'], 1)
        self.assertTrue(puntos[0]['latitud'].startswith('20.88'))

    def test_mapa_no_incluye_solicitadas_ni_entregadas(self):
        # Orden solo solicitada (pago sin confirmar): NO sale en el mapa
        self.como(self.empleado)
        self.crear_orden()
        self.como(self.holguin)
        self.assertEqual(len(self.client.get('/api/combos/ordenes/mapa/').data), 0)

        # Al confirmarse el pago de la segunda, el destinatario aparece
        # (la primera sigue solo solicitada y no cuenta como pendiente)
        orden = self.orden_en_destino()
        self.como(self.holguin)
        puntos = self.client.get('/api/combos/ordenes/mapa/').data
        self.assertEqual(len(puntos), 1)
        self.assertEqual(puntos[0]['combos_pendientes'], 1)

        # Tras la entrega vuelve a desaparecer (checklist completo -> entrega)
        for it in orden.combo.items.all():
            self.client.post(
                f'/api/combos/ordenes/{orden.id}/checklist/',
                {'item_id': it.id, 'comprado': True, 'precio_compra_usd': '10'},
                format='json')
        self.client.post(f'/api/combos/ordenes/{orden.id}/entregar/',
                         {'foto': foto_jpeg()}, format='multipart')
        self.assertEqual(len(self.client.get('/api/combos/ordenes/mapa/').data), 0)

    def test_con_pendientes_incluye_modulo_combo(self):
        self.orden_en_destino()

        self.como(self.holguin)
        r = self.client.get('/api/destinatarios/?con_pendientes=1')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        datos = json.loads(r.content)
        propio = [d for d in datos if d['id'] == self.destinatario.id]
        self.assertEqual(len(propio), 1)
        self.assertIn('combo', propio[0]['modulos'])
        self.assertEqual(propio[0]['combos_pendientes'], 1)


# ======================================================================
# INTEGRACIÓN: STATS, ESTADÍSTICAS DE MENSAJEROS Y REPORTES
# ======================================================================
class IntegracionCombosTests(BaseCombosTestCase):

    def test_stats_incluye_contadores_de_combos(self):
        self.como(self.empleado)
        self.crear_orden()      # una solicitada
        self.orden_en_destino()  # otra pagada

        self.como(self.admin)
        r = self.client.get('/api/paquetes/stats/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        datos = json.loads(r.content)
        self.assertEqual(datos['combos_solicitadas'], 1)
        self.assertEqual(datos['combos_por_entregar'], 1)
        self.assertEqual(datos['combos_entregados'], 0)

    def test_estadisticas_mensajeros_incluye_entregas_de_combos(self):
        orden = self.orden_en_destino()
        self.como(self.holguin)
        # Checklist completo para poder entregar sin observaciones
        items = list(orden.combo.items.all())
        for it in items:
            self.client.post(
                f'/api/combos/ordenes/{orden.id}/checklist/',
                {'item_id': it.id, 'comprado': True, 'precio_compra_usd': '10'},
                format='json')
        self.como(self.mensajero)
        r = self.client.post(f'/api/combos/ordenes/{orden.id}/entregar/',
                             {'foto': foto_jpeg()}, format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

        self.como(self.holguin)
        r = self.client.get('/api/estadisticas/mensajeros/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        self.assertEqual(r.data['entregas_combos'], 1)
        self.assertEqual(r.data['entregas_remesas'], 0)
        self.assertEqual(r.data['entregas_paquetes'], 0)
        self.assertEqual(r.data['total_entregas'], 1)
        ranking = {m['username']: m for m in r.data['ranking']}
        self.assertIn(self.mensajero.username, ranking)
        self.assertEqual(ranking[self.mensajero.username]['total'], 1)

    def test_reportes_estados_incluye_combos(self):
        self.como(self.empleado)
        self.crear_orden()      # una solicitada
        self.orden_en_destino()  # otra pagada

        self.como(self.admin)
        r = self.client.get('/api/reports/estados/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        estados = {e['estado']: e['cantidad'] for e in json.loads(r.content)}
        self.assertEqual(estados.get('combo_solicitada'), 1)
        self.assertEqual(estados.get('combo_pagada'), 1)

    def test_estadisticas_mensajeros_orden_tarjetas(self):
        """entregas_paquetes + remesas + combos = total (paquetes delante)."""
        orden = self.orden_en_destino()
        self.como(self.mensajero)
        self.client.post(f'/api/combos/ordenes/{orden.id}/entregar/',
                         {'foto': foto_jpeg()}, format='multipart')

        self.como(self.holguin)
        r = self.client.get('/api/estadisticas/mensajeros/')
        datos = json.loads(r.content)
        self.assertIn('entregas_paquetes', datos)
        self.assertEqual(
            datos['entregas_paquetes'] + datos['entregas_remesas']
            + datos['entregas_combos'],
            datos['total_entregas'])

    def test_reportes_resumen_incluye_combos(self):
        self.como(self.empleado)
        r = self.crear_orden()          # orden A: solicitada (45.00)
        orden_a = r.data['orden']['id']
        self.orden_en_destino()          # orden B: pagada (45.00)

        self.como(self.holguin)
        self.client.post(f'/api/combos/ordenes/{orden_a}/confirmar-pago/',
                         {'metodo_pago': 'efectivo'}, format='json')
        self.client.post(f'/api/combos/ordenes/{orden_a}/registrar-compra/',
                         {'costo_compra_usd': '30.00'}, format='json')

        self.como(self.admin)
        r = self.client.get('/api/reports/resumen/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['total_combos'], 2)
        self.assertEqual(Decimal(str(r.data['ingresos_combos'])), Decimal('90.00'))
        self.assertEqual(Decimal(str(r.data['costos_combos'])), Decimal('30.00'))
        self.assertEqual(r.data['combos_por_entregar'], 2)

        esperado = (Decimal(str(r.data['ingresos_totales']))
                    + Decimal(str(r.data['ingresos_remesas']))
                    + Decimal(str(r.data['ingresos_combos'])))
        self.assertEqual(
            Decimal(str(r.data['ingresos_totales_con_remesas_y_combos'])),
            esperado)


# ======================================================================
# PASAR A ENTREGA + ENTREGA PARCIAL CON ORDEN HEREDADA
# ======================================================================
class PasarAEntregaHeredadasTests(BaseCombosTestCase):
    """«Pasar a Entrega» (modal de compra): mueve la tarjeta de «Combos por
    Comprar» a «Combos» y, con la casilla «Entrega parcial» y faltantes,
    crea la orden HEREDADA (COM-2026-0009-1) que queda en «Combos por
    Comprar» SOLO con los productos pendientes, con notificación diaria
    de los faltantes hasta comprarlos y entregarlos."""

    def pasar(self, orden, **datos):
        return self.client.post(
            f'/api/combos/ordenes/{orden.id}/pasar-a-entrega/',
            datos, format='json')

    def _escenario_parcial(self):
        """Orden con UN producto comprado en CUP y «pasar a entrega» con
        entrega parcial -> original 'consolidada' + heredada con el faltante."""
        orden = self.orden_en_destino()
        self.como(self.holguin)
        arroz = orden.combo.items.first()
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': arroz.id, 'comprado': True, 'precio_compra_cup': '5000'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        r = self.pasar(orden, entrega_parcial=True)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        return orden, r.data

    def test_checklist_en_cup_guarda_cup_sin_conversion(self):
        """La compra se registra en CUP tal cual; NO se convierte a USD
        (la conversión USD↔CUP es exclusiva de las remesas entregadas en
        moneda nacional)."""
        orden = self.orden_en_destino()
        self.como(self.holguin)
        arroz = orden.combo.items.first()          # 5 lb de Arroz
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': arroz.id, 'comprado': True, 'precio_compra_cup': '3600'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        arroz.refresh_from_db()
        self.assertEqual(arroz.precio_compra_cup, Decimal('3600.00'))
        self.assertIsNone(arroz.precio_compra_usd)   # sin conversión

        # Al completar el checklist la orden NO se consolida sola: sigue
        # «pagada» (en «Combos por Comprar») hasta «Pasar a Entrega»
        aceite = orden.combo.items.last()
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': aceite.id, 'comprado': True, 'precio_compra_cup': '720'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'pagada')
        self.assertTrue(r.data['orden']['checklist_completo'])

        # Solo al pulsar «Pasar a Entrega» se consolida, con el costo total
        # calculado SOLO en CUP (sin conversión)
        r = self.pasar(orden)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'consolidada')
        self.assertEqual(Decimal(r.data['orden']['costo_compra_cup']),
                         Decimal('3600.00') * 5 + Decimal('720.00'))
        self.assertIsNone(r.data['orden']['costo_compra_usd'])  # sin conversión

    def test_requiere_entrega_parcial_cuando_hay_faltantes(self):
        orden = self.orden_en_destino()
        self.como(self.holguin)
        arroz = orden.combo.items.first()
        self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': arroz.id, 'comprado': True, 'precio_compra_cup': '5000'},
            format='json')

        # Sin entrega parcial y con faltantes -> 400 con los nombres
        r = self.pasar(orden)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Aceite vegetal', r.data['error'])
        self.assertIn('Entrega parcial', r.data['error'])

        # Sin NINGÚN producto marcado -> 400 aunque la casilla esté activa
        # (combo aparte: el checklist se guarda en los items del combo)
        combo2 = Combo.objects.create(nombre='Combo Sin Marcar',
                                      precio_usd=Decimal('12.00'),
                                      creado_por=self.admin)
        ComboItem.objects.create(combo=combo2, nombre='Frijol', cantidad=2)
        self.como(self.empleado)
        r2 = self.crear_orden(combo=combo2)
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED, r2.data)
        orden2_id = r2.data['orden']['id']
        self.client.post(f'/api/combos/ordenes/{orden2_id}/confirmar-pago/',
                         {'metodo_pago': 'zelle'}, format='json')
        self.como(self.holguin)
        r = self.pasar(OrdenCombo.objects.get(id=orden2_id),
                       entrega_parcial=True)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('al menos un producto', r.data['error'])

    def test_pasar_a_entrega_solo_personal_de_compra(self):
        orden = self.orden_en_destino()
        arroz = orden.combo.items.first()

        # Mensajero y Miami no pasan a entrega (solo Holguín y admin)
        for user in (self.mensajero, self.empleado):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.pasar(orden, entrega_parcial=True)
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        # Completar el checklist NO consolida: el paso se hace UNA sola vez
        # al pulsar «Pasar a Entrega»; repetirlo devuelve 409
        self.como(self.holguin)
        self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': arroz.id, 'comprado': True, 'precio_compra_cup': '5000'},
            format='json')
        self.client.post(
            f'/api/combos/ordenes/{orden.id}/checklist/',
            {'item_id': orden.combo.items.last().id, 'en_almacen': True},
            format='json')
        orden.refresh_from_db()
        self.assertEqual(orden.estado, 'pagada')   # sigue en «por comprar»
        r = self.pasar(orden, entrega_parcial=True)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        r = self.pasar(orden, entrega_parcial=True)
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)

    def test_entrega_parcial_crea_heredada_solo_con_faltantes(self):
        orden, data = self._escenario_parcial()
        heredada = data['heredada']

        # El original pasa a «Combos» (Pendiente de Entrega)
        self.assertEqual(data['orden']['estado'], 'consolidada')
        # La heredada toma el código del original con sufijo -1
        self.assertEqual(heredada['codigo'], f"{orden.codigo}-1")
        self.assertEqual(heredada['estado'], 'pagada')
        self.assertTrue(heredada['es_heredada'])
        self.assertEqual(heredada['heredada_de']['codigo'], orden.codigo)
        # No es una venta nueva
        self.assertEqual(Decimal(heredada['precio_usd']), Decimal('0.00'))
        # Solo arrastra el producto que faltaba
        nombres = [i['nombre'] for i in heredada['combo']['items']]
        self.assertEqual(nombres, ['Aceite vegetal'])
        self.assertFalse(heredada['checklist_completo'])

        # Costos del original: 5 lb de Arroz a 5000 CUP la libra
        self.assertEqual(Decimal(data['orden']['costo_compra_cup']),
                         Decimal('25000.00'))

        # La cola queda repartida: original en «Combos» y
        # heredada en «Combos por Comprar»
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertIn(orden.id, [o['id'] for o in r.data['por_entregar']])
        heredada_id = OrdenCombo.objects.get(
            codigo=f'{orden.codigo}-1').id
        self.assertIn(heredada_id, [o['id'] for o in r.data['por_comprar']])

        # Y se notifica a Holguín y mensajeros el faltante
        self.assertTrue(Notificacion.objects.filter(
            datos__orden_id=heredada_id,
            titulo__contains='faltan',
        ).exists())

    def test_heredada_compra_entrega_y_cierra_el_original(self):
        orden, data = self._escenario_parcial()
        heredada_id = data['heredada']['id']

        # 1) El original se entrega PARCIAL (foto + faltante en observación)
        r = self.client.post(
            f'/api/combos/ordenes/{orden.id}/entregar/',
            {'foto': foto_constancia(), 'observacion': 'Falta aceite'},
            format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'entregada_parcial')

        # 2) La heredada: se compra su único producto; NO se consolida sola
        r = self.client.post(
            f'/api/combos/ordenes/{heredada_id}/checklist/',
            {'item_id': 0, 'comprado': True, 'precio_compra_cup': '3000'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'pagada')

        # …y solo al pulsar «Pasar a Entrega» pasa a «Combos» con su costo
        r = self.pasar(OrdenCombo.objects.get(id=heredada_id))
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'consolidada')
        self.assertEqual(Decimal(r.data['orden']['costo_compra_cup']),
                         Decimal('3000.00'))

        # 3) Se entrega COMPLETA (sin observación: todo su checklist listo)
        r = self.client.post(
            f'/api/combos/ordenes/{heredada_id}/entregar/',
            {'foto': foto_constancia()}, format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(r.data['orden']['estado'], 'entregada')

        # 4) El original queda COMPLETADO (ya se entregó todo el combo)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, 'entregada')
        self.assertIn('COMPLETADO con la entrega de', orden.observacion_entrega)

        # 5) Aviso a quien confirmó el pago original
        self.assertTrue(Notificacion.objects.filter(
            usuario=self.empleado,
            datos__orden_id=orden.id,
            titulo__icontains='completado',
        ).exists())

        # La cola de destino queda vacía
        r = self.client.get('/api/combos/ordenes/pendientes/')
        self.assertEqual(r.data['total_por_comprar'], 0)
        self.assertEqual(r.data['total_por_entregar'], 0)

    def test_checklist_heredada_valida_indice(self):
        orden, data = self._escenario_parcial()
        r = self.client.post(
            f"/api/combos/ordenes/{data['heredada']['id']}/checklist/",
            {'item_id': 5, 'comprado': True, 'precio_compra_cup': '3000'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_generar_codigo_ignora_las_heredadas(self):
        """El sufijo de la heredada (COM-2026-0002-1) no altera la secuencia
        de los códigos base (la siguiente orden sigue siendo COM-2026-0003)."""
        from django.utils import timezone as tz
        year = tz.now().year
        for n in (1, 2):
            OrdenCombo.objects.create(
                codigo=f'COM-{year}-{n:04d}', combo=self.combo,
                cliente=self.cliente, destinatario=self.destinatario,
                precio_usd=Decimal('45.00'), estado='pagada')
        OrdenCombo.objects.create(
            codigo=f'COM-{year}-0002-1', combo=self.combo,
            cliente=self.cliente, destinatario=self.destinatario,
            precio_usd=Decimal('0.00'), estado='pagada')

        self.como(self.empleado)
        r = self.crear_orden()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data['orden']['codigo'], f'COM-{year}-0003')

    def test_notificacion_diaria_de_faltantes_no_se_duplica(self):
        from apps.combos.services import notificar_productos_pendientes
        orden, data = self._escenario_parcial()

        # 1ª llamada del día: avisa del faltante de la heredada
        creadas = notificar_productos_pendientes()
        self.assertGreaterEqual(creadas, 1)
        self.assertTrue(Notificacion.objects.filter(
            datos__orden_id=data['heredada']['id'],
            titulo__contains='por comprar',
        ).exists())

        # 2ª llamada el MISMO día: no duplica (máximo una por orden al día)
        self.assertEqual(notificar_productos_pendientes(), 0)

    def test_command_notificar_combos_pendientes(self):
        from django.core.management import call_command
        orden, data = self._escenario_parcial()
        salida = io.StringIO()
        call_command('notificar_combos_pendientes', stdout=salida)
        self.assertIn('Notificaciones de combos pendientes creadas:',
                      salida.getvalue())


# ======================================================================
# EDICIÓN POR ORDEN: copia «X Personalizado» para UN cliente
# ======================================================================
class EdicionComboPorOrdenTests(BaseCombosTestCase):
    URL = '/api/combos/ordenes/{id}/editar-combo/'

    def _editar(self, orden, usuario=None, datos=None):
        self.como(usuario or self.admin)
        return self.client.put(
            self.URL.format(id=orden.id),
            datos or {
                'precio_usd': '50.00',
                'items': [
                    {'nombre': 'Arroz', 'cantidad': 10, 'unidad': 'lb'},
                    {'nombre': 'Atún en lata', 'cantidad': 6, 'unidad': 'lata'},
                ],
            }, format='json')

    def test_crea_copia_personalizada_y_no_toca_el_original(self):
        self.como(self.empleado)
        orden = self.orden_en_destino()
        original_id = self.combo.id

        r = self._editar(orden)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

        orden.refresh_from_db()
        copia = orden.combo
        self.assertNotEqual(copia.id, original_id)
        self.assertEqual(copia.combo_padre_id, original_id)
        self.assertEqual(copia.nombre, 'Cesta Familiar Personalizado')
        self.assertTrue(orden.combo_personalizado)

        # El combo original queda EXACTAMENTE como estaba
        original = Combo.objects.get(id=original_id)
        self.assertEqual(original.nombre, 'Cesta Familiar')
        self.assertEqual(original.precio_usd, Decimal('45.00'))
        self.assertEqual(
            [(i.nombre, i.cantidad) for i in original.items.all()],
            [('Arroz', 5), ('Aceite vegetal', 1)])

        # La copia lleva la composición editada
        self.assertEqual(
            [(i.nombre, i.cantidad) for i in copia.items.all()],
            [('Arroz', 10), ('Atún en lata', 6)])
        self.assertEqual(copia.precio_usd, Decimal('50.00'))

        # El nombre mostrado NO duplica el sufijo «Personalizado»
        self.assertEqual(r.data['orden']['combo']['nombre_display'],
                         'Cesta Familiar Personalizado')

    def test_el_catalogo_no_muestra_la_copia(self):
        self.como(self.empleado)
        orden = self.orden_en_destino()
        self._editar(orden)

        self.como(self.admin)
        r = self.client.get('/api/combos/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        nombres = [c['nombre'] for c in r.data['resultados']]
        self.assertIn('Cesta Familiar', nombres)
        self.assertNotIn('Cesta Familiar Personalizado', nombres)

    def test_las_demas_ordenes_quedan_como_estaban(self):
        self.como(self.empleado)
        otra = self.orden_en_destino()
        self.como(self.empleado)
        orden = self.orden_en_destino()

        r = self._editar(orden)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

        otra.refresh_from_db()
        self.assertEqual(otra.combo_id, self.combo.id)
        self.assertFalse(otra.combo_personalizado)

    def test_segunda_edicion_reutiliza_la_misma_copia(self):
        self.como(self.empleado)
        orden = self.orden_en_destino()

        r = self._editar(orden)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        r = self._editar(orden, datos={'precio_usd': '55.00'})
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

        self.assertEqual(
            Combo.objects.filter(combo_padre=self.combo).count(), 1)
        orden.refresh_from_db()
        self.assertEqual(orden.combo.precio_usd, Decimal('55.00'))
        # El nombre base del formulario no pisa la copia (unique del catálogo)
        self.assertEqual(orden.combo.nombre, 'Cesta Familiar Personalizado')

    def test_solo_admin_y_supervisor_editan(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                self.como(self.empleado)
                orden = self.orden_en_destino()
                r = self._editar(orden, usuario=user)
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
                orden.refresh_from_db()
                self.assertEqual(orden.combo_id, self.combo.id)

    def test_acepta_items_como_string_json_multipart(self):
        """Con foto promocional el formulario envía multipart y los items
        llegan como string JSON: deben parsearse, no ignorarse."""
        self.como(self.empleado)
        orden = self.orden_en_destino()
        self.como(self.admin)
        r = self.client.put(
            self.URL.format(id=orden.id),
            {'precio_usd': '60.00',
             'items': json.dumps([{'nombre': 'Azúcar', 'cantidad': 4,
                                   'unidad': 'lb'}])},
            format='multipart')
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        orden.refresh_from_db()
        self.assertEqual(
            [(i.nombre, i.cantidad) for i in orden.combo.items.all()],
            [('Azúcar', 4)])

    def test_orden_entregada_o_cancelada_no_se_edita(self):
        self.como(self.empleado)
        orden = self.orden_en_destino()
        OrdenCombo.objects.filter(id=orden.id).update(estado='entregada')
        r = self._editar(orden)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        orden.refresh_from_db()
        self.assertEqual(orden.combo_id, self.combo.id)
