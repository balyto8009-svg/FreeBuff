"""
importador.py
Núcleo de carga a la base de datos Django:

  - Cliente: se crea si no existe (el REMITENTE de la factura vieja es el
    cliente que envía desde Miami). Si ya existe se COMPLETAN sus datos
    (domicilio/teléfono) sin sobrescribir lo que ya tiene.
  - Destinatario: se crea si no existe (por CI, o por nombre dentro del mismo
    cliente) con reparto, municipio y provincia coherentes. Si coincide con
    uno existente solo se rellenan los datos que faltan: nunca se duplica.
    Los apellidos ausentes se completan con la palabra «APELLIDO» y el CI
    ausente con 10000000000.

  - Paquete / EventoTracking / Factura: la importación es COMPLETA. Cada
    factura genera un paquete con su código de seguimiento, su evento de
    tracking acorde al estado elegido y su factura histórica pagada.
    (Estuvo desactivado durante la carga masiva de contactos; el bloque
    comentado original queda documentado en el historial del repositorio.)

Idempotencia: cada imagen se registra en ImportacionFactura; si se vuelve a
procesar la misma imagen (mismo nombre + mismo hash de contenido) no se
duplican registros y se devuelve el resultado anterior.
"""
import hashlib
import logging
import re
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from apps.core.models import Cliente, Destinatario, Paquete, Factura
from django.utils import timezone
from apps.tracking.models import EventoTracking
from services.codigo_service import CodigoService

from .texto import capitalizar
from .geocoder import geolocalizar

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Valores de relleno para facturas viejas incompletas
# ------------------------------------------------------------------
APELLIDO_POR_DEFECTO = "APELLIDO"
CI_POR_DEFECTO = "10000000000"
PROVINCIA_POR_DEFECTO = "HOL"
MUNICIPIO_POR_DEFECTO = "HLG"
REPARTO_POR_DEFECTO = "CC"   # Centro Ciudad (reparto válido de Holguín)
LAT_POR_DEFECTO = 20.88691871
LON_POR_DEFECTO = -76.25923043
TELEFONO_POR_DEFECTO = "00000000"

# El modelo de Destinatario solo admite letras, espacios, puntos y guiones, y
# exige al menos un nombre y dos apellidos (validar_nombre_completo).
RE_NOMBRE_INVALIDO = re.compile(r"[^A-Za-zÁÉÍÓÚÑáéíóúñ\s\.\-]")


# ------------------------------------------------------------------
# Registro de importaciones (idempotencia)
# ------------------------------------------------------------------
def _hash_contenido(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


class ImportacionFactura:
    """Proxy mínimo sobre una tabla JSON persistente (sin migraciones)."""
    _RUTA = None  # se define en el management command (singleton simple)

    @staticmethod
    def registrar(nombre_archivo, hash_archivo, estado, detalle):
        from .registro import registrar_importacion
        return registrar_importacion(nombre_archivo, hash_archivo, estado, detalle)

    @staticmethod
    def buscar(nombre_archivo, hash_archivo):
        from .registro import buscar_importacion
        return buscar_importacion(nombre_archivo, hash_archivo)


# ------------------------------------------------------------------
# Utilidades de coincidencia
# ------------------------------------------------------------------
def _dq(valor, places=2):
    """Float/int/str -> Decimal cuantizado (los DecimalField exigen un máx.
    de decimales y un float Python los rompe con 17 dígitos)."""
    if valor is None:
        return None
    exp = Decimal(1).scaleb(-places)
    return Decimal(str(valor)).quantize(exp, rounding=ROUND_HALF_UP)


def _norm(t):
    """Normaliza nombres: sin acentos, mayúsculas, espacios simples."""
    import unicodedata
    t = (t or "").strip().upper()
    t = "".join(c for c in unicodedata.normalize("NFD", t)
                if unicodedata.category(c) != "Mn")
    return " ".join(t.split())


def _vacio(valor):
    return valor is None or str(valor).strip() == ""


def _limpiar_nombre(texto):
    """Quita caracteres que el modelo de Destinatario rechaza."""
    limpio = RE_NOMBRE_INVALIDO.sub(" ", str(texto or ""))
    return " ".join(limpio.split())


def _nombre_destinatario(nombre):
    """
    Nombre apto para `Destinatario.save()`: mínimo tres palabras (un nombre y
    dos apellidos). Los apellidos que falten se completan con «APELLIDO» en
    MAYÚSCULAS (se añade después de capitalizar para no perder las mayúsculas).
    """
    partes = [p for p in _limpiar_nombre(capitalizar(nombre)).split() if len(p) >= 2]
    if not partes:
        partes = ["Sin", "Nombre"]
    while len(partes) < 3:
        partes.append(APELLIDO_POR_DEFECTO)
    return " ".join(partes)[:100]


def _primer_nombre(nombre):
    partes = (nombre or "").split()
    return partes[0] if partes else ""


def _codigo_valido(valor, opciones, defecto=""):
    """Código de catálogo (provincia/municipio/reparto); si no existe, el
    valor por defecto. Evita que `full_clean()` rechace una factura entera."""
    codigos = {codigo for codigo, _ in opciones}
    candidato = (valor or "").strip().upper()
    return candidato if candidato in codigos else defecto


def _ci_real(ci):
    """CI utilizable para emparejar: None si viene vacío o es el de relleno."""
    valor = re.sub(r"\D", "", str(ci or ""))
    if not valor or valor == CI_POR_DEFECTO or len(valor) > 11:
        return None
    return valor


def _telefono_opcional(valor):
    """Teléfono de Cuba: 8 dígitos o None (el modelo rechaza otra cosa)."""
    digitos = re.sub(r"\D", "", str(valor or "").replace("+53", ""))
    return digitos if len(digitos) == 8 else None


def _ubicacion(datos_dest):
    """
    Provincia/municipio/reparto coherentes con las validaciones del modelo:
    el municipio solo aplica en Holguín y el reparto solo en el municipio
    Holguín. Así `Destinatario.save()` no falla con facturas incompletas.
    """
    provincia = _codigo_valido(datos_dest.get("provincia"),
                               Destinatario.PROVINCIAS_CUBA, PROVINCIA_POR_DEFECTO)
    if provincia != "HOL":
        return provincia, "", ""
    municipio = _codigo_valido(datos_dest.get("municipio"),
                               Destinatario.MUNICIPIOS_HOLGUIN, MUNICIPIO_POR_DEFECTO)
    if municipio != "HLG":
        return provincia, municipio, ""
    reparto = _codigo_valido(datos_dest.get("reparto"),
                             Destinatario.REPARTOS_HOLGUIN, REPARTO_POR_DEFECTO)
    return provincia, municipio, reparto


def _mejor_texto(actual, nuevo):
    """De dos textos, el que más datos aporte (más palabras y más largo)."""
    actual = str(actual or "").strip()
    nuevo = str(nuevo or "").strip()
    if not nuevo:
        return actual
    if not actual:
        return nuevo
    return nuevo if (len(nuevo.split()), len(nuevo)) > (len(actual.split()), len(actual)) else actual


# ------------------------------------------------------------------
# Cliente
# ------------------------------------------------------------------
def _obtener_o_crear_cliente(datos_rem):
    """
    Cliente por nombre normalizado; si ya existe se COMPLETAN los datos que
    falten (domicilio, teléfono) sin sobrescribir lo que ya tiene. Así varias
    facturas del mismo remitente no duplican el cliente: se conserva el
    registro y se fusiona solo lo que falta.
    """
    nombre = _norm(datos_rem.get("nombre")) or "CLIENTE DE FACTURA ANTIGUA"
    nombre_legible = (capitalizar(nombre) or "Cliente")[:100]
    domicilio = (capitalizar(datos_rem.get("domicilio")) or "")[:200]
    telefono = (datos_rem.get("telefono") or "").strip()[:20]

    cliente = Cliente.objects.filter(nombre_completo__iexact=nombre_legible).first()
    if cliente is None:
        # Tolerancia con variantes de escritura (acentos/espacios)
        for candidato in Cliente.objects.all():
            if _norm(candidato.nombre_completo) == nombre:
                cliente = candidato
                break
    if cliente:
        return _fusionar_cliente(cliente, nombre_legible, domicilio, telefono)

    cliente = Cliente.objects.create(
        nombre_completo=nombre_legible,
        domicilio=domicilio,
        telefono=telefono,
        activo=True,
    )
    return cliente, True


def _obtener_cliente_sin_crear(datos_rem):
    """Busca el cliente de la factura con las MISMAS reglas de coincidencia
    que _obtener_o_crear_cliente, pero SIN crearlo. Devuelve (cliente, None)
    si existe o (None, nombre_que_se_crearía) si no."""
    nombre = _norm(datos_rem.get("nombre")) or "CLIENTE DE FACTURA ANTIGUA"
    nombre_legible = (capitalizar(nombre) or "Cliente")[:100]

    cliente = Cliente.objects.filter(nombre_completo__iexact=nombre_legible).first()
    if cliente is None:
        for candidato in Cliente.objects.all():
            if _norm(candidato.nombre_completo) == nombre:
                cliente = candidato
                break
    return cliente, (None if cliente else nombre_legible)


def _fusionar_cliente(cliente, nombre, domicilio, telefono):
    """Completa los campos vacíos del cliente con los datos de la factura."""
    cambios = []
    mejor = _mejor_texto(cliente.nombre_completo, nombre)
    if mejor != cliente.nombre_completo:
        cliente.nombre_completo = mejor
        cambios.append("nombre_completo")
    for campo, valor in (("domicilio", domicilio), ("telefono", telefono)):
        if _vacio(getattr(cliente, campo)) and not _vacio(valor):
            setattr(cliente, campo, valor)
            cambios.append(campo)
    if cambios:
        cliente.save(update_fields=cambios)
    return cliente, False


# ------------------------------------------------------------------
# Destinatario
# ------------------------------------------------------------------
def _destinatario_por_norm(cliente, nombre, reparto, solo_primer_nombre=False):
    """
    Fallback de coincidencia SIN ACENTOS (mismas reglas que
    _obtener_o_crear_cliente hace con _norm): «JOSÉ MARÍA PÉREZ» y
    «JOSE MARIA PEREZ» son la misma persona, así las variantes de escritura
    no crean duplicados. Comparación en Python con _norm porque el iexact de
    SQL no ignora los acentos. Si hay varios homónimos se prefiere el del
    mismo reparto; con solo_primer_nombre solo se exige coincidencia del
    primer nombre (facturas que traen únicamente el de pila, como el
    fallback istartswith de siempre). Devuelve el Destinatario o None.
    """
    nombre_norm = _norm(nombre)
    objetivo = nombre_norm.split()[0] if solo_primer_nombre else nombre_norm
    if not objetivo:
        return None
    coincidencias = []
    for d in Destinatario.objects.filter(cliente=cliente):
        partes = _norm(d.nombre_completo or "").split()
        if solo_primer_nombre:
            if len(partes) <= 1 or partes[0] != objetivo:
                continue
        elif " ".join(partes) != nombre_norm:
            continue
        coincidencias.append(d)
    if reparto:
        for d in coincidencias:
            if d.reparto == reparto:
                return d
    return coincidencias[0] if coincidencias else None


def _buscar_destinatario_existente(cliente, datos_dest):
    """Primera fase de _obtener_o_crear_destinatario (coincidencia sin crear):
    1) mismo CI real; 2) mismo cliente + nombre; 2b) mismo cliente + primer
    nombre cuando la factura solo trae el nombre de pila. Devuelve el
    Destinatario existente o None. Reutilizada para mostrar en el mapa de la
    revisión la ubicación que TIENE el destinatario en la BD."""
    nombre = _nombre_destinatario(datos_dest.get("nombre"))
    ci = _ci_real(datos_dest.get("ci"))
    _, _, reparto = _ubicacion(datos_dest)

    if ci:
        existente = Destinatario.objects.filter(ci=ci).first()
        if existente:
            return existente

    if cliente is None:
        return None
    qs = Destinatario.objects.filter(cliente=cliente, nombre_completo__iexact=nombre)
    existente = (qs.filter(reparto=reparto).first() if reparto else None) or qs.first()
    if existente is None:
        # Fallback SIN ACENTOS (como _obtener_o_crear_cliente con _norm):
        # evita duplicados por variantes de escritura del mismo nombre.
        existente = _destinatario_por_norm(cliente, nombre, reparto)
    if existente is None:
        primer = _primer_nombre(nombre)
        if primer and len((datos_dest.get("nombre") or "").split()) <= 1:
            candidatos = Destinatario.objects.filter(
                cliente=cliente, nombre_completo__istartswith=f"{primer} ")
            existente = (candidatos.filter(reparto=reparto).first()
                         if reparto else None) or candidatos.first()
            if existente is None:
                # Mismo fallback sin acentos para el nombre de pila solo
                existente = _destinatario_por_norm(
                    cliente, nombre, reparto, solo_primer_nombre=True)
    return existente


def _destinatario_ya_existe_por_nombre_y_direccion(cliente, datos_dest):
    """Verificación anti-duplicados ANTES de importar: devuelve el
    Destinatario si ya existe uno del mismo cliente con el MISMO nombre y la
    MISMA dirección exacta (comparación sin acentos ni mayúsculas); None si
    es nuevo. Si la factura trae la dirección vacía vale la coincidencia por
    nombre (la de las reglas de siempre); si trae dirección distinta, es
    otra persona/domicilio y sí se importa como destinatario nuevo."""
    if cliente is None:
        return None
    nombre_factura = _nombre_destinatario(datos_dest.get("nombre"))
    if not nombre_factura or nombre_factura.startswith("Sin Nombre"):
        return None
    nombre_norm = _norm(nombre_factura)
    domicilio_factura = _norm(datos_dest.get("domicilio") or "")
    for d in Destinatario.objects.filter(cliente=cliente):
        if _norm(d.nombre_completo or "") != nombre_norm:
            continue
        if domicilio_factura:
            if _norm(d.domicilio_exacto or "") == domicilio_factura:
                return d
        else:
            return d
    return None


def ubicacion_destinatario_existente(datos):
    """
    Para la web de revisión: si el destinatario de la factura ya existe en la
    BD (mismas reglas de coincidencia que la importación), devuelve su
    ubicación guardada como dict {lat, lon, fuente, destinatario} para que el
    mapa del formulario arranque en ese punto; None si es nuevo o no tiene
    coordenadas.
    """
    dest_datos = datos.get("destinatario") or {}
    if not (dest_datos.get("nombre") or "").strip():
        return None
    cliente, _ = _obtener_cliente_sin_crear(datos.get("remitente") or {})
    existente = _buscar_destinatario_existente(cliente, dest_datos)
    if existente and existente.latitud is not None and existente.longitud is not None:
        return {
            "lat": float(existente.latitud),
            "lon": float(existente.longitud),
            "fuente": "bd",
            "destinatario": existente.nombre_completo,
        }
    return None


def _obtener_o_crear_destinatario(cliente, datos_dest, coords,
                                  coords_manuales=False):
    """
    Coincidencia: 1) mismo CI real; 2) mismo cliente + nombre; 3) crear nuevo.
    Si el destinatario ya existe solo se rellenan los datos que falten.
    Coordenadas: tuple (lat, lon) o None. `coords_manuales` indica que el
    usuario MOVIÓ el marcador en el mapa de revisión: entonces la ubicación
    elegida a mano se guarda también en el destinatario existente (antes
    solo la recibía el paquete importado).
    """
    nombre = _nombre_destinatario(datos_dest.get("nombre"))
    ci = _ci_real(datos_dest.get("ci"))
    provincia, municipio, reparto = _ubicacion(datos_dest)

    # Coincidencia con lo ya guardado (mismas reglas que usa la web de
    # revisión para pre-cargar la ubicación del mapa)
    existente = _buscar_destinatario_existente(cliente, datos_dest)
    if existente:
        return _fusionar_destinatario(
            existente, cliente, nombre, ci, datos_dest,
            provincia, municipio, reparto, coords=coords,
            coords_manuales=coords_manuales)

    lat, lon = (coords or (None, None))[:2]
    destinatario = Destinatario.objects.create(
        cliente=cliente,
        nombre_completo=nombre,
        ci=ci or CI_POR_DEFECTO,
        domicilio_exacto=(capitalizar(datos_dest.get("domicilio")) or "Sin dirección")[:200],
        provincia=provincia,
        municipio=municipio,
        reparto=reparto,
        telefono=_telefono_opcional(datos_dest.get("telefono")) or TELEFONO_POR_DEFECTO,
        telefono2=_telefono_opcional(datos_dest.get("telefono2")),
        latitud=_dq(lat if lat is not None else LAT_POR_DEFECTO, 8),
        longitud=_dq(lon if lon is not None else LON_POR_DEFECTO, 8),
    )
    return destinatario, True


def _fusionar_destinatario(destinatario, cliente, nombre, ci, datos_dest,
                           provincia, municipio, reparto, coords=None,
                           coords_manuales=False):
    """
    Rellena SOLO los datos que faltan del destinatario; nunca sobrescribe un
    valor ya informado. Los apellidos ausentes ya vienen en `nombre` con
    «APELLIDO» y el CI ausente con 10000000000.

    Única excepción (coords_manuales): si el usuario movió el marcador en el
    mapa de revisión, la ubicación elegida a mano se guarda en el
    destinatario; antes esas coordenadas solo llegaban al EventoTracking del
    paquete importado y la BD del destinatario quedaba desactualizada. Sin
    movimiento manual solo se completan las coordenadas si faltan.
    """
    cambios = []
    mejor = _mejor_texto(destinatario.nombre_completo, nombre)
    if mejor != destinatario.nombre_completo:
        destinatario.nombre_completo = mejor
        cambios.append("nombre_completo")

    ci_actual = _ci_real(destinatario.ci)
    if ci and ci != ci_actual:
        # CI real en la factura: corrige el de relleno
        destinatario.ci = ci
        cambios.append("ci")
    elif _vacio(destinatario.ci):
        destinatario.ci = CI_POR_DEFECTO
        cambios.append("ci")

    # ---------- Ubicación en el mapa ----------
    lat, lon = (coords or (None, None))[:2]
    if lat is not None and lon is not None:
        lat_q, lon_q = _dq(lat, 8), _dq(lon, 8)
        if coords_manuales:
            if (destinatario.latitud != lat_q
                    or destinatario.longitud != lon_q):
                destinatario.latitud = lat_q
                destinatario.longitud = lon_q
                cambios.extend(["latitud", "longitud"])
        else:
            # Geolocalización automática: solo rellena lo que falta.
            if destinatario.latitud is None:
                destinatario.latitud = lat_q
                cambios.append("latitud")
            if destinatario.longitud is None:
                destinatario.longitud = lon_q
                cambios.append("longitud")

    for campo, valor in (
        ("domicilio_exacto", (capitalizar(datos_dest.get("domicilio")) or "")[:200]),
        ("telefono", _telefono_opcional(datos_dest.get("telefono"))),
        ("telefono2", _telefono_opcional(datos_dest.get("telefono2"))),
        ("provincia", provincia),
        ("municipio", municipio),
        ("reparto", reparto),
    ):
        if _vacio(getattr(destinatario, campo)) and not _vacio(valor):
            setattr(destinatario, campo, valor)
            cambios.append(campo)

    if cambios:
        try:
            destinatario.save(update_fields=cambios)
        except Exception as e:  # nunca interrumpir la importación
            logger.warning("No se pudo actualizar el destinatario %s: %s",
                           destinatario.id, e)
    return destinatario, False


# ------------------------------------------------------------------
# Reparto de peso por categoría (se guarda en pesos_categoria del paquete)
# ------------------------------------------------------------------
def _pesos_por_categoria(productos, peso_total):
    """
    Reparte el peso total de la factura entre las CATEGORÍAS CONFIGURADAS del
    sistema, clasificando cada producto por palabras clave (importador.
    clasificador). El reparto es proporcional a las unidades detectadas en cada
    categoría. Devuelve el JSON pesos_categoria {categoria_id: kg}.
    """
    from apps.core.models import Categoria
    from importador.clasificador import clasificar_producto, CATEGORIA_GENERICA

    # Unidades por categoría detectada
    unidades = {}
    for p in productos or []:
        nombre_cat = (p.get("categoria") if isinstance(p, dict) else None) \
            or clasificar_producto((p or {}).get("nombre") if isinstance(p, dict) else None)
        unidades[nombre_cat] = unidades.get(nombre_cat, 0) + ((p.get("cantidad") or 1)
                                                              if isinstance(p, dict) else 1)
    if not unidades:
        unidades = {CATEGORIA_GENERICA: 1}

    # Resolver cada nombre a una categoría real ya configurada (sin crear
    # duplicados). Si no existe, se cae a la categoría genérica «Miscelaneas».
    categorias = list(Categoria.objects.all())

    def _resolver(nombre):
        if not nombre:
            return None
        bajo = _norm(nombre).lower()
        # «Miscelanea» (singular) y otras variantes apuntan a «Miscelaneas»
        if bajo.rstrip("s") == "miscelanea":
            bajo = "miscelaneas"
        for c in categorias:
            if c.nombre.lower() == bajo:
                return c
        for c in categorias:
            if bajo in c.nombre.lower() or c.nombre.lower() in bajo:
                return c
        for c in categorias:
            if c.nombre.lower() == CATEGORIA_GENERICA.lower():
                return c
        # Último recurso: crear la categoría que falta
        cat, _ = Categoria.objects.get_or_create(nombre=nombre)
        categorias.append(cat)
        return cat

    # Fusionar categorías que resuelven a la misma (p. ej. «otros» -> «Miscelaneas»)
    por_id = {}
    for nombre_cat, cant in unidades.items():
        cat = _resolver(nombre_cat)
        if cat is not None:
            por_id[cat.id] = por_id.get(cat.id, 0) + cant

    total_unidades = sum(por_id.values()) or 1
    pesos = {}
    if peso_total:
        restante = float(peso_total)
        claves = list(por_id.keys())
        for i, cat_id in enumerate(claves):
            if i == len(claves) - 1:
                parte = round(restante, 2)
            else:
                parte = round(float(peso_total) * por_id[cat_id] / total_unidades, 2)
                restante -= parte
            if parte > 0:
                pesos[str(cat_id)] = parte
    return pesos


# ------------------------------------------------------------------
# Importación de una factura
# ------------------------------------------------------------------
def importar_factura(datos, ruta_imagen, usuario=None, usar_nominatim=True,
                     estado="recibido"):
    """
    datos: salida de parser_factura.parsear()
    ruta_imagen: para el hash de idempotencia.
    estado: estado con el que se importa el paquete ('recibido' por defecto;
            'en_cuba' para envíos ya llegados a la sede).
    Devuelve dict con el resultado (cliente, destinatario, creados, avisos).
    """
    if estado not in dict(Paquete.ESTADOS):
        estado = "recibido"
    avisos = []
    hash_archivo = _hash_contenido(ruta_imagen)
    nombre_archivo = ruta_imagen.replace("\\", "/").split("/")[-1]

    previa = ImportacionFactura.buscar(nombre_archivo, hash_archivo)
    if previa and previa.get("estado") == "ok":
        return {"omitido": True, "mensaje": "Factura ya importada",
                "previa": previa}

    dest_datos = datos.get("destinatario") or {}
    rem_datos = datos.get("remitente") or {}
    if not dest_datos.get("nombre") and not rem_datos.get("nombre"):
        return {"omitido": True,
                "error": "No se pudo leer destinatario ni remitente"}

    # ---------- Coordenadas (reparto como base + Nominatim) ----------
    # Si la revisión web corrigió la posición en el mapa, manda lo manual.
    lat = dest_datos.get("lat")
    lon = dest_datos.get("lon")
    # ¿El usuario MOVIÓ el marcador en el mapa de revisión? Si es así, la
    # ubicación elegida a mano se guarda también en el destinatario de la BD
    # (antes solo iba al EventoTracking del paquete importado).
    coords_manuales = lat is not None and lon is not None
    fuente_coord = "manual" if coords_manuales else None
    if lat is None or lon is None:
        lat = lon = None
        fuente_coord = None
        # ------------------------------------------------------------------
        # BÚSQUEDA DE COORDENADAS (reparto como base + Nominatim).
        # Se puede desactivar por llamada con usar_nominatim=False (la
        # caché de repartos sigue dando coordenadas sin petición de red).
        # ------------------------------------------------------------------
        try:
            lat, lon, fuente_coord = geolocalizar(
                dest_datos.get("domicilio"), dest_datos.get("reparto"),
                reparto_nombre=dest_datos.get("reparto_nombre"),
                municipio=dest_datos.get("municipio", "HLG"),
                usar_nominatim=usar_nominatim,
            )
        except Exception as e:
            avisos.append(f"Geolocalización falló: {e}")

    with transaction.atomic():
        cliente, cliente_creado = _obtener_o_crear_cliente(rem_datos)

        # Verificación pedida: si el destinatario de la factura YA existe en la
        # BD (mismo cliente + mismo nombre + misma dirección), NO se importa la
        # factura y se informa claramente el motivo.
        destinatario_ya = _destinatario_ya_existe_por_nombre_y_direccion(
            cliente, dest_datos)
        if destinatario_ya is not None:
            nombre_ya = destinatario_ya.nombre_completo
            nombre_mostrar = nombre_ya or (dest_datos.get("nombre") or "")
            mensaje = (
                f"Factura NO importada: el destinatario '{nombre_mostrar}' "
                f"ya existe en la base de datos (mismo cliente, nombre y "
                f"dirección)."
            )
            avisos.append(mensaje)
            ImportacionFactura.registrar(nombre_archivo, hash_archivo,
                                         "destinatario_existente", {
                                             "mensaje": mensaje,
                                             "cliente": cliente.nombre_completo,
                                             "destinatario": nombre_ya,
                                         })
            return {
                "omitido": True,
                "error": mensaje,
                "mensaje": mensaje,
                "destinatario_existe": True,
                "cliente": cliente.nombre_completo,
                "destinatario": nombre_ya,
                "avisos": avisos,
            }

        destinatario, destinatario_creado = _obtener_o_crear_destinatario(
            cliente, dest_datos, (lat, lon), coords_manuales=coords_manuales)

        # ==============================================================
        # PAQUETES / PRODUCTOS (la importación es completa: paquete +
        # tracking + factura en cada confirmación)
        # ==============================================================
        fecha_recepcion = None
        if datos.get("fecha"):
            from datetime import datetime
            try:
                dt = datetime.fromisoformat(datos["fecha"] + "T12:00:00")
                fecha_recepcion = timezone.make_aware(dt)
            except ValueError:
                pass

        descripcion = datos.get("descripcion_completa") or "Artículos varios"
        peso = _dq(datos.get("peso_kg") or 0, 2)
        tarifa = _dq(datos.get("precio") or 0, 2)

        servicio = CodigoService()
        paquete = Paquete(
            cliente=cliente,
            destinatario=destinatario,
            codigo_seguimiento=servicio.generar_codigo_seguimiento(),
            descripcion=descripcion,
            peso_total_kg=peso,
            pesos_categoria=_pesos_por_categoria(datos.get("productos"),
                                                 datos.get("peso_kg") or 0),
            tarifa=tarifa,
            tarifa_original=tarifa,
            estado=estado,
            creado_por=usuario,
            observaciones=(f"Importado de factura vieja ({nombre_archivo}); "
                           f"envío {datos.get('numero_envio') or 's/n'}"),
        )
        if fecha_recepcion:
            paquete.save()
            Paquete.objects.filter(pk=paquete.pk).update(
                fecha_recepcion=fecha_recepcion)
        else:
            paquete.save()

        # ---------- Tracking acorde al estado elegido ----------
        tipo_evento = {
            "en_cuba": "llegada_cuba",
            "recibido": "recibido",
            "consolidado": "consolidado",
            "en_transito": "en_transito",
            "entregado": "entregado",
        }.get(estado, "llegada_cuba")
        EventoTracking.objects.create(
            paquete=paquete,
            tipo=tipo_evento,
            descripcion=(f"Importado del formato viejo: factura "
                         f"{nombre_archivo} (envío {datos.get('numero_envio') or 's/n'})"),
            ubicacion="Holguín, Cuba" if tipo_evento == "llegada_cuba" else "",
            usuario=usuario,
            latitud=_dq(lat, 8),
            longitud=_dq(lon, 8),
        )

        # ---------- Factura histórica ----------
        numero = servicio.generar_numero_factura()
        Factura.objects.create(
            paquete=paquete,
            numero_factura=numero,
            subtotal=tarifa,
            impuesto=0,
            descuento=0,
            total=tarifa,
            estado="pagada",
            metodo_pago="Importado (formato viejo)",
            observaciones=f"Importada desde {nombre_archivo}",
        )
        # ==============================================================

    ImportacionFactura.registrar(nombre_archivo, hash_archivo, "ok", {
        "paquete": paquete.codigo_seguimiento,
        "cliente": cliente.nombre_completo,
        "cliente_creado": cliente_creado,
        "destinatario": destinatario.nombre_completo,
        "destinatario_creado": destinatario_creado,
        "fuente_coords": fuente_coord,
    })
    return {
        "omitido": False,
        "paquete": paquete.codigo_seguimiento,
        "mensaje": f"Factura importada: paquete {paquete.codigo_seguimiento}",
        "cliente": cliente.nombre_completo,
        "cliente_creado": cliente_creado,
        "destinatario": destinatario.nombre_completo,
        "destinatario_creado": destinatario_creado,
        "reparto": dest_datos.get("reparto_nombre"),
        "coords": (lat, lon, fuente_coord),
        "avisos": avisos,
    }
