# Guía de despliegue a producción — Miami305

Esta guía describe cómo desplegar Miami305 en un servidor **Ubuntu** con **gunicorn + nginx + TLS (Let's Encrypt)**, incluyendo `collectstatic`, migraciones y el checklist completo de variables de entorno.

> **Punto de partida asumido:** `https://miami305.com` (sustitúyelo por tu dominio real en todos los comandos y archivos).

---

## 1. Arquitectura

```
Internet ──HTTPS──▶ nginx :443 ──▶ gunicorn (127.0.0.1:8000) ──▶ Django (config.settings.production)
                        │
                        ├── /static/  → /srv/miami305/backend/staticfiles/   (collectstatic)
                        ├── /media/   → /srv/miami305/backend/media/         (fotos de entregas, facturas)
                        └── /         → /srv/miami305/frontend/dist/         (SPA React/Vite)
```

- El backend **no** sirve static ni media en producción (`config/urls.py` solo los registra si `DEBUG=True`): **nginx debe servirlos**.
- `config/wsgi.py` usa `config.settings.production` por defecto, así que gunicorn arranca en producción sin variables extra.

---

## 2. Prerequisitos (Ubuntu 22.04/24.04)

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip postgresql nginx git
sudo apt install -y certbot python3-certbot-nginx   # TLS con Let's Encrypt

# gunicorn NO está en requirements.txt — instálalo aparte
# (o añádelo a requirements.txt y reinstala; ver sección 10)
```

PostgreSQL con base de datos y usuario dedicados:

```sql
CREATE DATABASE envios_cuba;
CREATE USER envios_user WITH PASSWORD '***';
GRANT ALL PRIVILEGES ON DATABASE envios_cuba TO envios_user;
ALTER DATABASE envios_cuba OWNER TO envios_user;
```

> Los nombres `envios_cuba` / `envios_user` son los defaults del proyecto (`config/settings/base.py`); usa contraseñas fuertes y nunca la del desarrollo (`admin123`).

---

## 3. Código y entorno virtual

```bash
sudo mkdir -p /srv/miami305 && sudo chown $USER /srv/miami305
cd /srv/miami305
git clone <URL_DEL_REPO> backend
cd backend

python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/pip install gunicorn        # ⚠️ no está en requirements.txt
```

---

## 4. Variables de entorno (`.env` en `/srv/miami305/backend/.env`)

El proyecto carga `.env` con **python-dotenv**. Crea el archivo con este contenido ajustado:

```env
# ---- Núcleo Django (OBLIGATORIOS en producción) ----
DJANGO_SECRET_KEY=<genera con el comando indicado abajo>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=miami305.com,www.miami305.com
DJANGO_SITE_URL=https://miami305.com
FRONTEND_URL=https://miami305.com

# ---- Base de datos PostgreSQL ----
DB_NAME=envios_cuba
DB_USER=envios_user
DB_PASSWORD=<contraseña fuerte>
DB_HOST=localhost
DB_PORT=5432

# ---- CORS / CSRF ----
DJANGO_CSRF_TRUSTED_ORIGINS=https://miami305.com,https://www.miami305.com
CORS_ALLOWED_ORIGINS=https://miami305.com,https://www.miami305.com

# ---- Seguridad TLS/HSTS ----
DJANGO_SECURE_SSL_REDIRECT=True     # False solo si nginx no reenvía HTTPS (no es este caso)
DJANGO_HSTS_SECONDS=31536000        # 1 año; sube a 63072000 cuando confirmes que todo va bien

# ---- Celery / Redis (cola de tareas; ver sección 9) ----
REDIS_URL=redis://:<clave-fuerte>@localhost:6379/0

# ---- Email (opcional; sin EMAIL_HOST_USER se usa consola) ----
# EMAIL_HOST_USER=...
# EMAIL_HOST_PASSWORD=...
# EMAIL_PORT=587
# DEFAULT_FROM_EMAIL=noreply@miami305.com
```

Generar la clave secreta:

```bash
venv/bin/python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Notas:

- `production.py` **falla al arrancar** si faltan `DJANGO_SECRET_KEY` o `DJANGO_ALLOWED_HOSTS` (`ImproperlyConfigured`).
- `DJANGO_ALLOWED_HOSTS` **no** debe incluir `testserver` ni `localhost`.
- `DJANGO_SITE_URL` se usa en los enlaces de notificaciones; `FRONTEND_URL` en el hipervínculo de rastreo de las facturas PDF.
- Permisos: `chmod 600 .env` (contiene la clave secreta y la contraseña de la BD).

### 4.1 Checklist de verificación

| Variable | Valor esperado | Si falta / está mal |
|---|---|---|
| `DJANGO_SECRET_KEY` | aleatoria, 50+ caracteres | **No arranca** (ImproperlyConfigured) |
| `DJANGO_DEBUG` | `False` | Páginas de error con traceback expuesto |
| `DJANGO_ALLOWED_HOSTS` | dominio real, sin `testserver` | **No arranca** / rechaza peticiones |
| `DJANGO_SITE_URL` / `FRONTEND_URL` | `https://miami305.com` | Links de notificaciones/facturas apuntan a localhost |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | credenciales de producción | `connection refused` / `password authentication failed` |
| `DB_HOST` / `DB_PORT` | `localhost` / `5432` | No conecta a PostgreSQL |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://miami305.com,...` | 403 `CSRF Failed: Origin checking failed` en POST/PUT/DELETE |
| `CORS_ALLOWED_ORIGINS` | `https://miami305.com,...` | Peticiones bloqueadas por CORS |
| `DJANGO_SECURE_SSL_REDIRECT` | `True` | HTTP no redirige a HTTPS desde Django |
| `DJANGO_HSTS_SECONDS` | `31536000` | Sin cabecera HSTS |

---

## 5. Migraciones, static y superusuario

```bash
venv/bin/python manage.py check --deploy      # validación de seguridad; revisa los warnings
venv/bin/python manage.py migrate
venv/bin/python manage.py collectstatic --noinput
venv/bin/python manage.py createsuperuser
```

- `collectstatic` copia todo a `staticfiles/` (incluye `static/img/logo.png` que usan las facturas PDF).
- `makemigrations` **solo en desarrollo**; en producción solo se ejecuta `migrate`.

---

## 6. Frontend (build de producción)

```bash
cd /srv/miami305/frontend
npm ci && npm run build          # genera frontend/dist/ (~30-40 s)
```

Antes de compilar, crea `frontend/.env` con las URLs de producción (se **incrustan en el bundle en tiempo de build**, no se leen en runtime):

```env
VITE_API_URL=https://miami305.com/api/
VITE_MEDIA_BASE=https://miami305.com
```

(Plantilla completa en `frontend/.env.example`.)

nginx servirá `frontend/dist/` directamente: no hace falta servirlo desde Django.

---

## 7. Servicio systemd de gunicorn

`/etc/systemd/system/miami305.service`:

```ini
[Unit]
Description=Miami305 Django (gunicorn)
After=network.target postgresql.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/srv/miami305/backend
Environment="DJANGO_SETTINGS_MODULE=config.settings.production"
# python-dotenv lee .env desde el WorkingDirectory; no hace falta listar las variables aquí
ExecStart=/srv/miami305/backend/venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3 --timeout 120
Restart=always

[Install]
WantedBy=multi-user.target
```

> gunicorn necesita permiso de lectura sobre el código y el venv: `sudo chgrp -R www-data /srv/miami305/backend && sudo chmod -R g+rX /srv/miami305/backend`. `--timeout 120` cubre la generación de facturas PDF con estampado de fotos.

Habilitar e iniciar:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now miami305.service
curl -s http://127.0.0.1:8000/api/ -o /dev/null -w "%{http_code}\n"   # espera 200/301/302
```

---

## 8. nginx + TLS

`/etc/nginx/sites-available/miami305`:

```nginx
server {
    listen 80;
    server_name miami305.com www.miami305.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name miami305.com www.miami305.com;

    ssl_certificate     /etc/letsencrypt/live/miami305.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/miami305.com/privkey.pem;

    client_max_body_size 25M;   # fotos de entregas y facturas

    # ---- Frontend (SPA) ----
    root /srv/miami305/frontend/dist;
    index index.html;

    location / {
        try_files $uri /index.html;            # fallback SPA: rutas de React sin archivo
        add_header Cache-Control "no-cache";   # index.html siempre fresco
    }

    # Assets con hash de Vite: cache agresivo
    location /assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
    }

    # ---- Static de Django ----
    location /static/ {
        alias /srv/miami305/backend/staticfiles/;
        expires 30d;
        add_header Cache-Control "public";
    }

    # ---- Media (fotos/facturas) ----
    location /media/ {
        alias /srv/miami305/backend/media/;
        expires 7d;
    }

    # ---- API y admin → gunicorn ----
    location ~ ^/(api|admin)/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;   # crítico para SECURE_PROXY_SSL_HEADER
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 120s;
    }
}
```

> `X-Forwarded-Proto: $scheme` es **obligatorio**: `production.py` usa `SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')` para saber que la conexión es HTTPS; sin él, Django redirige en bucle o rechaza con CSRF.

Habilitar el sitio:

```bash
sudo ln -s /etc/nginx/sites-available/miami305 /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

Emitir el certificado TLS (certbot modifica el server block y configura la renovación automática):

```bash
sudo certbot --nginx -d miami305.com -d www.miami305.com
```

> Si `DJANGO_SECURE_SSL_REDIRECT=True` provoca un bucle de redirección, revisa que nginx pase `X-Forwarded-Proto` (no desactives la setting salvo para diagnosticar).

---

## 9. Celery con Redis

`apps/core/tasks.py` define las tareas (facturas PDF asíncronas, emails de notificación, sincronización de la tasa elToque). La app vive en `config/celery.py` (arranca con settings de producción por defecto, igual que `wsgi.py`) y la configuración está en `base.py` con prefijo `CELERY_`, leyendo el broker de `REDIS_URL`.

1. Instala Redis y ponle contraseña:

```bash
sudo apt install -y redis-server
# en /etc/redis/redis.conf: requirepass <clave-fuerte>
sudo systemctl enable --now redis-server
redis-cli ping    # espera PONG
```

2. Añade al `.env` del backend:

```env
REDIS_URL=redis://:<clave-fuerte>@localhost:6379/0
```

3. Unit `/etc/systemd/system/miami305-celery.service` (análogo al de gunicorn):

```ini
[Unit]
Description=Miami305 Celery worker
After=network.target redis-server.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/srv/miami305/backend
Environment="DJANGO_SETTINGS_MODULE=config.settings.production"
ExecStart=/srv/miami305/backend/venv/bin/celery -A config worker -l info --concurrency 2
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

4. Tareas periódicas (Celery Beat). `CELERY_BEAT_SCHEDULE` en `base.py` programa `sincronizar_tasa_toque_task` a las 08:00, 12:00, 16:00 y 20:00 (hora local `TIME_ZONE`): actualiza la tasa informal USD→MN de elToque que se usa para calcular los montos en MN de las remesas. Si elToque está caído o cambió su HTML, la tasa vigente queda como está y el fallo queda en el log del worker. Unit `/etc/systemd/system/miami305-beat.service`:

```ini
[Unit]
Description=Miami305 Celery beat (tareas periódicas)
After=network.target redis-server.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/srv/miami305/backend
Environment="DJANGO_SETTINGS_MODULE=config.settings.production"
ExecStart=/srv/miami305/backend/venv/bin/celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

> El scheduler por defecto (`celery.beat.PersistentScheduler`) no necesita nada extra; el de base de datos (`django_celery_beat`) solo si añades ese paquete a `requirements.txt` y quieres gestionar el horario desde el admin. Con el scheduler por defecto deja la línea tal cual sin `--scheduler ...`.

```bash
sudo systemctl enable --now miami305-beat.service
sudo journalctl -u miami305-beat -f   # debe registrar el envío de la tarea en cada franja horaria
```

5. Habilita y verifica el worker:

```bash
sudo systemctl enable --now miami305-celery.service
sudo journalctl -u miami305-celery -f   # debe listar las colas y quedar "ready"
```

Notas:
- En desarrollo (Windows): `venv\Scripts\celery -A config worker -l info --pool=solo` y, en otra consola, `venv\Scripts\celery -A config beat -l info`.
- Para lanzar la sincronización a mano en cualquier momento: `venv/bin/python manage.py sincronizar_tasa` (imprime "Tasa elToque sincronizada: 1 USD = X MN", "La tasa de elToque sigue igual: X MN/USD." o termina en error si elToque no está accesible).
- Tras cada despliegue, reinicia también `miami305-celery.service` (el worker mantiene el código en memoria).
- El archivo `config/settings.py` (junto a `config/urls.py`) es código legado sombreado por el paquete `config/settings/`: no lo uses como referencia.

---

## 10. Actualización de la aplicación

```bash
cd /srv/miami305/backend
sudo -u www-data git pull
sudo -u www-data venv/bin/pip install -r requirements.txt   # solo si cambió
sudo -u www-data venv/bin/pip install gunicorn              # recordatorio: sigue sin estar en requirements.txt
sudo -u www-data venv/bin/python manage.py migrate
sudo -u www-data venv/bin/python manage.py collectstatic --noinput
cd /srv/miami305/frontend && sudo -u www-data npm ci && sudo -u www-data npm run build
sudo systemctl restart miami305.service
sudo systemctl restart miami305-celery.service   # el worker mantiene el código en memoria
```

> **Recomendación:** añade `gunicorn==23.0.0` (o la última estable) a `requirements.txt` para eliminar este paso manual.

---

## 11. Advertencias conocidas antes de salir a producción

1. ~~**`MEDIA_BASE` hardcodeado en el frontend.**~~ **Resuelto**: ahora se configura con `VITE_MEDIA_BASE` en `frontend/.env` (mira [frontend/.env.example](frontend/.env.example) y la sección 6); el código usa el helper de [frontend/src/config/media.js](frontend/src/config/media.js) con default de desarrollo `http://127.0.0.1:8000`.
2. **`.env` de desarrollo ≠ producción.** No copies el `.env` local al servidor: contiene `DEBUG` y credenciales de desarrollo.
3. **Zona horaria.** El proyecto usa `TIME_ZONE = 'America/New_York'` con `USE_TZ = True`; los reportes diarios usan `timezone.localdate()`. No cambies la zona sin revisar los reportes.
4. **Backups.** Programa `pg_dump envios_cuba` diario y copia del directorio `media/`.
5. **Historial de Git.** El `.env` estuvo en el historial y fue purgado con `git filter-repo` (30/09/2026). Si despliegas desde un clon nuevo, clona **después** del force-push; la rotación de credenciales está documentada en [docs/ROTACION_CREDENCIALES.md](docs/ROTACION_CREDENCIALES.md).

---

## 12. Verificación final

```bash
# 1. Servicio arriba
systemctl status miami305.service

# 2. HTTPS funciona y redirige
curl -I http://miami305.com          # espera 301 → https
curl -I https://miami305.com         # espera 200

# 3. API responde
curl https://miami305.com/api/ -o /dev/null -w "%{http_code}\n"

# 4. Cabeceras de seguridad
curl -sI https://miami305.com | grep -i -E "strict-transport|x-frame|x-content"

# 5. Revisión de seguridad de Django
venv/bin/python manage.py check --deploy
```

Si los 5 pasos pasan, el despliegue está completo.
