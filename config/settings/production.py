"""
Configuración para entorno de PRODUCCIÓN.

Diferencias clave respecto a development.py:
  - DEBUG forzado a False (fail-closed; base.py ya también lo hace).
  - DJANGO_SECRET_KEY y DJANGO_ALLOWED_HOSTS son OBLIGATORIOS: el proceso
    no arranca sin ellos.
  - SSL/HSTS/cookies seguras activadas (con interruptor por si el despliegue
    va detrás de un proxy que no reenvía HTTPS).
  - Nunca activa CORS_ALLOW_ALL_ORIGINS: los orígenes vienen del entorno.

Arranque: gunicorn config.wsgi   (config/wsgi.py ya apunta aquí)
"""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

# ==========================================
# SEGURIDAD BÁSICA (obligatoria en producción)
# ==========================================
DEBUG = False

if not os.getenv('DJANGO_SECRET_KEY'):
    raise ImproperlyConfigured(
        'Producción: DJANGO_SECRET_KEY es obligatoria. Genera una con '
        'python -c "import secrets; print(secrets.token_urlsafe(50))" '
        'y colócala en el entorno del servidor (nunca en el repositorio).'
    )

if not os.getenv('DJANGO_ALLOWED_HOSTS'):
    raise ImproperlyConfigured(
        'Producción: define DJANGO_ALLOWED_HOSTS con el/los dominios '
        'públicos, p. ej. "miami305.com,www.miami305.com".'
    )
ALLOWED_HOSTS = [h.strip() for h in os.getenv('DJANGO_ALLOWED_HOSTS').split(',') if h.strip()]

# URL pública del sitio: los correos de notificación construyen con ella los
# links de seguimiento (services/notificacion_service.py). En producción el
# default localhost no sirve de nada: si DJANGO_SITE_URL no viene del entorno
# se asume el dominio público del proyecto.
SITE_URL = os.getenv('DJANGO_SITE_URL', 'https://miami305.com').rstrip('/')

# ==========================================
# ESTÁTICOS (admin y DRF) SERVIDOS POR WHITENOISE
# ==========================================
# En Render no hay Nginx delante: gunicorn sirve la app y WhiteNoise sirve
# lo recogido por `collectstatic` en el propio proceso. Sin esto el admin
# se ve sin CSS.
MIDDLEWARE = list(MIDDLEWARE)
MIDDLEWARE.insert(1, 'whitenoise.middleware.WhiteNoiseMiddleware')

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

# ==========================================
# SSL / HSTS / COOKIES SEGURAS
# ==========================================
# Si el servidor de aplicaciones no termina TLS directamente (hay un proxy
# delante), el proxy DEBE reenviar el esquema original; si no puede,
# desactiva la redirección con DJANGO_SECURE_SSL_REDIRECT=False en el entorno.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = os.getenv('DJANGO_SECURE_SSL_REDIRECT', 'True') == 'True'

SECURE_HSTS_SECONDS = int(os.getenv('DJANGO_HSTS_SECONDS', '31536000'))  # 1 año
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

# Orígenes del frontend y de CSRF: SIEMPRE desde el entorno en producción
# (p. ej. https://app.miami305.com). Same-origin no necesita configuración.
if os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS'):
    CSRF_TRUSTED_ORIGINS = [
        o.strip() for o in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS').split(',') if o.strip()
    ]
if os.getenv('CORS_ALLOWED_ORIGINS'):
    CORS_ALLOWED_ORIGINS = [
        o.strip() for o in os.getenv('CORS_ALLOWED_ORIGINS').split(',') if o.strip()
    ]

# ==========================================
# LOGGING (consola: el servicio contenedor/systemd recoge el stdout)
# ==========================================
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
        'level': 'INFO',
    },
    'loggers': {
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
