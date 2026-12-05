/**
 * desktop/src/lib/db.js
 *
 * Base local del renderer: sql.js (WASM, sin dependencias nativas) y
 * persistencia en disco a través del proceso principal de Electron.
 */
import initSqlJs from 'sql.js';
import wasmUrl from 'sql.js/dist/sql-wasm.wasm?url';
import { abrirBase } from './db-core.js';

let SQL = null;
let base = null;
let guardadoPendiente = null;

async function cargarSql() {
  if (!SQL) SQL = await initSqlJs({ locateFile: () => wasmUrl });
  return SQL;
}

/** Abre (o crea) la base local y la deja lista para usar. */
export async function abrirDbLocal() {
  if (base) return base;
  const motor = await cargarSql();
  const bytes = await window.miami.cargarDb();
  base = abrirBase(motor, bytes ? new Uint8Array(bytes) : null);
  return base;
}

/** Persiste la base en userData (debounced: las consultas son frecuentes). */
export function guardarDb(diferir = true) {
  if (!base) return Promise.resolve();
  const escribir = async () => {
    try {
      await window.miami.guardarDb(Array.from(base.exportar()));
    } catch (error) {
      console.error('No se pudo guardar la base local', error);
    }
  };
  if (!diferir) return escribir();
  clearTimeout(guardadoPendiente);
  guardadoPendiente = setTimeout(escribir, 400);
  return Promise.resolve();
}

export function db() {
  if (!base) throw new Error('La base local no está abierta');
  return base;
}
