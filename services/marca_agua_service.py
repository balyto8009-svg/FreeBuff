"""
services/marca_agua_service.py
Ubicación: Miami305/services/marca_agua_service.py

DESCRIPCIÓN:
Servicio para estampar la fecha y la hora de la entrega sobre la fotografía
tomada por el personal de Holguín. La evidencia queda grabada con la leyenda
"ENTREGADO", el día de la semana, la fecha y la hora exactas de la toma, lo
que impide manipular la constancia posteriormente.

Diseño del sello (parecido a un sello de cámara): únicamente texto:
    ENTREGADO
    Miércoles, 16 de Septiembre de 2026
    02:15:30 PM
    PKG-2026-0004            (solo si se indica el código)

NO incluye icono, dirección ni coordenadas: esos datos viven en el evento de
tracking, no en la imagen.
"""
import logging
from io import BytesIO

from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

DIAS_SEMANA = {
    0: 'Lunes',
    1: 'Martes',
    2: 'Miércoles',
    3: 'Jueves',
    4: 'Viernes',
    5: 'Sábado',
    6: 'Domingo',
}

MESES = {
    1: 'Enero', 2: 'Febrero', 3: 'Marzo', 4: 'Abril',
    5: 'Mayo', 6: 'Junio', 7: 'Julio', 8: 'Agosto',
    9: 'Septiembre', 10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre',
}

ALTURA_BANDA_REL = 0.26   # La banda ocupa ~26% de la altura de la foto
MARGEN_REL = 0.03

COLOR_VERDE = (82, 196, 26)      # ENTREGADO
COLOR_BLANCO = (255, 255, 255)   # fecha y código
COLOR_AMBAR = (255, 214, 102)    # hora
COLOR_SOMBRA = (0, 0, 0)


def _cargar_fuente(tamano):
    """Intenta cargar una fuente TTF del sistema; usa la default si falla."""
    candidatos = [
        'C:/Windows/Fonts/arialbd.ttf',
        'C:/Windows/Fonts/arial.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        '/System/Library/Fonts/Helvetica.ttc',
    ]
    for ruta in candidatos:
        try:
            return ImageFont.truetype(ruta, tamano)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=tamano)
    except TypeError:
        return ImageFont.load_default()


def _partes_constancia(momento=None):
    """
    Devuelve (fecha_legible, hora_legible) para el sello:
      ("Miércoles, 16 de Septiembre de 2026", "02:15:30 PM")
    """
    if momento is None:
        momento = timezone.localtime()
    dia = DIAS_SEMANA.get(momento.weekday(), '')
    mes = MESES.get(momento.month, '')
    fecha = f"{dia}, {momento.day} de {mes} de {momento.year}"
    hora = momento.strftime('%I:%M:%S %p').lstrip('0')
    return fecha, hora


def _texto_constancia(momento=None):
    """Compatibilidad: texto de una sola línea de la constancia."""
    fecha, hora = _partes_constancia(momento)
    return f"ENTREGADO - {fecha} - {hora}"


def _ajustar_fuente(draw, texto, tam_max, ancho_maximo):
    """
    Reduce la fuente (y, si hace falta, acorta el texto) hasta que quepa en
    `ancho_maximo`. Devuelve (texto, fuente, ancho).
    """
    tam = tam_max
    fuente = _cargar_fuente(tam)
    caja = draw.textbbox((0, 0), texto, font=fuente)
    ancho = caja[2] - caja[0]
    while ancho > ancho_maximo and tam > 8:
        tam -= 1
        fuente = _cargar_fuente(tam)
        caja = draw.textbbox((0, 0), texto, font=fuente)
        ancho = caja[2] - caja[0]
    while ancho > ancho_maximo and len(texto) > 12:
        texto = texto[:-2].rstrip() + '…'
        caja = draw.textbbox((0, 0), texto, font=fuente)
        ancho = caja[2] - caja[0]
    return texto, fuente, ancho, caja


def estampar_constancia(imagen_bytes, momento=None, codigo_paquete='',
                        destinatario_nombre=''):
    """
    Recibe los bytes de una foto de entrega y devuelve los bytes de la imagen
    con la banda de constancia (destinatario, fecha y hora) estampada en la
    base.

    La banda SIEMPRE queda dentro del marco: cada línea se ajusta (reduciendo
    la fuente y, como último recurso, acortando el texto) hasta que quepa con
    margen.

    Args:
        imagen_bytes: contenido binario de la imagen original
        momento: datetime con la fecha/hora de la entrega (por defecto, ahora)
        codigo_paquete: opcional, se imprime como última línea
        destinatario_nombre: nombre del destinatario, se imprime primero

    Returns:
        bytes de la imagen JPEG con la constancia estampada
    """
    try:
        img = Image.open(BytesIO(imagen_bytes))
        img = img.convert('RGB')
    except Exception as e:
        logger.error(f"No se pudo abrir la imagen de entrega: {e}")
        raise

    ancho, alto = img.size

    fecha, hora = _partes_constancia(momento)

    # Dimensiones responsivas de la banda
    altura_banda = max(80, int(alto * ALTURA_BANDA_REL))
    margen = max(8, int(ancho * MARGEN_REL))
    ancho_maximo = ancho - 2 * margen
    y_banda = alto - altura_banda

    # Banda oscura semitransparente para legibilidad
    overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rectangle(
        [0, y_banda, ancho, alto],
        fill=(0, 21, 41, 210),  # Azul oscuro institucional, ~82% opaco
    )
    img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')
    draw = ImageDraw.Draw(img)

    # ------------------------------------------------------------------
    # Líneas del sello: solo texto (sin icono, dirección ni coordenadas).
    # El tamaño de cada línea se ajusta a su lugar en la banda.
    # ------------------------------------------------------------------
    # El nombre del destinatario va PRIMERO; luego el resto de los datos.
    lineas = []
    if destinatario_nombre:
        lineas.append((destinatario_nombre, max(13, int(altura_banda * 0.22)), COLOR_BLANCO))
    lineas += [
        ('ENTREGADO', max(11, int(altura_banda * 0.15)), COLOR_VERDE),
        (fecha, max(12, int(altura_banda * 0.19)), COLOR_BLANCO),
        (hora, max(15, int(altura_banda * 0.25)), COLOR_AMBAR),
    ]
    if codigo_paquete:
        lineas.append((codigo_paquete, max(10, int(altura_banda * 0.14)), COLOR_BLANCO))

    separacion = max(3, int(altura_banda * 0.02))

    # Primera pasada: ajustar cada línea al ancho disponible y medirla
    preparadas = []
    for texto, tam, color in lineas:
        texto, fuente, ancho_txt, caja = _ajustar_fuente(
            draw, texto, tam, ancho_maximo)
        preparadas.append((texto, fuente, ancho_txt, caja, color))

    # Segunda pasada: distribuir el bloque de líneas centrado en la banda
    alto_total = (sum((c[3][3] - c[3][1]) for c in preparadas)
                  + separacion * (len(preparadas) - 1))
    y = y_banda + max(4, (altura_banda - alto_total) / 2)
    for texto, fuente, ancho_txt, caja, color in preparadas:
        x = max(margen, (ancho - ancho_txt) // 2)
        # Sombra para asegurar contraste sobre cualquier zona de la foto
        draw.text((x + 2, y - caja[1] + 2), texto, font=fuente, fill=COLOR_SOMBRA)
        draw.text((x, y - caja[1]), texto, font=fuente, fill=color)
        y += (caja[3] - caja[1]) + separacion

    buffer = BytesIO()
    img.save(buffer, format='JPEG', quality=88, optimize=True)
    buffer.seek(0)
    return buffer.getvalue()
