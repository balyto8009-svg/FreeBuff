"""
apps/core/management/commands/importar_facturas.py

Importa facturas del formato viejo (imágenes JPG escaneadas) a la base de
datos. Uso:

    # PRUEBA (no guarda nada): muestra lo que haría
    venv/Scripts/python.exe manage.py importar_facturas "D:/ruta/carpeta"

    # Importa de verdad
    venv/Scripts/python.exe manage.py importar_facturas "D:/ruta/carpeta" --guardar

    # Sin consultar Nominatim (sólo coordenadas base por reparto)
    venv/Scripts/python.exe manage.py importar_facturas "D:/ruta" --guardar --sin-nominatim

    # Un archivo individual
    venv/Scripts/python.exe manage.py importar_facturas "D:/ruta/factura.jpg" --guardar

Requisitos de una sola vez (ya hecho):
    venv/Scripts/uv.exe venv --python 3.13 ocr_venv
    venv/Scripts/uv.exe pip install --python ocr_venv/Scripts/python.exe paddlepaddle paddleocr
Clon local del modelo de layout: D:/Tesis/PP-DocLayoutV2 (o variable de
entorno MIAMI305_PP_DOCLAYOUT).
"""
import os

from django.core.management.base import BaseCommand, CommandError

import sys as _sys
import os as _os
# La carpeta del proyecto (padre de apps/) al path para importar 'importador'
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))))

from importador import ocr_cliente, parser_factura  # noqa: E402
from importador.importador import importar_factura  # noqa: E402

from apps.users.models import Usuario  # noqa: E402


class Command(BaseCommand):
    help = ("Importa facturas viejas escaneadas (JPG) a la BD: crea clientes "
            "y destinatarios si no existen, paquete PKG en estado en_cuba, "
            "tracking y factura. Extrae el reparto y geolocaliza.")

    def add_arguments(self, parser):
        parser.add_argument("origen", help="Carpeta de imágenes o archivo JPG")
        parser.add_argument("--guardar", action="store_true",
                            help="Guarda en la BD (por defecto solo muestra)")
        parser.add_argument("--sin-nominatim", action="store_true",
                            help="No consultar Nominatim (sólo coordenadas base por reparto)")
        parser.add_argument("--limite", type=int, default=0,
                            help="Procesar solo N imágenes (0 = todas)")

    # ------------------------------------------------------------------
    def _resumen(self, datos, resultado=None):
        d = datos.get("destinatario", {})
        r = datos.get("remitente", {})
        self.stdout.write(f"   destinatario : {d.get('nombre') or '?'}"
                          f"  (CI {d.get('ci') or '—'})")
        self.stdout.write(f"   direccion    : {d.get('domicilio') or '—'}")
        self.stdout.write(f"   reparto      : {d.get('reparto_nombre') or 'no detectado'}"
                          f" [{d.get('reparto') or '—'}]"
                          f"  · municipio {d.get('municipio')}")
        self.stdout.write(f"   remitente    : {r.get('nombre') or '?'}"
                          f"  tel {r.get('telefono') or '—'}")
        self.stdout.write(f"   productos    : {len(datos.get('productos') or [])}"
                          f"  · peso {datos.get('peso_kg') or '—'} kg"
                          f"  · precio ${datos.get('precio') or '—'}"
                          f"  · fecha {datos.get('fecha') or '—'}")
        if resultado:
            if resultado.get("omitido"):
                self.stdout.write(self.style.WARNING(
                    f"   ⇒ {resultado.get('mensaje') or resultado.get('error')}"))
            else:
                lat, lon, fuente = resultado.get("coords", (None, None, None))
                self.stdout.write(self.style.SUCCESS(
                    f"   ⇒ paquete {resultado['paquete']} · "
                    f"cliente {'nuevo' if resultado['cliente_creado'] else 'existente'} · "
                    f"destinatario {'nuevo' if resultado['destinatario_creado'] else 'existente'} · "
                    f"coords {lat}, {lon} ({fuente})"))

    def _ocr_en_lotes(self, rutas, tamano=6):
        """
        OCR por lotes: el worker carga los modelos UNA VEZ por lote (~3 min)
        y procesa varias imágenes seguidas (unos segundos cada una extra).
        Devuelve {ruta: resultado}.
        """
        resultados = {}
        for i in range(0, len(rutas), tamano):
            lote = rutas[i:i + tamano]
            self.stdout.write(f"   OCR lote {i // tamano + 1} "
                              f"({len(lote)} imágenes)...")
            resultados.update(ocr_cliente.ejecutar_ocr(lote))
        return resultados

    # ------------------------------------------------------------------
    def handle(self, *args, **opts):
        origen = opts["origen"]
        guardar = opts["guardar"]
        usar_nominatim = not opts["sin_nominatim"]

        # Carpeta o archivo individual
        if os.path.isdir(origen):
            imagenes = ocr_cliente.listar_imagenes(origen)
        elif os.path.isfile(origen) and origen.lower().endswith(
                ocr_cliente.EXTENSIONES):
            imagenes = [origen]
        else:
            raise CommandError(f"No hay imágenes en: {origen}")

        if not imagenes:
            raise CommandError(f"No hay imágenes en: {origen}")
        if opts["limite"]:
            imagenes = imagenes[:opts["limite"]]

        modo = "GUARDANDO EN LA BD" if guardar else "MODO PRUEBA (no guarda)"
        self.stdout.write(self.style.MIGRATE_HEADING(
            f"Importador de facturas viejas — {len(imagenes)} imagen(es) — {modo}"))
        if not ocr_cliente.ocr_disponible():
            raise CommandError(
                "No se encontró ocr_venv/Scripts/python.exe. Créalo con uv "
                "(ver docstring del comando).")

        # 1) OCR de TODAS las imágenes en lotes (los modelos cargan una vez)
        try:
            resultados_ocr = self._ocr_en_lotes(imagenes)
        except Exception as e:
            raise CommandError(f"El OCR falló: {e}")

        usuario = Usuario.objects.filter(is_superuser=True).first()

        exitosos = omitidos = errores = 0
        for i, ruta in enumerate(imagenes, 1):
            nombre = ruta.replace("\\", "/").split("/")[-1]
            self.stdout.write(self.style.HTTP_INFO(
                f"\n[{i}/{len(imagenes)}] {nombre}"))

            # 2) Resultado del OCR (ya calculado en lote)
            res = resultados_ocr.get(ruta)
            if not res or not res.get("ok"):
                self.stdout.write(self.style.ERROR(
                    f"   OCR falló: {res.get('error') if res else 'sin resultado'}"))
                errores += 1
                continue

            # 3) Parser del formato viejo
            datos = parser_factura.parsear(res["texto"])
            self._resumen(datos)

            # 4) Carga en la BD
            if not guardar:
                continue
            try:
                resultado = importar_factura(datos, ruta, usuario=usuario,
                                             usar_nominatim=usar_nominatim)
                self._resumen(datos, resultado)
                if resultado.get("omitido"):
                    omitidos += 1
                else:
                    exitosos += 1
            except Exception as e:
                errores += 1
                self.stdout.write(self.style.ERROR(f"   Error al importar: {e}"))

        self.stdout.write(self.style.MIGRATE_HEADING(
            f"\nResumen: {exitosos} importadas · {omitidos} omitidas · "
            f"{errores} errores"))
        if not guardar:
            self.stdout.write("Era una PRUEBA: no se guardó nada. "
                              "Añade --guardar para importar de verdad.")
