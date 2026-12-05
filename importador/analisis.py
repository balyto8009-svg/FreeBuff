"""
analisis.py
Análisis de facturas EN SEGUNDO PLANO para la web de revisión.

El OCR tarda minutos (los modelos de Paddle cargan ~3-6 min por proceso),
una eternidad para una petición HTTP. Por eso:

  1. La vista encola los archivos (estado 'pendiente_ocr') y responde al
     instante.
  2. Un HILO del servidor toma los pendientes por lotes, corre el worker
     de OCR (una carga de modelos por lote) y el parser de cada imagen.
  3. La web consulta el progreso y muestra los datos ya extraídos.

Se inicia perezosamente con la primera petición a la web de revisión
(`asegurar_hilo()`), igual que hace cualquier worker "in-process".
"""
import logging
import threading

from . import ocr_cliente, parser_factura
from . import revisiones_store as store

logger = logging.getLogger(__name__)

TAMANO_LOTE = 3  # imágenes por ejecución del worker (una carga de modelos); en CPU lenta el OCR puede tardar minutos por imagen


def _procesar_pendientes():
    """Toma TODOS los pendientes actuales y los analiza por lotes."""
    pendientes = store.pendientes_ocr()
    if not pendientes:
        return

    for i in range(0, len(pendientes), TAMANO_LOTE):
        lote = pendientes[i:i + TAMANO_LOTE]
        rutas = [info["ruta"] for _, info in lote]
        logger.info("Revisión: OCR de %d factura(s)...", len(rutas))
        try:
            resultados = ocr_cliente.ejecutar_ocr(rutas)
        except Exception as e:
            logger.error("Revisión: lote de OCR falló: %s", e)
            for hash_archivo, _ in lote:
                store.marcar_error(hash_archivo, e)
            continue

        for hash_archivo, info in lote:
            res = resultados.get(info["ruta"])
            if not res or not res.get("ok"):
                store.marcar_error(
                    hash_archivo,
                    (res or {}).get("error") or "El OCR no devolvió resultado")
                continue
            try:
                datos = parser_factura.parsear(res["texto"])
                store.marcar_listo(hash_archivo, datos)
            except Exception as e:
                logger.exception("Revisión: parser falló para %s", info["archivo"])
                store.marcar_error(hash_archivo, e)


def _bucle():
    while True:
        try:
            _procesar_pendientes()
        except Exception:
            logger.exception("Revisión: error inesperado en el hilo de análisis")
        threading.Event().wait(2.0)  # sondeo suave de la cola


def asegurar_hilo():
    """Arranca el hilo de análisis una única vez por proceso."""
    global _hilo
    if _hilo is not None and _hilo.is_alive():
        return
    _hilo = threading.Thread(target=_bucle, name="analisis-facturas", daemon=True)
    _hilo.start()
    logger.info("Revisión: hilo de análisis de facturas iniciado")


_hilo = None
