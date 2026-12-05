"""
importador/clasificador.py
Ubicación: Miami305/importador/clasificador.py

DESCRIPCIÓN:
Clasificación de los productos de una factura vieja por PALABRAS CLAVE en las
categorías que usa el negocio (Alimentos, Medicamentos, Electrodomésticos,
Ropa y la categoría genérica «Miscelaneas»). Se usa en dos momentos:

  1. Al analizar una factura (parser_factura): cada producto recibe un campo
     `categoria`, que la web de revisión muestra para que el operador confirme.
  2. Al importar la factura (importador): el peso total se reparte entre las
     categorías reales configuradas en el sistema, proporcional a las unidades
     detectadas en cada una.

Es independiente de la base de datos: sólo devuelve NOMBRES de categoría. Quien
lo use (el importador) los resuelve contra las categorías configuradas.
"""

# ---------------------------------------------------------------------------
# Palabras clave por categoría (en minúsculas; se busca como subcadena).
# Se incluyen términos en español e inglés porque las facturas mezclan ambos.
# ---------------------------------------------------------------------------
PALABRAS_POR_CATEGORIA = {
    "Medicamentos": [
        # genéricos
        "medicina", "medicamento", "medicinal", "pastilla", "tableta", "tablet",
        "cápsula", "capsula", "capsule", "jarabe", "syrup", "gotas", "pomada",
        "ungüento", "unguento", "crema", "gel ", "suero", "inyección", "inyeccion",
        "ampolla", "tabletas", "vitamina", "vitamin", "suplemento", "supplement",
        "melatonina", "complejo", "analgésico", "analgesico", "antibiótico",
        "antibiotico", "antiinflamatorio", "antidiarreico", "antipirético",
        "desinflamatorio", "tónico", "tonico",        "mg", "mcg", "ml ", "caplet", "caplets", "naproxen", "ibuprofen",
        "acetaminophen", "meloxicam", "diphenhydramine", "loratadine",
        # principios activos comunes
        "paracetamol", "acetaminofén", "acetaminofen", "ibuprofeno", "aspirina",
        "amoxicilina", "omeprazol", "diclofenac", "loratadina", "enalapril",
        "metformina", "losartán", "losartan", "salbutamol", "prednisona",
        "aciclovir", "azitromicina", "ceftriaxona", "insulina",
        # insumos médicos
        "gasa", "venda", "curita", "apósito", "aposito", "termómetro",
        "termometro", "jeringa", "alcohol", "antibacterial",
    ],
    "Alimentos": [
        "alimento", "comida", "comestible", "arroz", "frijol", "frijoles",
        "azúcar", "azucar", "café", "cafe", "coffee", "aceite", "oil", "leche",
        "milk", "queso", "cheese", "galleta", "galletas", "cookie", "cookies",
        "pasta", "spaghetti", "macarrón", "macarron", "fideo", "harina", "flour",
        "salsa", "mayonesa", "kétchup", "ketchup", "atún", "atun", "tuna", "lata",
        "latas", "conserva", "refresco", "jugo", "juice", "soda", "malta",
        "cerveza", "vino", "chocolate", "dulce", "caramelo", "cereal", "avena",
        "comino", "condimento", "especia", "sopa", "soup", "lenteja", "garbanzo",
        "maíz", "maiz", "pan", "gelatina", "colágeno", "colageno", "miel",
        "mermelada", "yogur", "yogurt", "natilla", "salchicha", "jamón", "jamon",
        "embutido", "mortadela", "picadillo", "croqueta", "sal ", "sal,",
        "té", "te ", "té ", "sobres de te", "cafetera de", "horchata",
        "candy", "snack", "almendra", "nuez", "avellana", "pasas", "higo",
        "mantequilla", "margarina", "manteca", "vinagre", "mostaza", "aderezo",
        "caldo", "frijol negro", "gandul", "chícharo", "chicharo",
    ],
    "Electrodomésticos": [
        "electrodoméstico", "electrodomestico", "appliance", "ventilador", "fan",
        "licuadora", "blender", "batidora", "freidora", "air fryer", "freidora de aire",
        "horno", "microondas", "microwave", "televisor", "tv", "radio", "plancha",
        "iron", "olla", "ollas", "arrocera", "cafetera", "tostadora", "sandwichera",
        "wafflera", "wafle", "secadora", "refrigerador", "nevera", "lavadora",
        "aspiradora", "molinillo", "molino", "picadora", "procesador", "estufa",
        "calentador", "hervidor", "kettle", "planchita", "cargador", "power bank",
        "linterna", "bombillo", "bombilla", "foco", "extensión", "extension",
        "adaptador", "bocina", "speaker", "audífono", "audifono", "auricular",
        "control remoto", "telefono", "teléfono", "celular", "radio reloj",
        "pesa", "pesas", "máquina de coser", "maquina de coser",
    ],
    "Ropa": [
        "ropa", "clothing", "clothes", "camiseta", "camisa", "shirt", "pantalón",
        "pantalon", "pant", "blusa", "falda", "vestido", "dress", "zapato",
        "zapatos", "tenis", "sneakers", "sandalia", "chancleta", "medias",
        "calcetín", "calcetin", "calcetines", "suéter", "sueter", "chaqueta",
        "abrigo", "short", "jeans", "vaquero", "pijama", "bata", "traje",
        "gorra", "sombrero", "bufanda", "toalla", "sábana", "sabana", "pañal",
        "panal", "diaper", "bra", "blúmer", "blumer", "ropa interior", "lentes",
        "cinto", "correa", "cartera", "mochila",
    ],
}

# Categoría genérica para todo lo que no coincide con ninguna palabra clave.
# «Miscelaneas» es la categoría base del negocio (antes se llamaba «Paq»).
CATEGORIA_GENERICA = "Miscelaneas"

# Falsos positivos: términos que contienen una palabra clave pero NO son de esa
# categoría (p. ej. «pasta dental» no es un alimento).
EXCEPCIONES = {
    "pasta dental": CATEGORIA_GENERICA,
    "crema dental": CATEGORIA_GENERICA,
    "cepillo dental": CATEGORIA_GENERICA,
    "cepillo de dientes": CATEGORIA_GENERICA,
    "aceite de motor": CATEGORIA_GENERICA,
}


def palabras_default():
    """Copia de las palabras clave por defecto {categoría: [palabras]}."""
    return {nombre: list(palabras) for nombre, palabras in PALABRAS_POR_CATEGORIA.items()}


def palabras_efectivas():
    """
    {nombre_categoria: [palabras]} combinando lo CONFIGURADO en la base de datos
    (Categoria.palabras_clave) con los valores por defecto. Las categorías sin
    palabras propias usan las de por defecto (por nombre). Nunca falla: si la
    base de datos no está disponible devuelve sólo los valores por defecto.
    """
    try:
        from apps.core.models import Categoria
        efectivas = {}
        for c in Categoria.objects.all():
            propias = [str(p).strip().lower()
                       for p in (c.palabras_clave or []) if str(p).strip()]
            efectivas[c.nombre] = propias or list(PALABRAS_POR_CATEGORIA.get(c.nombre, []))
        # Categorías por defecto que no existan en la BD (p. ej. Ropa)
        for nombre, palabras in PALABRAS_POR_CATEGORIA.items():
            efectivas.setdefault(nombre, list(palabras))
        return efectivas
    except Exception:
        return palabras_default()


def clasificar_producto(nombre, palabras=None):
    """
    Devuelve el nombre de categoría detectado para un artículo.
    `palabras` permite reutilizar un mapa ya cargado: {categoría: [palabras]}.
    """
    texto = (nombre or "").lower()
    if not texto:
        return CATEGORIA_GENERICA
    for termino, categoria in EXCEPCIONES.items():
        if termino in texto:
            return categoria
    mapa = palabras if palabras is not None else palabras_efectivas()
    for categoria, lista in mapa.items():
        if any(p in texto for p in lista):
            return categoria
    return CATEGORIA_GENERICA


def clasificar_productos(productos, palabras=None):
    """
    Añade (o corrige) el campo `categoria` de cada producto.
    Muta la lista recibida y la devuelve para encadenar. Carga las palabras
    clave configuradas UNA sola vez para todos los productos.
    """
    mapa = palabras if palabras is not None else palabras_efectivas()
    for p in productos or []:
        if not isinstance(p, dict):
            continue
        p["categoria"] = clasificar_producto(p.get("nombre"), mapa)
    return productos


def resumen_por_categoria(productos):
    """Cuenta unidades por categoría detectada. Útil para la revisión web."""
    resumen = {}
    for p in productos or []:
        categoria = (p.get("categoria") if isinstance(p, dict) else None) \
            or clasificar_producto((p or {}).get("nombre") if isinstance(p, dict) else None)
        resumen[categoria] = resumen.get(categoria, 0) + ((p.get("cantidad") or 1)
                                                          if isinstance(p, dict) else 1)
    return resumen
