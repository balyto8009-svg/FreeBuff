# Fase 1 — Supabase + Render Free

Guía para mover la base de datos del proyecto a **Supabase** y desplegar el
backend Django en **Render Free**, sin Celery ni Redis.

Para el despliegue en servidor propio (VPS) sigue usando `DESPLEGUE.md`.

- [1. Qué cambia](#1-qué-cambia)
- [2. Requisitos](#2-requisitos)
- [3. Crear el proyecto en Supabase](#3-crear-el-proyecto-en-supabase)
- [4. Migrar esquema y datos](#4-migrar-esquema-y-datos)
- [5. Variables de entorno](#5-variables-de-entorno)
- [6. Desplegar en Render](#6-desplegar-en-render)
- [7. Tareas periódicas](#7-tareas-periódicas)
- [8. Frontend](#8-frontend)
- [9. Limitaciones de Render Free](#9-limitaciones-de-render-free)
- [10. Verificación](#10-verificación)
- [11. Revertir](#11-revertir)

---

## 1. Qué cambia

| Antes | Ahora |
| --- | --- |
| PostgreSQL local / VPS | PostgreSQL de Supabase (pooler IPv4) |
| Celery worker + beat + Redis | Endpoint `POST /api/tareas/ejecutar/` + cron de GitHub Actions |
| Nginx sirviendo `/static/` | WhiteNoise dentro de gunicorn |
| `manage.py runserver` / gunicorn con unit de systemd | Blueprint `render.yaml` (plan Free) |

Ya implementado en el repositorio:

- `config/settings/base.py` — `DB_SSLMODE`, `DB_SSLROOTCERT`, `DB_CONN_MAX_AGE`,
  `TAREAS_API_TOKEN`.
- `config/settings/production.py` — WhiteNoise + `STORAGES` para estáticos.
- `apps/core/views/tareas_views.py` — tareas por HTTP (`apps/core/urls.py`).
- `scripts/migrar_a_supabase.sh` — volcado local y restauración en Supabase.
- `render.yaml` — blueprint del servicio.
- `.github/workflows/keepalive-supabase.yml` y `tareas-periodicas.yml`.
- `tests/test_tareas.py` — pruebas del endpoint.

---

## 2. Requisitos

- Cuenta en [Supabase](https://supabase.com) y en [Render](https://render.com).
- `pg_dump` y `psql` en el PATH (el proyecto se desarrolló con PostgreSQL 18).
- Repositorio en GitHub (Render y los workflows lo leen de ahí).
- Python ≥ 3.12 (Django 6).

## 3. Crear el proyecto en Supabase

1. **New project**. Elige región cercana (p. ej. `us-east-1`) y guarda la
   contraseña de la base de datos en un lugar seguro.
2. Ve a **Project Settings → Database → Connection string → Connection
   pooling**. Este es el dato crítico:

   > La conexión **directa** (`db.<ref>.supabase.co:5432`) es **solo IPv6** y
   > **Render sale a Internet por IPv4**. Hay que usar el **pooler**.

3. Copia estos valores (modo **Session**, puerto **5432**):

   | Variable | Ejemplo |
   | --- | --- |
   | `DB_HOST` | `aws-0-us-east-1.pooler.supabase.com` |
   | `DB_PORT` | `5432` |
   | `DB_NAME` | `postgres` |
   | `DB_USER` | `postgres.<ref-del-proyecto>` |
   | `DB_PASSWORD` | la contraseña del proyecto |
   | `DB_SSLMODE` | `require` |

   El modo **Transaction** (6543) también funciona, pero obliga a desactivar
   cursores de servidor; **usa Session** salvo que necesites más conexiones.

4. La cadena completa del pooler (la usan el script y el workflow de
   keep-alive) es:

   ```
   postgresql://postgres.<ref>:<clave>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```

## 4. Migrar esquema y datos

Los datos actuales son pequeños (≈12 MB: 61 paquetes, 162 clientes, 176
destinatarios, 6 remesas, 25 combos, 12 usuarios), así que caben de sobra en el
plan Free (500 MB).

**1) Volcar la base local** (esquema + datos + secuencias):

```bash
./scripts/migrar_a_supabase.sh dump
# -> backups/local_<fecha>.sql   (respaldo completo; backups/ está en .gitignore)
```

**2) Restaurar el volcado en Supabase** (el esquema `public` del proyecto
recién creado está vacío):

```bash
SUPABASE_DB_URL='postgresql://postgres.<ref>:<clave>@aws-0-us-east-1.pooler.supabase.com:5432/postgres' \
  ./scripts/migrar_a_supabase.sh restore backups/local_<fecha>.sql
```

Se restaura el volcado **completo**, no solo los datos: `combos_combo` y
`combos_ordencombo` tienen claves foráneas circulares, y en un volcado
completo pg_dump crea las restricciones después de los datos (un
`--data-only` fallaría según el orden). El volcado incluye
`django_migrations`, así que Supabase queda con el mismo estado de
migraciones que la base local (sincronizada hasta la última migración).

**3) Comprobar** con las credenciales de Supabase en el entorno:

```bash
# bash (Git Bash en Windows). Datos del pooler del paso 3.
export DB_HOST=aws-0-us-east-1.pooler.supabase.com
export DB_PORT=5432
export DB_NAME=postgres
export DB_USER=postgres.<ref>
export DB_PASSWORD='<clave>'
export DB_SSLMODE=require

venv/Scripts/python.exe manage.py showmigrations --settings=config.settings.production
venv/Scripts/python.exe manage.py migrate --check --settings=config.settings.production
```

> `manage.py` usa `config.settings.development` por defecto; el flag
> `--settings` es obligatorio para que las conexiones salgan con SSL.
>
> Si `migrate --check` dijera que falta la migración inicial (pasa solo si el
> volcado salió de una base con las migraciones ya consolidadas), aplícala
> con `migrate --fake-initial`: detecta que las tablas ya existen y la marca
> como aplicada sin recrearlas.

**4) Arrancar contra Supabase en local** (opcional, para validar antes de
desplegar): con esas `DB_*` en el entorno, `manage.py runserver` ya usa
Supabase.

## 5. Variables de entorno

`.env.example` tiene la plantilla completa. En Render se configuran como
variables del servicio (ver §6). Las nuevas de esta fase:

| Variable | Valor |
| --- | --- |
| `DB_SSLMODE` | `require` |
| `DB_SSLROOTCERT` | vacío (o ruta a `ca.pem` si usas `verify-full`) |
| `DB_CONN_MAX_AGE` | `0` |
| `TAREAS_API_TOKEN` | token aleatorio de 32+ caracteres |

Genera los secretos con:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"   # DJANGO_SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(32))"   # TAREAS_API_TOKEN
```

## 6. Desplegar en Render

1. **New → Blueprint**, elige el repositorio. Render lee `render.yaml` y crea
   el servicio `miami305-backend` (plan Free, región Ohio).
2. Rellena las variables marcadas como `sync: false`:

   ```
   DB_HOST=aws-0-us-east-1.pooler.supabase.com
   DB_PORT=5432
   DB_NAME=postgres
   DB_USER=postgres.<ref>
   DB_PASSWORD=<clave>
   DJANGO_SECRET_KEY=<secreto>
   DJANGO_ALLOWED_HOSTS=miami305-backend.onrender.com
   DJANGO_CSRF_TRUSTED_ORIGINS=https://miami305-backend.onrender.com
   CORS_ALLOWED_ORIGINS=https://<tu-frontend>
   DJANGO_SITE_URL=https://<tu-frontend>
   FRONTEND_URL=https://<tu-frontend>
   TAREAS_API_TOKEN=<secreto>
   ```

   `DJANGO_ALLOWED_HOSTS` **debe** incluir el host `.onrender.com`, o Render
   recibirá `DisallowedHost`.

3. El build ejecuta `pip install -r requirements.txt` + `collectstatic`; el
   arranque es `gunicorn config.wsgi:application` (ya usa
   `config.settings.production`). El health check es `/health/`.
4. Render construye con su versión de Python por defecto (3.13). Si necesitas
   fijarla, añade la variable `PYTHON_VERSION` con una versión que aparezca en
   el panel de Render.
5. Crea el superusuario una sola vez desde la consola del servicio (Shell):

   ```bash
   python manage.py createsuperuser --settings=config.settings.production
   ```

## 7. Tareas periódicas

Render Free no tiene workers ni cron, así que las tareas de
`CELERY_BEAT_SCHEDULE` se ejecutan por HTTP:

```
POST https://<servicio>.onrender.com/api/tareas/ejecutar/
X-Tareas-Token: <TAREAS_API_TOKEN>
{"tarea": "sincronizar_tasa_toque"}      # o "notificar_combos_pendientes"
```

En GitHub → **Settings → Secrets and variables → Actions** crea:

| Secreto | Valor |
| --- | --- |
| `APP_BASE_URL` | `https://<servicio>.onrender.com` (sin `/` final) |
| `TAREAS_API_TOKEN` | el mismo token de Render |
| `SUPABASE_DB_URL` | cadena del pooler (keep-alive) |

Workflows incluidos:

- `tareas-periodicas.yml` — sincroniza la tasa elToque 4 veces al día
  (08:00/12:00/16:00/20:00 hora de Nueva York) y notifica los combos
  pendientes a las 09:00. También se puede lanzar a mano
  (**Run workflow**).
- `keepalive-supabase.yml` — consulta diaria para que Supabase Free no pause
  el proyecto por inactividad (≈7 días).

Si `TAREAS_API_TOKEN` no está configurado, el endpoint responde `503` y no
ejecuta nada.

## 8. Frontend

Apunta el frontend a la URL de Render (`VITE_API_URL` o equivalente en
`frontend/.env`) y añade ese origen a `CORS_ALLOWED_ORIGINS` y
`DJANGO_CSRF_TRUSTED_ORIGINS`. El frontend no necesita cambios de código.

## 9. Limitaciones de Render Free

Estas limitaciones son de la plataforma, no del código:

1. **El disco es efímero.** Todo lo subido a `MEDIA_ROOT` (fotos de entregas,
   bultos, combos, facturas escaneadas — hoy 19 MB en `media/`) **se pierde**
   en cada despliegue, reinicio o suspensión del servicio. Es el pendiente
   más importante de la Fase 2: pasar los medios a **Supabase Storage** con
   `django-storages`. Mientras tanto, los paquetes antiguos mostrarán sus
   fotos solo si se volvieron a subir.
2. **SMTP bloqueado.** Render Free bloquea los puertos 25/465/587, así que
   los correos por Gmail SMTP no salen. Las notificaciones **in-app** (app
   `notificaciones`) sí funcionan. Para correo real hace falta un proveedor
   por HTTPS (Resend, Brevo, SendGrid…) en la Fase 2.
3. **Suspensión por inactividad.** Tras ~15 minutos sin tráfico el servicio
   se duerme y la siguiente petición tarda ~1 minuto en responder.
4. **Sin Celery ni Redis.** Por eso existe el endpoint de tareas; el envío de
   PDFs y correos pesados ocurre dentro de la petición (con
   `--timeout 120` en gunicorn).
5. **Importador de facturas.** `escanear_carpeta` lee una carpeta del equipo
   local; en el servidor no hay carpeta que escanear. La subida de archivos
   (`/api/importador/subir/`) sí funciona, pero sus archivos se pierden igual
   que el resto de medios (punto 1).

## 10. Verificación

Antes de dar por buena la migración:

- `https://<servicio>.onrender.com/health/` responde `{"status": "ok"}`.
- El admin (`/admin/`) se ve **con estilos** (WhiteNoise + `collectstatic`).
- Login con un usuario restaurado y el listado de paquetes devuelve los 61
  paquetes.
- `POST /api/tareas/ejecutar/` con el token devuelve `200` y sin token `403`.
- El workflow `Tareas periódicas` ejecutado a mano termina en verde.
- `python manage.py migrate --check` no detecta migraciones pendientes.

## 11. Revertir

El despliegue no toca los datos locales: el Postgres de desarrollo sigue
intacto. Para volver atrás basta con apuntar `DB_*` otra vez al servidor
anterior y usar el despliegue de `DESPLEGUE.md`. El respaldo completo está en
`backups/local_<fecha>.sql`.
