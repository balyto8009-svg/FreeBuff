/**
 * Pruebas del núcleo de datos de la consola: esquema, aplicación de la
 * instantánea y cola de escrituras offline. No necesitan Electron ni red.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import initSqlJs from 'sql.js';
import { abrirBase } from '../src/lib/db-core.js';
import { aplicarSnapshot, leerSnapshot } from '../src/lib/snapshot-core.js';
import { encolar, pendientes, resumenCola, vaciarCola } from '../src/lib/outbox-core.js';

const SQL = await initSqlJs();

let db;

function snapshot(extra = {}) {
  return {
    generado_en: '2026-05-01T12:00:00Z',
    usuario: { id: 1, username: 'ops', nombre: 'Operador', roles: ['admin'], is_admin: true },
    notificaciones_no_leidas: 2,
    stats: { paquetes_total: 2, paquetes_por_estado: { recibido: 1, entregado: 1 }, ingresos_mes: 40 },
    categorias: [{ id: 1, nombre: 'Ropa', precio_por_kg: 6 }],
    clientes: [{ id: 10, nombre: 'Ana', domicilio: 'Calle 1', telefono: '305', email: '', activo: true }],
    destinatarios: [
      { id: 20, cliente_id: 10, cliente: 'Ana', nombre: 'Luis', telefono: '535', domicilio: 'Calle 8', provincia: 'Holguín', municipio: 'Holguín', reparto: 'Centro', lat: 20.8, lng: -76.2 },
    ],
    paquetes: [
      { id: 1, codigo: 'PKG-1', cliente_id: 10, cliente: 'Ana', destinatario_id: 20, destinatario: 'Luis', municipio: 'Holguín', estado: 'recibido', estado_display: 'Recibido en Miami', peso: 2, tarifa: 13 },
      { id: 2, codigo: 'PKG-2', cliente_id: 10, cliente: 'Ana', destinatario_id: 20, destinatario: 'Luis', municipio: 'Holguín', estado: 'entregado', estado_display: 'Entregado', peso: 4, tarifa: 27 },
    ],
    bultos: [],
    remesas: [],
    combos: [],
    ...extra,
  };
}

beforeEach(() => {
  db = abrirBase(SQL);
});

describe('base local', () => {
  it('crea las tablas y arranca vacía', () => {
    const tablas = db
      .all("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
      .map((t) => t.name);

    for (const esperada of ['clientes', 'destinatarios', 'paquetes', 'bultos', 'remesas', 'combos', 'outbox', 'meta']) {
      expect(tablas).toContain(esperada);
    }
    expect(db.one('SELECT COUNT(*) AS n FROM paquetes').n).toBe(0);
    expect(db.getValor('version_esquema')).toBe('1');
  });
});

describe('aplicarSnapshot', () => {
  it('carga todas las colecciones y los metadatos', () => {
    aplicarSnapshot(db, snapshot());

    expect(db.one('SELECT COUNT(*) AS n FROM paquetes').n).toBe(2);
    expect(db.one('SELECT COUNT(*) AS n FROM clientes').n).toBe(1);
    expect(db.one('SELECT COUNT(*) AS n FROM destinatarios').n).toBe(1);

    const paquete = db.one('SELECT * FROM paquetes WHERE codigo = ?', ['PKG-2']);
    expect(paquete.estado).toBe('entregado');
    expect(paquete.estado_display).toBe('Entregado');

    const stats = JSON.parse(db.one('SELECT payload FROM stats WHERE id = 1').payload);
    expect(stats.ingresos_mes).toBe(40);
    expect(JSON.parse(db.getValor('usuario')).username).toBe('ops');
    expect(db.getValor('notificaciones')).toBe('2');
    expect(db.getValor('ultima_sincronizacion')).not.toBeNull();
  });

  it('es idempotente y reemplaza lo que ya no existe', () => {
    aplicarSnapshot(db, snapshot());
    aplicarSnapshot(db, snapshot());
    expect(db.one('SELECT COUNT(*) AS n FROM paquetes').n).toBe(2);

    const reducido = snapshot();
    reducido.paquetes = reducido.paquetes.slice(0, 1);
    aplicarSnapshot(db, reducido);
    expect(db.one('SELECT COUNT(*) AS n FROM paquetes').n).toBe(1);
    expect(db.one('SELECT codigo FROM paquetes').codigo).toBe('PKG-1');
  });

  it('una instantánea inválida no rompe la base', () => {
    aplicarSnapshot(db, snapshot());
    expect(() => aplicarSnapshot(db, null)).toThrow();
    expect(db.one('SELECT COUNT(*) AS n FROM paquetes').n).toBe(2);
  });

  it('se puede volver a leer completa', () => {
    aplicarSnapshot(db, snapshot());
    const leido = leerSnapshot(db);
    expect(leido.paquetes).toHaveLength(2);
    expect(leido.stats.paquetes_total).toBe(2);
  });
});

describe('cola de escrituras', () => {
  it('encola y contabiliza las acciones pendientes', () => {
    encolar(db, 'paquete.estado', { id: 2, estado: 'entregado' });
    encolar(db, 'cliente.crear', { nombre: 'Nuevo' });

    expect(resumenCola(db)).toEqual({ pendientes: 2, errores: 0, total: 2 });
    expect(pendientes(db)).toHaveLength(2);
  });

  it('rechaza acciones desconocidas', () => {
    expect(() => encolar(db, 'inventado', {})).toThrow(/Acción desconocida/);
  });

  it('envía y vacía la cola cuando el servidor responde bien', async () => {
    const id = encolar(db, 'paquete.estado', { id: 2, estado: 'entregado' });
    const enviar = vi.fn().mockResolvedValue({ ok: true, status: 200, datos: {} });

    const resultado = await vaciarCola(db, enviar);

    expect(resultado.enviados).toBe(1);
    expect(enviar).toHaveBeenCalledWith({
      metodo: 'PATCH',
      ruta: '/api/paquetes/2/',
      cuerpo: { estado: 'entregado' },
    });
    expect(db.one('SELECT * FROM outbox WHERE id = ?', [id])).toBeNull();
    expect(resumenCola(db).pendientes).toBe(0);
  });

  it('marca error definitivo ante un 4xx y no reintenta', async () => {
    encolar(db, 'cliente.crear', { nombre: 'Sin teléfono' });
    const enviar = vi.fn().mockResolvedValue({
      ok: false, status: 400, datos: { error: 'Datos inválidos' },
    });

    await vaciarCola(db, enviar);

    const fila = db.one('SELECT * FROM outbox');
    expect(fila.estado).toBe('error');
    expect(fila.ultimo_error).toContain('Datos inválidos');
    expect(resumenCola(db)).toMatchObject({ pendientes: 0, errores: 1 });
  });

  it('mantiene pendiente y cuenta el intento cuando no hay red', async () => {
    encolar(db, 'paquete.estado', { id: 5, estado: 'en_cuba' });
    encolar(db, 'paquete.estado', { id: 6, estado: 'en_cuba' });
    const enviar = vi.fn().mockRejectedValue(new Error('ECONNREFUSED'));

    const resultado = await vaciarCola(db, enviar);

    expect(resultado.enviados).toBe(0);
    // Se detiene en el primer fallo de red: no castiga al resto de la cola.
    expect(enviar).toHaveBeenCalledTimes(1);
    const fila = db.one('SELECT * FROM outbox ORDER BY id LIMIT 1');
    expect(fila.estado).toBe('pendiente');
    expect(fila.intentos).toBe(1);
    expect(fila.ultimo_error).toContain('ECONNREFUSED');
    expect(resumenCola(db).pendientes).toBe(2);
  });

  it('un 5xx se reintenta en la siguiente sincronización', async () => {
    encolar(db, 'remesa.confirmar_pago', { id: 3 });
    const enviar = vi.fn().mockResolvedValue({ ok: false, status: 502, datos: {} });

    await vaciarCola(db, enviar);

    const fila = db.one('SELECT * FROM outbox');
    expect(fila.estado).toBe('pendiente');
    expect(fila.intentos).toBe(1);
    expect(fila.ultimo_error).toContain('502');
  });
});
