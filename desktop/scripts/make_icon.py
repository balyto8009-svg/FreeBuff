"""
Genera desktop/build/icon.ico y icon.png (cuadrado ámbar con el sello 305).

Uso:  venv/Scripts/python.exe desktop/scripts/make_icon.py
Requiere Pillow (ya está en el venv del proyecto por ImageField de Django).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "build"
DESTINO.mkdir(exist_ok=True)

AMARILLO = (246, 169, 59)
NARANJA = (224, 120, 31)
TINTA = (18, 16, 10)

FUENTES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def fuente(tamano: int) -> ImageFont.FreeTypeFont:
    for ruta in FUENTES:
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tamano)
    return ImageFont.load_default(size=tamano)


def dibujar(lado: int) -> Image.Image:
    escala = 4  # se dibuja en grande y se reduce para suavizar bordes
    grande = lado * escala
    imagen = Image.new("RGBA", (grande, grande), (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(imagen)

    # Fondo degradado dentro de un cuadrado redondeado
    degradado = Image.new("RGBA", (grande, grande))
    pixeles = degradado.load()
    for y in range(grande):
        for x in range(grande):
            t = (x + y) / (2 * grande)
            pixeles[x, y] = (
                int(AMARILLO[0] + (NARANJA[0] - AMARILLO[0]) * t),
                int(AMARILLO[1] + (NARANJA[1] - AMARILLO[1]) * t),
                int(AMARILLO[2] + (NARANJA[2] - AMARILLO[2]) * t),
                255,
            )
    mascara = Image.new("L", (grande, grande), 0)
    ImageDraw.Draw(mascara).rounded_rectangle(
        (0, 0, grande - 1, grande - 1), radius=int(grande * 0.2), fill=255
    )
    imagen.paste(degradado, (0, 0), mascara)

    # Sello "305"
    texto = "305"
    letra = fuente(int(grande * 0.42))
    caja = dibujo.textbbox((0, 0), texto, font=letra)
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    dibujo.text(
        ((grande - ancho) / 2 - caja[0], (grande - alto) / 2 - caja[1] - grande * 0.01),
        texto,
        font=letra,
        fill=TINTA,
    )

    # Línea inferior tipo etiqueta de bodega
    dibujo.rounded_rectangle(
        (grande * 0.28, grande * 0.74, grande * 0.72, grande * 0.79),
        radius=int(grande * 0.02),
        fill=(*TINTA, 150),
    )

    return imagen.resize((lado, lado), Image.LANCZOS)


def main() -> None:
    icono = dibujar(512)
    icono.save(DESTINO / "icon.png")
    icono.save(
        DESTINO / "icon.ico",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print("Icono generado en", DESTINO)


if __name__ == "__main__":
    main()
