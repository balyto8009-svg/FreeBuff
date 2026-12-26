/**
 * desktop/electron/main.cjs
 *
 * Proceso principal de Electron. Es el único que habla con Django: así el
 * renderer nunca necesita CORS, y las cookies de sesión y el token CSRF viven
 * en la sesión persistente de Electron (sobreviven al cierre de la app).
 *
 * También persiste la base SQLite local (sql.js) en userData, para que la
 * consola funcione sin internet y conserve la cola de escrituras pendientes.
 */
const { app, BrowserWindow, ipcMain, session, shell } = require('electron');
const path = require('node:path');
const fs = require('node:fs/promises');
const fsSync = require('node:fs');

const ES_PRUEBA = process.argv.includes('--screenshot');
const MODO_DEMO = process.argv.includes('--demo') || process.env.MIAMI_DEMO === '1';
const DEV_URL = process.env.MIAMI_DEV_URL || '';

/**
 * URL del backend. Orden: variable de entorno > config.json en userData >
 * localhost. El config.json permite apuntar la app instalada a otro servidor
 * sin tocar el ejecutable:
 *   %APPDATA%/Miami305/config.json  →  { "apiUrl": "https://mi-servidor" }
 */
let urlApi = null;
function apiUrl() {
  if (urlApi) return urlApi;
  let config = {};
  try {
    config = JSON.parse(
      fsSync.readFileSync(path.join(app.getPath('userData'), 'config.json'), 'utf8')
    );
  } catch {
    /* sin config.json: se usan los valores por defecto */
  }
  urlApi = (process.env.MIAMI_API_URL || config.apiUrl || 'http://127.0.0.1:8000').replace(/\/+$/, '');
  return urlApi;
}

app.setName('Miami305');

function rutaBase() {
  return path.join(app.getPath('userData'), 'datos');
}

async function rutaDb() {
  await fs.mkdir(rutaBase(), { recursive: true });
  return path.join(rutaBase(), 'miami305.sqlite');
}

/** Cabeceras que satisfacen el control CSRF de Django para un cliente nativo. */
async function cabecerasBase() {
  const ses = session.defaultSession;
  const base = apiUrl();
  const cookies = await ses.cookies.get({ url: base });
  const csrf = cookies.find((c) => c.name === 'csrftoken');
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    // Django comprueba Origin/Referer en peticiones no seguras: declaramos el
    // propio backend (debe estar en DJANGO_CSRF_TRUSTED_ORIGINS).
    Origin: base,
    Referer: `${base}/`,
  };
  if (csrf) headers['X-CSRFToken'] = csrf.value;
  return headers;
}

async function pedir(metodo, ruta, cuerpo) {
  const url = `${apiUrl()}${ruta}`;
  const opciones = { method: metodo, headers: await cabecerasBase(), credentials: 'include' };
  if (cuerpo !== undefined && cuerpo !== null) opciones.body = JSON.stringify(cuerpo);

  const respuesta = await session.defaultSession.fetch(url, opciones);
  const texto = await respuesta.text();
  let datos = null;
  try {
    datos = texto ? JSON.parse(texto) : null;
  } catch {
    datos = { error: texto.slice(0, 300) };
  }
  return { ok: respuesta.ok, status: respuesta.status, datos };
}

ipcMain.handle('app:info', () => ({
  version: app.getVersion(),
  electron: process.versions.electron,
  apiUrl: apiUrl(),
  demo: MODO_DEMO,
  empaquetada: app.isPackaged,
  userData: app.getPath('userData'),
  plataforma: process.platform,
}));

ipcMain.handle('api:request', async (_evento, { method = 'GET', path: ruta, body } = {}) => {
  try {
    return await pedir(method, ruta, body);
  } catch (error) {
    return { ok: false, status: 0, datos: { error: `Sin conexión con el servidor: ${error.message}` } };
  }
});

ipcMain.handle('auth:login', async (_evento, { username, password }) => {
  try {
    // 1) Cookie csrftoken
    await pedir('GET', '/api/csrf/');
    // 2) Login con la cookie ya emitida
    const resultado = await pedir('POST', '/api/login/', { username, password });
    if (!resultado.ok) {
      return { ok: false, error: resultado.datos?.error || 'No se pudo iniciar sesión' };
    }
    return { ok: true, user: resultado.datos?.user ?? null };
  } catch (error) {
    return { ok: false, error: `Sin conexión: ${error.message}` };
  }
});

ipcMain.handle('auth:logout', async () => {
  try {
    await pedir('POST', '/api/logout/');
  } catch {
    /* el logout local sigue adelante aunque el servidor no responda */
  }
  return { ok: true };
});

ipcMain.handle('db:load', async () => {
  try {
    return await fs.readFile(await rutaDb());
  } catch {
    return null;
  }
});

ipcMain.handle('db:save', async (_evento, bytes) => {
  const destino = await rutaDb();
  const temporal = `${destino}.tmp`;
  await fs.writeFile(temporal, Buffer.from(bytes));
  await fs.rename(temporal, destino);
  return true;
});

ipcMain.handle('db:reset', async () => {
  try {
    await fs.unlink(await rutaDb());
  } catch {
    /* no existía */
  }
  return true;
});

ipcMain.handle('app:abrirExterno', async (_evento, url) => {
  if (/^https?:\/\//.test(url)) await shell.openExternal(url);
});

function crearVentana() {
  const ventana = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1100,
    minHeight: 680,
    show: false,
    backgroundColor: '#0b1220',
    title: 'Miami305 · Consola de operaciones',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      // La consola sincroniza en segundo plano aunque la ventana esté oculta.
      backgroundThrottling: false,
    },
  });

  if (DEV_URL) ventana.loadURL(DEV_URL);
  else ventana.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));

  ventana.once('ready-to-show', () => ventana.show());

  if (process.env.MIAMI_DEBUG === '1') {
    ventana.webContents.on('console-message', (_e, nivel, mensaje) => {
      console.log(`[renderer:${nivel}] ${mensaje}`);
    });
  }

  if (ES_PRUEBA) {
    ventana.webContents.once('did-finish-load', async () => {
      // Margen para que React monte y el primer render de datos termine.
      await new Promise((r) => setTimeout(r, 3500));
      const imagen = await ventana.webContents.capturePage();
      // Dentro del paquete asar no se puede escribir: la captura va a temp.
      const salida = app.isPackaged
        ? path.join(app.getPath('temp'), 'miami305-screenshot.png')
        : path.join(__dirname, '..', 'screenshot.png');
      await fs.writeFile(salida, imagen.toPNG());
      console.log(`Captura guardada en ${salida}`);
      app.quit();
    });
  }

  return ventana;
}

app.whenReady().then(() => {
  crearVentana();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) crearVentana();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
