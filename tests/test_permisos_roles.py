"""
tests/test_permisos_roles.py
Ubicación: Miami305/tests/test_permisos_roles.py

DESCRIPCIÓN:
Pruebas automatizadas del control de acceso por rol en la API.

Cubre los cuatro recursos sensibles:
  - Paquetes      (/api/paquetes/)            ViewSet DRF con IsMiamiOrReadOnly
  - Destinatarios (/api/destinatarios/)       vistas función con comprobaciones manuales
  - Categorías    (/api/categorias/)          solo admin/supervisor escriben
  - Usuarios      (/api/users/usuarios/)      solo admin/supervisor (@requiere_rol)

Además verifica que los ROLES ADICIONALES (roles_extra) se tengan en cuenta:
un usuario puede ser, p. ej., 'holguin' + 'mensajero', o 'mensajero' + 'admin'.

NOTA TÉCNICA:
force_authenticate() de DRF solo autentica vistas DRF (inyecta
`request._force_auth_user`, que el Request de DRF consume). Las vistas son
function-based Django normales, así que aquí se usa `client.force_login()`
(autenticación por sesión), que funciona para ambos tipos de vista.
"""
import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import Categoria, Cliente, Destinatario, Paquete

User = get_user_model()

PASSWORD = 'testpass123'


def nombre_valido(user):
    """Convierte un username en texto apto para el validador de nombres."""
    return user.username.replace('_', ' ').replace('-', ' ')


class BasePermisosTestCase(APITestCase):
    """Usuarios por rol + datos mínimos compartidos por las pruebas."""

    @classmethod
    def setUpTestData(cls):
        # ------------------------------------------------------------------
        # Un usuario por rol
        # ------------------------------------------------------------------
        cls.admin = User.objects.create_user(
            username='rol_admin', password=PASSWORD, rol='admin')
        cls.supervisor = User.objects.create_user(
            username='rol_supervisor', password=PASSWORD, rol='supervisor')
        cls.empleado = User.objects.create_user(
            username='rol_empleado', password=PASSWORD, rol='empleado')
        cls.holguin = User.objects.create_user(
            username='rol_holguin', password=PASSWORD, rol='holguin')
        cls.mensajero = User.objects.create_user(
            username='rol_mensajero', password=PASSWORD, rol='mensajero')
        # Doble rol: Holguín que también reparte
        cls.holguin_mensajero = User.objects.create_user(
            username='rol_doble', password=PASSWORD, rol='holguin',
            roles_extra=['mensajero'])
        # Un mensajero que además es admin por rol adicional
        cls.mensajero_admin = User.objects.create_user(
            username='rol_mensajero_admin', password=PASSWORD, rol='mensajero',
            roles_extra=['admin'])
        cls.superuser = User.objects.create_superuser(
            username='rol_root', password=PASSWORD, email='root@example.com')
        # Usuario sin roles relevantes, usado como objetivo del CRUD de usuarios
        cls.objetivo = User.objects.create_user(
            username='rol_objetivo', password=PASSWORD, rol='empleado')

        # ------------------------------------------------------------------
        # Datos de negocio
        # ------------------------------------------------------------------
        cls.cliente = Cliente.objects.create(
            nombre_completo='Juan Pérez Pérez',
            domicilio='Calle 1 #234',
            telefono='3055551234',
        )
        cls.destinatario = Destinatario.objects.create(
            cliente=cls.cliente,
            nombre_completo='María García García',
            domicilio_exacto='Calle 2 #345',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono='53556701',
            # Se pasan explícitas: el default flotante del modelo no supera
            # la validación de decimales de full_clean().
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )
        cls.categoria = Categoria.objects.create(
            nombre='Categoría Prueba', precio_por_kg=Decimal('6.00'))

        cls.paquete = Paquete.objects.create(
            cliente=cls.cliente,
            destinatario=cls.destinatario,
            codigo_seguimiento='PKG-TEST-0001',
            descripcion='Paquete de prueba',
            pesos_categoria={str(cls.categoria.id): '2.0'},
            peso_total_kg=Decimal('2.00'),
            tarifa=Decimal('10.00'),
            estado='recibido',
            creado_por=cls.admin,
        )

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def como(self, user):
        """Autentica al cliente de pruebas como `user` (sesión)."""
        self.client.force_login(user)
        return self.client

    def anonimo(self):
        self.client.logout()
        return self.client

    def datos_destinatario(self, **extra):
        datos = {
            'cliente_id': self.cliente.id,
            'nombre_completo': 'Ana López López',
            'domicilio_exacto': 'Calle 9 #111',
            'provincia': 'HOL',
            'municipio': 'HLG',
            'reparto': 'VAL',
            'telefono': '53556702',
        }
        datos.update(extra)
        return datos

    def crear_destinatario(self, nombre, telefono):
        return Destinatario.objects.create(
            cliente=self.cliente,
            nombre_completo=nombre,
            domicilio_exacto='Calle 5 #100',
            provincia='HOL',
            municipio='HLG',
            reparto='VAL',
            telefono=telefono,
            latitud=Decimal('20.88691871'),
            longitud=Decimal('-76.25923043'),
        )

    def datos_paquete(self):
        return {
            'cliente_id': self.cliente.id,
            'destinatario_id': self.destinatario.id,
            'descripcion': 'Paquete nuevo de prueba',
            'pesos_categoria': {str(self.categoria.id): '2.5'},
        }


# ======================================================================
# PAQUETES
# ======================================================================
class PaquetesPermisosTests(BasePermisosTestCase):
    """GET lo puede todo el personal; escribir solo Miami (o superusuario)."""

    URL = '/api/paquetes/'

    def test_listado_permite_a_todo_el_personal(self):
        for user in (self.admin, self.supervisor, self.empleado,
                     self.holguin, self.mensajero, self.holguin_mensajero,
                     self.mensajero_admin, self.superuser):
            with self.subTest(usuario=user.username):
                self.como(user)
                r = self.client.get(self.URL)
                self.assertEqual(r.status_code, status.HTTP_200_OK)
                self.assertIn('results', r.data)

    def test_detalle_permite_a_todo_el_personal(self):
        self.como(self.holguin)
        r = self.client.get(f'{self.URL}{self.paquete.id}/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_crear_solo_miami(self):
        miami = (self.admin, self.supervisor, self.empleado,
                 self.mensajero_admin, self.superuser)
        no_miami = (self.holguin, self.mensajero, self.holguin_mensajero)

        for user in no_miami:
            with self.subTest(rol=user.username, accion='crear'):
                self.como(user)
                r = self.client.post(self.URL, self.datos_paquete(), format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in miami:
            with self.subTest(rol=user.username, accion='crear'):
                self.como(user)
                r = self.client.post(self.URL, self.datos_paquete(), format='json')
                self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_editar_solo_miami(self):
        for user in (self.holguin, self.mensajero, self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.put(
                    f'{self.URL}{self.paquete.id}/',
                    {'descripcion': 'intento no autorizado'}, format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.empleado)
        r = self.client.put(
            f'{self.URL}{self.paquete.id}/',
            {'descripcion': 'actualizado por Miami'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_eliminar_solo_miami(self):
        for user in (self.holguin, self.mensajero, self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.delete(f'{self.URL}{self.paquete.id}/')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.admin)
        r = self.client.delete(f'{self.URL}{self.paquete.id}/')
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)

    def test_consolidar_solo_miami(self):
        url = f'{self.URL}consolidar/'
        for user in (self.holguin, self.mensajero, self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(url, {'paquete_ids': [self.paquete.id]},
                                     format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonimo_no_puede_leer(self):
        self.anonimo()
        r = self.client.get(self.URL)
        self.assertIn(r.status_code,
                      (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))


# ======================================================================
# DESTINATARIOS
# ======================================================================
class DestinatariosPermisosTests(BasePermisosTestCase):
    """
    GET abierto al personal; crear solo Miami; editar todo el personal;
    eliminar solo admin/supervisor.
    """

    URL = '/api/destinatarios/'

    def test_leer_permite_a_todo_el_personal(self):
        for user in (self.admin, self.empleado, self.holguin,
                     self.mensajero, self.holguin_mensajero):
            with self.subTest(usuario=user.username):
                self.como(user)
                r = self.client.get(self.URL)
                self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_crear_solo_miami(self):
        miami = (self.admin, self.supervisor, self.empleado,
                 self.mensajero_admin, self.superuser)
        no_miami = (self.holguin, self.mensajero, self.holguin_mensajero)

        for user in no_miami:
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(self.URL, self.datos_destinatario(),
                                     format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in miami:
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    self.URL,
                    self.datos_destinatario(
                        nombre_completo=f'Nombre {nombre_valido(user)} Test'),
                    format='json')
                self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_crear_anonimo_da_403(self):
        self.anonimo()
        r = self.client.post(self.URL, self.datos_destinatario(), format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_editar_permite_a_todo_el_personal(self):
        for user in (self.empleado, self.holguin, self.mensajero,
                     self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.put(
                    f'{self.URL}{self.destinatario.id}/',
                    {'referencias': f'Editado por {user.username}'},
                    format='json')
                self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_editar_anonimo_da_403(self):
        self.anonimo()
        r = self.client.put(
            f'{self.URL}{self.destinatario.id}/',
            {'referencias': 'sin sesión'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_eliminar_solo_admin(self):
        # No admin: sigue existiendo
        for user in (self.empleado, self.holguin, self.mensajero,
                     self.holguin_mensajero):
            with self.subTest(rol=user.username):
                victim = self.crear_destinatario(
                    f'Borrable {nombre_valido(user)} Test', '53556703')
                self.como(user)
                r = self.client.delete(f'{self.URL}{victim.id}/')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
                self.assertTrue(Destinatario.objects.filter(id=victim.id).exists())

        # Admin y supervisor: pueden eliminar
        for user in (self.admin, self.supervisor):
            with self.subTest(rol=user.username):
                victim = self.crear_destinatario(
                    f'Borrable {nombre_valido(user)} Test', '53556704')
                self.como(user)
                r = self.client.delete(f'{self.URL}{victim.id}/')
                self.assertEqual(r.status_code, status.HTTP_200_OK)
                self.assertFalse(Destinatario.objects.filter(id=victim.id).exists())


# ======================================================================
# CATEGORÍAS
# ======================================================================
class CategoriasPermisosTests(BasePermisosTestCase):
    """Leer: todo el personal. Escribir: solo admin/supervisor."""

    URL = '/api/categorias/'

    def test_leer_permite_a_todo_el_personal(self):
        for user in (self.admin, self.empleado, self.holguin,
                     self.mensajero, self.holguin_mensajero):
            with self.subTest(usuario=user.username):
                self.como(user)
                r = self.client.get(self.URL)
                self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_crear_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero,
                     self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    self.URL,
                    {'nombre': f'Categoria {user.username}', 'precio_por_kg': 6},
                    format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in (self.admin, self.supervisor, self.mensajero_admin,
                     self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    self.URL,
                    {'nombre': f'Categoria {user.username}', 'precio_por_kg': 6},
                    format='json')
                self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_editar_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.put(
                    f'{self.URL}{self.categoria.id}/',
                    {'precio_por_kg': 99}, format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.admin)
        r = self.client.put(
            f'{self.URL}{self.categoria.id}/',
            {'precio_por_kg': 7.5}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_eliminar_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                victim = Categoria.objects.create(
                    nombre=f'Cat {user.username}', precio_por_kg=5)
                self.como(user)
                r = self.client.delete(f'{self.URL}{victim.id}/')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
                self.assertTrue(Categoria.objects.filter(id=victim.id).exists())

        victim = Categoria.objects.create(nombre='Cat borrable', precio_por_kg=5)
        self.como(self.admin)
        r = self.client.delete(f'{self.URL}{victim.id}/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertFalse(Categoria.objects.filter(id=victim.id).exists())

    def test_clasificador_solo_admin(self):
        url = f'{self.URL}clasificar/'
        cuerpo = {'texto': '2 LATAS DE ATUN'}

        self.como(self.holguin)
        r = self.client.post(url, cuerpo, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.admin)
        r = self.client.post(url, cuerpo, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn('resultados', json.loads(r.content))


# ======================================================================
# USUARIOS
# ======================================================================
class UsuariosPermisosTests(BasePermisosTestCase):
    """Todo el CRUD de usuarios está reservado a admin/supervisor."""

    URL = '/api/users/usuarios/'

    def test_listar_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero,
                     self.holguin_mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.get(self.URL)
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        for user in (self.admin, self.supervisor, self.mensajero_admin,
                     self.superuser):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.get(self.URL)
                self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_listar_anonimo_da_403(self):
        self.anonimo()
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_crear_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.post(
                    self.URL,
                    {'username': f'creado_{user.username}',
                     'password': 'secret123', 'rol': 'empleado'},
                    format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.admin)
        r = self.client.post(
            self.URL,
            {'username': 'creado_admin', 'password': 'secret123', 'rol': 'empleado'},
            format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_editar_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                self.como(user)
                r = self.client.put(
                    f'{self.URL}{self.objetivo.id}/',
                    {'first_name': 'X'}, format='json')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.como(self.supervisor)
        r = self.client.put(
            f'{self.URL}{self.objetivo.id}/',
            {'first_name': 'Ana'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_eliminar_solo_admin(self):
        for user in (self.empleado, self.holguin, self.mensajero):
            with self.subTest(rol=user.username):
                victim = User.objects.create_user(
                    username=f'victima_{user.username}', password=PASSWORD,
                    rol='empleado')
                self.como(user)
                r = self.client.delete(f'{self.URL}{victim.id}/')
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
                self.assertTrue(User.objects.filter(id=victim.id).exists())

        victim = User.objects.create_user(
            username='victima_admin', password=PASSWORD, rol='empleado')
        self.como(self.admin)
        r = self.client.delete(f'{self.URL}{victim.id}/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(id=victim.id).exists())


# ======================================================================
# ROLES ADICIONALES (roles_extra)
# ======================================================================
class RolesExtraPermisosTests(BasePermisosTestCase):
    """
    Los roles adicionales deben sumar privilegios: un usuario puede ser
    Holguín + mensajero, o mensajero + admin.
    """

    def test_doble_rol_holguin_mensajero(self):
        # Puede editar destinatarios (ambos roles están en ROLES_TODOS)...
        self.como(self.holguin_mensajero)
        r = self.client.put(
            f'/api/destinatarios/{self.destinatario.id}/',
            {'referencias': 'doble rol'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        # ...pero NO crear destinatarios (ninguno de sus roles es de Miami)
        r = self.client.post('/api/destinatarios/', self.datos_destinatario(),
                             format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_rol_extra_admin_otorga_permisos_de_admin(self):
        self.como(self.mensajero_admin)
        # Puede gestionar usuarios y categorías, y crear paquetes,
        # aunque su rol principal sea 'mensajero'.
        r = self.client.get('/api/users/usuarios/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        r = self.client.post('/api/categorias/',
                             {'nombre': 'Extra Admin', 'precio_por_kg': 6},
                             format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

        r = self.client.post('/api/paquetes/', self.datos_paquete(), format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)


# ======================================================================
# ACCESO ANÓNIMO (retirada de @csrf_exempt en la API CRUD)
# ======================================================================
class AccesoAnonimoTests(BasePermisosTestCase):
    """Sin sesión, toda la API responde 403 (antes había GET/POST abiertos)."""

    def test_categorias_y_provincias_exigen_sesion(self):
        self.anonimo()
        for url in ('/api/categorias/', '/api/categorias/activas/',
                    '/api/provincias/'):
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_clasificador_y_siembra_exigen_sesion(self):
        self.anonimo()
        r = self.client.post('/api/categorias/clasificar/',
                             {'texto': '2 LATAS DE ATUN'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        r = self.client.post('/api/provincias/sembrar/', {}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_destinatarios_y_gpx_exigen_sesion(self):
        self.anonimo()
        r = self.client.get('/api/destinatarios/')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        r = self.client.get('/api/destinatarios/gpx/')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
