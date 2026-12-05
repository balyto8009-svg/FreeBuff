"""
apps/core/management/commands/unificar_categorias.py
Ubicación: Miami305/apps/core/management/commands/unificar_categorias.py

DESCRIPCIÓN:
Unifica DOS categorías duplicadas en una sola, moviendo todo lo que las
referencia:

  - Paquetes : los pesos por categoría viven en el JSON `pesos_categoria`
               (clave = id de categoría). Se remapea la clave de la origen a
               la destino, sumando el peso si el paquete ya tenía la destino.
  - Palabras clave : se fusionan las de la origen con las de la destino.
  - La categoría origen se elimina al final.

No toca el modelo `Tarifa`: es legacy, no está registrado en las migraciones
(no tiene tabla) y su import registra una `Categoria` duplicada.

Uso:
    python manage.py unificar_categorias [origen] [destino]
    # por defecto: Electrodomesticos -> Electrodomésticos

Todo ocurre en una transacción: si algo falla, no se cambia nada.
"""
import unicodedata

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.models import Categoria, Paquete


def _sin_tildes(texto):
    base = unicodedata.normalize('NFD', texto or '')
    return ''.join(c for c in base if unicodedata.category(c) != 'Mn').lower().strip()


class Command(BaseCommand):
    help = 'Unifica dos categorías duplicadas (pesos de paquetes y palabras clave) en una.'

    def add_arguments(self, parser):
        parser.add_argument('origen', nargs='?', default='Electrodomesticos',
                            help='Nombre de la categoría a eliminar/absorber.')
        parser.add_argument('destino', nargs='?', default='Electrodomésticos',
                            help='Nombre de la categoría que se conserva.')

    def _buscar(self, nombre):
        categorias = list(Categoria.objects.all())
        # 1) coincidencia exacta (sin distinguir mayúsculas) para no confundir
        #    «Electrodomesticos» con «Electrodomésticos».
        exactas = [c for c in categorias if c.nombre.lower() == nombre.lower()]
        if exactas:
            return exactas
        # 2) si no, coincidencia ignorando tildes
        objetivo = _sin_tildes(nombre)
        return [c for c in categorias if _sin_tildes(c.nombre) == objetivo]

    def handle(self, *args, **options):
        origenes = self._buscar(options['origen'])
        destinos = self._buscar(options['destino'])

        if not origenes:
            # No existe el duplicado: nada que unificar. Se avisa (en vez de
            # fallar) para poder ejecutar el comando de forma segura varias
            # veces, p. ej. tras cada importación.
            self.stdout.write(self.style.WARNING(
                f'No existe ninguna categoría llamada "{options["origen"]}": '
                'nada que unificar.'))
            return
        if len(origenes) > 1:
            raise CommandError(
                f'La categoría origen "{options["origen"]}" no es única '
                f'(coincidencias: {[c.nombre for c in origenes]}).')
        if len(destinos) != 1:
            raise CommandError(
                f'La categoría destino "{options["destino"]}" no es única '
                f'(coincidencias: {[c.nombre for c in destinos]}).')

        origen, destino = origenes[0], destinos[0]
        if origen.id == destino.id:
            raise CommandError('La categoría origen y destino son la misma.')

        self.stdout.write(
            f'Unificando "{origen.nombre}" (id {origen.id}) -> '
            f'"{destino.nombre}" (id {destino.id})...')

        with transaction.atomic():
            # 1) Paquetes: remapear el JSON pesos_categoria
            clave_origen, clave_destino = str(origen.id), str(destino.id)
            paquetes_afectados = 0
            for paquete in Paquete.objects.all().only('id', 'pesos_categoria'):
                pesos = paquete.pesos_categoria or {}
                if clave_origen not in pesos:
                    continue
                nuevo = dict(pesos)
                peso = nuevo.pop(clave_origen)
                nuevo[clave_destino] = round(
                    float(nuevo.get(clave_destino, 0) or 0) + float(peso or 0), 2)
                paquete.pesos_categoria = nuevo
                paquete.save(update_fields=['pesos_categoria'])
                paquetes_afectados += 1

            # 2) Palabras clave: fusionar
            propias_destino = list(destino.palabras_clave or [])
            nuevas = [w for w in (origen.palabras_clave or []) if w not in propias_destino]
            if nuevas:
                destino.palabras_clave = propias_destino + nuevas
                destino.save(update_fields=['palabras_clave'])

            # 3) Eliminar la categoría origen
            nombre_origen = origen.nombre
            origen.delete()

        self.stdout.write(self.style.SUCCESS(
            'Unificación completada:'
            f'\n  • Paquetes actualizados: {paquetes_afectados}'
            f'\n  • Palabras clave fusionadas: {len(nuevas)}'
            f'\n  • Categoría "{nombre_origen}" eliminada.'))
