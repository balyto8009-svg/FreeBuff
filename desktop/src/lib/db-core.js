/**
 * desktop/src/lib/db-core.js
 *
 * Envoltorio de sql.js independiente del entorno (sirve en Electron y en las
 * pruebas de Node). No toca disco ni IPC: recibe la factoría SQL y los bytes
 * de una base existente, y expone una API pequeña y síncrona.
 */
import { ESQUEMA, VERSION_ESQUEMA } from './schema.js';

export function abrirBase(SQL, bytes) {
  const db = bytes && bytes.length ? new SQL.Database(bytes) : new SQL.Database();
  db.run('PRAGMA foreign_keys = ON');
  for (const sentencia of ESQUEMA) db.run(sentencia);
  db.run(
    `INSERT INTO meta (clave, valor) VALUES ('version_esquema', '${VERSION_ESQUEMA}')
     ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor`
  );
  return envolver(db);
}

function envolver(db) {
  const all = (sql, params = []) => {
    const stmt = db.prepare(sql);
    try {
      stmt.bind(params);
      const filas = [];
      while (stmt.step()) filas.push(stmt.getAsObject());
      return filas;
    } finally {
      stmt.free();
    }
  };

  const one = (sql, params = []) => all(sql, params)[0] ?? null;

  const run = (sql, params = []) => {
    db.run(sql, params);
    return cambios();
  };

  const cambios = () => db.getRowsModified();

  const transaccion = (fn) => {
    db.run('BEGIN');
    try {
      const resultado = fn();
      db.run('COMMIT');
      return resultado;
    } catch (error) {
      db.run('ROLLBACK');
      throw error;
    }
  };

  const setValor = (clave, valor) => {
    db.run(
      `INSERT INTO meta (clave, valor) VALUES (?, ?)
       ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor`,
      [clave, valor === null || valor === undefined ? '' : String(valor)]
    );
  };

  const getValor = (clave) => one('SELECT valor FROM meta WHERE clave = ?', [clave])?.valor ?? null;

  return {
    raw: db,
    all,
    one,
    run,
    transaccion,
    setValor,
    getValor,
    exportar: () => db.export(),
    cerrar: () => db.close(),
  };
}

/** Inserta filas en una tabla dentro de la transacción en curso. */
export function insertarFilas(db, tabla, columnas, filas) {
  if (!filas?.length) return 0;
  const sql = `INSERT INTO ${tabla} (${columnas.join(', ')}) VALUES (${columnas
    .map(() => '?')
    .join(', ')})`;
  for (const fila of filas) {
    db.raw.run(
      sql,
      columnas.map((c) => {
        const valor = fila[c];
        if (valor === undefined || valor === null) return null;
        if (typeof valor === 'boolean') return valor ? 1 : 0;
        if (typeof valor === 'object') return JSON.stringify(valor);
        return valor;
      })
    );
  }
  return filas.length;
}
