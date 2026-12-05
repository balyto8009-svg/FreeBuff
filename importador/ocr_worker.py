"""
ocr_worker.py
Ejecutar SIEMPRE con el Python del venv de OCR:
    ocr_venv/Scripts/python.exe importador/ocr_worker.py <entrada.json> <salida.json>

Le <-protocolo> stdin. Para cada imagen {id, ruta} devuelve:
  {id, ok, texto: [lineas {texto, score, caja:[x1,y1,x2,y2]}],
   zonas: [{label, score, caja}], ancho, alto}

Motivos para un worker aparte:
 - PaddleOCR exige Python <= 3.13; el venv del proyecto (Django) es 3.14.
 - El modelo de layout PP-DocLayoutV2 se carga del clon local
   (D:/Tesis/PP-DocLayoutV2) sin descargar nada.
 - Aislado del proyecto: un error de Paddle no toca a Django.

Además imprime por stdout SÓLO el JSON final (los mensajes de PaddleOCR van
a stderr), para que el padre pueda parsearlo directamente.
"""
import json
import os
import sys

# Evita la comprobación de conectividad de PaddleX en cada arranque
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

# Clon local de PP-DocLayoutV2 (pesos descargados por el usuario)
CLON_PP_DOCLAYOUT = os.environ.get(
    "MIAMI305_PP_DOCLAYOUT", "D:/Tesis/PP-DocLayoutV2"
)

_processor = None  # caché del proceso OCR


def _obtener_procesador():
    """Carga (una vez) los modelos: PaddleOCR texto + layout del clon."""
    global _processor
    if _processor is not None:
        return _processor

    from paddleocr import LayoutDetection, PaddleOCR

    ocr = PaddleOCR(
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        enable_mkldnn=False,  # bug de Paddle 3 + oneDNN en Windows CPU
    )
    try:
        # Layout: usa los pesos del clon local (PP-DocLayoutV2)
        layout = LayoutDetection(
            model_name="PP-DocLayoutV2",
            model_dir=CLON_PP_DOCLAYOUT,
            device="cpu",
        )
    except Exception as e:  # sin el clon sigue funcionando sólo el texto
        print(f"[worker] layout del clon no disponible: {e}", file=sys.stderr)
        layout = None

    _processor = (ocr, layout)
    return _processor


def _lista(x):
    """Cajas de Paddle: numpy -> ints planos para JSON."""
    try:
        return [int(v) for v in list(x)]
    except TypeError:
        return [int(v) for v in list(x[0])] if x is not None else []


def procesar_imagen(ruta):
    """Ejecuta OCR + layout sobre una imagen. Devuelve dict serializable."""
    from PIL import Image

    ancho, alto = Image.open(ruta).size
    ocr, layout = _obtener_procesador()

    # 1) Texto completo con coordenadas
    lineas = []
    for r in ocr.predict(ruta):
        for t, s, b in zip(r["rec_texts"], r["rec_scores"], r["rec_boxes"]):
            lineas.append({"texto": t, "score": float(s), "caja": _lista(b)})

    # 2) Zonas del documento con el clon PP-DocLayoutV2 (layout)
    zonas = []
    if layout is not None:
        for r in layout.predict(ruta):
            for b in r["boxes"]:
                zonas.append({
                    "label": b["label"],
                    "score": float(b["score"]),
                    "caja": _lista(b["coordinate"]),
                })

    return {
        "ruta": ruta,
        "ok": True,
        "ancho": ancho,
        "alto": alto,
        "texto": lineas,
        "zonas": zonas,
    }


def main():
    peticion = json.loads(sys.stdin.read())
    salida = []
    for item in peticion.get("imagenes", []):
        try:
            resultado = procesar_imagen(item["ruta"])
            resultado["id"] = item.get("id")
            salida.append(resultado)
        except Exception as e:
            salida.append({"id": item.get("id"), "ruta": item.get("ruta"),
                           "ok": False, "error": str(e)})
    sys.stdout.write(json.dumps({"resultados": salida}, ensure_ascii=False))


if __name__ == "__main__":
    main()
