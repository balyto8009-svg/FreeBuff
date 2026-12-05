"""
apps/combos/views.py
Ubicación: Miami305/apps/combos/views.py

DESCRIPCIÓN:
API del módulo Combos de Alimentos (patrón Remesas):

  GET  /api/combos/                        -> catálogo (activo=1 solo activos)
  POST /api/combos/                        -> crear combo (admin/supervisor)
  PUT/PATCH/DELETE /api/combos/<id>/       -> editar / retirar del catálogo
  GET  /api/combos/ordenes/                -> listado de órdenes (estado, search)
  POST /api/combos/ordenes/                -> registrar orden (Miami)
  GET  /api/combos/ordenes/pendientes/     -> cola de Operaciones Destino
  GET  /api/combos/ordenes/<id>/           -> detalle
  GET  /api/combos/ordenes/<id>/factura/   -> factura PDF de la orden
  POST /api/combos/ordenes/<id>/confirmar-pago/ -> 'pagada' + notifica destino
  POST /api/combos/ordenes/<id>/checklist/  -> marca producto listo (almacén/
                                               compra con precio en CUP, SIN
                                               conversión USD); al completar
                                               todos, la orden pasa a
                                               'consolidada'
  POST /api/combos/ordenes/<id>/pasar-a-entrega/
      -> mueve la orden de «Combos por Comprar» a «Combos» ('consolidada');
         con «entrega_parcial» y faltantes crea la orden HEREDADA
         (COM-2026-0009-1) que queda en «Combos por Comprar» solo con los
         productos pendientes y dispara la notificación diaria de faltantes
  POST /api/combos/ordenes/<id>/entregar/  -> entrega con foto estampada
      (orden 'consolidada' -> 'entregada'; con faltantes ->
       'entregada_parcial'; los faltantes NO se anotan en la observación)
  POST /api/combos/ordenes/<id>/cancelar/  -> cancelación
"""
import json
import logging
from decimal import Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Avg
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.models import Cliente, Destinatario
from apps.core.permissions.roles import ROLES_DESTINO
from apps.notificaciones.services import notificar, notificar_a_roles
from services.marca_agua_service import estampar_constancia

from .models import Combo, ComboItem, OrdenCombo, ProductCombo

logger = logging.getLogger(__name__)

# Personal de Miami que gestiona combos (publica, vende, cobra)
ROLES_GESTION = ('admin', 'supervisor', 'empleado')
# Estados que cuentan como "por entregar" en la cola de destino
ESTADOS_POR_ENTREGAR = ['pagada', 'consolidada', 'entregada_parcial']
# Estados que faltan por COMPRAR en Holguín (pestaña «Combos por Comprar»)
ESTADOS_POR_COMPRAR = ['pagada']
# Estados con la compra COMPLETA, pendientes de entrega (pestaña «Combos»)
ESTADOS_PENDIENTES_ENTREGA = ['consolidada', 'entregada_parcial']
# Solo el personal de Holguín (y administración) REGISTRA LA COMPRA: los
# mensajeros ven las tarjetas de «Combos por Comprar» pero no compran.
ROLES_COMPRA = ('admin', 'supervisor', 'holguin')


def _es_personal_rol(request, roles):
    roles_usuario = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    return request.user.is_superuser or bool(roles_usuario & set(roles))


def _puede_comprar(request):
    """True si el usuario puede registrar compras (personal de Holguín
    y administración; los mensajeros NO compran)."""
    return _es_personal_rol(request, ROLES_COMPRA)


def _nombre_pendiente(p):
    """Nombre de un producto pendiente: ComboItem o dict JSON de heredada."""
    return p.get('nombre') if isinstance(p, dict) else p.nombre


def _texto_pendientes(pendientes):
    """
    Bloque de OBSERVACIÓN cuando faltan productos (entrega parcial):
        Productos pendientes: 6 x Lata de Embutido
				   6 x Atún en lata
    (una línea por producto, con su cantidad). Acepta ComboItem o dicts
    (productos_pendientes de una orden heredada). Cadena vacía si no falta
    nada.
    """
    lineas = []
    for p in pendientes or []:
        nombre = _nombre_pendiente(p)
        if not nombre:
            continue
        try:
            cantidad = int(p.get('cantidad') or 1) if isinstance(p, dict) \
                else int(p.cantidad or 1)
        except (TypeError, ValueError):
            cantidad = 1
        lineas.append(f'{cantidad} x {nombre}')
    if not lineas:
        return ''
    return 'Productos pendientes: ' + '\n\t\t\t\t   '.join(lineas)


def _totales_compra(productos):
    """Costos reales (precio unitario × cantidad) en USD y CUP de los
    productos marcados. Acepta ComboItem o dicts de productos_pendientes."""
    total_usd = Decimal('0')
    total_cup = Decimal('0')
    for p in productos:
        if isinstance(p, dict):
            cantidad = int(p.get('cantidad') or 1)
            usd = Decimal(str(p.get('precio_compra_usd') or 0))
            cup = Decimal(str(p.get('precio_compra_cup') or 0))
        else:
            cantidad = int(p.cantidad or 1)
            usd = p.precio_compra_usd or Decimal('0')
            cup = p.precio_compra_cup or Decimal('0')
        total_usd += usd * cantidad
        total_cup += cup * cantidad
    return total_usd.quantize(Decimal('0.01')), total_cup.quantize(Decimal('0.01'))


def _item_a_pendiente(i):
    """ComboItem sin marcar -> dict con la forma de productos_pendientes
    (para que la orden heredada arrastre solo los faltantes)."""
    return {
        'nombre': i.nombre,
        'cantidad': i.cantidad,
        'unidad': i.unidad,
        'unidad_display': i.get_unidad_display(),
        'nota': i.nota,
        'en_almacen': False,
        'comprado': False,
        'precio_compra_usd': None,
        'precio_compra_cup': None,
    }


def _cerrar_ascendientes(orden):
    """Una orden HEREDADA que completa la entrega cierra la entrega PARCIAL
    de sus ascendientes (original y herederas intermedias) y avisa a quien
    confirmó el pago original."""
    ancestro = orden.heredada_de
    while ancestro:
        if ancestro.estado == 'entregada_parcial':
            ancestro.estado = 'entregada'
            ancestro.observacion_entrega = (
                f'{ancestro.observacion_entrega} '
                f'[COMPLETADO con la entrega de {orden.codigo}]').strip()
            ancestro.save(update_fields=['estado', 'observacion_entrega'])
            if ancestro.confirmada_por:
                notificar(
                    ancestro.confirmada_por,
                    f'✅ Combo {ancestro.combo.nombre} completado ({ancestro.codigo})',
                    f'La orden heredada {orden.codigo} completó la entrega '
                    f'de los productos que faltaban.',
                    tipo='combo', url='/gestion?tab=combos',
                    datos={'orden_id': ancestro.id},
                )
        ancestro = ancestro.heredada_de


def _precios_promedio_por_producto():
    """Promedio de precio de compra (por unidad) de cada producto, sobre el
    HISTORIAL REAL de compras (items marcados `comprado` con precio > 0 en
    órdenes anteriores). Devuelve {'arroz': Decimal('1.25'), ...} con la
    clave en minúsculas para que «Arroz», «arroz» y «ARROZ» coincidan.
    Una única query agregada: barato para llamar en cada listado.
    """
    filas = (
        ComboItem.objects
        .filter(comprado=True, precio_compra_usd__gt=0)
        .values(nombre_minuscula=Lower('nombre'))
        .annotate(promedio=Avg('precio_compra_usd'))
    )
    return {f['nombre_minuscula']: f['promedio'] for f in filas}


def _item_json(i, precios_promedio=None):
    precio_promedio = None
    if precios_promedio:
        precio_promedio = precios_promedio.get((i.nombre or '').strip().lower())
    return {
        'id': i.id,
        'nombre': i.nombre,
        'cantidad': i.cantidad,
        'unidad': i.unidad,
        'unidad_display': i.get_unidad_display(),
        'nota': i.nota,
        'en_almacen': i.en_almacen,
        'comprado': i.comprado,
        'precio_compra_usd': str(i.precio_compra_usd) if i.precio_compra_usd is not None else None,
        'precio_compra_cup': str(i.precio_compra_cup) if i.precio_compra_cup is not None else None,
        'listo': i.listo,
        # Sugerencia de referencia para el checklist de compra: promedio de
        # las compras anteriores del MISMO producto (puede ser None si es
        # nuevo o nunca se compró con precio).
        'precio_sugerido_usd': str(round(precio_promedio, 2)) if precio_promedio is not None else None,
    }


def _combo_json(c, precios_promedio=None):
    return {
        'id': c.id,
        'nombre': c.nombre,
        'descripcion': c.descripcion,
        'precio_usd': str(c.precio_usd),
        'activo': c.activo,
        'foto': c.foto.url if c.foto else None,
        'items': [_item_json(i, precios_promedio) for i in c.items.all()],
        'items_texto': c.items_texto,
        'fecha_creacion': c.fecha_creacion.isoformat(),
    }


def _item_pendiente_json(p, indice, precios_promedio=None):
    """
    Producto PENDIENTE de una orden heredada (diccionario del JSONField
    `productos_pendientes`) con la misma forma que _item_json, para que las
    tarjetas y el modal de compra lo muestren sin cambios de interfaz.
    `id` es el índice dentro de la lista (así el checklist lo marca).
    """
    precio_promedio = None
    if precios_promedio:
        precio_promedio = precios_promedio.get((p.get('nombre') or '').strip().lower())
    return {
        'id': indice,
        'nombre': p.get('nombre') or '',
        'cantidad': p.get('cantidad') or 1,
        'unidad': p.get('unidad') or 'u',
        'unidad_display': p.get('unidad_display') or p.get('unidad') or 'u',
        'nota': p.get('nota') or '',
        'en_almacen': bool(p.get('en_almacen')),
        'comprado': bool(p.get('comprado')),
        'precio_compra_usd': (
            str(p['precio_compra_usd']) if p.get('precio_compra_usd') is not None else None),
        'precio_compra_cup': (
            str(p['precio_compra_cup']) if p.get('precio_compra_cup') is not None else None),
        'listo': bool(p.get('en_almacen') or p.get('comprado')),
        'precio_sugerido_usd': str(round(precio_promedio, 2)) if precio_promedio is not None else None,
    }


def _pendientes_de_orden(orden):
    """
    Productos aún SIN marcar (ni en almacén ni comprados) de una orden:
    de su checklist de combo, o —si es HEREDADA— de su lista de pendientes.
    """
    if orden.heredada_de_id:
        return [
            p for p in (orden.productos_pendientes or [])
            if not (p.get('en_almacen') or p.get('comprado'))
        ]
    return [i for i in orden.combo.items.all() if not i.listo]


def _orden_json(o, completo=True, precios_promedio=None):
    items = list(o.combo.items.all())
    es_heredada = o.heredada_de_id is not None
    # La orden HEREDADA solo arrastra sus productos pendientes: se muestran
    # como si fueran los items del combo (checklist sobre el JSON).
    if es_heredada:
        pendientes = list(o.productos_pendientes or [])
        items_json = [_item_pendiente_json(p, i, precios_promedio)
                      for i, p in enumerate(pendientes)]
    else:
        items_json = [_item_json(i, precios_promedio) for i in items]
    data = {
        'id': o.id,
        'codigo': o.codigo,
        'estado': o.estado,
        'estado_display': o.get_estado_display(),
        'combo': {
            'id': o.combo_id,
            'nombre': o.combo.nombre,
            # Display consistente: «Familiar Personalizado». Si la orden ya
            # usa una copia (su nombre YA termina en «Personalizado»), no se
            # vuelve a añadir el sufijo.
            'nombre_display': (
                o.combo.nombre
                if (not o.combo_personalizado or o.combo.combo_padre_id)
                else f'{o.combo.nombre} Personalizado'),
            'personalizado': o.combo_personalizado,
            'precio_usd': str(o.combo.precio_usd),
            'foto': o.combo.foto.url if o.combo.foto else None,
            'items': items_json,
            'items_texto': o.combo.items_texto,
        },
        # Resumen del checklist de la compra en destino
        'items_totales': len(items_json),
        'items_listos': sum(1 for i in items_json if i['listo']),
        'checklist_completo': bool(items_json) and all(i['listo'] for i in items_json),
        # Mensaje estándar por cada producto pendiente (ni en almacén ni
        # comprado): «Falta por entregar el producto X». Lo usa la entrega
        # parcial en su observación automática.
        'productos_faltantes': [
            f'Falta por entregar el producto {i["nombre"]}'
            for i in items_json if not i['listo']
        ],
        # Bloque listo para las OBSERVACIONES de entrega (Operaciones
        # Destino): «Productos pendientes: 6 x Lata de Embutido …».
        'pendientes_texto': _texto_pendientes(
            [i for i in items_json if not i['listo']]),
        'precio_usd': str(o.precio_usd),
        'costo_compra_usd': str(o.costo_compra_usd) if o.costo_compra_usd is not None else None,
        'costo_compra_cup': str(o.costo_compra_cup) if o.costo_compra_cup is not None else None,
        # Entrega PARCIAL con herencia: la orden heredada solo muestra los
        # productos pendientes de la original (COM-2026-0009 -> -0009-1).
        'es_heredada': es_heredada,
        'heredada_de': (
            {'id': o.heredada_de_id, 'codigo': o.heredada_de.codigo}
            if es_heredada else None),
        'nota_compra': o.nota_compra,
        'metodo_pago': o.metodo_pago,
        'referencia_pago': o.referencia_pago,
        'cliente': {
            'id': o.cliente_id,
            'nombre_completo': o.cliente.nombre_completo,
            'telefono': o.cliente.telefono,
        },
        'destinatario': {
            'id': o.destinatario_id,
            'nombre_completo': o.destinatario.nombre_completo,
            'ci': o.destinatario.ci,
            'domicilio_exacto': o.destinatario.domicilio_exacto,
            'telefono': o.destinatario.telefono,
            'telefono2': o.destinatario.telefono2,
            'reparto': o.destinatario.reparto,
            'reparto_display': o.destinatario.get_reparto_display(),
            'municipio': o.destinatario.municipio,
            'municipio_display': o.destinatario.get_municipio_display(),
            'provincia': o.destinatario.provincia,
            'provincia_display': o.destinatario.get_provincia_display(),
            'latitud': str(o.destinatario.latitud or ''),
            'longitud': str(o.destinatario.longitud or ''),
            'referencias': o.destinatario.referencias,
        },
        'fecha_creacion': o.fecha_creacion.isoformat(),
        'fecha_entrega': o.fecha_entrega.isoformat() if o.fecha_entrega else None,
    }
    if completo:
        data['foto_entrega'] = o.foto_entrega.url if o.foto_entrega else None
        # Segunda constancia: la completación de una entrega parcial
        data['foto_entrega_parcial'] = (
            o.foto_entrega_parcial.url if o.foto_entrega_parcial else None)
        data['observacion_entrega'] = o.observacion_entrega
    return data


# ==========================================
# Catálogo de PRODUCTOS para confeccionar combos (autocompletado)
# ==========================================

# Lista base sugerida de alimentos para combos (se siembra si la tabla está vacía)
PRODUCTOS_BASE = [
    'Arroz', 'Frijol negro', 'Frijol rojo', 'Frijol blanco', 'Gandules',
    'Garbanzos', 'Lentejas', 'Maíz', 'Harina de trigo', 'Harina de maíz',
    'Azúcar', 'Sal', 'Aceite vegetal', 'Aceite de oliva', 'Vinagre',
    'Café molido', 'Leche en polvo', 'Leche condensada', 'Leche evaporada',
    'Chocolate en polvo', 'Pan', 'Galletas saladas', 'Galletas dulces',
    'Pasta paraespagueti', 'Espagueti', 'Macarrones', 'Salsa de tomate',
    'Atún en lata', 'Sardinas en lata', 'Chuletas ahumadas', 'Mortadela',
    'Jamonella', 'Salchichas', 'Picadillo de res', 'Pollo entero',
    'Muslos de pollo', 'Pechuga de pollo', 'Carne de cerdo', 'Queso gouda',
    'Queso crema', 'Mantequilla', 'Margarina', 'Mayonesa', 'Ketchup',
    'Mostaza', 'Ajo', 'Cebolla', 'Pimiento', 'Tomate', 'Papa', 'Plátano',
    'Malanga', 'Yuca', 'Boniate', 'Naranja', 'Mango', 'Mamoncillo',
    'Aguacate', 'Guayaba', 'Piña', 'Huevos', 'Cereal de maíz', 'Avena',
    'Refresco en lata', 'Jugo en polvo', 'Agua embotellada', 'Malta',
    'Cerveza', 'Vino seco', 'Cigarros', 'Dulces surtidos', 'Turrones',
    'Mermelada', 'Miel de abeja', 'Gelatina', 'Flan en polvo',
    'Sopa en sobre', 'Consomé en cubitos', 'Comino', 'Orégano',
    'Pimienta negra', 'Laurel', 'Sazonador completo', 'Detergente',
    'Jabón de baño', 'Jabón de lavar', 'Papel sanitario', 'Pasta dental',
    'Cepillo dental', 'Shampoo', 'Pañales', 'Toallas sanitarias',
    'Baterías AA', 'Baterías AAA', 'Bombillos LED', 'Fósforos', 'Velas',
]


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def productos_combos(request):
    """
    Lista de productos que pueden incluirse en combos (autocompletado).
    GET /api/combos/productos/?search=ar  -> sugerencias.
    POST /api/combos/productos/ {nombre}  -> agrega el producto si no existe
    (se usa al confeccionar combos: escribir uno nuevo lo añade a la lista).
    """
    if request.method == 'GET':
        if not ProductCombo.objects.exists():
            ProductCombo.objects.bulk_create(
                [ProductCombo(nombre=n) for n in PRODUCTOS_BASE])
        search = (request.GET.get('search') or '').strip()
        qs = ProductCombo.objects.all()
        if search:
            from django.db.models import Q
            qs = qs.filter(nombre__icontains=search)
        return Response({'resultados': [
            {'id': p.id, 'nombre': p.nombre} for p in qs[:100]
        ]})

    datos = request.data or {}
    nombre = (datos.get('nombre') or '').strip()
    if not nombre:
        return Response({'error': 'Indique el nombre del producto.'}, status=400)
    producto, creado = ProductCombo.objects.get_or_create(
        nombre__iexact=nombre, defaults={'nombre': nombre})
    return Response({'producto': {'id': producto.id, 'nombre': producto.nombre},
                     'creado': creado})


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def producto_combo_detail(request, producto_id):
    """
    Elimina un producto de la lista de combos (solo admin/supervisor).
    Los ítems ya guardados en combos no se ven afectados (texto plano).
    """
    roles = set(request.user.roles_efectivos()) if request.user.is_authenticated else set()
    if not (request.user.is_superuser or 'admin' in roles or 'supervisor' in roles):
        return Response({'error': 'Solo administración puede eliminar productos.'},
                        status=403)
    producto = ProductCombo.objects.filter(id=producto_id).first()
    if not producto:
        return Response({'error': 'Producto no encontrado.'}, status=404)
    producto.delete()
    return Response({'message': f'Producto "{producto.nombre}" eliminado de la lista.'})


# ==========================================
# Catálogo de combos
# ==========================================

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def combos(request):
    if request.method == 'GET':
        # El catálogo muestra SOLO los combos originales: las copias
        # personalizadas (combo_padre no nulo) pertenecen a una orden.
        qs = Combo.objects.prefetch_related('items').filter(
            combo_padre__isnull=True)
        if (request.GET.get('activo') or '').lower() in ('1', 'true'):
            qs = qs.filter(activo=True)
        search = (request.GET.get('search') or '').strip()
        if search:
            from django.db.models import Q
            qs = qs.filter(Q(nombre__icontains=search) | Q(items__nombre__icontains=search)).distinct()
        return Response({'resultados': [_combo_json(c) for c in qs]})

    if not _es_personal_rol(request, ('admin', 'supervisor')):
        return Response({'error': 'Solo administración puede publicar combos.'}, status=403)

    datos = request.data or {}
    nombre = (datos.get('nombre') or '').strip()
    if not nombre:
        return Response({'error': 'El nombre es obligatorio.'}, status=400)
    try:
        precio = Decimal(str(datos.get('precio_usd')))
        if precio <= 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        return Response({'error': 'Precio inválido.'}, status=400)

    combo = Combo(
        nombre=nombre,
        descripcion=(datos.get('descripcion') or '').strip(),
        precio_usd=precio,
        creado_por=request.user if request.user.is_authenticated else None,
    )
    # Foto promocional del combo (multipart/form-data)
    foto = request.FILES.get('foto') or request.FILES.get('imagen')
    if foto:
        combo.foto = foto
    # Los items llegan como JSON string cuando el formulario es multipart
    items = datos.get('items') or []
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except json.JSONDecodeError:
            items = []
    try:
        combo.full_clean(exclude=['foto'])
        combo.save()
    except Exception as e:
        return Response({'error': str(e)}, status=400)

    for it in items:
        nombre_item = (it.get('nombre') or '').strip()
        if not nombre_item:
            continue
        try:
            cantidad = max(1, int(it.get('cantidad') or 1))
        except (TypeError, ValueError):
            cantidad = 1
        ComboItem.objects.create(
            combo=combo, nombre=nombre_item, cantidad=cantidad,
            unidad=it.get('unidad') or 'u',
            nota=(it.get('nota') or '')[:200])

    return Response({'message': f'Combo {combo.nombre} publicado.',
                     'combo': _combo_json(combo)}, status=201)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def combo_detail(request, combo_id):
    combo = get_object_or_404(Combo, id=combo_id)

    if request.method == 'GET':
        return Response(_combo_json(combo))

    if request.method == 'DELETE':
        if not _es_personal_rol(request, ('admin', 'supervisor')):
            return Response({'error': 'Solo administración puede retirar combos.'}, status=403)
        # Retirada suave: hay órdenes asociadas (PROTECT) -> desactivar
        combo.activo = False
        combo.save()
        return Response({'message': f'Combo {combo.nombre} retirado del catálogo.',
                         'combo': _combo_json(combo)})

    if not _es_personal_rol(request, ('admin', 'supervisor')):
        return Response({'error': 'Solo administración puede editar combos.'}, status=403)

    datos = request.data or {}
    if 'nombre' in datos:
        nombre = (datos['nombre'] or '').strip()
        if not nombre:
            return Response({'error': 'El nombre es obligatorio.'}, status=400)
        combo.nombre = nombre
    if 'descripcion' in datos:
        combo.descripcion = (datos['descripcion'] or '').strip()
    if 'precio_usd' in datos:
        try:
            precio = Decimal(str(datos['precio_usd']))
            if precio <= 0:
                raise ValueError
        except (InvalidOperation, ValueError, TypeError):
            return Response({'error': 'Precio inválido.'}, status=400)
        combo.precio_usd = precio
    if 'activo' in datos:
        combo.activo = bool(datos['activo'])
    try:
        combo.full_clean(exclude=['foto'])
        combo.save()
    except Exception as e:
        return Response({'error': str(e)}, status=400)

    if 'items' in datos and isinstance(datos['items'], list):
        combo.items.all().delete()
        for it in datos['items']:
            nombre_item = (it.get('nombre') or '').strip()
            if not nombre_item:
                continue
            try:
                cantidad = max(1, int(it.get('cantidad') or 1))
            except (TypeError, ValueError):
                cantidad = 1
            ComboItem.objects.create(
                combo=combo, nombre=nombre_item, cantidad=cantidad,
                unidad=it.get('unidad') or 'u',
                nota=(it.get('nota') or '')[:200])

    # Nueva foto promocional (multipart/form-data)
    foto = request.FILES.get('foto') or request.FILES.get('imagen')
    if foto:
        combo.foto = foto
        combo.save(update_fields=['foto'])

    return Response({'message': 'Combo actualizado.', 'combo': _combo_json(combo)})


# ======================================================================
# EDICIÓN POR ORDEN: copia «X Personalizado» para UN cliente
# ======================================================================
def _crear_copia_personalizada(combo):
    """Copia el combo del catálogo a una variante «X Personalizado»
    (ligada vía combo_padre) que NO aparece en el catálogo y que pasa a
    ser el combo de UNA orden concreta. Conserva el estado del checklist
    (la orden puede estar ya en curso)."""
    nombre_base = f'{combo.nombre} Personalizado'
    nombre, i = nombre_base, 2
    while Combo.objects.filter(nombre=nombre).exists():
        nombre = f'{nombre_base} ({i})'
        i += 1
    copia = Combo.objects.create(
        nombre=nombre, descripcion=combo.descripcion,
        precio_usd=combo.precio_usd, foto=combo.foto,
        activo=combo.activo, creado_por=combo.creado_por,
        combo_padre=combo)
    for it in combo.items.all():
        ComboItem.objects.create(
            combo=copia, nombre=it.nombre, cantidad=it.cantidad,
            unidad=it.unidad, nota=it.nota,
            en_almacen=it.en_almacen, comprado=it.comprado,
            precio_compra_usd=it.precio_compra_usd,
            precio_compra_cup=it.precio_compra_cup,
            comprado_por=it.comprado_por, fecha_compra=it.fecha_compra)
    return copia


def _reemplazar_items(combo, items, conservar_checklist):
    """Sustituye la composición del combo. Con conservar_checklist, los
    productos que se mantienen (por nombre) arrastran su estado de compra."""
    previos = ({(i.nombre or '').strip().lower(): i
                for i in combo.items.all()} if conservar_checklist else {})
    combo.items.all().delete()
    for it in items:
        nombre_item = (it.get('nombre') or '').strip()
        if not nombre_item:
            continue
        try:
            cantidad = max(1, int(it.get('cantidad') or 1))
        except (TypeError, ValueError):
            cantidad = 1
        previo = previos.get(nombre_item.lower())
        ComboItem.objects.create(
            combo=combo, nombre=nombre_item, cantidad=cantidad,
            unidad=it.get('unidad') or 'u',
            nota=(it.get('nota') or '')[:200],
            en_almacen=previo.en_almacen if previo else False,
            comprado=previo.comprado if previo else False,
            precio_compra_usd=previo.precio_compra_usd if previo else None,
            precio_compra_cup=previo.precio_compra_cup if previo else None,
            comprado_por=previo.comprado_por if previo else None,
            fecha_compra=previo.fecha_compra if previo else None)


@api_view(['PUT', 'PATCH'])
@permission_classes([IsAuthenticated])
def editar_combo_orden(request, orden_id):
    """
    PUT /api/combos/ordenes/<id>/editar-combo/
    Edita el combo de UNA orden concreta creando (o reutilizando) su copia
    «X Personalizado». El combo ORIGINAL del catálogo y las demás órdenes
    quedan exactamente como están.
    """
    if not _es_personal_rol(request, ('admin', 'supervisor')):
        return Response({'error': 'Solo administración puede editar combos.'},
                        status=403)
    orden = get_object_or_404(
        OrdenCombo.objects.select_related('combo'), id=orden_id)
    if orden.estado in ('entregada', 'cancelada'):
        return Response({'error': 'La orden no admite edición del combo.'},
                        status=400)

    datos = request.data or {}
    # Los items llegan como JSON string cuando el formulario es multipart.
    # (OJO: datos puede ser un QueryDict; dict(qd) deja las listas crudas,
    # así que se parsea el valor singular y se copia plano el resto.)
    items_crudos = datos.get('items')
    if isinstance(items_crudos, str):
        try:
            items = json.loads(items_crudos)
        except json.JSONDecodeError:
            items = []
        datos = {k: datos[k] for k in datos}
        datos['items'] = items
    combo = orden.combo

    try:
        with transaction.atomic():
            # La 1ª edición desacopla la orden: copia personalizada propia.
            if combo.combo_padre_id is None:
                combo = _crear_copia_personalizada(combo)
                orden.combo = combo
                orden.combo_personalizado = True
            # El formulario de edición trae el nombre del combo ORIGINAL:
            # la copia conserva su «X Personalizado» (renombrarla a otro
            # distinto sí se aplica, pero nunca se vuelve al nombre base,
            # que además chocaría con el unique del catálogo).
            nombre_base = (combo.combo_padre.nombre
                           if combo.combo_padre_id else combo.nombre)

            if 'nombre' in datos:
                nombre = (datos['nombre'] or '').strip()
                if not nombre:
                    return Response({'error': 'El nombre es obligatorio.'},
                                    status=400)
                if nombre not in (combo.nombre, nombre_base):
                    combo.nombre = nombre
            if 'descripcion' in datos:
                combo.descripcion = (datos['descripcion'] or '').strip()
            if 'precio_usd' in datos:
                try:
                    precio = Decimal(str(datos['precio_usd']))
                    if precio <= 0:
                        raise ValueError
                except (InvalidOperation, ValueError, TypeError):
                    return Response({'error': 'Precio inválido.'}, status=400)
                combo.precio_usd = precio
            if 'activo' in datos:
                combo.activo = bool(datos['activo'])
            combo.full_clean(exclude=['foto'])
            combo.save()

            if 'items' in datos and isinstance(datos['items'], list):
                _reemplazar_items(combo, datos['items'],
                                  conservar_checklist=True)

            foto = request.FILES.get('foto') or request.FILES.get('imagen')
            if foto:
                combo.foto = foto
                combo.save(update_fields=['foto'])

            orden.save()
    except Exception as e:
        return Response({'error': str(e)}, status=400)

    return Response({
        'message': (
            f'Combo {combo.nombre} actualizado solo para esta orden; '
            'el combo original del catálogo no cambió.'),
        'combo': _combo_json(combo),
        'orden': _orden_json(orden),
    })


# ==========================================
# Órdenes de combos
# ==========================================

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def ordenes(request):
    if request.method == 'GET':
        qs = OrdenCombo.objects.select_related('cliente', 'destinatario', 'combo', 'entregada_por')
        estado = request.GET.get('estado')
        if estado:
            qs = qs.filter(estado=estado)
        search = (request.GET.get('search') or '').strip()
        if search:
            from django.db.models import Q
            qs = qs.filter(
                Q(codigo__icontains=search)
                | Q(cliente__nombre_completo__icontains=search)
                | Q(destinatario__nombre_completo__icontains=search)
                | Q(combo__nombre__icontains=search))
        desde = request.GET.get('desde')
        hasta = request.GET.get('hasta')
        if desde:
            qs = qs.filter(fecha_creacion__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha_creacion__date__lte=hasta)
        limite = min(int(request.GET.get('limite') or 200), 1000)
        precios = _precios_promedio_por_producto()
        return Response({'resultados': [_orden_json(o, precios_promedio=precios) for o in qs[:limite]],
                         'total': qs.count()})

    if not _es_personal_rol(request, ROLES_GESTION):
        return Response({'error': 'Solo el personal de Miami puede registrar órdenes de combos.'},
                        status=403)

    datos = request.data or {}
    try:
        combo = Combo.objects.get(id=datos.get('combo_id'))
        cliente = Cliente.objects.get(id=datos.get('cliente_id'))
        destinatario = Destinatario.objects.get(id=datos.get('destinatario_id'))
    except (Combo.DoesNotExist, Cliente.DoesNotExist, Destinatario.DoesNotExist):
        return Response({'error': 'Combo, cliente y destinatario son obligatorios.'}, status=400)
    if not combo.activo:
        return Response({'error': 'Ese combo no está activo en el catálogo.'}, status=400)

    orden = OrdenCombo(
        combo=combo, cliente=cliente, destinatario=destinatario,
        precio_usd=combo.precio_usd,
        metodo_pago=datos.get('metodo_pago') or '',
        referencia_pago=(datos.get('referencia_pago') or '')[:100],
        solicitada_por=request.user if request.user.is_authenticated else None,
    )
    try:
        orden.full_clean(exclude=['costo_compra_usd'])
        orden.save()
    except Exception as e:
        return Response({'error': str(e)}, status=400)

    return Response({
        'message': f'Orden {orden.codigo} registrada ({combo.nombre}). Confirme el pago para activar la entrega.',
        'orden': _orden_json(orden),
    }, status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def orden_detalle(request, orden_id):
    orden = get_object_or_404(OrdenCombo, id=orden_id)
    return Response(_orden_json(orden))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def factura_orden(request, orden_id):
    """Factura PDF de la orden de combo (mismo diseño Miami305)."""
    import re
    from django.http import HttpResponse
    from services.factura_service import FacturaService

    orden = get_object_or_404(OrdenCombo, id=orden_id)
    try:
        pdf_bytes = FacturaService().generar_factura_combo(orden)
    except Exception as e:
        logger.error('Error al generar la factura de %s: %s', orden.codigo, e)
        return HttpResponse(f'Error: {e}', status=500)
    nombre = re.sub(r'[^a-zA-Z0-9._-]', '_',
                    f"{orden.codigo}_{orden.destinatario.nombre_completo}")
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="{nombre[:80]}.pdf"'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirmar_pago(request, orden_id):
    try:
        orden = OrdenCombo.objects.select_related('cliente', 'destinatario', 'combo').get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)

    if orden.estado not in ('solicitada', 'cancelada'):
        return Response({'error': f'La orden ya está {orden.get_estado_display()}'}, status=409)

    datos = request.data or {}
    orden.metodo_pago = datos.get('metodo_pago') or orden.metodo_pago or 'efectivo'
    orden.referencia_pago = (datos.get('referencia_pago') or orden.referencia_pago or '')[:100]
    orden.estado = 'pagada'
    orden.fecha_confirmacion = timezone.now()
    orden.confirmada_por = request.user if request.user.is_authenticated else None
    orden.save()

    titulo = f'🎁 Combo {orden.combo.nombre} por entregar ({orden.codigo})'
    mensaje = (
        f'{orden.destinatario.nombre_completo} '
        f'({orden.destinatario.get_reparto_display()}) debe recibir el combo '
        f'"{orden.combo.nombre}" de {orden.cliente.nombre_completo}. '
        f'Compre los productos y entregue con foto de constancia.'
    )
    creadas = notificar_a_roles(
        {'holguin', 'mensajero'}, titulo, mensaje,
        tipo='combo', url='/holguin', datos={'orden_id': orden.id},
    )

    return Response({
        'message': f'Pago de {orden.codigo} confirmado. Notificaciones enviadas: {creadas}.',
        'orden': _orden_json(orden),
        'notificaciones': creadas,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ordenes_pendientes(request):
    """
    Cola para Operaciones Destino, separada en las dos pestañas del módulo:
      - por_comprar:      'pagada' (estado «Pendiente de Compra»)
      - por_entregar:     'consolidada' y 'entregada_parcial' («Pendiente de
        Entrega»: checklist de compra completo, falta entregar)
      - entregadas_hoy:   entregas del día.
    Además `por_entregar_total` mantiene el total histórico de la cola
    (por_comprar + por_entregar) por compatibilidad con consumidores
    antiguos. Solo holguin, mensajeros y administración.
    """
    if not _es_personal_rol(request, ROLES_DESTINO):
        return Response({'error': 'Solo personal de destino y administración.'}, status=403)

    base = (OrdenCombo.objects.select_related(
        'cliente', 'destinatario', 'combo', 'heredada_de').prefetch_related('combo__items'))
    por_comprar = base.filter(estado__in=ESTADOS_POR_COMPRAR)
    por_entregar = base.filter(estado__in=ESTADOS_PENDIENTES_ENTREGA)
    # Fecha LOCAL (no UTC): el lookup __date compara en la zona activa y, si
    # se usara timezone.now().date(), las entregas de la noche (20:00–24:00
    # en Cuba) desaparecerían de "entregadas de hoy".
    hoy = timezone.localdate()
    entregadas_hoy = OrdenCombo.objects.filter(
        estado__in=['entregada', 'entregada_parcial'],
        fecha_entrega__date=hoy).select_related(
        'cliente', 'destinatario', 'combo', 'entregada_por')

    precios = _precios_promedio_por_producto()
    return Response({
        'por_comprar': [_orden_json(o, precios_promedio=precios) for o in por_comprar],
        'por_entregar': [_orden_json(o, precios_promedio=precios) for o in por_entregar],
        'entregadas_hoy': [_orden_json(o, precios_promedio=precios) for o in entregadas_hoy[:50]],
        'total_por_comprar': por_comprar.count(),
        'total_por_entregar': por_entregar.count(),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def registrar_compra(request, orden_id):
    """
    Compra global (compatibilidad): registra el costo total real y una nota.
    Marca los productos pendientes como comprados y consolida la orden.
    El flujo recomendado es el checklist producto a producto (/checklist/).
    """
    try:
        orden = OrdenCombo.objects.prefetch_related('combo__items').get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)

    if orden.estado not in ('pagada', 'consolidada'):
        return Response({'error': f'Solo se registran compras de órdenes pagadas '
                                  f'(estado actual: {orden.get_estado_display()})'}, status=409)

    if not _puede_comprar(request):
        return Response({'error': 'Solo el personal de Holguín puede registrar la compra.'},
                        status=403)

    datos = request.data or {}
    # Sin conversión USD↔CUP: cada moneda se guarda en su campo (la
    # conversión es exclusiva de las remesas en moneda nacional).
    try:
        costo = (Decimal(str(datos.get('costo_compra_usd')))
                 if datos.get('costo_compra_usd') not in (None, '') else None)
        costo_cup = (Decimal(str(datos.get('costo_compra_cup')))
                     if datos.get('costo_compra_cup') not in (None, '') else None)
        if costo is None and costo_cup is None:
            return Response({'error': 'Indique el costo de la compra (CUP o USD).'},
                            status=400)
        if (costo is not None and costo < 0) or (costo_cup is not None and costo_cup < 0):
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        return Response({'error': 'Costo de compra inválido.'}, status=400)

    momento = timezone.now()
    orden.costo_compra_usd = costo
    orden.costo_compra_cup = costo_cup
    orden.nota_compra = (datos.get('nota_compra') or orden.nota_compra or '')[:2000]
    orden.estado = 'consolidada'
    orden.fecha_compra = momento
    orden.comprada_por = request.user if request.user.is_authenticated else None
    orden.save()

    # Los productos sin verificar pasan a "comprados" (compatibilidad) con el
    # PRECIO UNITARIO repartido del costo global (compat con flujos viejos).
    if orden.heredada_de_id:
        pendientes = [p for p in (orden.productos_pendientes or [])
                      if not (p.get('en_almacen') or p.get('comprado'))]
        unidades_pend = sum(int(p.get('cantidad') or 1) for p in pendientes) or 1
        for p in pendientes:
            cantidad = Decimal(int(p.get('cantidad') or 1))
            p['comprado'] = True
            p['comprado_por'] = request.user.username
            p['fecha_compra'] = momento.isoformat()
            # Solo se reparte la moneda recibida (sin conversión entre ellas)
            p['precio_compra_usd'] = (
                str((costo * cantidad / Decimal(unidades_pend)).quantize(Decimal('0.01')))
                if costo is not None else None)
            p['precio_compra_cup'] = (
                str((costo_cup * cantidad / Decimal(unidades_pend)).quantize(Decimal('0.01')))
                if costo_cup is not None else None)
        orden.save(update_fields=['productos_pendientes'])
    else:
        pendientes = [i for i in orden.combo.items.all() if not i.listo]
        unidades_pend = sum(i.cantidad or 1 for i in pendientes) or 1
        for item in pendientes:
            item.comprado = True
            item.comprado_por = request.user
            item.fecha_compra = momento
            item.precio_compra_usd = (
                (costo * Decimal(item.cantidad or 1) / Decimal(unidades_pend))
                .quantize(Decimal('0.01')) if costo is not None else None)
            item.precio_compra_cup = (
                (costo_cup * Decimal(item.cantidad or 1) / Decimal(unidades_pend))
                .quantize(Decimal('0.01')) if costo_cup is not None else None)
            item.save(update_fields=['comprado', 'comprado_por', 'fecha_compra',
                                     'precio_compra_usd', 'precio_compra_cup'])

    detalle_costo = ' · '.join(v for v in (
        f'{costo} USD' if costo is not None else None,
        f'{costo_cup} CUP' if costo_cup is not None else None,
    ) if v)
    return Response({
        'message': f'Compra registrada para {orden.codigo} ({detalle_costo}). '
                   f'El combo queda listo para entregar.',
        'orden': _orden_json(orden),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def checklist_producto(request, orden_id):
    """
    Marca UN producto de la orden como LISTO:
      { item_id: int,                      # ComboItem, o índice en heredadas
        en_almacen: bool,                  # ya estaba en el almacén
        comprado: bool,                    # o comprado…
        precio_compra_cup: '4500' }        # …con su precio unitario en CUP
    (precio_compra_usd se acepta por compatibilidad; SIN conversión entre
    monedas: cada una se guarda en su campo). La orden SOLO pasa a
    'consolidada' al pulsar «Pasar a Entrega».
    """
    try:
        orden = OrdenCombo.objects.select_related('combo').get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)

    if orden.estado not in ('pagada', 'consolidada'):
        return Response({'error': f'Solo se verifica la compra de órdenes pagadas '
                                  f'(estado actual: {orden.get_estado_display()})'}, status=409)

    if not _puede_comprar(request):
        return Response({'error': 'Solo el personal de Holguín puede verificar los productos.'},
                        status=403)

    datos = request.data or {}
    en_almacen = bool(datos.get('en_almacen'))
    comprado = bool(datos.get('comprado'))

    # La compra se registra en CUP (moneda local en destino). NO se convierte
    # USD↔CUP aquí: esa conversión es EXCLUSIVA de las remesas que el
    # cliente pide entregar en moneda nacional. Cada moneda se guarda tal
    # cual en su campo (los flujos antiguos que mandan USD siguen igual).
    precio_usd = precio_cup = None
    if comprado:
        try:
            if datos.get('precio_compra_cup') not in (None, ''):
                precio_cup = Decimal(str(datos.get('precio_compra_cup')))
            if datos.get('precio_compra_usd') not in (None, ''):
                precio_usd = Decimal(str(datos.get('precio_compra_usd')))
            if (precio_usd is not None and precio_usd < 0) or (
                    precio_cup is not None and precio_cup < 0):
                raise ValueError
        except (InvalidOperation, ValueError, TypeError):
            return Response({'error': 'Precio de compra inválido.'}, status=400)

    es_heredada = orden.heredada_de_id is not None
    if es_heredada:
        # La orden HEREDADA solo arrastra sus productos pendientes en el
        # JSONField; `item_id` es el índice dentro de esa lista.
        pendientes = list(orden.productos_pendientes or [])
        try:
            indice = int(datos.get('item_id'))
            p = pendientes[indice]
        except (ValueError, TypeError, IndexError):
            return Response({'error': 'Producto no encontrado en esta orden.'}, status=404)

        if en_almacen:
            p.update(en_almacen=True, comprado=False,
                     precio_compra_usd=None, precio_compra_cup=None)
        elif comprado:
            p.update(en_almacen=False, comprado=True,
                     comprado_por=request.user.username,
                     fecha_compra=timezone.now().isoformat())
            # Solo se guarda la moneda recibida (sin conversión)
            p['precio_compra_usd'] = str(precio_usd) if precio_usd is not None else None
            p['precio_compra_cup'] = str(precio_cup) if precio_cup is not None else None
        else:
            # Desmarcar (corrección): el producto vuelve a quedar pendiente
            p.update(en_almacen=False, comprado=False,
                     precio_compra_usd=None, precio_compra_cup=None,
                     comprado_por=None, fecha_compra=None)
        orden.productos_pendientes = pendientes
        orden.save(update_fields=['productos_pendientes'])

        items = pendientes
        nombre = p.get('nombre') or 'Producto'
    else:
        try:
            item = orden.combo.items.get(id=datos.get('item_id'))
        except ComboItem.DoesNotExist:
            return Response({'error': 'Producto no encontrado en este combo.'}, status=404)

        if en_almacen:
            item.en_almacen = True
            item.comprado = False
            item.precio_compra_usd = None
            item.precio_compra_cup = None
        elif comprado:
            item.en_almacen = False
            item.comprado = True
            item.precio_compra_usd = precio_usd
            item.precio_compra_cup = precio_cup
            item.comprado_por = request.user
            item.fecha_compra = timezone.now()
        else:
            # Desmarcar (corrección): el producto vuelve a quedar pendiente
            item.en_almacen = False
            item.comprado = False
            item.precio_compra_usd = None
            item.precio_compra_cup = None
            item.comprado_por = None
            item.fecha_compra = None
        item.save()

        items = list(orden.combo.items.all())
        nombre = item.nombre

    if es_heredada:
        listos = [q for q in items if q.get('en_almacen') or q.get('comprado')]
    else:
        listos = [i for i in items if i.listo]
    completo = bool(items) and len(listos) == len(items)

    # Ya NO se consolida automáticamente al marcar todos los productos.
    # La transición a 'consolidada' solo ocurre cuando el usuario pulsa
    # «Pasar a Entrega» (/pasar-a-entrega/). Si se desmarcó un producto
    # después de consolidada (caso poco común), se vuelve a 'pagada'.
    if not completo and orden.estado == 'consolidada':
        orden.estado = 'pagada'
        orden.save()

    return Response({
        'message': (f'"{nombre}" verificado. '
                    f'{len(listos)} de {len(items)} productos listos.'),
        'orden': _orden_json(orden, precios_promedio=_precios_promedio_por_producto()),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def pasar_a_entrega(request, orden_id):
    """
    «Pasar a Entrega» (botón final del modal de compra):
      { entrega_parcial?: bool, nota_compra?: str }
    Mueve la tarjeta de «Combos por Comprar» a «Combos» (estado
    'consolidada': checklist completo, falta entregar). Si quedan productos
    SIN marcar y la casilla «Entrega parcial» está activada, además se crea
    la orden HEREDADA (COM-2026-0009-1) que permanece en «Combos por
    Comprar» SOLO con esos productos pendientes y dispara la notificación
    diaria de faltantes. Si faltan productos sin entrega parcial, se
    rechaza.
    """
    try:
        orden = OrdenCombo.objects.select_related(
            'combo', 'heredada_de').prefetch_related('combo__items').get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)

    if not _puede_comprar(request):
        return Response({'error': 'Solo el personal de Holguín puede pasar a entrega.'},
                        status=403)

    if orden.estado != 'pagada':
        return Response({'error': f'Solo se pasa a entrega de órdenes pendientes '
                                  f'de compra (estado actual: {orden.get_estado_display()})'},
                        status=409)

    datos = request.data or {}
    entrega_parcial = bool(datos.get('entrega_parcial'))

    es_heredada = orden.heredada_de_id is not None
    pendientes = _pendientes_de_orden(orden)
    faltantes = [_nombre_pendiente(p) for p in pendientes]
    if es_heredada:
        marcados = [p for p in (orden.productos_pendientes or [])
                    if (p.get('en_almacen') or p.get('comprado'))]
        items = list(orden.productos_pendientes or [])
    else:
        items = list(orden.combo.items.all())
        marcados = [i for i in items if i.listo]

    if not marcados:
        return Response({'error': 'Marque al menos un producto como comprado o '
                                  'en almacén antes de pasar a entrega.'}, status=400)
    if faltantes and not entrega_parcial:
        return Response({'error': f'Faltan {len(faltantes)} productos por comprar: '
                                  f'{", ".join(faltantes)}. Actívele «Entrega parcial» '
                                  f'o márquelos en el checklist.'}, status=400)

    momento = timezone.now()
    orden.estado = 'consolidada'
    orden.fecha_compra = momento
    orden.comprada_por = request.user if request.user.is_authenticated else None
    total_usd, total_cup = _totales_compra(marcados)
    orden.costo_compra_usd = total_usd or None
    orden.costo_compra_cup = total_cup or None
    if datos.get('nota_compra') is not None:
        orden.nota_compra = str(datos.get('nota_compra') or '')[:2000]
    orden.save()

    heredada = None
    if faltantes:
        # La orden HEREDADA arrastra SOLO los productos que faltan y toma el
        # código del original con sufijo: COM-2026-0009 -> COM-2026-0009-1.
        raiz = orden
        while raiz.heredada_de_id:
            raiz = raiz.heredada_de
        sufijos = []
        for codigo in OrdenCombo.objects.filter(
                codigo__startswith=f'{raiz.codigo}-').values_list('codigo', flat=True):
            sufijo = codigo.split('-')[-1]
            if sufijo.isdigit():
                sufijos.append(int(sufijo))
        numero = max(sufijos) + 1 if sufijos else 1

        productos = ([dict(p) for p in pendientes] if es_heredada
                     else [_item_a_pendiente(i) for i in pendientes])
        heredada = OrdenCombo.objects.create(
            codigo=f'{raiz.codigo}-{numero}',
            combo=orden.combo, cliente=orden.cliente,
            destinatario=orden.destinatario,
            # No es una venta nueva: solo arrastra los faltantes a comprar.
            precio_usd=Decimal('0.00'),
            metodo_pago=orden.metodo_pago,
            referencia_pago=orden.referencia_pago,
            estado='pagada',
            heredada_de=raiz,
            productos_pendientes=productos,
            nota_compra=(f'Hereda de {orden.codigo} (entrega parcial): '
                         + ', '.join(p.get('nombre') or '' for p in productos)),
        )
        notificar_a_roles(
            {'holguin', 'mensajero'},
            f'🛒 Combo {heredada.codigo}: faltan {len(productos)} productos',
            f'{heredada.combo.nombre} para {heredada.destinatario.nombre_completo} '
            f'(entrega parcial de {orden.codigo}): faltan por comprar '
            f'{", ".join(p.get("nombre") or "" for p in productos)}. '
            f'Cómprelos y entregue con constancia.',
            tipo='combo', url='/holguin', datos={'orden_id': heredada.id},
        )

    return Response({
        'message': (
            f'{orden.codigo} pasa a entrega («Combos»).'
            + (f' Se creó {heredada.codigo} con {len(pendientes)} producto(s) '
               f'pendiente(s) en «Combos por Comprar».' if heredada else '')),
        'orden': _orden_json(orden),
        'heredada': _orden_json(heredada) if heredada else None,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def entregar_orden(request, orden_id):
    """
    Entrega del combo al destinatario con foto de evidencia estampada
    (código, destinatario, fecha/hora). multipart/form-data:
      { foto: File, observacion?: str, latitud?: str, longitud?: str }

    - Con todos los productos listos: estado 'entregada'.
    - Faltando productos: estado 'entregada_parcial' y la orden sigue
      visible en Operaciones Destino. Los faltantes NO se anotan en la
      observación: quedan en la orden heredada y en el listado del modal.
    """
    try:
        orden = OrdenCombo.objects.select_related(
            'cliente', 'destinatario', 'combo').prefetch_related('combo__items').get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)

    if orden.estado not in ('pagada', 'consolidada'):
        return Response({'error': f'Solo se entregan órdenes pagadas o compradas '
                                  f'(estado actual: {orden.get_estado_display()})'}, status=409)

    if not _es_personal_rol(request, ROLES_DESTINO):
        return Response({'error': 'Solo el personal de destino puede entregar combos.'},
                        status=403)

    foto = request.FILES.get('foto') or request.FILES.get('foto_entrega')
    if not foto:
        return Response({'error': 'La foto de constancia de entrega es obligatoria.'}, status=400)

    observacion = (request.data.get('observacion') or '').strip()
    # En órdenes HEREDADAS solo cuentan sus productos pendientes (JSON).
    pendientes = _pendientes_de_orden(orden)
    completo = not pendientes
    # Entrega parcial SIN observación escrita: permitida. Los productos
    # pendientes NO se anotan aquí: ya salen en los listados del modal de
    # entrega («a entregar» y «pendientes») y en la orden heredada.

    momento = timezone.now()
    try:
        imagen_estampada = estampar_constancia(
            foto.read(),
            momento=momento,
            codigo_paquete=orden.codigo,
            destinatario_nombre=orden.destinatario.nombre_completo,
        )
    except Exception as e:
        logger.error('No se pudo estampar la constancia de %s: %s', orden.codigo, e)
        return Response({'error': f'No se pudo estampar la foto: {e}'}, status=400)

    orden.estado = 'entregada' if completo else 'entregada_parcial'
    orden.fecha_entrega = momento
    orden.entregada_por = request.user
    # SOLO lo que escribió el operador (o el texto por defecto): sin el
    # bloque automático de productos pendientes, que ya NO va en las
    # observaciones de la entrega.
    orden.observacion_entrega = (
        observacion or 'Entregado al destinatario con constancia fotográfica')
    orden.save()

    # La orden HEREDADA que entrega TODO lo que faltaba cierra la entrega
    # parcial del original (y de las herederas intermedias).
    if completo and orden.heredada_de_id:
        _cerrar_ascendientes(orden)

    nombre_archivo = f"entrega_{orden.codigo}_{momento.strftime('%Y%m%d_%H%M%S')}.jpg"
    orden.foto_entrega.save(nombre_archivo, ContentFile(imagen_estampada), save=True)

    # Aviso a quien confirmó el pago
    if orden.confirmada_por:
        notificar(
            orden.confirmada_por,
            (f'✅ Combo {orden.combo.nombre} entregado ({orden.codigo})'
             if completo else
             f'⚠️ Combo {orden.combo.nombre} entregado parcialmente ({orden.codigo})'),
            (f'{orden.destinatario.nombre_completo} recibió el combo. '
             f'Entregado por {request.user.username}.'),
            tipo='combo', url='/gestion?tab=combos', datos={'orden_id': orden.id},
        )

    return Response({
        'message': (f'Combo {orden.codigo} entregado. Constancia fotográfica estampada.'
                    if completo else
                    'Entrega PARCIAL de ' + orden.codigo + ' registrada. '
                    + _texto_pendientes(pendientes)),
        'orden': _orden_json(orden),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def completar_entrega_parcial(request, orden_id):
    """
    COMPLETACIÓN de una entrega PARCIAL (segunda foto):
    multipart/form-data { foto: File, observacion?: str }.

    Verifica los productos que faltaban y mueve la orden de
    'entregada_parcial' a 'entregada', guardando la segunda constancia
    fotográfica estampada en foto_entrega_parcial.
    """
    try:
        orden = OrdenCombo.objects.select_related(
            'cliente', 'destinatario', 'combo').prefetch_related('combo__items').get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)

    if orden.estado != 'entregada_parcial':
        return Response(
            {'error': f'Solo se completan entregas PARCIALES '
                      f'(estado actual: {orden.get_estado_display()})'}, status=409)
    if not _es_personal_rol(request, ROLES_DESTINO):
        return Response({'error': 'Solo el personal de destino puede completar la entrega.'},
                        status=403)

    foto = request.FILES.get('foto') or request.FILES.get('foto_entrega')
    if not foto:
        return Response({'error': 'La foto de constancia de la completación es obligatoria.'},
                        status=400)

    momento = timezone.now()
    try:
        imagen_estampada = estampar_constancia(
            foto.read(),
            momento=momento,
            codigo_paquete=orden.codigo,
            destinatario_nombre=orden.destinatario.nombre_completo,
        )
    except Exception as e:
        logger.error('No se pudo estampar la constancia de %s: %s', orden.codigo, e)
        return Response({'error': f'No se pudo estampar la foto: {e}'}, status=400)

    # Todo lo que faltaba queda verificado (entregado en esta segunda visita)
    if orden.heredada_de_id:
        pendientes = list(orden.productos_pendientes or [])
        for p in pendientes:
            if not (p.get('en_almacen') or p.get('comprado')):
                p['en_almacen'] = True
                p['comprado_por'] = request.user.username
        orden.productos_pendientes = pendientes
        orden.save(update_fields=['productos_pendientes'])
        _cerrar_ascendientes(orden)
    else:
        for item in orden.combo.items.all():
            if not item.listo:
                item.en_almacen = True
                item.comprado_por = request.user
                item.save(update_fields=['en_almacen', 'comprado_por'])

    orden.estado = 'entregada'
    orden.fecha_entrega = momento
    orden.entregada_por = request.user
    orden.observacion_entrega = (
        (request.data.get('observacion') or '').strip()
        or 'Entrega COMPLETADA con segunda constancia fotográfica')
    orden.save()

    nombre_archivo = f"completa_{orden.codigo}_{momento.strftime('%Y%m%d_%H%M%S')}.jpg"
    orden.foto_entrega_parcial.save(nombre_archivo, ContentFile(imagen_estampada), save=True)

    if orden.confirmada_por:
        notificar(
            orden.confirmada_por,
            f'✅ Combo {orden.combo.nombre} completado ({orden.codigo})',
            (f'{orden.destinatario.nombre_completo} recibió los productos que '
             f'faltaban. Entregado por {request.user.username}.'),
            tipo='combo', url='/gestion?tab=combos', datos={'orden_id': orden.id},
        )

    return Response({
        'message': f'Entrega de {orden.codigo} COMPLETADA. Segunda constancia estampada.',
        'orden': _orden_json(orden),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cancelar_orden(request, orden_id):
    try:
        orden = OrdenCombo.objects.get(id=orden_id)
    except OrdenCombo.DoesNotExist:
        return Response({'error': 'Orden no encontrada'}, status=404)
    if orden.estado in ('entregada', 'entregada_parcial'):
        return Response({'error': 'No se puede cancelar una orden ya entregada.'}, status=409)
    orden.estado = 'cancelada'
    orden.save()
    return Response({'message': f'Orden {orden.codigo} cancelada.',
                     'orden': _orden_json(orden)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def combos_mapa(request):
    """
    Puntos de los combos por entregar para el Mapa de Destinatarios:
    destinatarios con orden 'pagada' o 'comprada' (pendiente de entrega).
    """
    if not _es_personal_rol(request, ROLES_DESTINO):
        return Response({'error': 'Solo personal de destino y administración.'}, status=403)

    d = Destinatario.objects.filter(
        ordenes_combo__estado__in=ESTADOS_POR_ENTREGAR,
        latitud__isnull=False,
    ).distinct().select_related('cliente')

    return Response([
        {
            'id': x.id,
            'nombre_completo': x.nombre_completo,
            'domicilio_exacto': x.domicilio_exacto,
            'reparto': x.reparto,
            'reparto_display': x.get_reparto_display(),
            'municipio_display': x.get_municipio_display(),
            'telefono': x.telefono,
            'telefono2': x.telefono2,
            'latitud': str(x.latitud),
            'longitud': str(x.longitud),
            'modulos': ['combo'],
            'combos_pendientes': x.ordenes_combo.filter(
                estado__in=ESTADOS_POR_ENTREGAR).count(),
        }
        for x in d
    ])
