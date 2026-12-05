/**
 * desktop/src/lib/snapshot-core.js
 *
 * Aplica la instantánea de Django a la base local. Es idempotente: cada
 * sincronización reemplaza las colecciones dentro de una transacción, así que
 * repetirla no duplica filas y una respuesta a medias nunca deja la base
 * inconsistente.
 */
import { insertarFilas } from './db-core.js';

const COLUMNAS = {
  clientes: ['id', 'nombre', 'domicilio', 'telefono', 'email', 'activo', 'fecha_registro'],
  destinatarios: [
    'id', 'cliente_id', 'cliente', 'nombre', 'telefono', 'domicilio',
    'provincia', 'municipio', 'reparto', 'lat', 'lng',
  ],
  paquetes: [
    'id', 'codigo', 'cliente_id', 'cliente', 'cliente_telefono',
    'destinatario_id', 'destinatario', 'destinatario_telefono', 'municipio',
    'reparto', 'estado', 'estado_display', 'peso', 'tarifa', 'descripcion',
    'fecha_recepcion', 'fecha_entrega_real', 'bulto_id', 'bulto_codigo',
  ],
  bultos: [
    'id', 'codigo', 'estado', 'estado_display', 'cantidad_paquetes', 'peso_total',
    'aerolinea', 'numero_vuelo', 'fecha_creacion', 'fecha_salida', 'fecha_llegada',
  ],
  remesas: [
    'id', 'codigo', 'cliente', 'destinatario', 'monto_usd', 'total_cobrado_usd',
    'monto_entregado_mn', 'moneda_entrega', 'estado', 'estado_display', 'fecha_creacion',
  ],
  combos: [
    'id', 'codigo', 'combo', 'cliente', 'precio_usd', 'estado', 'estado_display',
    'productos_pendientes', 'fecha_creacion',
  ],
  categorias: ['id', 'nombre', 'precio_por_kg'],
};

export const COLECCIONES = Object.keys(COLUMNAS);

export function aplicarSnapshot(db, snapshot) {
  if (!snapshot || typeof snapshot !== 'object') {
    throw new Error('Instantánea inválida');
  }

  return db.transaccion(() => {
    for (const tabla of COLECCIONES) {
      const filas = Array.isArray(snapshot[tabla]) ? snapshot[tabla] : [];
      db.raw.run(`DELETE FROM ${tabla}`);
      insertarFilas(db, tabla, COLUMNAS[tabla], filas);
    }

    if (snapshot.stats) {
      db.raw.run(
        `INSERT INTO stats (id, payload, generado_en) VALUES (1, ?, ?)
         ON CONFLICT(id) DO UPDATE SET payload = excluded.payload,
                                       generado_en = excluded.generado_en`,
        [JSON.stringify(snapshot.stats), snapshot.generado_en ?? new Date().toISOString()]
      );
    }

    if (snapshot.usuario) db.setValor('usuario', JSON.stringify(snapshot.usuario));
    if (snapshot.notificaciones_no_leidas !== undefined) {
      db.setValor('notificaciones', String(snapshot.notificaciones_no_leidas));
    }
    if (snapshot.generado_en) db.setValor('generado_en', snapshot.generado_en);
    db.setValor('ultima_sincronizacion', new Date().toISOString());

    return { colecciones: COLECCIONES.length };
  });
}

/** Lee la instantánea como objeto (para depuración y pruebas). */
export function leerSnapshot(db) {
  const resultado = {};
  for (const tabla of COLECCIONES) resultado[tabla] = db.all(`SELECT * FROM ${tabla}`);
  const stats = db.one('SELECT payload FROM stats WHERE id = 1');
  resultado.stats = stats?.payload ? JSON.parse(stats.payload) : {};
  return resultado;
}
