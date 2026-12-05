"""
revisiones_store.py
Persistencia JSON del flujo de REVISIÓN de facturas: el OCR + parser se
ejecutan en segundo plano (tarda minutos: los modelos cargan ~3-6 min) y
mientras tanto la web consulta el estado, muestra los datos extraídos y
permite confirmar/corregir cada factura antes de escribirla en la BD.

Estructura del archivo (importador/revisiones.json):
{
  "<sha256 de la imagen>": {
    "archivo": "IMG-....jpg",
    "ruta": "D:/.../IMG-....jpg",
    "estado": "pendiente_ocr" | "listo" | "error_ocr" | "importada" | "descartada",
    "iniciado": "2026-09-25T10:00:00",
    "terminado": "2026-09-25T10:04:00",
    "error": "mensaje si error_ocr",
    "datos": { ...salida del parser: destinatario, remitente, productos... }
  }, ...
}

Simple a propósito: un archivo plano como importaciones.json. No requiere
migraciones y sobrevive a reinicios del servidor de desarrollo.
"""
import datetime
import json
import os
import threading

_RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "revisiones.json")
_lock = threading.Lock()

# Estados posibles de una factura en revisión
PENDIENTE = "pendiente_ocr"
LISTO = "listo"
ERROR = "error_ocr"
IMPORTADA = "importada"
DESCARTADA = "descartada"


def _leer():
    if os.path.exists(_RUTA):
        try:
            with open(_RUTA, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _escribir(datos):
    tmp = _RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _RUTA)  # atómico: ninguna lectura ve un JSON a medias


def _ahora():
    return datetime.datetime.now().isoformat(timespec="seconds")


def crear_pendiente(hash_archivo, nombre_archivo, ruta):
    """Registra una factura que acaba de entrar a la cola de análisis."""
    with _lock:
        datos = _leer()
        if hash_archivo in datos:
            return datos[hash_archivo]
        datos[hash_archivo] = {
            "archivo": nombre_archivo,
            "ruta": ruta,
            "estado": PENDIENTE,
            "iniciado": _ahora(),
            "terminado": None,
            "error": None,
            "datos": None,
        }
        _escribir(datos)
        return datos[hash_archivo]


def marcar_listo(hash_archivo, datos_parser):
    with _lock:
        rev = _leer()
        if hash_archivo not in rev:
            return
        rev[hash_archivo]["estado"] = LISTO
        rev[hash_archivo]["datos"] = datos_parser
        rev[hash_archivo]["terminado"] = _ahora()
        _escribir(rev)


def marcar_error(hash_archivo, error):
    with _lock:
        rev = _leer()
        if hash_archivo not in rev:
            return
        rev[hash_archivo]["estado"] = ERROR
        rev[hash_archivo]["error"] = str(error)
        rev[hash_archivo]["terminado"] = _ahora()
        _escribir(rev)


def marcar_importada(hash_archivo, paquete):
    with _lock:
        rev = _leer()
        if hash_archivo not in rev:
            return
        rev[hash_archivo]["estado"] = IMPORTADA
        rev[hash_archivo]["paquete"] = paquete
        rev[hash_archivo]["terminado"] = _ahora()
        _escribir(rev)


def marcar_descartada(hash_archivo):
    with _lock:
        rev = _leer()
        if hash_archivo not in rev:
            return
        rev[hash_archivo]["estado"] = DESCARTADA
        rev[hash_archivo]["terminado"] = _ahora()
        _escribir(rev)


def reencolar(hash_archivo):
    """Vuelve a poner en cola una factura cuyo análisis falló (reintentar)."""
    with _lock:
        rev = _leer()
        if hash_archivo not in rev:
            return
        rev[hash_archivo]["estado"] = PENDIENTE
        rev[hash_archivo]["error"] = None
        rev[hash_archivo]["datos"] = None
        rev[hash_archivo]["terminado"] = None
        _escribir(rev)


def buscar(hash_archivo):
    return _leer().get(hash_archivo)


def listar():
    """Lista ordenada por fecha de inicio descendente (más recientes primero)."""
    datos = _leer()
    return sorted(datos.items(), key=lambda kv: kv[1].get("iniciado") or "", reverse=True)


def pendientes_ocr():
    return [kv for kv in listar() if kv[1].get("estado") == PENDIENTE]
