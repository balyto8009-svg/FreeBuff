"""
registro.py
Registro simple de importaciones (JSON persistente) para no duplicar
facturas si el proceso se corre dos veces sobre la misma carpeta.
"""
import json
import os

RUTA = os.path.join(os.path.dirname(__file__), "importaciones.json")


def _leer():
    if os.path.exists(RUTA):
        try:
            with open(RUTA, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _escribir(datos):
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def buscar_importacion(nombre_archivo, hash_archivo):
    return _leer().get(hash_archivo)


def registrar_importacion(nombre_archivo, hash_archivo, estado, detalle):
    datos = _leer()
    datos[hash_archivo] = {
        "archivo": nombre_archivo,
        "estado": estado,
        "fecha": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        **(detalle or {}),
    }
    _escribir(datos)
    return datos[hash_archivo]
