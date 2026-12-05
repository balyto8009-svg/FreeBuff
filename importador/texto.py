"""
texto.py
Normalización de texto legible para el importador: los OCR y el formato viejo
vienen TODO EN MAYÚSCULAS; los nombres, apellidos y direcciones se guardan
"Tipo Título" (primera letra mayúscula, resto minúscula).
"""
import re

# Conectores que van en minúscula dentro del nombre/dirección
# (no aplican a la primera palabra)
_CONECTORES = {
    "de", "del", "la", "las", "los", "el", "y", "e", "o", "u",
    "a", "al", "en", "su",
}

_LETRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")

# Tras una barra ("E/CALLE" → "E/Calle") también se capitaliza
_BARRA = re.compile(r"/([a-záéíóúüñ]+)")


def capitalizar(texto):
    """
    "LILIAM RODRIGUEZ RODRIGUEZ" -> "Liliam Rodriguez Rodriguez"
    "CALLE 8VA #41, RPTO PARERA" -> "Calle 8va #41, Rpto Parera"

    Reglas:
      - Colapsa espacios múltiples.
      - Palabra con alguna letra -> Primera Mayúscula + resto minúscula
        (si empieza por dígito, p. ej. "8VA", sólo se pasa el resto a
        minúscula: "8va").
      - Conectores (de, del, la, y, ...) en minúscula, salvo al inicio.
      - Tokens sin letras (números, #41, 12-1) se quedan igual.
    """
    if texto is None:
        return None
    t = " ".join(str(texto).split())
    if not t:
        return t

    salida = []
    for palabra in t.split(" "):
        if not _LETRA.search(palabra):
            salida.append(palabra)
        elif palabra.lower() in _CONECTORES and salida:
            salida.append(palabra.lower())
        elif _LETRA.match(palabra):
            p = palabra[:1].upper() + palabra[1:].lower()
            salida.append(_BARRA.sub(lambda m: "/" + m.group(1).capitalize(), p))
        else:  # empieza por dígito: "8VA" -> "8va"
            salida.append(palabra.lower())
    return " ".join(salida)
