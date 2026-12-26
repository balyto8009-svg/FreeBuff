# Miami305 · Consola de operaciones (escritorio)

Aplicación de escritorio para la operación diaria (Miami → Holguín). Funciona
**sin internet**: guarda una copia local de paquetes, clientes, destinatarios,
bultos, remesas y combos, y encola las escrituras hasta que vuelve la conexión.

- [Arranque rápido](#arranque-rápido)
- [Arquitectura](#arquitectura)
- [Qué hace cada pantalla](#qué-hace-cada-pantalla)
- [Trabajo sin conexión](#trabajo-sin-conexión)
- [Límites y cuándo revisar el motor](#límites-y-cuándo-revisar-el-motor)
- [Pruebas y verificación](#pruebas-y-verificación)
- [Empaquetado](#empaquetado)

## Arranque rápido

Requisitos: Node 20+ y el backend Django corriendo.

```bash
# 1) backend (desde la raíz del proyecto)
venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000

# 2) consola
cd desktop
npm install
npm start          # compila y abre la app
```

Modo demo (datos de ejemplo, sin servidor):

```bash
npm start -- --demo
```

Otras variables: `MIAMI_API_URL` (servidor) y `MIAMI_DEV_URL` (Vite en
caliente). Ver `.env.example`.

## Arquitectura

```
Electron (main)                     Renderer (React + Vite)
├─ sesión y cookies de Django  ◄──►  IPC  ──►  UI (9 pantallas)
├─ cliente HTTP + CSRF               │
└─ archivo SQLite en userData        └─ motor de sincronización (cada 60 s)
                                        ├─ envía la cola `outbox` a Django
                                        └─ pide /api/desktop/snapshot/
```

- **Django es la única fuente de verdad.** La instantánea es de solo lectura;
  ninguna escritura va directa a Postgres. Así se conservan validaciones,
  tarifas, numeración de facturas, roles y las pruebas del backend.
- **sql.js (WASM)** evita dependencias nativas: la base local vive en
  `%APPDATA%/Miami305/datos/miami305.sqlite`.
- **El renderer no tiene Node ni red**: todo pasa por `preload.cjs`
  (`contextIsolation`, `nodeIntegration: false`).
- Las cookies de sesión y el token CSRF los maneja el proceso principal, que
  además envía `Origin`/`Referer` del backend para pasar el control CSRF de
  Django (añade la URL de la API a `DJANGO_CSRF_TRUSTED_ORIGINS`).

### Estructura

```
desktop/
├── electron/        main.cjs (HTTP, IPC, ventana), preload.cjs
├── src/
│   ├── lib/         schema, db-core, snapshot-core, outbox-core, sync, repo
│   ├── components/  ui.jsx, icons.jsx
│   ├── pages/       Dashboard, Paquetes, Clientes, Destinatarios, Holguin,
│   │                Remesas, Combos, Reportes, Configuracion, Login
│   └── state/       store.jsx (sesión, sincronización, cola, avisos)
└── tests/           pruebas del núcleo de datos (vitest)
```

## Qué hace cada pantalla

| Pantalla | Contenido |
| --- | --- |
| Panel | KPIs de carga, volumen por estado, ingresos por mes, últimos paquetes, estado de sincronización |
| Paquetes | Búsqueda y filtro por estado, detalle, cambio de estado y alta de paquete (en cola) |
| Clientes | Agenda de remitentes y alta offline |
| Destinatarios | Direcciones, repartos, GPS y carga por municipio |
| Operaciones Holguín | Bultos y vuelos, pendientes de reparto, marcar entregado, pasar a reparto |
| Remesas | Cobros, por entregar, confirmar pago |
| Combos | Por comprar / por entregar, productos pendientes, confirmar pago |
| Reportes | Ingresos, ticket medio, kg, top clientes, volumen por municipio y estado |
| Configuración | API, modo, cola de escrituras, reintentos, tasa elToque, sesión y datos locales |

## Trabajo sin conexión

1. La app arranca y lee **siempre** del SQLite local.
2. Las acciones (crear cliente/destinatario/paquete, cambiar estado, confirmar
   pago) se guardan en la tabla `outbox` con su estado y se reflejan al
   instante en la interfaz.
3. Cada 60 segundos (y al recuperar `online`), el motor:
   - envía la cola en orden a los endpoints de Django;
   - pide la instantánea y reemplaza el espejo local.
4. Errores 4xx quedan como `error` visibles en Configuración (con botón para
   descartar); los fallos de red se reintentan sin perder nada.

## Límites y cuándo revisar el motor

Hay un solo motor de sincronización: espejo local + cola. Se descartó añadir
PowerSync porque tampoco resuelve las escrituras (las reglas viven en Django),
obligaría a mantener la cola igual y sumaría un servicio más que configurar.

Límite conocido: la instantánea es completa, no incremental. Con decenas o
cientos de filas sobra. Si algún día hay miles de filas, varios equipos
sincronizando a la vez o se necesita tiempo real entre Miami y Holguín, toca
revisarlo: primero un cursor de cambios (`fecha_actualizacion`) y, solo si no
basta, un servicio de replicación como PowerSync.

## Pruebas y verificación

```bash
cd desktop
npm test        # 11 pruebas del esquema, la instantánea y la cola
npm run build   # compila el renderer
npm start       # app real contra el backend
npm run screenshot   # captura la UI en modo demo
```

Backend:

```bash
venv/Scripts/python.exe manage.py test tests.test_desktop_snapshot
```

## Empaquetado (instalador de Windows)

Requisitos: Windows x64, Node 20+ y `npm install` hecho en `desktop/`.

```bash
cd desktop
npm run pack    # carpeta ejecutable, sin instalador → release/win-unpacked/
npm run dist    # instalador NSIS → release/Miami305-Consola-1.0.0-setup.exe
```

- `npm run pack` sirve para probar rápido y no descarga las herramientas de
  NSIS. La app queda en `release/win-unpacked/Miami305 Consola.exe`.
- `npm run dist` genera el instalador: permite elegir carpeta, crea accesos
  directos en escritorio e inicio, y no borra los datos locales al desinstalar.
- La configuración vive en `desktop/electron-builder.yml`. El icono se genera
  con `venv/Scripts/python.exe desktop/scripts/make_icon.py` (Pillow).
- `release/` no se sube a git.

### Probar el paquete

```bash
"release/win-unpacked/Miami305 Consola.exe" --demo        # datos de ejemplo, sin servidor
"release/win-unpacked/Miami305 Consola.exe" --screenshot  # captura en %TEMP%/miami305-screenshot.png y cierra
```

La primera vez que se empaqueta, electron-builder descarga NSIS y las
herramientas de firma a su caché: necesita internet.

### Apuntar la app instalada a tu servidor

El ejecutable usa `http://127.0.0.1:8000` por defecto. Para cambiarlo sin
recompilar, crea `%APPDATA%/Miami305/config.json`:

```json
{ "apiUrl": "https://tu-backend-en-render.onrender.com" }
```

También vale la variable de entorno `MIAMI_API_URL` (tiene prioridad).

### Firma de código

El binario no va firmado. Windows mostrará el aviso de SmartScreen
("Windows protegió tu PC") hasta que se firme con un certificado de código.
Es opcional para uso interno; si se compra el certificado, se añade en
`electron-builder.yml` con las variables `CSC_LINK` y `CSC_KEY_PASSWORD`.
