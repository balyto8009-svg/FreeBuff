# Rotación de credenciales expuestas — Miami305

> **Contexto:** el `.env` entró al repositorio en el commit inicial (`65a6d67` "Primer commit") y permaneció en el historial de los 4 commits originales publicados en GitHub (`balyto8009-svg/Miami305`, rama `main`). El 30/09/2026 se **purgó del historial con `git filter-repo`** (guía de despliegue y configuración relacionada en [DESPLEGUE.md](DESPLEGUE.md)). Purgar evita exposiciones futuras, pero **no des-expone**: cualquier clon, fork o caché previo a la purga conserva los valores. **Todas las credenciales del `.env` deben considerarse comprometidas y rotarse.**

## Qué claves había y qué rotar

| Clave | ¿Rotar? | Acción |
|---|---|---|
| `DJANGO_SECRET_KEY` | **SÍ — crítica** | §1 |
| `DB_PASSWORD` | **SÍ — crítica** | §2 |
| `EMAIL_HOST_PASSWORD` | **SÍ — crítica** | §3 |
| `REDIS_URL` | Sí, si el Redis no es local | §4 |
| `EMAIL_HOST_USER` | No | Es el remitente; rota su *contraseña* (§3) |
| `DB_NAME`, `DB_USER`, `DB_HOST`, `DB_PORT` | No | Nombres, no secretos |
| Resto (`EMPRESA_*`, `TARIFA_*`, `PESO_BASE`, `SOBRECARGO_*`, `API_*`, `LOG_*`, `MEDIA_*`, `STATIC_*`, `TIME_ZONE`, `LANGUAGE_CODE`, `CORS_ALLOWED_ORIGINS`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`) | No | Configuración, no credenciales |

---

## 0. Antes de rotar: completa la purga en GitHub

La purga local ya está hecha, pero **el historial viejo sigue en GitHub** hasta el force-push (hazlo tú con tus credenciales de GitHub, confirmando antes que nadie más tenga trabajo pendiente en el repo):

```bash
git push --force origin main
```

Tras el push:

1. **Clones existentes:** cualquier clon anterior (otros equipos, CI, portátiles) conserva el historial viejo. En cada clon, guarda primero tus cambios locales (`git stash`) y luego:
   ```bash
   git fetch origin
   git reset --hard origin/main
   ```
2. **GitHub Support** (https://support.github.com/contact): pide que purguen cachés y objetos dangling del repositorio; los commits huérfanos pueden sobrevivir ~2 semanas hasta el `git gc` interno y seguir accesibles por hash.
3. **Forks:** si alguien hizo fork antes de la purga, el historial viejo vive en el fork; solicita su eliminación o inclúyelo en el tiquete a Support.
4. **Escaneo de secretos:** revisa las alertas de GitGuardian/TruffleHog generadas por el leak y ciérralas cuando las credenciales estén rotadas.

### Orden correcto por credencial

1. Genera el valor nuevo.
2. Actualízalo en el `.env` local (y en el del servidor cuando exista).
3. Despliega/reinicia lo que lo usa.
4. **Solo entonces** revoca el anterior — nunca antes de desplegar el nuevo (evitas downtime).
5. Registra fecha y responsable en la tabla final (§6).

## 1. `DJANGO_SECRET_KEY` — crítica

Con la clave vieja se pueden firmar cookies de sesión y CSRF, enlaces de restablecimiento de contraseña y tokens firmados. Al sustituirla, **todas las sesiones activas se invalidan** (los usuarios vuelven a iniciar sesión; efecto aceptado para este sistema interno).

```bash
venv/Scripts/python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
# Alternativa sin Django:
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

1. `.env` local y del servidor: `DJANGO_SECRET_KEY=<nueva>`.
2. En producción: reinicia el servicio systemd `miami305.service` con permisos de administrador (unit descrito en [DESPLEGUE.md](DESPLEGUE.md)).
3. No hay paso de revocación adicional: la clave antigua deja de tener efecto al reiniciar.

## 2. `DB_PASSWORD` — crítica

```bash
# Usuario/BD por defecto del proyecto: envios_user / envios_cuba
psql -U postgres -c "ALTER USER envios_user WITH PASSWORD '<nueva>';"
```

1. Ejecuta el `ALTER USER` en el servidor PostgreSQL.
2. `.env` local y del servidor: `DB_PASSWORD=<nueva>`.
3. Verifica conexión: `venv/Scripts/python.exe manage.py check` y `manage.py migrate --plan` sin errores.
4. Actualiza también `.pgpass`, `PGPASSWORD` en CI/scripts, y conexiones guardadas en pgAdmin/DBeaver.

## 3. `EMAIL_HOST_PASSWORD` — crítica

El proyecto envía por SMTP (Gmail por defecto, `base.py`).

- **Si era una contraseña normal de la cuenta:** cámbiala (ya quedó expuesta) y, en lo posible, migra a un servicio transaccional (SendGrid/Mailgun/SES) para no depender de una cuenta personal.
- **Si era una App Password de Google:** revócala en myaccount.google.com → Seguridad → Contraseñas de aplicación y genera otra (requiere 2FA activo).

1. `.env`: nueva `EMAIL_HOST_PASSWORD` (`EMAIL_HOST_USER` no cambia).
2. Prueba de envío:

```bash
venv/Scripts/python.exe manage.py shell -c "from django.core.mail import send_mail; send_mail('Prueba rotacion', 'OK', None, ['tu-correo@ejemplo.com'], fail_silently=False)"
```

## 4. `REDIS_URL` (si el Redis no es local)

La URL puede incluir contraseña (`redis://:password@host:6379/0`). Celery ya está cableado con Redis (ver [DESPLEGUE.md](DESPLEGUE.md) §9), así que rota esta clave siempre que el Redis de producción no sea local/estrictamente interno. Si apunta a un Redis remoto:

```bash
redis-cli
CONFIG SET requirepass "<nueva>"
# y fíjala en redis.conf para hacerla permanente
```

Actualiza `REDIS_URL=redis://:<nueva>@host:6379/0` en el `.env`.

## 5. Verificación final

```bash
# App arranca con las credenciales nuevas
venv/Scripts/python.exe manage.py check
venv/Scripts/python.exe manage.py test tests          # 102 tests deben pasar

# No queda rastro del .env en el repo local
git log --all --oneline -- .env                       # sin salida
git ls-files | grep -E "^\.env$"                      # sin salida
```

Tras el force-push: la búsqueda de código de GitHub **no** es una verificación concluyente (no indexa todo); usa el tiquete a GitHub Support para confirmar la purga de cachés y dangling objects.

## 6. Registro de rotación

| Credencial | Rotada el | Por | Anterior revocada | Notas |
|---|---|---|---|---|
| DJANGO_SECRET_KEY | ☐ | | ☐ | §1 |
| DB_PASSWORD | ☐ | | ☐ | §2 |
| EMAIL_HOST_PASSWORD | ☐ | | ☐ | §3 |
| REDIS_URL | ☐ | | ☐ | §4, solo si no es local |
