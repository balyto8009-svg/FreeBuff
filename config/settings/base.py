"""
Configuración base de Django para Miami305
"""
import os
from pathlib import Path

from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured

from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()

# Directorio base del proyecto
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# ==========================================
# SEGURIDAD
# ==========================================
# DEBUG solo es True si el entorno lo pide EXPLÍCITAMENTE; el fallo seguro es
# cerrarlo. El desarrollo lo fuerza a True en config/settings/development.py.
DEBUG = os.getenv('DJANGO_DEBUG', 'False') == 'True'

# La clave secreta NO tiene valor por defecto: debe venir del entorno (.env).
# Solo se acepta una clave de prueba mientras DEBUG=True (desarrollo).
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-clave-temporal-solo-para-desarrollo'
    else:
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY no está definida. Establece en el entorno o en '
            '.env una clave aleatoria (mínimo 50 caracteres; genera una con '
            'python -c "import secrets; print(secrets.token_urlsafe(50))") '
            'antes de ejecutar con DEBUG=False.'
        )

ALLOWED_HOSTS = os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

# URL pública del frontend: la usan los correos de notificación para los
# links de seguimiento (services/notificacion_service.py)
SITE_URL = os.getenv('DJANGO_SITE_URL', 'http://localhost:5173').rstrip('/')

# ==========================================
# APLICACIONES INSTALADAS
# ==========================================
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Terceros
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    'django_filters',
    
    # Locales (nuestras apps)
    'apps.core',
    'apps.users',
    'apps.tracking',
    'apps.reports',
    'apps.remesas',
    'apps.combos',
    'apps.notificaciones',
]

# ==========================================
# MIDDLEWARE
# ==========================================
MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',  # CORS - DEBE IR ARRIBA
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

# ==========================================
# TEMPLATES
# ==========================================
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ==========================================
# BASE DE DATOS
# ==========================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'envios_cuba'),
        'USER': os.getenv('DB_USER', 'envios_user'),
        'PASSWORD': os.getenv('DB_PASSWORD', 'admin123'),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    }
}

# SSL de la conexión a la base de datos (Supabase lo EXIGE).
# En local se deja vacío: el Postgres de desarrollo no usa SSL.
#   DB_SSLMODE=require          -> Supabase desde Render (pooler)
#   DB_SSLROOTCERT=/ruta/ca.pem -> opcional, si se quiere verify-full
DB_SSLMODE = os.getenv('DB_SSLMODE', '').strip()
DB_SSLROOTCERT = os.getenv('DB_SSLROOTCERT', '').strip()
if DB_SSLMODE:
    DATABASES['default'].setdefault('OPTIONS', {})['sslmode'] = DB_SSLMODE
if DB_SSLROOTCERT:
    DATABASES['default'].setdefault('OPTIONS', {})['sslrootcert'] = DB_SSLROOTCERT

# Reutilización de conexiones. Con el pooler de Supabase (Supavisor) hay que
# dejarla en 0: el pooler ya multiplexa y mantiene él las conexiones abiertas.
CONN_MAX_AGE = int(os.getenv('DB_CONN_MAX_AGE', '0'))
CONN_HEALTH_CHECKS = True

# Altura máxima de una petición HTTP (fotos de entregas y facturas subidas).
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.getenv('DATA_UPLOAD_MAX_MEMORY_SIZE', str(25 * 1024 * 1024)))

# ==========================================
# AUTENTICACIÓN
# ==========================================
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

AUTH_USER_MODEL = 'users.Usuario'

# ==========================================
# INTERNACIONALIZACIÓN
# ==========================================
LANGUAGE_CODE = 'es-es'
TIME_ZONE = 'America/New_York'
USE_I18N = True
USE_TZ = True

# ==========================================
# ARCHIVOS ESTÁTICOS Y MULTIMEDIA
# ==========================================
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static')]

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# ==========================================
# CONFIGURACIÓN DE DJANGO REST FRAMEWORK
# ==========================================
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
}

# ==========================================
# CORS
# ==========================================
CORS_ALLOWED_ORIGINS = os.getenv('CORS_ALLOWED_ORIGINS', 'http://localhost:5173').split(',')
CORS_ALLOW_CREDENTIALS = True

# ==========================================
# CSRF (necesario para POST/PUT/DELETE desde el frontend)
# DRF con SessionAuthentication exige que el Origin del frontend
# esté en esta lista; si no, responde 403 "CSRF Failed: Origin checking failed".
# ==========================================
CSRF_TRUSTED_ORIGINS = os.getenv(
    'DJANGO_CSRF_TRUSTED_ORIGINS',
    'http://localhost:5173,http://127.0.0.1:5173'
).split(',')

# ==========================================
# EMAIL
# ==========================================
# Si no hay configuración, usar consola
if not os.getenv('EMAIL_HOST_USER'):
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
    EMAIL_PORT = int(os.getenv('EMAIL_PORT', 587))
    EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True') == 'True'
    EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER')
    EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD')
    DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'noreply@miami305.com')

# ==========================================
# CONFIGURACIÓN POR DEFECTO
# ==========================================
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ==========================================
# URL PÚBLICA DEL FRONTEND
# ==========================================
# Las facturas PDF enlazan el código de seguimiento a la página de rastreo
# (<FRONTEND_URL>/tracking?codigo=...).
FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:5173')

# ==========================================
# CELERY (cola de tareas asíncronas)
# ==========================================
# El broker es Redis (misma variable REDIS_URL que ya usaba el proyecto).
# El worker se levanta con: celery -A config worker -l info
# (unit de systemd en DESPLEGUE.md §9).
CELERY_BROKER_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
CELERY_RESULT_BACKEND = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True

# Tareas periódicas (las lanza Celery Beat: celery -A config beat -l info)
# Sincroniza la tasa elToque 4 veces al día (08:00, 12:00, 16:00 y 20:00,
# hora local TIME_ZONE). La lógica es la de services/tasa_toque_service.py;
# si elToque no responde, la tasa vigente queda como está.
# ==========================================
# TAREAS PROGRAMADAS POR HTTP (despliegues sin Celery/Redis)
# ==========================================
# Render Free no ofrece workers ni cron de Celery. Las mismas tareas se
# ejecutan con POST /api/tareas/ejecutar/ protegido con este token, que
# dispara un cron de GitHub Actions (.github/workflows/).
TAREAS_API_TOKEN = os.getenv('TAREAS_API_TOKEN', '')

CELERY_BEAT_SCHEDULE = {
    'sincronizar-tasa-toque': {
        'task': 'apps.core.tasks.sincronizar_tasa_toque_task',
        'schedule': crontab(hour='8,12,16,20', minute=0),
    },
    # Notificación DIARIA de combos con productos pendientes de compra
    # (incluye las heredadas de una entrega parcial). Avisa a Holguín y
    # mensajeros; máximo una notificación por orden al día.
    'notificar-combos-pendientes': {
        'task': 'apps.core.tasks.notificar_combos_pendientes_task',
        'schedule': crontab(hour=9, minute=0),
    },
}