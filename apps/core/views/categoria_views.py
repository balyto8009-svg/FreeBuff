"""
apps/core/views/categoria_views.py
Ubicación: Miami305/apps/core/views/categoria_views.py

DESCRIPCIÓN:
Vistas para la gestión de Categorías (precio por kg) y Provincias
(costo de envío fijo). La lectura es para todo el personal; la escritura
es exclusiva de administradores y supervisores.

NOTA: los montos definidos aquí son los que usa services/tarifa_service.py
para calcular la tarifa de cada paquete.
"""
import json
import logging
import re
import unicodedata

from django.core.exceptions import ValidationError
from django.http import JsonResponse

from apps.core.models import Categoria, Paquete, Provincia
from apps.core.permissions.roles import (
    tiene_rol, requiere_rol, ROLES_ADMIN, ROLES_TODOS,
)
from importador.clasificador import PALABRAS_POR_CATEGORIA

logger = logging.getLogger(__name__)


def _clave_categoria(nombre):
    """
    Clave de comparación de nombres de categoría: sin tildes, sin espacios
    repetidos y sin la «s» final. Así «Miscelanea» y «Miscelaneas» (o
    «Electrodomesticos» y «Electrodomésticos») se detectan como duplicados al
    crear o renombrar y no vuelven a aparecer categorías equivalentes.
    """
    base = unicodedata.normalize('NFD', str(nombre or '').strip().lower())
    base = ''.join(c for c in base if unicodedata.category(c) != 'Mn')
    base = ' '.join(base.split())
    return base[:-1] if base.endswith('s') else base


def _nombre_equivalente_existe(nombre, excluir_id=None):
    """True si ya hay una categoría con un nombre equivalente al indicado."""
    clave = _clave_categoria(nombre)
    qs = Categoria.objects.all()
    if excluir_id is not None:
        qs = qs.exclude(id=excluir_id)
    return any(_clave_categoria(c.nombre) == clave for c in qs)


def _normalizar_palabras(valor):
    """
    Normaliza las palabras clave a una lista de términos en minúsculas.
    Acepta una lista o una cadena separada por comas / saltos de línea.
    Devuelve None si el formato es inválido.
    """
    if valor is None:
        return []
    if isinstance(valor, str):
        valor = re.split(r"[,\n;]", valor)
    if not isinstance(valor, (list, tuple)):
        return None
    limpias = []
    for p in valor:
        t = str(p).strip().lower()
        if t and t not in limpias:
            limpias.append(t)
    return limpias


def _categoria_json(c):
    propias = list(c.palabras_clave or [])
    return {
        'id': c.id,
        'nombre': c.nombre,
        'precio_por_kg': str(c.precio_por_kg),
        'activo': c.activo,
        'palabras_clave': propias,
        # Lo que el clasificador usará realmente: lo propio o, si está vacío,
        # las palabras por defecto para el nombre de la categoría.
        'palabras_clave_efectivas': propias or list(PALABRAS_POR_CATEGORIA.get(c.nombre, [])),
    }


def _provincia_json(p):
    return {
        'id': p.id,
        'codigo': p.codigo,
        'nombre': p.get_codigo_display(),
        'costo_envio': str(p.costo_envio),
        'activo': p.activo,
    }


# Catálogo activo para el modal de nuevo paquete: todo el personal (su
# contenido ya es legible vía GET /api/categorias/).
@requiere_rol(*ROLES_TODOS)
def categorias_activas(request):
    """
    API para obtener categorías activas (usada por el modal de nuevo paquete).
    """
    try:
        categorias = Categoria.objects.filter(activo=True).order_by('nombre')
        return JsonResponse([_categoria_json(c) for c in categorias], safe=False)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# ==========================================
# CATEGORÍAS (escritura: solo admin/supervisor)
# ==========================================

@requiere_rol(*ROLES_TODOS)
def categorias_list_create(request):
    """
    GET  /api/categorias/   → lista completa (activas e inactivas): todo el
                             personal; las tarifas son datos de negocio
    POST /api/categorias/   → crear (solo admin/supervisor, guard por método)
    """
    if request.method == 'GET':
        categorias = Categoria.objects.all().order_by('nombre')
        return JsonResponse([_categoria_json(c) for c in categorias], safe=False)

    if request.method == 'POST':
        # Solo admin/supervisor (el decorador exige sesión; el rol, este guard)
        user = getattr(request, 'user', None)
        if not (user.is_superuser or tiene_rol(user, *ROLES_ADMIN)):
            return JsonResponse({'error': 'Solo un administrador puede crear categorías'}, status=403)

        try:
            data = json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)

        nombre = (data.get('nombre') or '').strip()
        if not nombre:
            return JsonResponse({'error': 'El nombre es obligatorio'}, status=400)

        try:
            precio = round(float(data.get('precio_por_kg') or 0), 2)
        except (TypeError, ValueError):
            return JsonResponse({'error': 'precio_por_kg inválido'}, status=400)
        if precio < 0:
            return JsonResponse({'error': 'El precio no puede ser negativo'}, status=400)

        if _nombre_equivalente_existe(nombre):
            return JsonResponse(
                {'error': 'Ya existe una categoría con ese nombre (o uno '
                          'equivalente, p. ej. «Miscelanea» y «Miscelaneas»)'},
                status=400)

        palabras = _normalizar_palabras(data.get('palabras_clave'))
        if palabras is None:
            return JsonResponse({'error': 'palabras_clave debe ser una lista o texto'}, status=400)

        categoria = Categoria.objects.create(
            nombre=nombre, precio_por_kg=precio, palabras_clave=palabras)
        return JsonResponse(_categoria_json(categoria), status=201)

    return JsonResponse({'error': 'Método no permitido'}, status=405)


@requiere_rol(*ROLES_ADMIN)
def clasificar_preview(request):
    """
    POST /api/categorias/clasificar/
    Clasifica un texto de ejemplo con las palabras clave ACTUALES (las
    configuradas en cada categoría). Body: {"texto": "1 arroz\n2 queso"}
    Devuelve [{linea, articulo, categoria}] para la vista previa en Configuración.
    """
    try:
        data = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON inválido'}, status=400)

    from importador.clasificador import clasificar_producto, palabras_efectivas
    mapa = palabras_efectivas()

    resultados = []
    for linea in (data.get('texto') or '').splitlines():
        # Quita la cantidad inicial ("2 LATAS DE ATUN" -> "LATAS DE ATUN")
        limpia = re.sub(r'^\s*\d+\s*[-.)]?\s*', '', linea).strip()
        if not limpia:
            continue
        resultados.append({
            'linea': linea.strip(),
            'articulo': limpia,
            'categoria': clasificar_producto(limpia, mapa),
        })
    return JsonResponse({'resultados': resultados})


@requiere_rol(*ROLES_ADMIN)
def categoria_detail(request, categoria_id):
    """
    PUT/PATCH /api/categorias/<id>/  → editar (solo admin/supervisor)
    DELETE    /api/categorias/<id>/  → desactivar (solo admin/supervisor)
    """
    try:
        categoria = Categoria.objects.get(id=categoria_id)
    except Categoria.DoesNotExist:
        return JsonResponse({'error': 'Categoría no encontrada'}, status=404)

    if request.method in ('PUT', 'PATCH', 'DELETE') and not (
            request.user.is_superuser or tiene_rol(request.user, *ROLES_ADMIN)):
        return JsonResponse({'error': 'Solo un administrador puede modificar categorías'}, status=403)

    if request.method in ('PUT', 'PATCH'):
        try:
            data = json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)

        if 'nombre' in data:
            nombre = (data['nombre'] or '').strip()
            if not nombre:
                return JsonResponse({'error': 'El nombre es obligatorio'}, status=400)
            if _nombre_equivalente_existe(nombre, excluir_id=categoria.id):
                return JsonResponse(
                    {'error': 'Ya existe una categoría con ese nombre (o uno '
                              'equivalente, p. ej. «Miscelanea» y «Miscelaneas»)'},
                    status=400)
            categoria.nombre = nombre

        if 'precio_por_kg' in data:
            try:
                precio = round(float(data['precio_por_kg']), 2)
            except (TypeError, ValueError):
                return JsonResponse({'error': 'precio_por_kg inválido'}, status=400)
            if precio < 0:
                return JsonResponse({'error': 'El precio no puede ser negativo'}, status=400)
            categoria.precio_por_kg = precio

        if 'activo' in data:
            categoria.activo = bool(data['activo'])

        if 'palabras_clave' in data:
            palabras = _normalizar_palabras(data['palabras_clave'])
            if palabras is None:
                return JsonResponse({'error': 'palabras_clave debe ser una lista o texto'}, status=400)
            categoria.palabras_clave = palabras

        try:
            categoria.full_clean()
            categoria.save()
        except ValidationError as e:
            return JsonResponse({'error': 'Datos inválidos', 'detalle': e.message_dict}, status=400)

        return JsonResponse(_categoria_json(categoria))

    if request.method == 'DELETE':
        # Desactivación suave: las categorías en uso no deben perderse.
        # Los paquetes no tienen FK a Categoria: la relación se guarda en el
        # JSON 'pesos_categoria' con el id de la categoría como clave.
        en_uso = Paquete.objects.filter(
            pesos_categoria__has_key=str(categoria.id)
        ).exists()
        if en_uso:
            categoria.activo = False
            categoria.save()
            return JsonResponse({'success': True, 'desactivada': True,
                                 'detalle': 'Categoría con paquetes asociados: desactivada en lugar de eliminada'})
        categoria.delete()
        return JsonResponse({'success': True})

    return JsonResponse({'error': 'Método no permitido'}, status=405)


# ==========================================
# PROVINCIAS / TARIFAS DE ENVÍO (escritura: solo admin/supervisor)
# ==========================================

@requiere_rol(*ROLES_ADMIN)
def provincias_list(request):
    """
    GET  /api/provincias/   → lista de provincias con su costo de envío
    POST /api/provincias/   → crear (solo admin/supervisor)
    """
    if request.method == 'GET':
        provincias = Provincia.objects.all().order_by('codigo')
        return JsonResponse([_provincia_json(p) for p in provincias], safe=False)

    if request.method == 'POST':
        # Solo admin/supervisor (el decorador exige sesión; el rol, este guard)
        user = getattr(request, 'user', None)
        if not (user.is_superuser or tiene_rol(user, *ROLES_ADMIN)):
            return JsonResponse({'error': 'Solo un administrador puede crear provincias'}, status=403)

        try:
            data = json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)

        codigo = (data.get('codigo') or '').strip().upper()
        codigos_validos = {c for c, _ in Provincia.PROVINCIAS_CUBA}
        if codigo not in codigos_validos:
            return JsonResponse({'error': f'Código de provincia inválido: {codigo}'}, status=400)

        if Provincia.objects.filter(codigo=codigo).exists():
            return JsonResponse({'error': 'Ya existe esa provincia'}, status=400)

        try:
            costo = round(float(data.get('costo_envio') or 0), 2)
        except (TypeError, ValueError):
            return JsonResponse({'error': 'costo_envio inválido'}, status=400)
        if costo < 0:
            return JsonResponse({'error': 'El costo no puede ser negativo'}, status=400)

        provincia = Provincia.objects.create(codigo=codigo, costo_envio=costo)
        return JsonResponse(_provincia_json(provincia), status=201)

    return JsonResponse({'error': 'Método no permitido'}, status=405)


@requiere_rol(*ROLES_ADMIN)
def provincia_detail(request, provincia_id):
    """
    PUT/PATCH /api/provincias/<id>/  → editar costo de envío (solo admin/supervisor)
    DELETE    /api/provincias/<id>/  → desactivar (solo admin/supervisor)
    """
    try:
        provincia = Provincia.objects.get(id=provincia_id)
    except Provincia.DoesNotExist:
        return JsonResponse({'error': 'Provincia no encontrada'}, status=404)

    if request.method in ('PUT', 'PATCH', 'DELETE') and not (
            request.user.is_superuser or tiene_rol(request.user, *ROLES_ADMIN)):
        return JsonResponse({'error': 'Solo un administrador puede modificar tarifas'}, status=403)

    if request.method in ('PUT', 'PATCH'):
        try:
            data = json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)

        if 'costo_envio' in data:
            try:
                costo = round(float(data['costo_envio']), 2)
            except (TypeError, ValueError):
                return JsonResponse({'error': 'costo_envio inválido'}, status=400)
            if costo < 0:
                return JsonResponse({'error': 'El costo no puede ser negativo'}, status=400)
            provincia.costo_envio = costo

        if 'activo' in data:
            provincia.activo = bool(data['activo'])

        provincia.save()
        return JsonResponse(_provincia_json(provincia))

    if request.method == 'DELETE':
        provincia.activo = False
        provincia.save()
        return JsonResponse({'success': True, 'desactivada': True})

    return JsonResponse({'error': 'Método no permitido'}, status=405)


@requiere_rol(*ROLES_ADMIN)
def sembrar_provincias(request):
    """
    POST /api/provincias/sembrar/
    Crea las 16 provincias de Cuba si no existen (solo admin/supervisor).
    """
    creadas = 0
    for codigo, _nombre in Provincia.PROVINCIAS_CUBA:
        _, created = Provincia.objects.get_or_create(codigo=codigo)
        if created:
            creadas += 1
    return JsonResponse({'success': True, 'creadas': creadas})