/**
 * scripts/descargar_teselas.mjs
 * Ubicación: Miami305/scripts/descargar_teselas.mjs
 *
 * DESCRIPCIÓN:
 * Descarga las teselas de OpenStreetMap para que el mapa de la aplicación
 * funcione SIN INTERNET (APK Android / entregas en la calle). Las guarda en
 * frontend/public/tiles/{z}/{x}/{y}.png, por lo que Vite las copia al build
 * y Capacitor las empaqueta dentro de la APK.
 *
 * USO (desde la raíz del proyecto):
 *
 *   # 1) Ciudad de Holguín y alrededores (comportamiento de siempre)
 *   node scripts/descargar_teselas.mjs
 *   node scripts/descargar_teselas.mjs 20.8869 -76.2592 12 18
 *       args: lat centro, lng centro, zoom mínimo, zoom máximo
 *
 *   # 2) PROVINCIA DE HOLGUÍN COMPLETA (caja envolvente del territorio)
 *   node scripts/descargar_teselas.mjs --provincia
 *   node scripts/descargar_teselas.mjs --provincia 8 13
 *       args: zoom mínimo, zoom máximo (8 y 13 por defecto)
 *
 *   # Opciones
 *   --pausa=700   milisegundos entre descargas reales (por defecto 1100)
 *   --forzar      permite zooms > 13 en modo provincia (¡son cientos de
 *                 miles de teselas y horas de descarga!)
 *
 * TAMAÑO Y LÍMITES:
 * La provincia completa ocupa aproximadamente:
 *   z8-z13 ....  2.572 teselas (≈45 min)   <- cobertura provincial
 *   z14 .......  7.316 teselas (≈2,2 h)
 *   z15 ....... 28.899 teselas (≈8,8 h)
 *   z18 .... 1.841.112 teselas (≈560 h)    <- inviable
 * Por eso el modo provincia se limita a z13 salvo que se pase --forzar.
 * Para el detalle a nivel de calle usa el modo ciudad o deja que el backend
 * (/api/tiles/) vaya guardando las teselas que se visitan.
 *
 * NOTAS:
 * - Sin dependencias externas (fetch nativo de Node 18+).
 * - Respeta el ritmo de OSM (1 petición/segundo aproximadamente) y detecta
 *   el aviso de bloqueo del proveedor para abortar.
 * - Reanudable: las teselas ya descargadas se saltan sin pedirlas.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SALIDA = path.join(RAIZ, 'frontend', 'public', 'tiles');

// Caja envolvente de la provincia de Holguín (Cuba), con margen.
// Incluye todos los municipios: Holguín, Banes, Antilla, Báguanos, Banes,
// Cacocum, Calixto García, Cueto, Frank País, Gibara, Mayarí, Moa, Rafael
// Freyre, Sagua de Tánamo y Urbano Noris.
const PROVINCIA = { N: 21.35, S: 20.15, W: -76.70, E: -74.00 };

// Margen en grados por nivel de zoom para el modo ciudad (aprox. área urbana
// + repartos). 17 y 18: solo el casco urbano (cada nivel cuadruplica).
const MARGEN_POR_ZOOM = {
  12: 0.35,
  13: 0.18,
  14: 0.09,
  15: 0.05,
  16: 0.03,
  17: 0.022,
  18: 0.014,
};

// Zooms > 13 en modo provincia: solo con --forzar
const ZOOM_MAX_PROVINCIA = 13;

const args = process.argv.slice(2);
const MODO_PROVINCIA = args.includes('--provincia');
const FORZAR = args.includes('--forzar');
const P = args.find((a) => a.startsWith('--pausa='));
const PAUSA = P ? parseInt(P.split('=')[1], 10) : 1100;
const numeros = args.filter((a) => !a.startsWith('--'));

// Modo ciudad (por defecto)
const LAT = parseFloat(numeros[0] || '20.8869');
const LNG = parseFloat(numeros[1] || '-76.2592');
// Modo provincia: primero y segundo número son zooms
const ZMIN = MODO_PROVINCIA
  ? parseInt(numeros[0] || '8', 10)
  : parseInt(numeros[2] || '12', 10);
const ZMAX = MODO_PROVINCIA
  ? parseInt(numeros[1] || String(ZOOM_MAX_PROVINCIA), 10)
  : parseInt(numeros[3] || '18', 10);

const lng2tile = (lng, z) => Math.floor(((lng + 180) / 360) * 2 ** z);
const lat2tile = (lat, z) => {
  const rad = (lat * Math.PI) / 180;
  return Math.floor(((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * 2 ** z);
};

const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

/** Rango de teselas de un zoom según el modo. */
function rango(z) {
  if (MODO_PROVINCIA) {
    return {
      x0: lng2tile(PROVINCIA.W, z),
      x1: lng2tile(PROVINCIA.E, z),
      y0: lat2tile(PROVINCIA.N, z),
      y1: lat2tile(PROVINCIA.S, z),
    };
  }
  const margen = MARGEN_POR_ZOOM[z] ?? 0.1;
  return {
    x0: lng2tile(LNG - margen, z),
    x1: lng2tile(LNG + margen, z),
    y0: lat2tile(LAT + margen, z),
    y1: lat2tile(LAT - margen, z),
  };
}

// Detección de bloqueo: si N respuestas consecutivas miden exactamente lo
// mismo, el proveedor está devolviendo su imagen de "Access blocked".
let ULTIMO_TAMANO = -1;
let repetidos = 0;

async function descargar(x, y, z) {
  const dir = path.join(SALIDA, String(z), String(x));
  const archivo = path.join(dir, `${y}.png`);
  if (fs.existsSync(archivo) && fs.statSync(archivo).size > 0) {
    return 'cache';
  }
  const url = `https://tile.openstreetmap.de/${z}/${x}/${y}.png`;
  const res = await fetch(url, {
    headers: { 'User-Agent': 'Miami305-OfflineTiles/1.0 (agencia de envios; uso puntual)' },
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const buf = Buffer.from(await res.arrayBuffer());
  // OSM/CARTO devuelven el aviso de bloqueo con HTTP 200: detectar réplicas
  // idénticas consecutivas (el aviso pesa siempre lo mismo) y abortar.
  if (buf.length === ULTIMO_TAMANO) {
    repetidos += 1;
    if (repetidos >= 5) {
      throw new Error(
        'BLOQUEO: el proveedor está devolviendo la misma imagen repetida (aviso de uso). Aborta, espera unas horas y re-intenta.'
      );
    }
  } else {
    repetidos = 0;
    ULTIMO_TAMANO = buf.length;
  }
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(archivo, buf);
  return 'ok';
}

let total = 0;
let descargadas = 0;
let enCache = 0;
let errores = 0;
const fallidas = [];
const inicio = Date.now();

if (MODO_PROVINCIA) {
  console.log('Modo: PROVINCIA DE HOLGUÍN completa');
  console.log(
    `Caja: lat ${PROVINCIA.S}-${PROVINCIA.N}, lng ${PROVINCIA.W} a ${PROVINCIA.E}`
  );
} else {
  console.log(`Modo: ciudad (${LAT}, ${LNG})`);
}
console.log(`Zooms ${ZMIN}-${ZMAX}   pausa ${PAUSA} ms   salida: ${SALIDA}\n`);

for (let z = ZMIN; z <= ZMAX; z++) {
  if (MODO_PROVINCIA && z > ZOOM_MAX_PROVINCIA && !FORZAR) {
    console.log(
      `Zoom ${z}: OMITIDO (más de ${ZOOM_MAX_PROVINCIA} en provincia requiere --forzar; son cientos de miles de teselas)`
    );
    continue;
  }

  const { x0, x1, y0, y1 } = rango(z);
  const filas = y1 - y0 + 1;
  const cols = x1 - x0 + 1;
  const delZoom = cols * filas;
  console.log(
    `Zoom ${z}: ${cols}x${filas} = ${delZoom} teselas (~${((delZoom * PAUSA) / 60000).toFixed(0)} min si hay que bajarlas todas)`
  );

  let desde = Date.now();
  let hechas = 0;
  for (let x = x0; x <= x1; x++) {
    for (let y = y0; y <= y1; y++) {
      total++;
      hechas++;
      try {
        const r = await descargar(x, y, z);
        if (r === 'ok') {
          descargadas++;
          process.stdout.write('.');
          await dormir(PAUSA); // política OSM: solo tras descarga real
        } else {
          enCache++;
          process.stdout.write('c'); // en caché: sin espera
        }
      } catch (e) {
        if (String(e.message).startsWith('BLOQUEO')) {
          console.error(`\n${e.message}`);
          console.log(
            `\nInterrumpido en el zoom ${z}. Vuelve a ejecutar el mismo comando más tarde: las teselas ya bajadas se conservan.`
          );
          process.exit(1);
        }
        errores++;
        fallidas.push(`${z}/${x}/${y}: ${e.message}`);
        process.stdout.write('X');
        await dormir(PAUSA);
      }

      // Progreso cada 50 teselas de este zoom
      if (hechas % 50 === 0) {
        const seg = (Date.now() - desde) / 1000;
        const restantes = delZoom - hechas;
        const eta = hechas > 0 ? (seg / hechas) * restantes : 0;
        process.stdout.write(
          ` [${hechas}/${delZoom} ${((hechas / delZoom) * 100).toFixed(0)}% ETA ${Math.ceil(eta / 60)} min]\n`
        );
      }
    }
  }
  console.log('');
}

const minutos = ((Date.now() - inicio) / 60000).toFixed(1);
console.log(
  `\nListo en ${minutos} min: ${descargadas} descargadas, ${enCache} ya existían, ${errores} errores, ${total} procesadas.`
);
if (errores > 0) {
  console.log('Primeras teselas fallidas:');
  fallidas.slice(0, 20).forEach((f) => console.log('  ' + f));
  console.log('Re-ejecuta el mismo comando para reintentar las teselas fallidas (X).');
}
console.log('Las teselas se empaquetan solas en la APK (frontend/public -> build -> Capacitor).');
