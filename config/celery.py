# config/celery.py
#
# Instancia de Celery del proyecto Miami305.
#
# Notas:
#  - Este archivo VIVIÓ en la raíz del proyecto y sombreaba la librería
#    `celery` (cualquier `import celery` fallaba con ImportError). Ahora
#    vive en config/ siguiendo la convención estándar de Django + Celery.
#  - Como wsgi.py y asgi.py, arranca con settings de PRODUCCIÓN por
#    defecto; manage.py fuerza desarrollo en local.
#  - Se arranca con: celery -A config worker -l info
import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.production')

app = Celery('miami305')

# Leer la configuración desde el settings de Django con prefijo CELERY_
# (p. ej. CELERY_BROKER_URL en config/settings/base.py).
app.config_from_object('django.conf:settings', namespace='CELERY')

# Descubre tareas en apps/*/tasks.py
app.autodiscover_tasks()

@app.task(bind=True)
def debug_task(self):
    print(f'Request: {self.request!r}')