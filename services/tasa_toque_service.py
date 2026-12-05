"""
services/tasa_toque_service.py
Ubicación: Miami305/services/tasa_toque_service.py

DESCRIPCIÓN:
Sincroniza la tasa informal USD→MN publicada por elToque
(https://eltoque.com/tasas-de-cambio-cuba) con la configuración del sistema.

  - obtener_tasa_eltoque(): descarga la página y extrae la tasa USD.
  - sincronizar_tasa(usuario): obtiene la tasa y, si cambió, la guarda en
    ConfigTasaToque + HistorialTasaToque (con variación respecto a la
    anterior y fuente='eltoque'). Es idempotente: si la tasa no cambió no
    duplica el registro del historial.

El sitio puede bloquear la IP del servidor (403/Reset) o cambiar su HTML:
obtener_tasa_eltoque() devuelve None en esos casos y sincronizar_tasa()
responde con el error; el administrador puede cargar la tasa a mano desde
la configuración de remesas.
"""
import re
import logging

import requests

logger = logging.getLogger(__name__)

URL_ELTOQUE = 'https://eltoque.com/tasas-de-cambio-cuba'
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/126.0 Safari/537.36'),
    'Accept-Language': 'es-ES,es;q=0.9,en;q=0.8',
    'Accept': 'text/html,application/xhtml+xml',
}
TIMEOUT = 20


def obtener_tasa_eltoque():
    """
    Descarga elToque y devuelve la tasa USD→MN como float (o None si no se
    pudo obtener: sin conexión, bloqueo o cambio del formato de la página).
    """
    try:
        resp = requests.get(URL_ELTOQUE, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
    except Exception as e:
        logger.warning('elToque no accesible: %s', e)
        return None

    texto = resp.text
    # El HTML puede llevar las entidades típicas: normalizar coma decimal
    texto = texto.replace('&nbsp;', ' ')

    # Patrones probados para elToque; se busca el número asociado a USD.
    patrones = [
        # JSON embebido: {"from":"USD","to":"CUP","price":420.00, ...}
        r'"from"\s*:\s*"USD"[^}]{0,200}?"price"\s*:\s*([\d]+[.,]?[\d]*)',
        r'"price"\s*:\s*([\d]+[.,]?[\d]*)[^}]{0,200}?"to"\s*:\s*"CUP"',
        # Tarjeta textual: «USD a CUP» … «420.00»
        r'USD\s*(?:a|to|→|->)\s*CUP[^0-9]{0,80}([\d]{2,4}(?:[.,]\d{1,2})?)',
        # Texto clásico: «1 USD = 420.00 CUP»
        r'1\s*USD\s*[=≈]\s*([\d]{2,4}(?:[.,]\d{1,2})?)\s*CUP',
    ]
    for patron in patrones:
        m = re.search(patron, texto, flags=re.IGNORECASE | re.DOTALL)
        if m:
            try:
                tasa = float(m.group(1).replace(',', '.'))
                # La tasa informal se mueve típicamente entre 50 y 2000 MN.
                if 50 <= tasa <= 2000:
                    return tasa
            except ValueError:
                continue
    logger.warning('elToque accesible pero no se pudo extraer la tasa USD.')
    return None


def sincronizar_tasa(usuario=None):
    """
    Obtiene la tasa de elToque y la registra si difiere de la vigente.
    Devuelve dict con el resultado para la vista que la invoque.
    """
    from apps.core.models import ConfigTasaToque, HistorialTasaToque
    from decimal import Decimal

    tasa = obtener_tasa_eltoque()
    if tasa is None:
        return {'ok': False,
                'error': 'No se pudo obtener la tasa de elToque '
                         '(sitio inaccesible o formato cambiado). '
                         'Cárguela manualmente.'}

    valor = Decimal(str(tasa)).quantize(Decimal('0.01'))
    config = ConfigTasaToque.obtener()
    anterior_historial = (HistorialTasaToque.objects
                          .order_by('-fecha').values_list('tasa', flat=True)
                          .first())

    if anterior_historial is not None and valor == Decimal(str(anterior_historial)):
        # La página aún muestra la misma tasa: nada que registrar.
        return {'ok': True, 'cambio': False, 'tasa': str(valor),
                'message': f'La tasa de elToque sigue igual: {valor} MN/USD.'}

    config.tasa = valor
    config.save()
    variacion = (valor - Decimal(str(anterior_historial))
                 ) if anterior_historial is not None else None
    HistorialTasaToque.objects.create(
        tasa=valor,
        variacion=variacion,
        fuente='eltoque',
        registrado_por=usuario if getattr(usuario, 'is_authenticated', False) else None,
    )
    return {'ok': True, 'cambio': True, 'tasa': str(valor),
            'message': f'Tasa elToque sincronizada: 1 USD = {valor} MN.'}
