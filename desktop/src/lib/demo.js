/**
 * desktop/src/lib/demo.js
 *
 * Instantánea de ejemplo para el MODO DEMO (`electron . --demo`). Solo se usa
 * cuando la base local está vacía y la app arranca con el flag; la interfaz
 * muestra un aviso permanente de que los datos son de demostración.
 */

const CLIENTES = [
  ['Yoel Martínez', '1120 NW 21st St, Miami', '3055550141', 'yoel.m@correo.com'],
  ['Marta Suárez', '845 SW 8th St, Miami', '3055550187', 'marta.s@correo.com'],
  ['Ernesto Valdés', '3120 W Flagler St, Miami', '3055550122', 'ernesto.v@correo.com'],
  ['Lourdes Cabrera', '670 NE 79th St, Miami', '3055550193', 'lourdes.c@correo.com'],
  ['Reinaldo Puig', '1450 NW 7th St, Miami', '3055550164', 'reinaldo.p@correo.com'],
  ['Caridad Núñez', '980 SW 27th Ave, Miami', '3055550175', 'caridad.n@correo.com'],
];

const DESTINOS = [
  ['María García', 'HLG', 'Holguín', 'Valle de Mayabe', 'Calle 14 #23', 20.8869, -76.2592],
  ['Pedro Ramírez', 'HLG', 'Holguín', 'Pedro Díaz Coello', 'Ave. 4 #110', 20.9021, -76.2411],
  ['Ana Torres', 'HLG', 'Banes', 'Centro', 'Calle 2 #45', 20.9626, -75.7186],
  ['Luis Fonseca', 'HLG', 'Mayarí', 'Centro', 'Calle 9 #7', 20.6598, -75.6781],
  ['Sonia Cruz', 'HLG', 'Moa', 'Centro', 'Calle 1 #18', 20.6556, -74.9417],
  ['Ramón Ibarra', 'HLG', 'Gibara', 'Centro', 'Calle 5 #33', 21.1097, -76.1319],
  ['Elisa Mora', 'HLG', 'Holguín', 'Alcides Pino', 'Calle 8 #92', 20.8936, -76.2738],
  ['Jorge Batista', 'HLG', 'Holguín', 'Sanfield', 'Calle 3 #14', 20.8711, -76.2389],
];

const ESTADOS = ['recibido', 'en_transito', 'en_cuba', 'en_reparto', 'entregado'];

export function demoSnapshot() {
  const ahora = Date.now();
  const iso = (dias, horas = 0) =>
    new Date(ahora - dias * 86400000 - horas * 3600000).toISOString();

  const clientes = CLIENTES.map(([nombre, domicilio, telefono, email], i) => ({
    id: i + 1, nombre, domicilio, telefono, email, activo: true, fecha_registro: iso(210 - i * 12),
  }));

  const destinatarios = DESTINOS.map(([nombre, provincia, municipio, reparto, domicilio, lat, lng], i) => ({
    id: i + 1,
    cliente_id: (i % clientes.length) + 1,
    cliente: clientes[i % clientes.length].nombre,
    nombre,
    telefono: `5355${String(1000 + i * 37).slice(0, 4)}`,
    domicilio,
    provincia,
    municipio,
    reparto,
    lat,
    lng,
  }));

  const paquetes = Array.from({ length: 26 }, (_, i) => {
    const dest = destinatarios[i % destinatarios.length];
    const estado = ESTADOS[i % ESTADOS.length];
    const peso = 1.5 + (i % 6) * 1.75;
    const tarifa = Math.round(peso * 6.5 * 100) / 100;
    return {
      id: i + 1,
      codigo: `PKG-2026-${String(4100 + i)}`,
      cliente_id: dest.cliente_id,
      cliente: dest.cliente,
      cliente_telefono: clientes[dest.cliente_id - 1].telefono,
      destinatario_id: dest.id,
      destinatario: dest.nombre,
      destinatario_telefono: dest.telefono,
      municipio: dest.municipio,
      reparto: dest.reparto,
      estado,
      estado_display: {
        recibido: 'Recibido en Miami',
        en_transito: 'En tránsito',
        en_cuba: 'En Cuba',
        en_reparto: 'En reparto',
        entregado: 'Entregado',
      }[estado],
      peso,
      tarifa,
      descripcion: ['Ropa y calzado', 'Medicinas', 'Alimentos secos', 'Electrónica', 'Útiles del hogar'][i % 5],
      fecha_recepcion: iso(48 - i * 1.7, 3),
      fecha_entrega_real: estado === 'entregado' ? iso(20 - i, 5) : null,
      bulto_id: i < 9 ? 1 : i < 18 ? 2 : null,
      bulto_codigo: i < 9 ? 'BLT-0091' : i < 18 ? 'BLT-0092' : null,
    };
  });

  const bultos = [
    {
      id: 1, codigo: 'BLT-0091', estado: 'completado', estado_display: 'Completado',
      cantidad_paquetes: 9, peso_total: 48.5, aerolinea: 'American Airlines',
      numero_vuelo: 'AA-1543', fecha_creacion: iso(34), fecha_salida: iso(30),
      fecha_llegada: iso(29),
    },
    {
      id: 2, codigo: 'BLT-0092', estado: 'en_curso', estado_display: 'En tránsito',
      cantidad_paquetes: 9, peso_total: 52.25, aerolinea: 'Cubana',
      numero_vuelo: 'CU-361', fecha_creacion: iso(6), fecha_salida: iso(2),
      fecha_llegada: null,
    },
  ];

  const remesas = [
    { id: 1, codigo: 'REM-2041', cliente: clientes[0].nombre, destinatario: 'María García', monto_usd: 150, total_cobrado_usd: 165, monto_entregado_mn: 0, moneda_entrega: 'MN', estado: 'pagada', estado_display: 'Por Entregar', fecha_creacion: iso(4) },
    { id: 2, codigo: 'REM-2042', cliente: clientes[2].nombre, destinatario: 'Ana Torres', monto_usd: 80, total_cobrado_usd: 88, monto_entregado_mn: 0, moneda_entrega: 'MN', estado: 'solicitada', estado_display: 'Solicitada', fecha_creacion: iso(2) },
    { id: 3, codigo: 'REM-2039', cliente: clientes[4].nombre, destinatario: 'Moisés Puig', monto_usd: 300, total_cobrado_usd: 330, monto_entregado_mn: 135000, moneda_entrega: 'MN', estado: 'entregada', estado_display: 'Entregada', fecha_creacion: iso(12) },
  ];

  const combos = [
    { id: 1, codigo: 'CMB-771', combo: 'Combo familiar', cliente: clientes[1].nombre, precio_usd: 95, estado: 'pagada', estado_display: 'Pendiente de Compra', productos_pendientes: 6, fecha_creacion: iso(5) },
    { id: 2, codigo: 'CMB-772', combo: 'Combo aseo', cliente: clientes[3].nombre, precio_usd: 42, estado: 'consolidada', estado_display: 'Pendiente de Entrega', productos_pendientes: 0, fecha_creacion: iso(7) },
    { id: 3, codigo: 'CMB-768', combo: 'Combo escolar', cliente: clientes[5].nombre, precio_usd: 58, estado: 'entregada', estado_display: 'Entregado', productos_pendientes: 0, fecha_creacion: iso(15) },
  ];

  return {
    generado_en: new Date().toISOString(),
    usuario: {
      id: 0, username: 'demo', nombre: 'Operador de demostración',
      rol: 'admin', roles: ['admin'], is_admin: true,
    },
    stats: {
      paquetes_total: paquetes.length,
      paquetes_por_estado: ESTADOS.reduce((acc, e) => {
        acc[e] = paquetes.filter((p) => p.estado === e).length;
        return acc;
      }, {}),
      paquetes_ultimos_30: 22,
      clientes_total: clientes.length,
      destinatarios_total: destinatarios.length,
      bultos_activos: 1,
      remesas_por_entregar: 1,
      combos_por_comprar: 1,
      combos_por_entregar: 1,
      ingresos_mes: 1284.5,
    },
    categorias: [
      { id: 1, nombre: 'Ropa', precio_por_kg: 6.5 },
      { id: 2, nombre: 'Medicinas', precio_por_kg: 8 },
      { id: 3, nombre: 'Alimentos', precio_por_kg: 4.5 },
      { id: 4, nombre: 'Electrónica', precio_por_kg: 12 },
    ],
    clientes,
    destinatarios,
    paquetes,
    bultos,
    remesas,
    combos,
    notificaciones_no_leidas: 3,
  };
}
