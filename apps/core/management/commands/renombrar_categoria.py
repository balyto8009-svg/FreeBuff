"""
apps/core/management/commands/renombrar_categoria.py
Ubicación: Miami305/apps/core/management/commands/renombrar_categoria.py

DESCRIPCIÓN:
Renombra una categoría existente (búsqueda por nombre, sin distinguir
mayúsculas). Los paquetes guardan el peso por ID de categoría, así que
renombrar no rompe ningún desglose.

Uso:
    python manage.py renombrar_categoria "Miscelanea" "Miscelaneas"
"""
from django.core.management.base import BaseCommand

from apps.core.models import Categoria


class Command(BaseCommand):
    help = 'Renombra una categoría por su nombre (sin distinguir mayúsculas).'

    def add_arguments(self, parser):
        parser.add_argument('actual', help='Nombre actual de la categoría')
        parser.add_argument('nuevo', help='Nuevo nombre de la categoría')

    def handle(self, *args, **options):
        actual = options['actual'].strip()
        nuevo = options['nuevo'].strip()

        categoria = Categoria.objects.filter(nombre__iexact=actual).first()
        if not categoria:
            self.stdout.write(self.style.WARNING(
                f"No existe ninguna categoría llamada '{actual}'."))
            return

        if categoria.nombre == nuevo:
            self.stdout.write(f"'{nuevo}' ya es el nombre: sin cambios.")
            return

        if Categoria.objects.filter(nombre__iexact=nuevo).exclude(pk=categoria.pk).exists():
            self.stderr.write(self.style.ERROR(
                f"Ya existe otra categoría llamada '{nuevo}'."))
            return

        anterior = categoria.nombre
        categoria.nombre = nuevo
        categoria.save(update_fields=['nombre', 'fecha_actualizacion'])
        self.stdout.write(self.style.SUCCESS(
            f"Categoría renombrada: '{anterior}' -> '{nuevo}'."))
