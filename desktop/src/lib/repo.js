/**
 * desktop/src/lib/repo.js
 *
 * Consultas de la consola contra la base local. Todo lo que ve el usuario
 * sale de aquí (SQLite), nunca de la red: por eso la app responde igual con
 * o sin internet.
 */

export const ESTADOS_PAQUETE = [
  { valor: 'recibido', etiqueta: 'Recibido en Miami' },
  { valor: 'en_transito', etiqueta: 'En tránsito' },
  { valor: 'en_cuba', etiqueta: 'En Cuba' },
  { valor: 'en_reparto', etiqueta: 'En reparto' },
  { valor: 'entregado', etiqueta: 'Entregado' },
];

export function stats(db) {
  const fila = db.one('SELECT payload, generado_en FROM stats WHERE id = 1');
  return {
    datos: fila?.payload ? JSON.parse(fila.payload) : {},
    generadoEn: fila?.generado_en ?? null,
  };
}

export function listarPaquetes(db, { busqueda = '', estado = '', limite = 400 } = {}) {
  const condiciones = [];
  const params = [];
  if (busqueda.trim()) {
    condiciones.push(
      '(codigo LIKE ? OR cliente LIKE ? OR destinatario LIKE ? OR descripcion LIKE ?)'
    );
    const patron = `%${busqueda.trim()}%`;
    params.push(patron, patron, patron, patron);
  }
  if (estado) {
    condiciones.push('estado = ?');
    params.push(estado);
  }
  const where = condiciones.length ? `WHERE ${condiciones.join(' AND ')}` : '';
  params.push(limite);
  return db.all(
    `SELECT * FROM paquetes ${where} ORDER BY fecha_recepcion DESC LIMIT ?`,
    params
  );
}

export function paquete(db, id) {
  return db.one('SELECT * FROM paquetes WHERE id = ?', [id]);
}

export function listarClientes(db, { busqueda = '', limite = 400 } = {}) {
  if (!busqueda.trim()) {
    return db.all('SELECT * FROM clientes ORDER BY nombre LIMIT ?', [limite]);
  }
  const patron = `%${busqueda.trim()}%`;
  return db.all(
    `SELECT * FROM clientes
     WHERE nombre LIKE ? OR telefono LIKE ? OR email LIKE ? OR domicilio LIKE ?
     ORDER BY nombre LIMIT ?`,
    [patron, patron, patron, patron, limite]
  );
}

export function listarDestinatarios(db, { busqueda = '', municipio = '', limite = 400 } = {}) {
  const condiciones = [];
  const params = [];
  if (busqueda.trim()) {
    condiciones.push('(nombre LIKE ? OR domicilio LIKE ? OR telefono LIKE ?)');
    const patron = `%${busqueda.trim()}%`;
    params.push(patron, patron, patron);
  }
  if (municipio) {
    condiciones.push('municipio = ?');
    params.push(municipio);
  }
  const where = condiciones.length ? `WHERE ${condiciones.join(' AND ')}` : '';
  params.push(limite);
  return db.all(
    `SELECT * FROM destinatarios ${where} ORDER BY nombre LIMIT ?`,
    params
  );
}

export function municipios(db) {
  return db.all(
    `SELECT municipio, COUNT(*) AS total FROM destinatarios
     WHERE municipio <> '' GROUP BY municipio ORDER BY total DESC`
  );
}

export function listarBultos(db, { estado = '' } = {}) {
  if (!estado) return db.all('SELECT * FROM bultos ORDER BY fecha_creacion DESC');
  return db.all('SELECT * FROM bultos WHERE estado = ? ORDER BY fecha_creacion DESC', [estado]);
}

export function listarRemesas(db, { estado = '' } = {}) {
  if (!estado) return db.all('SELECT * FROM remesas ORDER BY fecha_creacion DESC');
  return db.all('SELECT * FROM remesas WHERE estado = ? ORDER BY fecha_creacion DESC', [estado]);
}

export function listarCombos(db, { estado = '' } = {}) {
  if (!estado) return db.all('SELECT * FROM combos ORDER BY fecha_creacion DESC');
  return db.all('SELECT * FROM combos WHERE estado = ? ORDER BY fecha_creacion DESC', [estado]);
}

export function conteoPorEstado(db, tabla) {
  return db.all(
    `SELECT estado, estado_display, COUNT(*) AS total FROM ${tabla} GROUP BY estado, estado_display`
  );
}

export function entregasPorMes(db, meses = 6) {
  return db.all(
    `SELECT substr(fecha_recepcion, 1, 7) AS mes,
            COUNT(*) AS paquetes,
            ROUND(SUM(tarifa), 2) AS ingresos
     FROM paquetes
     WHERE fecha_recepcion IS NOT NULL AND fecha_recepcion <> ''
     GROUP BY mes ORDER BY mes DESC LIMIT ?`,
    [meses]
  ).reverse();
}

export function topClientes(db, limite = 6) {
  return db.all(
    `SELECT cliente, COUNT(*) AS paquetes, ROUND(SUM(tarifa), 2) AS ingresos
     FROM paquetes WHERE cliente <> '' GROUP BY cliente
     ORDER BY ingresos DESC LIMIT ?`,
    [limite]
  );
}

export function proximasEntregas(db, limite = 6) {
  return db.all(
    `SELECT * FROM paquetes
     WHERE estado <> 'entregado' AND estado <> 'cancelado'
     ORDER BY fecha_recepcion DESC LIMIT ?`,
    [limite]
  );
}

export function notificacionesNoLeidas(db) {
  return Number(db.getValor('notificaciones') ?? 0);
}
