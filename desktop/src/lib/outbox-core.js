/**
 * desktop/src/lib/outbox-core.js
 *
 * Cola de escrituras offline. La consola nunca escribe directo en Postgres:
 * encola la acción y la reintenta contra la API de Django (fuente de verdad)
 * en cuanto hay conexión.
 *
 * Los errores 4xx se consideran definitivos (validación/permisos) y quedan en
 * estado `error` para que el usuario los vea y los descarte. Los fallos de red
 * y los 5xx se reintentan con la siguiente sincronización.
 */
export const ACCIONES = {
  'cliente.crear': (p) => ({
    metodo: 'POST',
    ruta: '/api/clientes/crear/',
    cuerpo: {
      nombre_completo: p.nombre,
      domicilio: p.domicilio ?? '',
      telefono: p.telefono ?? '',
      email: p.email ?? '',
    },
  }),
  'destinatario.crear': (p) => ({
    metodo: 'POST',
    ruta: '/api/destinatarios/',
    cuerpo: {
      cliente_id: p.cliente_id,
      nombre_completo: p.nombre,
      domicilio_exacto: p.domicilio ?? '',
      provincia: p.provincia ?? 'HOL',
      municipio: p.municipio ?? 'HLG',
      reparto: p.reparto ?? '',
      telefono: p.telefono ?? '',
    },
  }),
  'paquete.crear': (p) => ({
    metodo: 'POST',
    ruta: '/api/paquetes/',
    cuerpo: {
      cliente_id: p.cliente_id,
      destinatario_id: p.destinatario_id,
      descripcion: p.descripcion ?? 'Paquete',
      pesos_categoria: p.pesos_categoria ?? {},
      observaciones: p.observaciones ?? '',
    },
  }),
  'paquete.estado': (p) => ({
    metodo: 'PATCH',
    ruta: `/api/paquetes/${p.id}/`,
    cuerpo: { estado: p.estado },
  }),
  'remesa.confirmar_pago': (p) => ({
    metodo: 'POST',
    ruta: `/api/remesas/${p.id}/confirmar-pago/`,
    cuerpo: {},
  }),
  'combo.confirmar_pago': (p) => ({
    metodo: 'POST',
    ruta: `/api/combos/ordenes/${p.id}/confirmar-pago/`,
    cuerpo: {},
  }),
  'remesa.sincronizar_tasa': () => ({
    metodo: 'POST',
    ruta: '/api/remesas/config/tasa-toque/sincronizar/',
    cuerpo: {},
  }),
};

export const ACCIONES_VALIDAS = Object.keys(ACCIONES);

export function encolar(db, tipo, payload) {
  if (!ACCIONES[tipo]) throw new Error(`Acción desconocida: ${tipo}`);
  db.run(
    `INSERT INTO outbox (tipo, payload, creado_en, estado) VALUES (?, ?, ?, 'pendiente')`,
    [tipo, JSON.stringify(payload ?? {}), new Date().toISOString()]
  );
  return db.one('SELECT last_insert_rowid() AS id')?.id ?? null;
}

export function pendientes(db, limite = 100) {
  return db.all(
    `SELECT * FROM outbox WHERE estado = 'pendiente' ORDER BY id LIMIT ?`,
    [limite]
  );
}

export function resumenCola(db) {
  const fila = db.one(
    `SELECT
       SUM(CASE WHEN estado = 'pendiente' THEN 1 ELSE 0 END) AS pendientes,
       SUM(CASE WHEN estado = 'error' THEN 1 ELSE 0 END) AS errores,
       COUNT(*) AS total
     FROM outbox`
  ) ?? { pendientes: 0, errores: 0, total: 0 };
  return {
    pendientes: fila.pendientes || 0,
    errores: fila.errores || 0,
    total: fila.total || 0,
  };
}

export function marcarError(db, id, mensaje) {
  db.run(
    `UPDATE outbox SET estado = 'error', ultimo_error = ?, intentos = intentos + 1
     WHERE id = ?`,
    [String(mensaje ?? 'Error desconocido').slice(0, 500), id]
  );
}

export function marcarReintento(db, id, mensaje) {
  db.run(
    `UPDATE outbox SET ultimo_error = ?, intentos = intentos + 1 WHERE id = ?`,
    [String(mensaje ?? 'Sin conexión').slice(0, 500), id]
  );
}

export function descartar(db, id) {
  db.run('DELETE FROM outbox WHERE id = ?', [id]);
}

/**
 * Envía las acciones pendientes en orden. `enviar` recibe
 * { metodo, ruta, cuerpo } y devuelve { ok, status, datos }.
 */
export async function vaciarCola(db, enviar, { limite = 50 } = {}) {
  const acciones = pendientes(db, limite);
  let enviados = 0;
  let fallidos = 0;

  for (const accion of acciones) {
    const construir = ACCIONES[accion.tipo];
    if (!construir) {
      marcarError(db, accion.id, `Acción desconocida: ${accion.tipo}`);
      fallidos += 1;
      continue;
    }

    const { metodo, ruta, cuerpo } = construir(JSON.parse(accion.payload || '{}'));
    let respuesta;
    try {
      respuesta = await enviar({ metodo, ruta, cuerpo });
    } catch (error) {
      marcarReintento(db, accion.id, error.message);
      fallidos += 1;
      // Sin red: no tiene sentido seguir intentando el resto ahora mismo.
      break;
    }

    if (respuesta.ok) {
      db.run('DELETE FROM outbox WHERE id = ?', [accion.id]);
      enviados += 1;
      continue;
    }

    const detalle = respuesta.datos?.error || respuesta.datos?.detail;
    const sobrante = respuesta.datos && Object.keys(respuesta.datos).length
      ? JSON.stringify(respuesta.datos).slice(0, 300)
      : '';
    const mensaje = detalle ? String(detalle) : (sobrante || `HTTP ${respuesta.status}`);

    if (respuesta.status >= 400 && respuesta.status < 500) {
      marcarError(db, accion.id, mensaje);
    } else {
      marcarReintento(db, accion.id, mensaje);
    }
    fallidos += 1;
  }

  return { enviados, fallidos, total: acciones.length };
}
