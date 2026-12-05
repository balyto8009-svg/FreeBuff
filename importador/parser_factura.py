"""
parser_factura.py
Parser del formato viejo de factura (AH Travel "PAQUETES - RELACION DE
ARTICULOS"). Entrada: las líneas del OCR con sus cajas (salida de
ocr_worker). Salida: dict con datos estructurados.

Estructura observada en las imágenes reales:
  - Cabecera AH Travel (dirección Miami, teléfono, e-mail) a la izquierda.
  - Bloque derecho por filas: "Envio: 12-1", "Peso: 10.00 11:44 AM",
    "Fecha: 3/31/2026" (formato US M/D/Y), "Paquete No: 11753/EXPRESS",
    "Mercancia: 0.00", "Precio: 49.90". El OCR separa a veces la etiqueta
    del valor en líneas distintas y a veces pega dos valores
    ("10.0010:53 AM"): se resuelve por geometría (misma franja vertical).
  - Columnas DESTINATARIO (izquierda) y REMITENTE (derecha): nombre,
    renglones de dirección (el reparto suele venir en alguno: "RPTO
    PARERA", "ZAYAS HOLGUIN", "RPTO EMILIO BARCENAS"), teléfono de 8
    dígitos (a veces 2), "CI:NNNNNNNNNNN" y el teléfono US del remitente.
  - "Descripcion": renglones "N ARTICULO..." con la cantidad al inicio
    (hay un renglón no-numérico "ENVIO EXPRESS" que se descarta).
  - Pie: firmas, empleado y página (ruido).
"""
import re

from .clasificador import clasificar_productos
from .texto import capitalizar

# -----------------------------------------
# Expresiones regulares del formato
# -----------------------------------------
RE_PESO = re.compile(r"Peso\b", re.I)
RE_FECHA = re.compile(r"Fecha\b", re.I)
RE_PRECIO = re.compile(r"Precio\b", re.I)
RE_MERCANCIA = re.compile(r"Mercancia\b", re.I)
RE_ENVIO = re.compile(r"Envio\b\s*:?\s*(\S+)?", re.I)
RE_VALOR_CON_HORA = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(\d{1,2}:\d{2})?\s*(AM|PM)?$", re.I)
RE_FECHA_US = re.compile(r"(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})")
RE_CI = re.compile(r"CI:?\s*([0-9]{9,11})", re.I)
RE_TEL_CU = re.compile(r"^\d{8}$")                               # Cuba
RE_TEL_US = re.compile(r"^\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}$")  # Miami
RE_CANTIDAD = re.compile(r"^(\d{1,3})\s+(.+)$")
RE_FIRMA = re.compile(r"f[ií]r?ma?s+del\s+(cliente|empleado)", re.I)
RE_PAGINA = re.compile(r"^Pagina\s+\d+", re.I)
RE_EMPLEADO = re.compile(r"Empl\.?:", re.I)
RE_RUIDO_CABECERA = re.compile(r"^(Ah Travel|4750 NW|MIAMI FL|Ph\.|Fax:|Email:)", re.I)
RE_TITULOS = re.compile(
    r"^(DESTINATARIO|REMITENTE|Descripcion|PAQUETES|RELACION DE ARTICULOS|"
    r"Envio:|Peso:|Fecha:|Paquete No:|Mercancia:|Precio:)",
    re.I,
)

# Municipios de Holguín (códigos del modelo Destinatario)
MUNICIPIOS = {
    "MAYARI": "MAY", "HOLGUIN": "HLG", "CUETO": "CUT", "BANES": "BAN",
    "ANTILLA": "ANT", "CALIXTO": "CGA", "CACOCUM": "CAC", "GIBARA": "GIB",
    "BAGUANO": "BAG", "MOA": "MOA", "SAGUA": "STA", "NORIS": "UNO",
    "FRANK PAIS": "FPA",
}

# Repartos de la ciudad de Holguín (igual que Destinatario.REPARTOS_HOLGUIN)
REPARTOS = {
    "VISTA ALEGRE": "VAL", "PIEDRA BLANCA": "PBL", "HARLEM": "HAR",
    "LENIN": "LEN", "PARERA": "PAR", "CIUDAD JARDIN": "CJA",
    "JARDIN": "CJA", "EL LLANO": "ELL", "LLANO": "ELL",
    "NUEVO LLANO": "NLL", "ALCIDES PINO": "API", "PINO": "API",
    "LOS GUILLENES": "LGU", "GUILLENES": "LGU", "LOS LIRIOS": "LLI",
    "LIRIOS": "LLI", "ZAYAS": "ZAY", "LA QUINTA": "LQU",
    "DAGOBERTO SANFIELD": "SNF", "SANFIELD": "SNF", "PERALTA": "PER",
    "LIBERTAD": "LIB", "PUEBLO NUEVO": "PNU", "VILLA NUEVA": "VN1",
    "HILDA TORRES": "HTO", "26 DE JULIO": "26J", "RAMON QUINTANA": "RQU",
    "EMILIO BARCENAS": "EBA", "BARCENAS": "EBA", "SANTIESTEBAN": "SAN",
    "LA ADUANA": "LAD", "NUEVO HOLGUIN": "NHO", "PEDRO DIAZ COELLO": "PDC",
    "HERMANOS AGUILERA": "HAG", "PITALUGA": "PIT", "MAYABE": "MAB",
    "CAYO DE MAYABE": "CMA", "SAN RAFAEL": "SRA", "LAS BIAJACAS": "LBI",
    "BIAJACAS": "LBI", "SAO ARRIBA": "SAR", "AGUAS CLARAS": "ACL",
    "EL PARAISO": "EPA", "PARAISO": "EPA", "SAN ANDRES": "SAD",
    "LUZ": "LUZ", "CENTRO CIUDAD": "CC", "JOSE DIAZ": "JD",
    "SALIDA SAN ANDRES": "SSA", "EDECIO PEREZ": "EP", "YAREYAL": "YAR",
    "EL COCO": "ELC", "GUIRABO": "GUI", "18 DE SEPTIEMBRE": "18S",
    "ALEX URQUIOLA": "AU", "URQUIOLA": "AU", "IBEROAMERICANO": "IBE",
}


def _limpiar(t):
    return (t or "").strip()


def _es_ruido(t):
    tu = t.upper()
    return bool(
        RE_TITULOS.match(tu) or RE_FIRMA.search(tu) or RE_PAGINA.match(tu)
        or RE_EMPLEADO.match(tu) or RE_RUIDO_CABECERA.match(tu)
    )


def _num(texto):
    try:
        return float(str(texto).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _cabecera(lineas):
    """
    Extrae peso, fecha (US), precio, mercancía y número de envío del bloque
    derecho, resolviendo por geometría: cada etiqueta ("Peso:", "Fecha:"...)
    capta los textos que quedan a su derecha EN LA MISMA franja vertical.
    """
    cab = {"peso": None, "fecha": None, "precio": None, "mercancia": None,
           "envio": None}
    filas = {}  # campo -> {y, x_derecha_etiqueta, valores: [(x, texto)]}

    # 1) Localizar las etiquetas
    for l in lineas:
        t = _limpiar(l["texto"])
        caja = l["caja"]
        for campo, regex in (("envio", RE_ENVIO), ("peso", RE_PESO),
                             ("fecha", RE_FECHA), ("precio", RE_PRECIO),
                             ("mercancia", RE_MERCANCIA)):
            if filas.get(campo):
                continue
            m = regex.match(t)
            if m:
                filas[campo] = {"y": (caja[1] + caja[3]) / 2,
                                "x": caja[2], "valores": []}
                if campo == "envio" and m.group(1):
                    filas[campo]["valores"].append((caja[2], m.group(1)))

    # 2) Cada línea se asigna a la etiqueta cuya fila está MÁS CERCANA
    #    verticalmente (las filas distan ~31 px; una franja amplia mezcla)
    for l in lineas:
        t = _limpiar(l["texto"])
        caja = l["caja"]
        y_centro = (caja[1] + caja[3]) / 2
        if any(r.match(t) for r in (RE_ENVIO, RE_PESO, RE_FECHA,
                                    RE_PRECIO, RE_MERCANCIA)):
            continue
        mejor_campo, mejor_dy = None, 1e9
        for campo, info in filas.items():
            if caja[0] < info["x"] - 15:
                continue  # no está a la derecha de esa etiqueta
            dy = abs(info["y"] - y_centro)
            if dy < mejor_dy:
                mejor_campo, mejor_dy = campo, dy
        if mejor_campo and mejor_dy < 22:
            filas[mejor_campo]["valores"].append((caja[0], t))

    # 3) Interpretar
    for campo, info in filas.items():
        valores = [v for _, v in sorted(info["valores"])]
        texto = " ".join(valores).strip()
        if not texto:
            continue
        if campo == "peso":
            m = RE_VALOR_CON_HORA.match(texto)
            cab["peso"] = _num(m.group(1)) if m else _num(valores[0])
        elif campo == "fecha":
            m = RE_FECHA_US.search(texto)
            if m:
                a, b, y = m.groups()  # formato US M/D/Y (a veces D/M/Y)
                y = y if len(y) == 4 else f"20{y}"
                if int(a) > 12:          # imposible que sea mes -> D/M/Y
                    dia, mes = int(a), int(b)
                else:                     # por defecto M/D/Y
                    mes, dia = int(a), int(b)
                try:
                    cab["fecha"] = f"{int(y):04d}-{mes:02d}-{dia:02d}"
                except ValueError:
                    pass
        elif campo == "precio":
            cab["precio"] = _num(valores[0])
        elif campo == "mercancia":
            cab["mercancia"] = _num(valores[0])
        elif campo == "envio":
            cab["envio"] = texto
    return cab


def _columnas(lineas):
    """
    Separa la zona DESTINATARIO / REMITENTE. Devuelve (dest, rem) con
    nombre, dirección, CI y teléfonos.
    """
    centro_dest = centro_remit = None
    for l in lineas:
        tu = _limpiar(l["texto"]).upper()
        caja = l["caja"]
        if tu.startswith("DESTINATARIO") and centro_dest is None:
            centro_dest = (caja[0] + caja[2]) / 2
        elif tu.startswith("REMITENTE") and centro_remit is None:
            centro_remit = (caja[0] + caja[2]) / 2
    corte = ((centro_dest or 150) + (centro_remit or 430)) / 2

    dest = {"nombre": None, "dir": [], "ci": None, "tels": []}
    rem = {"nombre": None, "dir": [], "tels": []}

    # Zona válida: DEBAJO de los títulos DESTINATARIO/REMITENTE (ambos
    # comparten fila: una línea cuenta si su borde inferior alcanza el
    # borde inferior del título) y ENCIMA del título "Descripcion".
    y_titulos = y_descripcion = None
    for l in lineas:
        tu = _limpiar(l["texto"]).upper()
        caja = l["caja"]
        if tu.startswith("DESTINATARIO") or tu.startswith("REMITENTE"):
            y_titulos = caja[3] if y_titulos is None else min(y_titulos, caja[3])
        elif tu.startswith("DESCRIPCION"):
            y_descripcion = caja[1]

    corte_dest = centro_remit = None  # (corte calculado antes)
    for l in sorted(lineas, key=lambda l: (l["caja"][1], l["caja"][0])):
        t = _limpiar(l["texto"])
        tu = t.upper()
        caja = l["caja"]
        centro = (caja[0] + caja[2]) / 2

        if tu.startswith("DESTINATARIO") or tu.startswith("REMITENTE"):
            continue
        if _es_ruido(t):
            continue
        if y_titulos is not None and caja[3] < y_titulos:
            continue  # cabecera de Miami / datos del bulto
        if y_descripcion is not None and caja[1] >= y_descripcion:
            continue  # zona de productos y pie

        col = dest if centro < corte else rem

        m = RE_CI.search(t)
        if m and dest["ci"] is None:
            dest["ci"] = m.group(1)
            continue

        if col["nombre"] is None:
            # un nombre real contiene letras
            if re.search(r"[A-ZÁÉÍÓÚÑ]", tu):
                col["nombre"] = t
            continue

        if RE_TEL_CU.match(t) or RE_TEL_US.match(t):
            col["tels"].append(t)
        elif col is dest and re.fullmatch(r"\d{9,11}", t) and dest["ci"] is None:
            dest["ci"] = t
        else:
            col["dir"].append(t)

    return dest, rem


def _productos(lineas):
    """
    Renglones 'N ARTICULO' bajo el título Descripcion. Cada artículo se
    clasifica por palabras clave en una categoría (Alimentos, Medicamentos,
    Electrodomésticos, Ropa o la genérica «Paq»).
    """
    productos = []
    en_descripcion = False
    for l in sorted(lineas, key=lambda l: (l["caja"][1], l["caja"][0])):
        t = _limpiar(l["texto"])
        tu = t.upper()
        if tu.startswith("DESCRIPCION"):
            en_descripcion = True
            continue
        if not en_descripcion:
            continue
        if _es_ruido(t) or RE_TITULOS.match(tu):
            en_descripcion = False
            continue
        if tu.startswith("ENVIO EXPRESS"):
            continue
        m = RE_CANTIDAD.match(t)
        if m:
            productos.append({"cantidad": int(m.group(1)),
                              "nombre": m.group(2).strip(" -")})
    return clasificar_productos(productos)


def _reparto_y_municipio(dir_texto):
    dir_may = (dir_texto or "").upper()
    reparto_codigo = reparto_nombre = None
    for nombre, codigo in REPARTOS.items():
        if re.search(rf"\b{re.escape(nombre)}\b", dir_may):
            reparto_codigo = codigo
            reparto_nombre = nombre
            break
    municipio = "HLG"
    for nombre, codigo in MUNICIPIOS.items():
        if re.search(rf"\b{re.escape(nombre)}\b", dir_may):
            municipio = codigo
            break
    return reparto_codigo, reparto_nombre, municipio


def parsear(lineas, metadatos=None):
    """
    lineas: [{texto, score, caja:[x1,y1,x2,y2]}] (salida de ocr_worker)
    Devuelve un dict con los datos estructurados de la factura.
    """
    cab = _cabecera(lineas)
    dest, rem = _columnas(lineas)
    productos = _productos(lineas)

    domicilio_dest = ", ".join(dest["dir"]) if dest["dir"] else None
    reparto, reparto_nombre, municipio = _reparto_y_municipio(domicilio_dest)

    dest["telefono"] = dest["tels"][0] if dest["tels"] else None
    dest["telefono2"] = dest["tels"][1] if len(dest["tels"]) > 1 else None
    rem["telefono"] = next((t for t in rem["tels"] if RE_TEL_US.match(t)),
                           rem["tels"][0] if rem["tels"] else None)

    # Texto legible: los OCR vienen EN MAYÚSCULAS
    domicilio_dest = capitalizar(domicilio_dest)
    domicilio_rem = capitalizar(", ".join(rem["dir"]) if rem["dir"] else None)

    return {
        "numero_envio": cab["envio"],
        "fecha": cab["fecha"],
        "peso_kg": cab["peso"],
        "precio": cab["precio"],
        "mercancia": cab["mercancia"],
        "destinatario": {
            "nombre": capitalizar(dest["nombre"]),
            "domicilio": domicilio_dest,
            "ci": dest["ci"],
            "telefono": dest["telefono"],
            "telefono2": dest["telefono2"],
            "reparto": reparto,
            "reparto_nombre": reparto_nombre,
            "municipio": municipio,
            "provincia": "HOL",
        },
        "remitente": {
            "nombre": capitalizar(rem["nombre"]),
            "domicilio": domicilio_rem,
            "telefono": rem["telefono"],
        },
        "productos": productos,
        "descripcion_completa": (
            "; ".join(f"{p['cantidad']} {p['nombre']}" for p in productos)
            or None
        ),
    }
