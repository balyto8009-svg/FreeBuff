"""
services/productos_service.py
Ubicación: Miami305/services/productos_service.py

DESCRIPCIÓN:
Desglose de los artículos de un paquete con su CATEGORÍA. Un paquete guarda
la descripción como texto y los pesos por categoría en el JSON
`pesos_categoria`; aquí se traduce esa información a una lista de productos
clasificados para que la muestren las pantallas de destino (Holguín) y el
detalle de la Gestión de Paquetes, con el mismo formato en todas.

Formatos de descripción soportados:
  - «[Categoría - X Lb]: artículos» (paquetes creados en la web): cada
    artículo hereda la categoría de su encabezado.
  - «Categoría:» en su propia línea.
  - Descripción plana (lista separada por «;» o un artículo por línea, típica
    del importador de facturas viejas): cada artículo se clasifica por
    palabras clave (importador.clasificador).
"""
import re


def categorias_desglose(paquete):
    """[{nombre, peso_kg}] desde el JSON `pesos_categoria` del paquete."""
    return [
        {'nombre': nombre, 'peso_kg': float(peso)}
        for nombre, peso in (paquete.peso_desglosado or {}).items()
    ]


def _separar_articulos(texto):
    """Divide una cadena de artículos separados por ';' en una lista limpia."""
    if not texto:
        return []
    return [p.strip() for p in re.split(r'\s*;\s*', texto) if p.strip()]


def productos_del_paquete(paquete, categorias=None):
    """
    Artículos del paquete con su categoría, para agruparlos correctamente:
      - Descripción con encabezados por categoría: el artículo hereda la del
        encabezado.
      - Descripción plana: se CLASIFICA por palabras clave (antes estos
        artículos caían todos en «Sin categoría»).
    `categorias` es el desglose [{nombre, peso_kg}]; si no se pasa se calcula
    desde el propio paquete.
    """
    categorias = categorias if categorias is not None else categorias_desglose(paquete)
    peso_por_nombre = {c['nombre'].lower(): c['peso_kg'] for c in (categorias or [])}

    def _vacio():
        return [
            {'nombre': c['nombre'], 'peso_kg': c['peso_kg'], 'categoria': c['nombre']}
            for c in (categorias or [])
        ]

    texto = (paquete.descripcion or '').strip()
    if not texto:
        return _vacio()

    # Clasificador por palabras clave (con las categorías configuradas en BD)
    try:
        from importador.clasificador import clasificar_producto, palabras_efectivas
        mapa_palabras = palabras_efectivas()
    except Exception:
        clasificar_producto = None
        mapa_palabras = None

    def clasificar(articulo):
        if clasificar_producto is None:
            return None
        try:
            return clasificar_producto(articulo, mapa_palabras)
        except Exception:
            return None

    renglones = [l.strip() for l in texto.replace('\r\n', '\n').split('\n') if l.strip()]

    # Lista de pares (categoria_o_None, articulo)
    pares = []
    categoria_actual = None
    for renglon in renglones:
        # Encabezado con corchetes: «[Categoría - X Lb]: artículos»
        m = re.match(r'^\[(.+?)\]\s*:?\s*(.*)$', renglon)
        if m:
            categoria_actual = re.split(r'\s+-\s+', m.group(1).strip())[0].strip()
            for articulo in _separar_articulos(m.group(2).strip()):
                pares.append((categoria_actual, articulo))
            continue
        # Encabezado sin corchetes: «Categoría:» o «Categoría - X Lb:»
        if renglon.endswith(':') or re.match(
                r'^[^;]{1,60}\s+-\s+[\d.,]+\s*(Lb|lb|kg|Kg|LB)\s*:?$', renglon):
            categoria_actual = re.split(
                r'\s+-\s+', renglon.rstrip(':').strip())[0].strip()
            continue
        for articulo in _separar_articulos(renglon):
            pares.append((categoria_actual, articulo))

    productos = []
    for categoria, articulo in pares:
        categoria_final = categoria or clasificar(articulo)
        productos.append({
            'nombre': articulo,
            'peso_kg': peso_por_nombre.get((categoria_final or '').lower()),
            'categoria': categoria_final,
        })

    return productos or _vacio()
