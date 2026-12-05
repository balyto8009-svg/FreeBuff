// frontend/src/pages/ReportesPage.jsx
//
// Reportes y estadísticas de la agencia (paquetes + remesas + combos):
//  - Tarjetas en orden fijo: Total de Clientes, Total de Destinatarios,
//    Paquetes, Remesas, Combos, Promedio de recepciones o pedidos diarios,
//    Promedio de entregas diarias.
//  - Gráficas de INGRESOS: diarios, mensuales, anuales y Total de Ingresos.
//  - COMPARATIVAS por módulos (paquetes / remesas / combos): diaria, mensual,
//    anual y total.
// El selector de período aplica a las TARJETAS y al export PDF/Excel; las
// gráficas tienen su propio alcance (30 días / 12 meses / histórico anual).
import { useState, useEffect, useMemo } from 'react';
import { Empty, Spin, Tag, Tooltip, Modal } from 'antd';
import MapaRutas from '../components/common/MapaRutas';
import {
  getReporteResumen, getReporteSeries, exportarResumenReportes, exportarEntregasGpx,
  getRepartosEntregas,
} from '../api/apiService';

// Filtro de período para las estadísticas: día, semana, mes, año y total
const PERIODOS = [
  { value: 'dia', label: '📅 Hoy' },
  { value: 'semana', label: '🗓️ Esta semana' },
  { value: 'mes', label: '📆 Este mes' },
  { value: 'anio', label: '🗓️ Este año' },
  { value: 'total', label: '∞ Total histórico' },
];

const COLOR_MODULO = {
  paquetes: '#1890ff',
  remesas: '#13c2c2',
  combos: '#722ed1',
};

/** Serie de barras reutilizable (ingresos por período o cantidades por módulo). */
const GraficaBarras = ({ datos, maximo, formatoValor, altura = 170 }) => {
  if (!datos || datos.length === 0) {
    return <Empty description="Sin datos disponibles" image={Empty.PRESENTED_IMAGE_SIMPLE} />;
  }
  const max = maximo || Math.max(1, ...datos.flatMap((d) => d.valores.map((v) => v.valor)));
  return (
    <div style={{ overflowX: 'auto' }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8, minWidth: datos.length * 60, height: altura + 34 }}>
        {datos.map((d) => (
          <div key={d.clave} style={{ flex: 1, textAlign: 'center', minWidth: 46 }}>
            <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'center', gap: 3, height: altura }}>
              {d.valores.map((v, i) => (
                <Tooltip key={i} title={`${v.nombre}: ${formatoValor ? formatoValor(v.valor) : v.valor}`}>
                  <div
                    style={{
                      width: Math.max(8, Math.floor((altura * 0.62) / d.valores.length)),
                      height: Math.max(3, (v.valor / max) * altura),
                      backgroundColor: v.color,
                      borderRadius: 3,
                      cursor: 'default',
                    }}
                  />
                </Tooltip>
              ))}
            </div>
            <div style={{ fontSize: 10, color: '#888', marginTop: 4, whiteSpace: 'nowrap' }}>{d.clave}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

/** Fila de leyenda para las gráficas por módulo. */
const Leyenda = ({ claves }) => (
  <div style={{ display: 'flex', gap: 14, fontSize: 12, marginBottom: 8, flexWrap: 'wrap' }}>
    {claves.map((c) => (
      <span key={c} style={{ color: COLOR_MODULO[c] }}>
        ■ {c.charAt(0).toUpperCase() + c.slice(1)}
      </span>
    ))}
  </div>
);

const ReportesPage = () => {
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [periodo, setPeriodo] = useState('total');
  const [exportando, setExportando] = useState(false);
  const [exportMsg, setExportMsg] = useState('');
  // Repartos con entregas pendientes (selector «ruta de un reparto» del GPX
  // y mapa de rutas: paradas en el mismo orden que el GPX exportado)
  const [repartosGpx, setRepartosGpx] = useState([]);
  const [mostrarRutasMapa, setMostrarRutasMapa] = useState(false);

  const [resumen, setResumen] = useState({});
  const [seriesDia, setSeriesDia] = useState([]);
  const [seriesMes, setSeriesMes] = useState([]);
  const [seriesAnio, setSeriesAnio] = useState([]);
  const [totalIngresos, setTotalIngresos] = useState(0);

  useEffect(() => {
    let cancelada = false;
    (async () => {
      try {
        setCargando(true);
        setError(null);
        const resumenTotal = await getReporteResumen('total');
        if (cancelada) return;
        setResumen(resumenTotal || {});
        setTotalIngresos(Number(resumenTotal?.ingresos_totales_con_remesas_y_combos ?? 0));

        // Series para las gráficas (día = 30 días, mes = 12 meses, año = histórico)
        const [d, m, a] = await Promise.all([
          getReporteSeries('dia').catch(() => ({ series: [] })),
          getReporteSeries('mes').catch(() => ({ series: [] })),
          getReporteSeries('anio').catch(() => ({ series: [] })),
        ]);
        if (cancelada) return;
        setSeriesDia(d?.series || []);
        setSeriesMes(m?.series || []);
        setSeriesAnio(a?.series || []);
      } catch (e) {
        console.error('❌ Error al cargar reportes:', e);
        if (!cancelada) setError(e.message || 'Error al cargar los reportes');
      } finally {
        if (!cancelada) setCargando(false);
      }
    })();
    return () => { cancelada = true; };
  }, []);

  // Las TARJETAS y el export respetan el período elegido (backend)
  useEffect(() => {
    let cancelada = false;
    (async () => {
      try {
        const r = await getReporteResumen(periodo);
        if (!cancelada) setResumen(r || {});
      } catch (e) {
        console.log('⚠️ Resumen no disponible:', e.message);
      }
    })();
    return () => { cancelada = true; };
  }, [periodo]);

  const descargar = async (formato) => {
    try {
      setExportando(true);
      setExportMsg('');
      const nombre = await exportarResumenReportes(formato, periodo);
      setExportMsg(`✔ ${nombre}`);
      setTimeout(() => setExportMsg(''), 5000);
    } catch (e) {
      setExportMsg('✖ Error al exportar');
      setTimeout(() => setExportMsg(''), 5000);
    } finally {
      setExportando(false);
    }
  };

  // Repartos con entregas pendientes para el selector de GPX por mensajero
  useEffect(() => {
    let vivo = true;
    getRepartosEntregas(periodo)
      .then((lista) => { if (vivo) setRepartosGpx(lista); })
      .catch(() => { if (vivo) setRepartosGpx([]); });
    return () => { vivo = false; };
  }, [periodo]);

  // GPX de entregas por reparto: para cargar en el GPS del mensajero
  const descargarGpx = async (opciones = {}) => {
    try {
      setExportando(true);
      setExportMsg('');
      const nombre = await exportarEntregasGpx(periodo, opciones);
      setExportMsg(`✔ ${nombre}`);
      setTimeout(() => setExportMsg(''), 5000);
    } catch (e) {
      setExportMsg(`✖ ${e?.message || 'Error al exportar'}`);
      setTimeout(() => setExportMsg(''), 5000);
    } finally {
      setExportando(false);
    }
  };

  const fmtMoney = (v) => `$${Number(v ?? 0).toFixed(2)}`;

  // ================= TARJETAS (orden solicitado) =================
  const tarjetas = [
    { titulo: '👥 Total de Clientes', valor: resumen.total_clientes ?? 0, color: '#52c41a' },
    { titulo: '🏠 Total de Destinatarios', valor: resumen.total_destinatarios ?? 0, color: '#389e0d' },
    { titulo: '📦 Paquetes', valor: resumen.total_envios ?? 0, color: '#1890ff' },
    {
      titulo: '💵 Remesas', valor: resumen.total_remesas ?? 0, color: '#fa8c16',
      sub: `Por entregar: ${resumen.remesas_por_entregar ?? 0} · Ingresos: ${fmtMoney(resumen.ingresos_remesas)}`,
    },
    {
      titulo: '🎁 Combos', valor: resumen.total_combos ?? 0, color: '#722ed1',
      sub: `Por entregar: ${resumen.combos_por_entregar ?? 0} · Ingresos: ${fmtMoney(resumen.ingresos_combos)}`,
    },
    { titulo: '📈 Promedio de recepciones o pedidos diarios', valor: Number(resumen.promedio_por_dia ?? 0).toFixed(2), color: '#faad14' },
    { titulo: '🚚 Promedio de entregas diarias', valor: Number(resumen.promedio_entregas_por_dia ?? 0).toFixed(2), color: '#eb2f96' },
  ];

  // ============ GRÁFICAS DE INGRESOS (desde las series) ============
  const barrasIngresosDia = useMemo(() => seriesDia.map((s) => ({
    clave: s.clave,
    valores: [
      { nombre: 'Paquetes', valor: Number(s.ingresos_paquetes || 0), color: COLOR_MODULO.paquetes },
      { nombre: 'Remesas', valor: Number(s.ingresos_remesas || 0), color: COLOR_MODULO.remesas },
      { nombre: 'Combos', valor: Number(s.ingresos_combos || 0), color: COLOR_MODULO.combos },
    ],
  })), [seriesDia]);

  const barrasIngresosMes = useMemo(() => seriesMes.map((s) => ({
    clave: s.clave?.slice(2),   // «26-09» en vez de «2026-09»
    valores: [
      { nombre: 'Paquetes', valor: Number(s.ingresos_paquetes || 0), color: COLOR_MODULO.paquetes },
      { nombre: 'Remesas', valor: Number(s.ingresos_remesas || 0), color: COLOR_MODULO.remesas },
      { nombre: 'Combos', valor: Number(s.ingresos_combos || 0), color: COLOR_MODULO.combos },
    ],
  })), [seriesMes]);

  const barrasIngresosAnio = useMemo(() => seriesAnio.map((s) => ({
    clave: s.clave,
    valores: [
      { nombre: 'Paquetes', valor: Number(s.ingresos_paquetes || 0), color: COLOR_MODULO.paquetes },
      { nombre: 'Remesas', valor: Number(s.ingresos_remesas || 0), color: COLOR_MODULO.remesas },
      { nombre: 'Combos', valor: Number(s.ingresos_combos || 0), color: COLOR_MODULO.combos },
    ],
  })), [seriesAnio]);

  // ============ COMPARATIVAS POR MÓDULOS (cantidades) ============
  const comparativaDia = useMemo(() => seriesDia.map((s) => ({
    clave: s.clave,
    valores: [
      { nombre: 'Paquetes', valor: s.paquetes || 0, color: COLOR_MODULO.paquetes },
      { nombre: 'Remesas', valor: s.remesas || 0, color: COLOR_MODULO.remesas },
      { nombre: 'Combos', valor: s.combos || 0, color: COLOR_MODULO.combos },
    ],
  })), [seriesDia]);

  const comparativaMes = useMemo(() => seriesMes.map((s) => ({
    clave: s.clave?.slice(2),
    valores: [
      { nombre: 'Paquetes', valor: s.paquetes || 0, color: COLOR_MODULO.paquetes },
      { nombre: 'Remesas', valor: s.remesas || 0, color: COLOR_MODULO.remesas },
      { nombre: 'Combos', valor: s.combos || 0, color: COLOR_MODULO.combos },
    ],
  })), [seriesMes]);

  const comparativaAnio = useMemo(() => seriesAnio.map((s) => ({
    clave: s.clave,
    valores: [
      { nombre: 'Paquetes', valor: s.paquetes || 0, color: COLOR_MODULO.paquetes },
      { nombre: 'Remesas', valor: s.remesas || 0, color: COLOR_MODULO.remesas },
      { nombre: 'Combos', valor: s.combos || 0, color: COLOR_MODULO.combos },
    ],
  })), [seriesAnio]);

  // TOTAL por módulos (histórico completo): viene del resumen total
  const comparativaTotal = [
    { nombre: 'Paquetes', valor: resumen.total_envios ?? 0, color: COLOR_MODULO.paquetes },
    { nombre: 'Remesas', valor: resumen.total_remesas ?? 0, color: COLOR_MODULO.remesas },
    { nombre: 'Combos', valor: resumen.total_combos ?? 0, color: COLOR_MODULO.combos },
  ];
  const totalComparativa = Math.max(1, ...comparativaTotal.map((c) => c.valor));

  if (cargando) {
    return (
      <div style={{ textAlign: 'center', padding: 80 }}>
        <Spin size="large" />
        <div style={{ marginTop: 12 }}>Cargando reportes...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div style={{ background: '#fff2f0', color: '#ff4d4f', padding: 20, borderRadius: 8, textAlign: 'center' }}>
        <div style={{ fontSize: 40, marginBottom: 16 }}>❌</div>
        <div>{error}</div>
        <button
          onClick={() => window.location.reload()}
          style={{
            marginTop: 16, background: '#1890ff', color: 'white', border: 'none',
            padding: '8px 24px', borderRadius: 4, cursor: 'pointer',
          }}
        >
          Reintentar
        </button>
      </div>
    );
  }

  const tarjetaStyle = (color) => ({
    background: 'white',
    padding: 16,
    borderRadius: 12,
    boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
    borderLeft: `4px solid ${color}`,
  });

  const panelStyle = {
    background: 'white',
    padding: 20,
    borderRadius: 12,
    boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
  };

  return (
    <div>
      <div style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        marginBottom: 24, flexWrap: 'wrap', gap: 12,
      }}>
        <h1 style={{ margin: 0 }}>📊 Reportes y Estadísticas</h1>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <select
            value={periodo}
            onChange={(e) => setPeriodo(e.target.value)}
            style={{ padding: '8px 12px', borderRadius: 4, border: '1px solid #d9d9d9', fontSize: 14, cursor: 'pointer' }}
          >
            {PERIODOS.map((p) => (
              <option key={p.value} value={p.value}>{p.label}</option>
            ))}
          </select>
          {exportMsg && (
            <span style={{ fontSize: 12, color: exportMsg.startsWith('✔') ? '#52c41a' : '#ff4d4f' }}>
              {exportMsg}
            </span>
          )}
          <button onClick={() => descargar('pdf')} disabled={exportando}
            title={`Descargar el resumen (${PERIODOS.find((p) => p.value === periodo)?.label}) en PDF`}
            style={{
              background: '#003366', color: 'white', border: 'none', padding: '8px 16px',
              borderRadius: 4, cursor: exportando ? 'wait' : 'pointer', opacity: exportando ? 0.7 : 1,
            }}>
            📄 Exportar PDF
          </button>
          <button onClick={() => descargar('excel')} disabled={exportando}
            title={`Descargar el resumen (${PERIODOS.find((p) => p.value === periodo)?.label}) en Excel`}
            style={{
              background: '#52c41a', color: 'white', border: 'none', padding: '8px 16px',
              borderRadius: 4, cursor: exportando ? 'wait' : 'pointer', opacity: exportando ? 0.7 : 1,
            }}>
            📥 Exportar Excel
          </button>
          <button onClick={() => descargarGpx()} disabled={exportando}
            title="Descargar las entregas pendientes por reparto como GPX para cargar en el GPS del mensajero (Locus Map / OsmAnd)"
            style={{
              background: '#722ed1', color: 'white', border: 'none', padding: '8px 16px',
              borderRadius: 4, cursor: exportando ? 'wait' : 'pointer', opacity: exportando ? 0.7 : 1,
            }}>
            🛰️ GPX (GPS)
          </button>
          <button onClick={() => setMostrarRutasMapa(true)} disabled={exportando}
            title="Ver las rutas de entrega por reparto en el mapa"
            style={{
              background: '#52c41a', color: 'white', border: 'none', padding: '8px 16px',
              borderRadius: 4, cursor: exportando ? 'wait' : 'pointer', opacity: exportando ? 0.7 : 1,
            }}>
            🗺️ Ver rutas en mapa
          </button>
          <select
            onChange={(e) => { const r = e.target.value; if (r) descargarGpx({ reparto: r }); e.target.value = ''; }}
            disabled={exportando}
            title="Descargar el GPX de un solo reparto para asignarle su ruta a un mensajero"
            style={{
              padding: '8px 10px', borderRadius: 4, border: '1px solid #d9d9d9',
              cursor: exportando ? 'wait' : 'pointer', background: 'white',
            }}>
            <option value="">
              {repartosGpx.length ? '👤 Ruta de un reparto…' : '👤 Sin entregas por reparto'}
            </option>
            {repartosGpx.map((r) => (
              <option key={r.reparto} value={r.reparto}>
                {r.reparto} ({r.total})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* ============ TARJETAS DE ESTADÍSTICAS (orden fijo) ============ */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 16, marginBottom: 24 }}>
        {tarjetas.map((t) => (
          <div key={t.titulo} style={tarjetaStyle(t.color)}>
            <div style={{ color: '#666', fontSize: 14 }}>{t.titulo}</div>
            <div style={{ fontSize: 28, fontWeight: 'bold', color: t.color }}>
              {t.valor}
            </div>
            {t.sub && <div style={{ color: '#999', fontSize: 12, marginTop: 4 }}>{t.sub}</div>}
          </div>
        ))}
      </div>

      {/* ============ GRÁFICAS DE INGRESOS ============ */}
      <h2 style={{ margin: '8px 0 12px' }}>💰 Gráficas de Ingresos</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: 24, marginBottom: 24 }}>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>📅 Ingresos diarios (últimos 30 días)</h3>
          <Leyenda claves={['paquetes', 'remesas', 'combos']} />
          <GraficaBarras datos={barrasIngresosDia} formatoValor={fmtMoney} altura={150} />
        </div>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>📆 Ingresos Mensuales (últimos 12 meses)</h3>
          <Leyenda claves={['paquetes', 'remesas', 'combos']} />
          <GraficaBarras datos={barrasIngresosMes} formatoValor={fmtMoney} altura={150} />
        </div>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>🗓️ Ingresos Anuales (histórico)</h3>
          <Leyenda claves={['paquetes', 'remesas', 'combos']} />
          <GraficaBarras datos={barrasIngresosAnio} formatoValor={fmtMoney} altura={150} />
        </div>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>∞ Total de Ingresos</h3>
          <div style={{ fontSize: 34, fontWeight: 800, color: '#13c2c2', margin: '12px 0 6px' }}>
            {fmtMoney(totalIngresos)}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 10 }}>
            {[
              { n: 'Paquetes', v: Number(resumen.ingresos_totales ?? 0), c: COLOR_MODULO.paquetes },
              { n: 'Remesas', v: Number(resumen.ingresos_remesas ?? 0), c: COLOR_MODULO.remesas },
              { n: 'Combos', v: Number(resumen.ingresos_combos ?? 0), c: COLOR_MODULO.combos },
            ].map((x) => (
              <div key={x.n}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: '#666' }}>
                  <span>{x.n}</span>
                  <span style={{ fontWeight: 600 }}>{fmtMoney(x.v)}</span>
                </div>
                <div style={{ height: 8, background: '#f0f0f0', borderRadius: 4, overflow: 'hidden' }}>
                  <div style={{
                    width: `${Math.min(100, (x.v / Math.max(1, Number(totalIngresos || 1))) * 100)}%`,
                    height: '100%', background: x.c, borderRadius: 4,
                  }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* ============ COMPARATIVAS POR MÓDULOS ============ */}
      <h2 style={{ margin: '8px 0 12px' }}>📊 Comparativas por Módulos</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: 24 }}>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>📅 Diaria por módulos (últimos 30 días)</h3>
          <Leyenda claves={['paquetes', 'remesas', 'combos']} />
          <GraficaBarras datos={comparativaDia} altura={140} />
        </div>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>📆 Mensual por módulos (últimos 12 meses)</h3>
          <Leyenda claves={['paquetes', 'remesas', 'combos']} />
          <GraficaBarras datos={comparativaMes} altura={140} />
        </div>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>🗓️ Anual por módulos (histórico)</h3>
          <Leyenda claves={['paquetes', 'remesas', 'combos']} />
          <GraficaBarras datos={comparativaAnio} altura={140} />
        </div>
        <div style={panelStyle}>
          <h3 style={{ marginBottom: 8 }}>∞ Total por módulos (histórico)</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 12 }}>
            {comparativaTotal.map((x) => (
              <div key={x.nombre}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, color: '#666' }}>
                  <span><Tag color={x.color} style={{ marginRight: 6 }}>{x.nombre}</Tag></span>
                  <span style={{ fontWeight: 600 }}>{x.valor}</span>
                </div>
                <div style={{ height: 10, background: '#f0f0f0', borderRadius: 5, overflow: 'hidden', marginTop: 4 }}>
                  <div style={{
                    width: `${(x.valor / totalComparativa) * 100}%`,
                    height: '100%', background: x.color, borderRadius: 5,
                  }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
      {/* ============ MODAL: RUTAS POR REPARTO EN EL MAPA ============ */}
      <Modal
        title="🗺️ Rutas de Entrega por Reparto"
        open={mostrarRutasMapa}
        onCancel={() => setMostrarRutasMapa(false)}
        maskClosable={false}
        width={1100}
        footer={null}
      >
        <p style={{ marginBottom: 12, color: '#666', fontSize: 13 }}>
          Las paradas de cada reparto se muestran en el MISMO orden que el GPX
          exportado (optimizador de vecino más cercano).
        </p>
        {repartosGpx.length === 0 ? (
          <Empty
            description="No hay repartos con entregas pendientes para el período seleccionado"
            image={Empty.PRESENTED_IMAGE_SIMPLE}
          />
        ) : (
          <MapaRutas repartos={repartosGpx} />
        )}
      </Modal>
    </div>
  );
};

export default ReportesPage;
