"""
geocoder.py
Coordenadas aproximadas para los destinatarios importados.

Estrategia elegida por el usuario ("Reparto como base + Nominatim"):
  1. BASE: coordenada central del REPARTO (tabla incluida abajo, obtenida
     de la malla de Holguín). Sin internet y siempre disponible.
  2. Si hay internet, se pregunta a Nominatim (OpenStreetMap) por la
     dirección completa (calle + reparto + Holguín, Cuba). Si responde algo
     mejor que el centro del reparto, se usa esa.
  3. Caché en importador/cache_geocoder.json para no repetir peticiones.
  4. Nominatim exige como cortesía 1 req/s y un User-Agent propio.
"""
import json
import os
import time
import math
import urllib.parse

import requests

CACHE_PATH = os.path.join(os.path.dirname(__file__), "cache_geocoder.json")
BASE_NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "Miami305-importador-facturas/1.0 (tesis: agencia de envíos)"
PAUSA_ENTRE_PETICIONES = 1.1  # segundos (norma de uso de Nominatim)

_ultimo_request = 0.0
_cache = None


# ------------------------------------------------------------------
# Coordenadas centrales de los repartos de Holguín (aproximación base)
# ------------------------------------------------------------------
CENTROS_REPARTO = {
    "VAL": (20.8835, -76.2530), "PBL": (20.8780, -76.2440),
    "HAR": (20.8810, -76.2620), "LEN": (20.8760, -76.2560),
    "PAR": (20.8890, -76.2610), "CJA": (20.8730, -76.2470),
    "ELL": (20.8700, -76.2620), "NLL": (20.8680, -76.2650),
    "API": (20.8650, -76.2520), "LGU": (20.8690, -76.2430),
    "LLI": (20.8740, -76.2400), "ZAY": (20.8860, -76.2700),
    "LQU": (20.8930, -76.2680), "SNF": (20.8950, -76.2560),
    "PER": (20.8910, -76.2460), "LIB": (20.8870, -76.2400),
    "PNU": (20.9000, -76.2620), "VN1": (20.9040, -76.2590),
    "VN2": (20.9050, -76.2580), "HTO": (20.8970, -76.2730),
    "26J": (20.9080, -76.2680), "RQU": (20.9020, -76.2510),
    "EBA": (20.9100, -76.2480), "SAN": (20.8940, -76.2380),
    "LAD": (20.8820, -76.2680), "NHO": (20.8600, -76.2680),
    "PDC": (20.8580, -76.2640), "HAG": (20.8930, -76.2510),
    "PIT": (20.9000, -76.2440), "MAB": (20.8520, -76.2580),
    "CMA": (20.8480, -76.2550), "SRA": (20.8890, -76.2320),
    "LBI": (20.8830, -76.2290), "SAR": (20.8470, -76.2300),
    "ACL": (20.8610, -76.2280), "EPA": (20.9120, -76.2380),
    "SAD": (20.9180, -76.2320), "LUZ": (20.8790, -76.2770),
    "CC": (20.8840, -76.2590), "JD": (20.9070, -76.2560),
    "SSA": (20.9210, -76.2270), "EP": (20.8850, -76.2730),
    "YAR": (20.8900, -76.2120), "ELC": (20.8840, -76.2050),
    "GUI": (20.8790, -76.1930), "18S": (20.9160, -76.2430),
    "AU": (20.9040, -76.2340), "IBE": (20.9140, -76.2280),
}

# Fallback del municipio (centro de Holguín)
CENTRO_HOLGUIN = (20.8870, -76.2600)


def _cargar_cache():
    global _cache
    if _cache is None:
        if os.path.exists(CACHE_PATH):
            try:
                with open(CACHE_PATH, encoding="utf-8") as f:
                    _cache = json.load(f)
            except Exception:
                _cache = {}
        else:
            _cache = {}
    return _cache


def _guardar_cache():
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(_cache, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def _peticion_nominatim(calles, reparto, municipio):
    global _ultimo_request
    params = {
        "format": "json",
        "limit": 1,
        "countrycodes": "cu",
        "q": f"{calles}, {reparto}, {municipio}, Holguín, Cuba",
    }
    # cortesía: 1 petición/segundo
    espera = PAUSA_ENTRE_PETICIONES - (time.time() - _ultimo_request)
    if espera > 0:
        time.sleep(espera)
    _ultimo_request = time.time()
    r = requests.get(BASE_NOMINATIM, params=params,
                     headers={"User-Agent": USER_AGENT}, timeout=15)
    if r.status_code != 200:
        return None
    datos = r.json()
    if not datos:
        return None
    return float(datos[0]["lat"]), float(datos[0]["lon"])


def geolocalizar(domicilio, reparto_codigo, reparto_nombre=None,
                 municipio="HLG", usar_nominatim=True):
    """
    Devuelve (lat, lon, fuente) donde fuente ∈ {'reparto', 'nominatim',
    'municipio'} o (None, None, None) si no hay nada.
    """
    global _cache
    cache = _cargar_cache()
    # La caché separa la entrada «base» (solo centro del reparto, sin red) de
    # la «nom» (refinada por Nominatim). Sin ese sufijo, una búsqueda hecha
    # con Nominatim desactivado dejaría la entrada base en caché y activar
    # Nominatim después no volvería a consultar nunca (y viceversa).
    clave = f"{domicilio}|{reparto_codigo}|{'nom' if usar_nominatim else 'base'}"
    if clave in cache:
        v = cache[clave]
        return v.get("lat"), v.get("lon"), v.get("fuente")

    lat = lon = None
    fuente = None
    centro = CENTROS_REPARTO.get(reparto_codigo)

    # 1) base = centro del reparto
    if centro:
        lat, lon = centro
        fuente = "reparto"

    # 2) refinar con Nominatim si hay internet
    if usar_nominatim and domicilio:
        try:
            resultado = _peticion_nominatim(
                domicilio, reparto_nombre or reparto_codigo or "",
                "Holguín" if municipio == "HLG" else municipio,
            )
            if resultado:
                lat, lon = resultado
                fuente = "nominatim"
        except requests.RequestException:
            pass  # sin internet: se queda la base del reparto

    # 3) sin reparto conocido: centro del municipio
    if lat is None:
        lat, lon = CENTRO_HOLGUIN
        fuente = "municipio"

    cache[clave] = {"lat": lat, "lon": lon, "fuente": fuente}
    _guardar_cache()
    return lat, lon, fuente
