/**
 * desktop/src/lib/schema.js
 *
 * Esquema de la base local (SQLite vía sql.js). Es un ESPEJO de solo lectura
 * de lo que manda Django en /api/desktop/snapshot/, más la cola de escrituras
 * (`outbox`) y la tabla de metadatos de sincronización.
 */

export const VERSION_ESQUEMA = 1;

export const ESQUEMA = [
  `CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL DEFAULT '',
    domicilio TEXT DEFAULT '',
    telefono TEXT DEFAULT '',
    email TEXT DEFAULT '',
    activo INTEGER DEFAULT 1,
    fecha_registro TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS destinatarios (
    id INTEGER PRIMARY KEY,
    cliente_id INTEGER,
    cliente TEXT DEFAULT '',
    nombre TEXT NOT NULL DEFAULT '',
    telefono TEXT DEFAULT '',
    domicilio TEXT DEFAULT '',
    provincia TEXT DEFAULT '',
    municipio TEXT DEFAULT '',
    reparto TEXT DEFAULT '',
    lat REAL,
    lng REAL
  )`,
  `CREATE TABLE IF NOT EXISTS paquetes (
    id INTEGER PRIMARY KEY,
    codigo TEXT,
    cliente_id INTEGER,
    cliente TEXT DEFAULT '',
    cliente_telefono TEXT DEFAULT '',
    destinatario_id INTEGER,
    destinatario TEXT DEFAULT '',
    destinatario_telefono TEXT DEFAULT '',
    municipio TEXT DEFAULT '',
    reparto TEXT DEFAULT '',
    estado TEXT DEFAULT '',
    estado_display TEXT DEFAULT '',
    peso REAL DEFAULT 0,
    tarifa REAL DEFAULT 0,
    descripcion TEXT DEFAULT '',
    fecha_recepcion TEXT,
    fecha_entrega_real TEXT,
    bulto_id INTEGER,
    bulto_codigo TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS bultos (
    id INTEGER PRIMARY KEY,
    codigo TEXT,
    estado TEXT DEFAULT '',
    estado_display TEXT DEFAULT '',
    cantidad_paquetes INTEGER DEFAULT 0,
    peso_total REAL DEFAULT 0,
    aerolinea TEXT DEFAULT '',
    numero_vuelo TEXT DEFAULT '',
    fecha_creacion TEXT,
    fecha_salida TEXT,
    fecha_llegada TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS remesas (
    id INTEGER PRIMARY KEY,
    codigo TEXT,
    cliente TEXT DEFAULT '',
    destinatario TEXT DEFAULT '',
    monto_usd REAL DEFAULT 0,
    total_cobrado_usd REAL DEFAULT 0,
    monto_entregado_mn REAL DEFAULT 0,
    moneda_entrega TEXT DEFAULT '',
    estado TEXT DEFAULT '',
    estado_display TEXT DEFAULT '',
    fecha_creacion TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS combos (
    id INTEGER PRIMARY KEY,
    codigo TEXT,
    combo TEXT DEFAULT '',
    cliente TEXT DEFAULT '',
    precio_usd REAL DEFAULT 0,
    estado TEXT DEFAULT '',
    estado_display TEXT DEFAULT '',
    productos_pendientes INTEGER,
    fecha_creacion TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS categorias (
    id INTEGER PRIMARY KEY,
    nombre TEXT DEFAULT '',
    precio_por_kg REAL DEFAULT 0
  )`,
  `CREATE TABLE IF NOT EXISTS stats (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    payload TEXT,
    generado_en TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS meta (
    clave TEXT PRIMARY KEY,
    valor TEXT
  )`,
  `CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    creado_en TEXT NOT NULL,
    intentos INTEGER NOT NULL DEFAULT 0,
    ultimo_error TEXT,
    estado TEXT NOT NULL DEFAULT 'pendiente'
  )`,
  'CREATE INDEX IF NOT EXISTS idx_paquetes_estado ON paquetes(estado)',
  'CREATE INDEX IF NOT EXISTS idx_paquetes_codigo ON paquetes(codigo)',
  'CREATE INDEX IF NOT EXISTS idx_paquetes_recepcion ON paquetes(fecha_recepcion)',
  'CREATE INDEX IF NOT EXISTS idx_destinatarios_municipio ON destinatarios(municipio)',
  'CREATE INDEX IF NOT EXISTS idx_clientes_nombre ON clientes(nombre)',
  'CREATE INDEX IF NOT EXISTS idx_outbox_estado ON outbox(estado)',
];
