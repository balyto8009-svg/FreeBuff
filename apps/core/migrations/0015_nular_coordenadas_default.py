"""
apps/core/migrations/0015_nular_coordenadas_default.py
Ubicación: Miami305/apps/core/migrations/0015_nular_coordenadas_default.py

DESCRIPCIÓN:
Limpieza de datos tras eliminar los defaults float de latitud/longitud
(0014): los destinatarios que conservan EXACTAMENTE el par del viejo default
(20.88691871, -76.25923043) nunca tuvieron GPS marcado — el valor lo puso el
modelo, no una persona. Se ponen sus coordenadas en NULL para que dejen de
aparecer como puntos falsos en el mapa, el GPX y el Excel de rutas.

No se toca el punto de entrega fijo de «(Recoger Casa De Odalis)»
(20.89135161, -76.25660374), que es una regla legítima del negocio.
"""
from decimal import Decimal

from django.db import migrations

# Par exacto del viejo default float del modelo (antes de 0014)
LAT_DEFAULT = '20.88691871'
LON_DEFAULT = '-76.25923043'


def nular_default(apps, schema_editor):
    Destinatario = apps.get_model('core', 'Destinatario')
    actualizados = Destinatario.objects.filter(
        latitud=Decimal(LAT_DEFAULT),
        longitud=Decimal(LON_DEFAULT),
    ).update(latitud=None, longitud=None)
    print(f'\n[0015] Coordenadas-falso-default anuladas: {actualizados}')


# La inversa no es recuperable (no sabemos cuáles eran reales), se deja sin-op
def restaurar_default(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0014_alter_destinatario_latitud_and_more'),
    ]

    operations = [
        migrations.RunPython(nular_default, restaurar_default),
    ]
