"""
smoke_test.py — Prueba rápida de la reorganización por módulos.
Ejecutar: PYTHONIOENCODING=utf-8 venv/Scripts/python.exe smoke_test.py
Crea usuarios/objetos tmp_* y los borra al final (no toca datos reales).
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
django.setup()

from decimal import Decimal

from django.test import Client
from django.contrib.auth import get_user_model

Usuario = get_user_model()

from apps.core.models import Cliente, Destinatario, Paquete
from apps.remesas.models import Remesa


def limpiar():
    # Las FKs son PROTECT: borrar primero hijos (remesas/paquetes/destinatarios)
    Remesa.objects.filter(cliente__nombre_completo__startswith='TMP_').delete()
    Paquete.objects.filter(cliente__nombre_completo__startswith='TMP_').delete()
    Destinatario.objects.filter(cliente__nombre_completo__startswith='TMP_').delete()
    Usuario.objects.filter(username__startswith='tmp_').delete()
    Cliente.objects.filter(nombre_completo__startswith='TMP_').delete()


limpiar()


def mkuser(username, rol):
    return Usuario.objects.create_user(
        username=username,
        password='tmp-pass-123',
        rol=rol,
        first_name='TMP',
        last_name=username,
        is_staff=True,
    )


def get_json(c, url):
    r = c.get(url)
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, {'_no_json': True}


# ================= 1) ESTADÍSTICAS (Dashboard) =================
print('== 1) /api/paquetes/stats/ ==')
c = Client(HTTP_HOST='localhost')
c.force_login(Usuario.objects.filter(is_superuser=True).first())
sc, stats = get_json(c, '/api/paquetes/stats/')
claves_remesas = ['remesas_solicitadas', 'remesas_por_entregar', 'remesas_entregadas', 'remesas_monto_pendiente']
claves_combos = ['combos_por_entregar', 'combos_entregados']
print('  status:', sc)
print('  remesas:', {k: stats.get(k) for k in claves_remesas})
print('  combos:', {k: stats.get(k) for k in claves_combos})

# ================= 2) REPORTES =================
print('== 2) /api/reports/* ==')
sc, resumen = get_json(c, '/api/reports/resumen/')
print('  resumen status:', sc)
print('  resumen:', {k: resumen.get(k) for k in [
    'total_remesas', 'remesas_por_entregar', 'ingresos_remesas',
    'ingresos_remesas_30d', 'remesas_ultimos_30_dias', 'ingresos_totales_con_remesas']})
sc, mensual = get_json(c, '/api/reports/envios-mensual/')
print('  envios-mensual status:', sc, 'filas:', len(mensual) if isinstance(mensual, list) else 'no-lista')
if isinstance(mensual, list) and mensual:
    print('  primera fila:', mensual[0])
sc, estados = get_json(c, '/api/reports/estados/')
claves_estados = [k for k in (estados.keys() if isinstance(estados, dict) else []) if k.startswith('remesa_')]
print('  estados remesa_*:', {k: estados[k] for k in claves_estados} if isinstance(estados, dict) else estados)

# ================= 3) DESTINATARIOS con_pendientes multi-módulo =================
print('== 3) /api/destinatarios/?con_pendientes=1 y /api/remesas/mapa/ ==')
cli = Cliente.objects.create(nombre_completo='TMP_Cliente_Smoke', telefono='00000000')
dest = Destinatario.objects.create(
    cliente=cli, nombre_completo='Juan Pérez Pérez', domicilio_exacto='Calle TMP #1',
    provincia='HOL', municipio='HLG', reparto='VAL', telefono='51234567',
    ci='', latitud=Decimal('20.88691871'), longitud=Decimal('-76.25923043'),
)
Paquete.objects.create(
    cliente=cli, destinatario=dest, codigo_seguimiento='TMP-PKG-1',
    descripcion='smoke', peso_total_kg=1.0, estado='en_cuba',
)
Remesa.objects.create(cliente=cli, destinatario=dest, monto_usd=50, estado='pagada')

sc, dests = get_json(c, '/api/destinatarios/?con_pendientes=1')
filas = dests.get('destinatarios', dests) if isinstance(dests, dict) else dests
fila = next((f for f in (filas or []) if f.get('id') == dest.id), None)
if fila:
    print('  destinatario TMP:', {k: fila.get(k) for k in ['id', 'modulos', 'paquetes_pendientes', 'remesas_pendientes']})
else:
    print('  !! destinatario TMP no encontrado en la respuesta')

sc, mapa = get_json(c, '/api/remesas/mapa/')
puntos = mapa.get('destinatarios', mapa) if isinstance(mapa, dict) else mapa
print('  /api/remesas/mapa/ status:', sc, 'puntos:', len(puntos) if isinstance(puntos, list) else mapa)

# ================= 4) ESTADÍSTICAS DE MENSAJEROS (con remesas) =================
print('== 4) /api/estadisticas/mensajeros/ ==')
from django.utils import timezone

mens = mkuser('tmp_mens', 'mensajero')
Remesa.objects.create(
    cliente=cli, destinatario=dest, monto_usd=30, estado='entregada',
    entregada_por=mens, fecha_entrega=timezone.now(),
)
sc, mj = get_json(c, '/api/estadisticas/mensajeros/')
print('  status:', sc)
lista = mj.get('mensajeros', mj.get('ranking')) if isinstance(mj, dict) else mj
if not isinstance(lista, list):
    posibles = [v for v in (mj.values() if isinstance(mj, dict) else []) if isinstance(v, list)]
    lista = max(posibles, key=len) if posibles else []
fila_m = next((m for m in lista if isinstance(m, dict) and (m.get('username') == 'tmp_mens' or m.get('id') == mens.id)), None)
if fila_m:
    print('  mensajero TMP en ranking:', {k: fila_m.get(k) for k in list(fila_m.keys())[:10]})
else:
    print('  !! tmp_mens no apareció en el ranking (revisar)')
print('  total_entregas:', mj.get('total_entregas'), '· entregas_hoy:', mj.get('entregas_hoy'))

# ================= LIMPIEZA =================
limpiar()
print('== Limpieza OK (tmp_* y TMP_* borrados) ==')
