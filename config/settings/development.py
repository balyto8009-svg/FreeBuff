"""
Configuración para entorno de desarrollo
"""
import os

# Garantiza una clave de prueba ANTES de importar base.py: si el entorno no
# define DJANGO_SECRET_KEY, base.py lanzaría ImproperlyConfigured en el
# import (aquí DEBUG aún no está a True). Crítico en CI, donde no hay .env.
os.environ.setdefault(
    'DJANGO_SECRET_KEY', 'django-insecure-clave-temporal-solo-para-desarrollo')

from .base import *

DEBUG = True

# Permitir todos los orígenes en desarrollo (SOLO DESARROLLO)
CORS_ALLOW_ALL_ORIGINS = True

# Mostrar emails en consola en lugar de enviarlos
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Logging para desarrollo
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'DEBUG',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}