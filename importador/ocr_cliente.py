"""
ocr_cliente.py
Puente entre Django (venv 3.14) y el worker de OCR (ocr_venv, Python 3.13):
  1. Escribe un JSON de petición con las imágenes.
  2. Ejecuta ocr_venv/Scripts/python.exe importador/ocr_worker.py.
  3. Devuelve {id: resultado} parseado del stdout del worker.

El worker carga PaddleOCR + el clon PP-DocLayoutV2 (ver ocr_worker.py).
"""
import hashlib
import json
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
PYTHON_OCR = os.path.join(BASE, "..", "ocr_venv", "Scripts", "python.exe")
WORKER = os.path.join(BASE, "ocr_worker.py")

EXTENSIONES = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def ocr_disponible():
    return os.path.exists(PYTHON_OCR)


def hash_archivo(ruta):
    """SHA-256 del contenido (idempotencia e identificación en revisión)."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def listar_imagenes(carpeta):
    """Imágenes de una carpeta (orden natural por nombre)."""
    if not os.path.isdir(carpeta):
        return []
    return sorted(
        (os.path.join(carpeta, f) for f in os.listdir(carpeta)
         if f.lower().endswith(EXTENSIONES)),
        key=lambda p: p.lower(),
    )


def ejecutar_ocr(rutas, timeout_por_imagen=600):
    """
    Corre el worker sobre una lista de imágenes EN UNA SOLA EJECUCIÓN: los
    modelos (PaddleOCR + PP-DocLayoutV2) cargan una vez (~3 min) y cada
    imagen extra cuesta apenas unos segundos.
    Devuelve {ruta: resultado_dict}.
    """
    if not rutas:
        return {}
    if not ocr_disponible():
        raise RuntimeError(
            "No existe ocr_venv. Créalo con: "
            "venv/Scripts/uv.exe venv --python 3.13 ocr_venv && "
            "venv/Scripts/uv.exe pip install --python ocr_venv/Scripts/python.exe "
            "paddlepaddle paddleocr"
        )

    peticion = {"imagenes": [{"id": i, "ruta": r} for i, r in enumerate(rutas)]}
    # En CPU de portátil el OCR llega a tardar ~5 min POR IMAGEN además
    # de la carga de modelos: margen generoso para no cortar lotes legítimos.
    timeout = 600 + timeout_por_imagen * len(rutas)
    # Forzar UTF-8 en el worker: si el padre no tiene PYTHONIOENCODING
    # (p. ej. el hilo de análisis dentro de Django), Windows pondría su
    # stdout en cp1252 y los acentos del texto OCR romperían el decode.
    env = dict(os.environ,
               PYTHONIOENCODING="utf-8",
               PYTHONUTF8="1",
               PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=os.environ.get(
                   "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True"))
    proc = subprocess.run(
        [PYTHON_OCR, WORKER],
        input=json.dumps(peticion).encode("utf-8"),
        capture_output=True,
        timeout=timeout,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "El worker de OCR falló:\n" + proc.stderr.decode("utf-8", "replace")[-2000:]
        )
    salida = json.loads(proc.stdout.decode("utf-8", "replace"))
    resultados = {}
    for res in salida.get("resultados", []):
        ruta = res.get("ruta")
        if res.get("ok"):
            resultados[ruta] = res
        else:
            resultados[ruta] = {"ok": False, "error": res.get("error")}
    return resultados
