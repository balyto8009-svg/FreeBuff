# config/__init__.py
#
# Cablea la app de Celery al proyecto (patrón oficial de Django + Celery):
# garantiza que @shared_task (apps/core/tasks.py) use esta instancia
# también cuando Django arranca sin Celery (runserver, gunicorn, tests).
from .celery import app as celery_app

__all__ = ('celery_app',)
