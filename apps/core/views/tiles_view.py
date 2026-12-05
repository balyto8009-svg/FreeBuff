"""
apps/core/views/tiles_view.py
Ubicación: Miami305/apps/core/views/tiles_view.py

DESCRIPCIÓN:
Teselas del mapa con GUARDADO AUTOMÁTICO (solicitud: "al visualizar el mapa
online, guardar las capas en la carpeta para usarlas offline").

Funcionamiento:
  1. El frontend pide /api/tiles/<z>/<x>/<y>.png en vez del proveedor en
     línea.
  2. Si la tesela ya existe en frontend/public/tiles se sirve de ahí
     (instantáneo, sin internet).
  3. Si no existe y hay internet, se descarga del proveedor, se GUARDA en
     la carpeta y se devuelve. La próxima vez (también offline) saldrá de
     disco; y queda incluida en la APK al reconstruir.
  4. Sin internet y sin copia local: 404 y el mapa deja la casilla vacía.

Visible para todo el personal autenticado (el mapa lo usan todos) y con
límite de tamaño para no llenar el disco.
"""
import logging
import os
import socket
import time

import requests
from django.conf import settings
from django.http import FileResponse, HttpResponse, JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

logger = logging.getLogger(__name__)

# Carpeta destino: las mismas teselas precargadas del script
# scripts/descargar_teselas.mjs (se empaquetan en la APK)
CARPETA_TILES = os.path.join(str(settings.BASE_DIR), 'frontend', 'public', 'tiles')

URL_PROVEEDOR = 'https://tile.openstreetmap.de/{z}/{x}/{y}.png'
# OSM pide un User-Agent identificable; sin él responde 403
HEADERS = {'User-Agent': 'Miami305-OfflineTiles/1.0 (agencia de envios; uso puntual)'}

MAX_ZOOM = 18
# Techo de seguridad: ~3 GB de teselas guardadas
PRESUPUESTO_BYTES = 3 * 1024 * 1024 * 1024

_PESO_CACHE = (0, 0.0)  # (bytes, timestamp) del tamaño de la carpeta


def _ruta_tesela(z, x, y):
    return os.path.join(CARPETA_TILES, str(z), str(x), f'{y}.png')


def _carpeta_peso():
    """Tamaño total en bytes de la carpeta de teselas (caché de 60 s)."""
    global _PESO_CACHE
    ahora = time.time()
    total, stamp = _PESO_CACHE
    if stamp and ahora - stamp < 60:
        return total
    total = 0
    for raiz, _dirs, archivos in os.walk(CARPETA_TILES):
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    _PESO_CACHE = (total, ahora)
    return total


def _respuesta_png(ruta):
    return FileResponse(open(ruta, 'rb'), content_type='image/png')


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tesela_mapa(request, z, x, y):
    """
    Sirve la tesela del mapa: primero la copia local, si no existe la
    descarga del proveedor Y LA GUARDA para el uso offline.
    """
    z, x, y = int(z), int(x), int(y)
    if z < 0 or z > MAX_ZOOM or x < 0 or y < 0:
        return JsonResponse({'error': 'Tesela fuera de rango'}, status=400)
    # Coherencia de coordenadas: en el zoom z hay 2^z teselas por eje
    if x >= 2 ** z or y >= 2 ** z:
        return JsonResponse({'error': 'Tesela fuera de rango'}, status=400)

    ruta = _ruta_tesela(z, x, y)
    if os.path.isfile(ruta) and os.path.getsize(ruta) > 0:
        return _respuesta_png(ruta)

    # ¿Cliente pidiendo modo estrictamente offline? (?online=0)
    if request.GET.get('online') in ('0', 'false', 'False'):
        return HttpResponse(status=404)

    # Detección rápida de "sin internet": si el proveedor no resuelve DNS,
    # no vale la pena intentar la descarga (evita esperas en la calle)
    try:
        socket.gethostbyname('tile.openstreetmap.de')
    except OSError:
        return HttpResponse(status=404)

    # Descarga + guardado permanente
    try:
        resp = requests.get(
            URL_PROVEEDOR.format(z=z, x=x, y=y),
            headers=HEADERS,
            timeout=(5, 20),
        )
    except requests.RequestException as e:
        logger.debug('Tile %s/%s/%s sin respuesta del proveedor: %s', z, x, y, e)
        return HttpResponse(status=404)
    if resp.status_code != 200 or not resp.content:
        return HttpResponse(status=404)
    # Guardia contra el aviso de bloqueo del proveedor (imagen "Access blocked")
    if len(resp.content) < 200:
        logger.warning('Tile %s/%s/%s: respuesta sospechosamente pequeña (%d B)',
                       z, x, y, len(resp.content))
        return HttpResponse(status=404)
    if _carpeta_peso() + len(resp.content) > PRESUPUESTO_BYTES:
        logger.warning('Carpeta de tiles llena (%.1f GB): no se guarda %s/%s/%s',
                       _carpeta_peso() / 1024 ** 3, z, x, y)
        return HttpResponse(resp.content, content_type='image/png')

    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        temporal = ruta + '.tmp'
        with open(temporal, 'wb') as f:
            f.write(resp.content)
        os.replace(temporal, ruta)  # atómico: nunca queda un PNG a medias
    except OSError as e:
        logger.error('No se pudo guardar la tesela %s/%s/%s: %s', z, x, y, e)

    return HttpResponse(resp.content, content_type='image/png')
