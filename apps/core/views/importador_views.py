"""
apps/core/views/importador_views.py
Ubicación: Miami305/apps/core/views/importador_views.py

DESCRIPCIÓN:
API del importador de facturas escaneadas (formato viejo). El análisis
(OCR + parser) corre en segundo plano y tarda minutos; estas vistas son
rápidas: encolan, consultan estado, sirven la imagen y confirman/descartan
cada factura ANTES de escribirla en la base de datos.

Roles: SOLO el superusuario (la importación masiva es una operación
administrativa).
"""
import json
import logging
import os
import re
import sys

from django.conf import settings
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))

from importador import analisis, ocr_cliente  # noqa: E402
from importador import revisiones_store as store  # noqa: E402
from importador.geocoder import geolocalizar  # noqa: E402
from importador.importador import importar_factura  # noqa: E402

from apps.core.models import Paquete  # noqa: E402
from apps.core.permissions.roles import requiere_rol  # noqa: E402

logger = logging.getLogger(__name__)

# ============================================================
# Helpers
# ============================================================


RE_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _limpiar_error(txt):
    """Quita códigos de color ANSI y recorta el stderr del worker."""
    if not txt:
        return None
    return RE_ANSI.sub("", str(txt))[-300:]


def _resumen_json(hash_archivo, rev, con_datos=True):
    """Serializa una entrada del store para la web."""
    out = {
        "hash": hash_archivo,
        "archivo": rev.get("archivo"),
        "estado": rev.get("estado"),
        "iniciado": rev.get("iniciado"),
        "terminado": rev.get("terminado"),
        "error": _limpiar_error(rev.get("error")),
        "paquete": rev.get("paquete"),
    }
    if con_datos and rev.get("datos"):
        out["datos"] = rev["datos"]
    return out


def _coordenadas_datos(datos, usar_nominatim):
    """
    (lat, lon, fuente) para los datos del parser. Con la caché de repartos
    no hay petición de red y la respuesta sigue siendo inmediata.
    """
    dest = datos.get("destinatario") or {}
    try:
        return geolocalizar(
            dest.get("domicilio"), dest.get("reparto"),
            reparto_nombre=dest.get("reparto_nombre"),
            municipio=dest.get("municipio", "HLG"),
            usar_nominatim=usar_nominatim,
        )
    except Exception:
        return None, None, None


# ============================================================
# 1) Escanear una carpeta: encola y responde al instante
# ============================================================

@requiere_rol()  # sin roles: solo el superusuario
@require_http_methods(["POST"])
def escanear_carpeta(request):
    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "JSON inválido"}, status=400)

    carpeta = (payload.get("carpeta") or "").strip()
    if not carpeta or not os.path.isdir(carpeta):
        return JsonResponse(
            {"error": f"La carpeta no existe en el servidor: {carpeta}"}, status=400)
    if not ocr_cliente.ocr_disponible():
        return JsonResponse(
            {"error": "No está disponible el entorno de OCR (ocr_venv) "
                      "en el servidor."}, status=503)

    imagenes = ocr_cliente.listar_imagenes(carpeta)
    if not imagenes:
        return JsonResponse({"error": "No hay imágenes en esa carpeta"}, status=400)

    nuevos = ya_vistos = 0
    for ruta in imagenes:
        try:
            hash_archivo = ocr_cliente.hash_archivo(ruta)
        except OSError:
            continue
        if store.buscar(hash_archivo):
            ya_vistos += 1
            continue
        store.crear_pendiente(
            hash_archivo, ruta.replace("\\", "/").split("/")[-1], ruta)
        nuevos += 1

    analisis.asegurar_hilo()

    return JsonResponse({
        "success": True,
        "nuevas": nuevos,
        "ya_vistas": ya_vistos,
        "mensaje": (f"{nuevos} factura(s) en cola de análisis. "
                    "El OCR tarda unos minutos por lote."),
    })


@requiere_rol()  # solo superusuario
@require_http_methods(["POST"])
def subir_facturas(request):
    """
    Alternativa al escaneo de carpeta del servidor: el superusuario
    selecciona un directorio local en su NAVEGADOR (<input webkitdirectory>)
    y las imágenes se suben aquí. Se guardan en MEDIA_ROOT/importador/ y
    entran a la misma cola de análisis que las de carpeta.
    """
    archivos = request.FILES.getlist("imagenes") or request.FILES.getlist("imagenes[]")
    if not archivos:
        return JsonResponse({"error": "No se recibieron imágenes"}, status=400)
    if not ocr_cliente.ocr_disponible():
        return JsonResponse(
            {"error": "No está disponible el entorno de OCR (ocr_venv) "
                      "en el servidor."}, status=503)

    carpeta_media = os.path.join(settings.MEDIA_ROOT, "importador")
    os.makedirs(carpeta_media, exist_ok=True)

    EXTENSIONES = tuple(ocr_cliente.EXTENSIONES)
    nuevos = rechazados = ya_vistos = 0
    for f in archivos:
        if not f.name.lower().endswith(EXTENSIONES):
            rechazados += 1
            continue
        # Nombre seguro con marca de tiempo para no pisar nada
        nombre_limpio = re.sub(r"[^\w.-]", "_", os.path.basename(f.name))
        destino = os.path.join(
            carpeta_media,
            f"{timezone.now().strftime('%Y%m%d-%H%M%S')}-{nombre_limpio}")
        with open(destino, "wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
        hash_archivo = ocr_cliente.hash_archivo(destino)
        if store.buscar(hash_archivo):
            ya_vistos += 1  # misma imagen ya en cola
            continue
        store.crear_pendiente(hash_archivo, nombre_limpio,
                              destino.replace("\\", "/"))
        nuevos += 1

    analisis.asegurar_hilo()
    return JsonResponse({
        "success": True,
        "recibidas": len(archivos),
        "nuevas": nuevos,
        "ya_vistas": ya_vistos,
        "rechazadas": rechazados,
        "mensaje": (f"{nuevos} factura(s) en cola de análisis. "
                    "El OCR tarda unos minutos por lote."),
    })


# ============================================================
# 2) Estado + lista de facturas en revisión
# ============================================================

@requiere_rol()  # solo superusuario
def estado_revision(request):
    # Auto-reparación: si el servidor se recargó (autoreload de desarrollo o
    # reinicio), el hilo de análisis muere; cada sondeo de la web lo revive
    # mientras haya facturas pendientes.
    analisis.asegurar_hilo()

    # Se incluyen los datos extraídos para que la lista pueda mostrar el
    # destinatario detectado y el resumen de cada factura escaneada.
    entradas = [_resumen_json(h, rev, con_datos=True)
                for h, rev in store.listar()]
    resumen = {}
    for e in entradas:
        resumen[e["estado"]] = resumen.get(e["estado"], 0) + 1

    # Paquetes creados por el importador (las observaciones los marcan) y el
    # último, para el contador de la página con enlace a su detalle.
    paquetes_qs = Paquete.objects.filter(
        observaciones__contains="Importado de factura vieja")
    ultimo = (paquetes_qs.select_related("cliente", "destinatario")
              .order_by("-pk").first())
    ultimo_paquete = None
    if ultimo:
        ultimo_paquete = {
            "id": ultimo.id,
            "codigo_seguimiento": ultimo.codigo_seguimiento,
            "estado": ultimo.estado,
            "estado_display": ultimo.get_estado_display(),
            "cliente": ultimo.cliente.nombre_completo,
            "destinatario": ultimo.destinatario.nombre_completo,
        }

    return JsonResponse({
        "facturas": entradas,
        "resumen": resumen,
        "pendientes_ocr": resumen.get(store.PENDIENTE, 0),
        "paquetes_importados": paquetes_qs.count(),
        "ultimo_paquete": ultimo_paquete,
    })


# ============================================================
# 3) Detalle de una factura (datos extraídos + coordenadas)
# ============================================================

@requiere_rol()  # solo superusuario
def detalle_factura(request, hash_archivo):
    rev = store.buscar(hash_archivo)
    if not rev:
        return JsonResponse({"error": "Factura no encontrada"}, status=404)
    if rev.get("estado") != store.LISTO or not rev.get("datos"):
        return JsonResponse({"error": "El análisis no está listo",
                             "estado": rev.get("estado")}, status=409)

    datos = rev["datos"]
    # Clasificar los productos por palabras clave si el análisis es anterior a
    # la incorporación del clasificador (datos guardados sin 'categoria').
    try:
        from importador.clasificador import clasificar_productos, CATEGORIA_GENERICA
        productos = datos.get("productos") or []
        if any("categoria" not in (p or {}) for p in productos):
            clasificar_productos(productos)
        # Facturas analizadas antes del cambio de nombre: la categoría genérica
        # «Paq» ya no se usa; ahora es «Miscelaneas».
        for p in productos:
            if isinstance(p, dict) and (p.get("categoria") or "").lower() == "paq":
                p["categoria"] = CATEGORIA_GENERICA
    except Exception:
        logger.exception("No se pudieron clasificar los productos de %s", hash_archivo)

    # ------------------------------------------------------------------
    # Coordenadas para el mapa de revisión: primero la ubicación guardada
    # del destinatario en la BD (la más precisa); si es nuevo, la
    # geolocalización automática (reparto como base + Nominatim). Se puede
    # desactivar con ?nominatim=0 desde la interfaz.
    # ------------------------------------------------------------------
    usar_nominatim = request.GET.get("nominatim", "1") != "0"
    lat = lon = fuente = None
    ubi_bd = None
    # Si el destinatario de la factura ya existe en la BD (mismas reglas de
    # coincidencia que la importación), el mapa de la revisión arranca en la
    # ubicación que ya tiene guardada en vez del centro por defecto.
    try:
        from importador.importador import ubicacion_destinatario_existente
        ubi_bd = ubicacion_destinatario_existente(datos)
        if ubi_bd:
            lat, lon, fuente = ubi_bd["lat"], ubi_bd["lon"], "bd"
    except Exception:
        logger.exception("No se pudo resolver la ubicación del destinatario")
    if lat is None:
        lat, lon, fuente = _coordenadas_datos(datos, usar_nominatim=usar_nominatim)
    return JsonResponse({**_resumen_json(hash_archivo, rev),
                         "coords": {"lat": lat, "lon": lon, "fuente": fuente,
                                    "destinatario": (ubi_bd or {}).get("destinatario")}})


# ============================================================
# 4) Vista previa de la imagen escaneada
# ============================================================

@requiere_rol()  # solo superusuario
def imagen_factura(request, hash_archivo):
    rev = store.buscar(hash_archivo)
    if not rev or not os.path.isfile(rev.get("ruta") or ""):
        return JsonResponse({"error": "Imagen no encontrada"}, status=404)
    return FileResponse(open(rev["ruta"], "rb"))


# ============================================================
# 5) Confirmar: importa a la BD con las correcciones del formulario
# ============================================================

@requiere_rol()  # solo superusuario
@require_http_methods(["POST"])
def confirmar_factura(request, hash_archivo):
    rev = store.buscar(hash_archivo)
    if not rev:
        return JsonResponse({"error": "Factura no encontrada"}, status=404)
    if rev.get("estado") != store.LISTO:
        return JsonResponse(
            {"error": f"Solo se pueden importar facturas 'listo' "
                      f"(estado actual: {rev.get('estado')})"}, status=409)
    if not os.path.isfile(rev.get("ruta") or ""):
        return JsonResponse({"error": "El archivo de la factura ya no existe"},
                            status=410)

    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "JSON inválido"}, status=400)

    datos = json.loads(json.dumps(rev.get("datos") or {}))  # copia profunda
    if not datos:
        return JsonResponse({"error": "La factura no tiene datos extraídos"},
                            status=409)

    # ---------- Aplicar correcciones del formulario ----------
    # Las ediciones llegan aplanadas: {destinatario: {...}, remitente: {...},
    # fecha, peso_kg, precio}
    ediciones = payload.get("datos") or {}

    def _mezclar(seccion, cambios):
        if not isinstance(cambios, dict):
            return
        datos.setdefault(seccion, {})
        for k, v in cambios.items():
            if v is None:
                continue
            datos[seccion][k] = v

    _mezclar("destinatario", ediciones.get("destinatario") or {})
    _mezclar("remitente", ediciones.get("remitente") or {})
    if ediciones.get("fecha"):
        datos["fecha"] = ediciones["fecha"]
    # Referencia del envío (número de envío de la factura vieja)
    if ediciones.get("referencia") not in (None, ""):
        datos["numero_envio"] = str(ediciones["referencia"]).strip()
    if ediciones.get("peso_kg") not in (None, ""):
        try:
            datos["peso_kg"] = float(ediciones["peso_kg"])
        except (TypeError, ValueError):
            return JsonResponse({"error": "Peso inválido"}, status=400)
    if ediciones.get("precio") not in (None, ""):
        try:
            datos["precio"] = float(ediciones["precio"])
        except (TypeError, ValueError):
            return JsonResponse({"error": "Precio inválido"}, status=400)
    # Coordenadas corregidas a mano sobre el mapa
    coords_manual = ediciones.get("coords") or {}
    lat_manual = coords_manual.get("lat")
    lon_manual = coords_manual.get("lon")
    if lat_manual in (None, "") or lon_manual in (None, ""):
        lat_manual = lon_manual = None

    # Estado inicial con el que se importa el paquete: por defecto 'recibido'
    # (permite confeccionar bultos con él); 'en_cuba' sería para envíos ya
    # llegados.
    estado = (payload.get("estado") or "").strip() or "recibido"
    if estado not in dict(Paquete.ESTADOS):
        return JsonResponse(
            {"error": f"Estado inválido: {estado}"}, status=400)

    usar_nominatim = bool(payload.get("usar_nominatim"))
    if lat_manual is not None:
        # Sólo si el usuario movió el marcador: el importador respeta las
        # coordenadas explícitas y se salta la geolocalización automática.
        datos.setdefault("destinatario", {})
        datos["destinatario"]["lat"] = float(lat_manual)
        datos["destinatario"]["lon"] = float(lon_manual)

    usuario = request.user if getattr(request.user, "is_authenticated", False) else None

    try:
        resultado = importar_factura(datos, rev["ruta"], usuario=usuario,
                                     usar_nominatim=usar_nominatim,
                                     estado=estado)
    except Exception as e:
        logger.exception("Revisión: error importando %s", rev.get("archivo"))
        return JsonResponse({"error": f"Error al importar: {e}"}, status=500)

    if resultado.get("omitido"):
        store.marcar_importada(hash_archivo, resultado.get("previa", {}).get("paquete")
                               or resultado.get("mensaje"))
        respuesta = {"success": True, "omitido": True,
                     "mensaje": resultado.get("mensaje", "Ya importada")}
        # Verificación anti-duplicados: el destinatario de la factura ya está
        # en la BD (mismo cliente, nombre y dirección) → NO se importó nada;
        # se devuelve el motivo para mostrárselo claramente al usuario.
        if resultado.get("destinatario_existe"):
            respuesta["destinatario_existe"] = True
            respuesta["cliente"] = resultado.get("cliente")
            respuesta["destinatario"] = resultado.get("destinatario")
        return JsonResponse(respuesta)

    # Importación completa (paquete + tracking + factura). 'solo_contactos'
    # queda solo por compatibilidad con respuestas antiguas.
    etiqueta = resultado.get("paquete") or (
        "Cliente y destinatario" if resultado.get("solo_contactos")
        else "Importada")
    store.marcar_importada(hash_archivo, etiqueta)
    return JsonResponse({
        "success": True,
        "omitido": False,
        "paquete": resultado.get("paquete"),
        "solo_contactos": bool(resultado.get("solo_contactos")),
        "mensaje": resultado.get("mensaje"),
        "estado": estado,
        "cliente": resultado.get("cliente"),
        "cliente_creado": resultado.get("cliente_creado"),
        "destinatario": resultado.get("destinatario"),
        "destinatario_creado": resultado.get("destinatario_creado"),
        "coords": resultado.get("coords"),
    })


# ============================================================
# 6) Descartar / reintentar análisis
# ============================================================

@requiere_rol()  # solo superusuario
@require_http_methods(["POST"])
def descartar_factura(request, hash_archivo):
    if not store.buscar(hash_archivo):
        return JsonResponse({"error": "Factura no encontrada"}, status=404)
    store.marcar_descartada(hash_archivo)
    return JsonResponse({"success": True})


@requiere_rol()  # solo superusuario
@require_http_methods(["POST"])
def reintentar_factura(request, hash_archivo):
    if not store.buscar(hash_archivo):
        return JsonResponse({"error": "Factura no encontrada"}, status=404)
    store.reencolar(hash_archivo)
    analisis.asegurar_hilo()
    return JsonResponse({"success": True})
