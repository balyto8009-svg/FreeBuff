// frontend/src/pages/Dashboard.jsx
// Panel Principal.
// Corrección #16: datos reales desde el backend y "Últimos paquetes"
// muestra todos los paquetes que NO han llegado a entregarse.
// Reorganización por módulos: pestañas General / Paquetes / Remesas / Combos.
// General: sin paquetes recibidos/en curso/en cuba; "Paquetes Entregados",
// Remesas Entregadas y Combos Entregados; gráfica comparativa mensual.
// Paquetes: Últimos Paquetes Recibidos. Combos: Solicitados,
// Consolidadas (compradas), Por Entregar y Entregados.
import { useEffect, useMemo, useState } from 'react';
import {
  Row, Col, Card, Statistic, Table, Tag, Badge, message, Spin, Tabs, Empty,
  Descriptions, Button, Modal, Image,
} from 'antd';
import {
  InboxOutlined, DatabaseOutlined, UserOutlined, TeamOutlined,
  SendOutlined, CheckCircleOutlined, DollarOutlined, GiftOutlined,
  BarChartOutlined, ArrowUpOutlined, ArrowDownOutlined,
} from '@ant-design/icons';
import { getStats, getPaquetes, getRemesas, getOrdenesCombos, getReporteEnviosMensual } from '../api/apiService';
import { CodigoClicable, CodigoPaquete } from '../components/common/DetallePaqueteModal';
import { formatearLb } from '../utils/peso';
import { fmtFechaHora } from '../utils/fechas';
import { urlMedia } from '../config/media';

const COLOR_ESTADO_REMESA = {
  solicitada: 'gold',
  pagada: 'blue',
  entregada: 'green',
  cancelada: 'red',
};
const NOMBRE_ESTADO_REMESA = {
  solicitada: 'Solicitada',
  pagada: 'Por Entregar',
  entregada: 'Entregada',
  cancelada: 'Cancelada',
};
const COLOR_ESTADO_COMBO = {
  solicitada: 'gold',
  pagada: 'blue',
  consolidada: 'purple',
  entregada_parcial: 'orange',
  entregada: 'green',
  cancelada: 'red',
};
const NOMBRE_ESTADO_COMBO = {
  solicitada: 'Solicitado',
  pagada: 'Pendiente de Compra',
  consolidada: 'Pendiente de Entrega',
  entregada_parcial: 'Entrega Parcial',
  entregada: 'Entregado',
  cancelada: 'Cancelado',
};

// Gráfica comparativa mensual por módulo (barras CSS: sin dependencias extra)
const GraficaMensual = ({ datos }) => {
  if (!datos || !datos.length) {
    return <Empty description="Sin movimientos en los últimos 12 meses" image={Empty.PRESENTED_IMAGE_SIMPLE} />;
  }
  const max = Math.max(
    ...datos.map((d) => Math.max(d.paquetes || 0, d.remesas || 0, d.combos || 0)),
    1,
  );
  return (
    <div>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginBottom: 10, fontSize: 12 }}>
        <span><Badge color="#1890ff" text="Paquetes" /></span>
        <span><Badge color="#13c2c2" text="Remesas" /></span>
        <span><Badge color="#722ed1" text="Combos" /></span>
      </div>
      <div style={{ overflowX: 'auto' }}>
        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 14, minWidth: 520, height: 180 }}>
          {datos.map((d) => (
            <div key={d.mes} style={{ flex: 1, textAlign: 'center', minWidth: 42 }}>
              <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'center', gap: 3, height: 150 }}>
                {[
                  { v: d.paquetes || 0, c: '#1890ff' },
                  { v: d.remesas || 0, c: '#13c2c2' },
                  { v: d.combos || 0, c: '#722ed1' },
                ].map((b, i) => (
                  <div
                    key={i}
                    title={`${d.mes}: ${b.v}`}
                    style={{
                      width: 12,
                      height: Math.max(4, (b.v / max) * 140),
                      backgroundColor: b.c,
                      borderRadius: 3,
                    }}
                  />
                ))}
              </div>
              <div style={{ fontSize: 10, color: '#888', marginTop: 4 }}>{d.mes.slice(5)}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

// Colores de módulo ya usados en la gráfica mensual del mismo Dashboard
const COLOR_MODULO_ENTREGA = {
  paquetes: '#1890ff',
  remesas: '#13c2c2',
  combos: '#722ed1',
};

// Sparkline de la EVOLUCIÓN DIARIA del mes en curso: `serie_diaria` es un
// conteo por día de calendario que calcula el backend (posición 0 = día 1 y
// la última = hoy). SVG a medida, sin dependencias, que se estira al ancho
// de la tarjeta; con menos de dos días todavía no hay línea que trazar.
const SparklineEntregas = ({ serie, color }) => {
  if (!serie || serie.length < 2) return null;
  const ancho = 100;
  const alto = 24;
  const paso = ancho / (serie.length - 1);
  const max = Math.max(1, ...serie);
  const puntos = serie.map(
    (v, i) => `${(i * paso).toFixed(2)},${(alto - 2 - (v / max) * (alto - 4)).toFixed(2)}`,
  );
  return (
    <svg
      viewBox={`0 0 ${ancho} ${alto}`}
      preserveAspectRatio="none"
      style={{ display: 'block', width: '100%', height: alto, marginTop: 6 }}
      role="img"
      aria-label={`Entregas por día del mes en curso: ${serie.join(' · ')}`}
    >
      <title>{`Entregas por día del mes en curso: ${serie.join(' · ')}`}</title>
      <polyline
        points={`0,${alto} ${puntos.join(' ')} ${ancho},${alto}`}
        fill={color}
        fillOpacity={0.12}
        stroke="none"
      />
      <polyline
        points={puntos.join(' ')}
        fill="none"
        stroke={color}
        strokeWidth={1.5}
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
};

// Comparativa de ENTREGAS: mes en curso vs mismo periodo del mes anterior
// (día 1 → hoy), la misma métrica de Estadísticas de Mensajeros, calculada
// en el backend dentro de `comparativa_entregas` (stats). Va dentro de las
// tarjetas de entregas de la pestaña General; sin datos en ninguno de los
// dos periodos no se muestra.
const ComparativaEntregas = ({ comparativa, modulo }) => {
  const c = comparativa?.[modulo];
  if (!c || (c.mes_curso === 0 && c.mes_anterior === 0)) return null;
  const fmtMes = (iso) => (iso
    ? new Date(`${iso}-01T12:00:00`).toLocaleDateString('es-ES', {
      month: 'long', year: 'numeric',
    })
    : '');
  const sube = c.diferencia > 0;
  const baja = c.diferencia < 0;
  return (
    <div style={{
      marginTop: 8, padding: '8px 10px', fontSize: 12, borderRadius: 8,
      background: 'linear-gradient(180deg, rgba(24,144,255,0.07), rgba(24,144,255,0.02))',
      border: '1px solid #e6f4ff',
    }}>
      <div style={{ color: '#8c8c8c' }}>📅 Acumulado del mes en curso (día 1 → hoy)</div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 6, flexWrap: 'wrap', marginTop: 2 }}>
        <strong style={{ fontSize: 20 }}>{c.mes_curso}</strong>
        <span style={{ color: '#8c8c8c' }}>vs {c.mes_anterior}</span>
        <Tag
          icon={sube ? <ArrowUpOutlined />
            : baja ? <ArrowDownOutlined /> : undefined}
          color={sube ? 'green' : baja ? 'red' : 'default'}
          style={{ marginInlineEnd: 0 }}
        >
          {sube ? '+' : ''}{c.diferencia}
          {c.porcentaje !== null
            ? ` (${sube ? '+' : ''}${c.porcentaje} %)` : ''}
        </Tag>
      </div>
      <SparklineEntregas serie={c.serie_diaria} color={COLOR_MODULO_ENTREGA[modulo] || '#1890ff'} />
      <div style={{ color: '#8c8c8c', marginTop: 4 }}>
        {c.porcentaje !== null
          ? `vs mismo periodo de ${fmtMes(comparativa.mes_anterior)}`
          : 'el mes anterior no tenía entregas en ese periodo'}
      </div>
    </div>
  );
};

const Dashboard = () => {
  const [stats, setStats] = useState(null);
  const [paquetes, setPaquetes] = useState([]);
  const [remesas, setRemesas] = useState([]);
  const [ordenesCombo, setOrdenesCombo] = useState([]);
  const [mensual, setMensual] = useState([]);
  const [remesaDetalle, setRemesaDetalle] = useState(null);
  const [comboDetalle, setComboDetalle] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const cargar = async () => {
      setLoading(true);
      try {
        // Datos reales del backend
        const res = await getStats();
        setStats(res);

        const data = await getPaquetes({});
        const lista = data.results || data || [];
        setPaquetes(lista);

        // Remesas (pestaña propia del Panel)
        try {
          const r = await getRemesas({ limite: 200 });
          setRemesas(r?.resultados || []);
        } catch (e) {
          setRemesas([]);
        }

        // Combos (pestaña propia del Panel)
        try {
          const c = await getOrdenesCombos({ limite: 200 });
          setOrdenesCombo(c?.resultados || []);
        } catch (e) {
          setOrdenesCombo([]);
        }

        // Comparativa mensual por módulo (paquetes + remesas + combos)
        try {
          const m = await getReporteEnviosMensual();
          setMensual(Array.isArray(m) ? m : []);
        } catch (e) {
          setMensual([]);
        }
      } catch (err) {
        console.error('Error al cargar el dashboard:', err);
        message.error('Error al cargar los datos del panel');
      } finally {
        setLoading(false);
      }
    };
    cargar();
  }, []);

  const getEstadoColor = (estado) => ({
    recibido: 'blue',
    consolidado: 'purple',
    en_transito: 'orange',
    en_cuba: 'cyan',
    entregado: 'green',
  }[estado] || 'default');

  const getEstadoBadge = (estado) => ({
    recibido: '📋 Recibido',
    consolidado: '📦 Consolidado',
    en_transito: '✈️ En Tránsito',
    en_cuba: '🌴 En Cuba',
    entregado: '✅ Entregado',
  }[estado] || estado);

  const columnasPaquetes = [
    {
      title: 'Código',
      dataIndex: 'codigo_seguimiento',
      key: 'codigo',
      render: (t, r) => (
        <CodigoPaquete id={r.id} codigo={t}
          cliente={r.cliente?.nombre_completo}
          destinatario={r.destinatario?.nombre_completo}
          estado={r.estado_display || r.estado} />
      ),
    },
    {
      title: 'Cliente',
      dataIndex: ['cliente', 'nombre_completo'],
      key: 'cliente',
      render: (t) => t || 'N/A',
    },
    {
      title: 'Destinatario',
      dataIndex: ['destinatario', 'nombre_completo'],
      key: 'destinatario',
      render: (t) => t || 'N/A',
    },
    {
      title: 'Peso (Lb)',
      dataIndex: 'peso_total_kg',
      key: 'peso',
      render: (v) => formatearLb(v),
    },
    {
      title: 'Estado',
      dataIndex: 'estado',
      key: 'estado',
      render: (estado) => (
        <Badge color={getEstadoColor(estado)} text={getEstadoBadge(estado)} />
      ),
    },
    {
      title: 'Fecha',
      dataIndex: 'fecha_recepcion',
      key: 'fecha',
      render: (f) => (f ? new Date(f).toLocaleDateString('es-ES') : '—'),
    },
  ];

  const columnasRemesas = [
    { title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 140,
      // Código clicable con el TOOLTIP unificado de la app
      // (Cliente · Dest en la 1ª línea y Estado en la 2ª)
      render: (c, r) => (
        <CodigoClicable
          codigo={c}
          cliente={r.cliente?.nombre_completo}
          destinatario={r.destinatario?.nombre_completo}
          estado={r.estado_display || NOMBRE_ESTADO_REMESA[r.estado] || r.estado}
          onClick={() => setRemesaDetalle(r)}
        />
      ) },
    { title: 'Cliente', key: 'cliente', render: (_, r) => r.cliente?.nombre_completo || '—' },
    { title: 'Destinatario', key: 'dest', render: (_, r) => r.destinatario?.nombre_completo || '—' },
    { title: 'Monto', dataIndex: 'monto_usd', key: 'monto', width: 100, align: 'right',
      render: (m) => `$${Number(m).toFixed(2)}` },
    { title: 'Estado', dataIndex: 'estado', key: 'estado', width: 200,
      render: (e) => <Tag color={COLOR_ESTADO_REMESA[e] || 'default'}>{NOMBRE_ESTADO_REMESA[e] || e}</Tag> },
    { title: 'Fecha', dataIndex: 'fecha_creacion', key: 'fecha',
      render: (f) => (f ? new Date(f).toLocaleDateString('es-ES') : '—') },
  ];

  const columnasCombos = [
    { title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 140,
      // Código clicable con el TOOLTIP unificado de la app
      // (Cliente · Dest en la 1ª línea y Estado en la 2ª)
      render: (c, o) => (
        <CodigoClicable
          codigo={c}
          cliente={o.cliente?.nombre_completo}
          destinatario={o.destinatario?.nombre_completo}
          estado={o.estado_display || NOMBRE_ESTADO_COMBO[o.estado] || o.estado}
          onClick={() => setComboDetalle(o)}
        />
      ) },
    { title: 'Combo', key: 'combo', render: (_, o) => o.combo?.nombre || '—' },
    { title: 'Cliente', key: 'cliente', render: (_, o) => o.cliente?.nombre_completo || '—' },
    { title: 'Destinatario', key: 'dest', render: (_, o) => o.destinatario?.nombre_completo || '—' },
    { title: 'Estado', dataIndex: 'estado', key: 'estado', width: 200,
      render: (e) => <Tag color={COLOR_ESTADO_COMBO[e] || 'default'}>{NOMBRE_ESTADO_COMBO[e] || e}</Tag> },
    { title: 'Fecha', dataIndex: 'fecha_creacion', key: 'fecha',
      render: (f) => (f ? new Date(f).toLocaleDateString('es-ES') : '—') },
  ];

  // Mapeo flexible de claves del backend (varios formatos históricos)
  const s = stats || {};
  const recibidos = s.paquetes_recibidos ?? s.recibidos ?? 0;
  const enCurso = (s.paquetes_en_transito ?? s.en_transito ?? 0) + (s.paquetes_consolidados ?? s.consolidados ?? 0);
  const enCuba = s.paquetes_en_cuba ?? s.en_cuba ?? 0;
  const entregados = s.paquetes_entregados ?? s.entregados ?? 0;
  const totalClientes = s.total_clientes ?? s.clientes ?? 0;
  const totalDestinatarios = s.total_destinatarios ?? s.destinatarios ?? 0;
  // Módulo Remesas
  const remesasSolicitadas = s.remesas_solicitadas ?? 0;
  const remesasPorEntregar = s.remesas_por_entregar ?? 0;
  const remesasEntregadas = s.remesas_entregadas ?? 0;
  // Módulo Combos
  const combosSolicitadas = s.combos_solicitadas ?? 0;
  const combosConsolidadas = s.combos_consolidadas ?? 0;
  const combosPorEntregar = s.combos_por_entregar ?? 0;
  const combosEntregados = s.combos_entregados ?? 0;
  // Comparativa de entregas: mes en curso vs mismo periodo del mes anterior
  const compEntregas = stats?.comparativa_entregas || null;

  // Últimos paquetes RECIBIDOS (por fecha de recepción, más nuevos primero)
  const ultimosRecibidos = useMemo(
    () => [...paquetes]
      .sort((a, b) => new Date(b.fecha_recepcion || 0) - new Date(a.fecha_recepcion || 0))
      .slice(0, 20),
    [paquetes],
  );

  // ===================== PESTAÑA GENERAL =====================
  // Orden fijo solicitado: Clientes, Destinatarios, Paquetes entregados,
  // Remesas entregadas, Combos entregados y Órdenes activas (por entregar).
  const pestanaGeneral = (
    <>
      <Row gutter={[16, 16]}>
        <Col xs={12} sm={8} md={6}>
          <Card style={{ height: '100%' }}>
            <Statistic title="Clientes" value={totalClientes} prefix={<UserOutlined />} valueStyle={{ color: '#fa8c16' }} />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card style={{ height: '100%' }}>
            <Statistic title="Destinatarios" value={totalDestinatarios} prefix={<TeamOutlined />} valueStyle={{ color: '#389e0d' }} />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card style={{ height: '100%' }}>
            <Statistic title="Paquetes entregados" value={entregados} prefix={<CheckCircleOutlined />} valueStyle={{ color: '#52c41a' }} />
            <ComparativaEntregas comparativa={compEntregas} modulo="paquetes" />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card style={{ height: '100%' }}>
            <Statistic title="Remesas entregadas" value={remesasEntregadas} prefix={<DollarOutlined />} valueStyle={{ color: '#13c2c2' }} />
            <ComparativaEntregas comparativa={compEntregas} modulo="remesas" />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card style={{ height: '100%' }}>
            <Statistic title="Combos entregados" value={combosEntregados} prefix={<GiftOutlined />} valueStyle={{ color: '#722ed1' }} />
            <ComparativaEntregas comparativa={compEntregas} modulo="combos" />
          </Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card style={{ height: '100%' }}>
            <Statistic title="Órdenes activas (por entregar)" value={combosPorEntregar + remesasPorEntregar + enCuba} prefix={<SendOutlined />} valueStyle={{ color: '#1890ff' }} />
          </Card>
        </Col>
      </Row>

      <Card
        title={<span><BarChartOutlined /> Comparativa mensual por módulo (últimos 12 meses)</span>}
        style={{ marginTop: 16, borderRadius: 8 }}
      >
        <GraficaMensual datos={mensual} />
      </Card>
    </>
  );

  // ===================== PESTAÑA PAQUETES =====================
  const pestanaPaquetes = (
    <>
      <Row gutter={[16, 16]}>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Recibidos" value={recibidos} prefix={<InboxOutlined />} valueStyle={{ color: '#1890ff' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="En curso" value={enCurso} prefix={<SendOutlined />} valueStyle={{ color: '#722ed1' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="En Cuba" value={enCuba} prefix={<DatabaseOutlined />} valueStyle={{ color: '#13c2c2' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Entregados" value={entregados} prefix={<CheckCircleOutlined />} valueStyle={{ color: '#52c41a' }} /></Card>
        </Col>
      </Row>
      <Card title="📦 Últimos Paquetes Recibidos" style={{ marginTop: 16, borderRadius: 8 }}>
        <Table
          columns={columnasPaquetes}
          dataSource={ultimosRecibidos}
          rowKey="id"
          size="small"
          loading={loading}
          pagination={{ pageSize: 10 }}
        />
      </Card>
    </>
  );

  // ===================== PESTAÑA REMESAS =====================
  const pestanaRemesas = (
    <>
      <Row gutter={[16, 16]}>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Solicitadas (sin pagar)" value={remesasSolicitadas} prefix={<DollarOutlined />} valueStyle={{ color: '#faad14' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Por entregar" value={remesasPorEntregar} prefix={<SendOutlined />} valueStyle={{ color: '#1890ff' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Entregadas" value={remesasEntregadas} prefix={<CheckCircleOutlined />} valueStyle={{ color: '#52c41a' }} /></Card>
        </Col>
      </Row>
      <Card title="💵 Últimas remesas" style={{ marginTop: 16, borderRadius: 8 }}>
        <Table
          columns={columnasRemesas}
          dataSource={remesas}
          rowKey="id"
          size="small"
          loading={loading}
          pagination={{ pageSize: 10, showTotal: (t) => `${t} remesas` }}
        />
      </Card>
    </>
  );

  // ===================== PESTAÑA COMBOS =====================
  const pestanaCombos = (
    <>
      <Row gutter={[16, 16]}>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Solicitados (sin pagar)" value={combosSolicitadas} prefix={<DollarOutlined />} valueStyle={{ color: '#faad14' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Consolidados (comprados)" value={combosConsolidadas} prefix={<InboxOutlined />} valueStyle={{ color: '#722ed1' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Por Entregar" value={combosPorEntregar} prefix={<SendOutlined />} valueStyle={{ color: '#1890ff' }} /></Card>
        </Col>
        <Col xs={12} sm={8} md={6}>
          <Card><Statistic title="Entregados" value={combosEntregados} prefix={<CheckCircleOutlined />} valueStyle={{ color: '#52c41a' }} /></Card>
        </Col>
      </Row>
      <Card title="🎁 Últimas órdenes de combos" style={{ marginTop: 16, borderRadius: 8 }}>
        <Table
          columns={columnasCombos}
          dataSource={ordenesCombo}
          rowKey="id"
          size="small"
          loading={loading}
          pagination={{ pageSize: 10, showTotal: (t) => `${t} órdenes de combos` }}
        />
      </Card>
    </>
  );

  return (
    <div style={{ padding: 24, backgroundColor: '#f4f6f9', minHeight: '100vh' }}>
      <div style={{ marginBottom: 8 }}>
        <h2 style={{ margin: 0, fontWeight: 700, color: '#001529' }}>📊 Panel Principal</h2>
        <p style={{ color: '#666', margin: 0 }}>Estado operativo en tiempo real de la agencia.</p>
      </div>

      <Spin spinning={loading}>
        <Tabs
          defaultActiveKey="general"
          items={[
            { key: 'general', label: 'General', children: pestanaGeneral },
            { key: 'paquetes', label: '📦 Paquetes', children: pestanaPaquetes },
            { key: 'remesas', label: '💵 Remesas', children: pestanaRemesas },
            { key: 'combos', label: '🎁 Combos', children: pestanaCombos },
          ]}
        />
      </Spin>

      {/* Detalle de remesa (código clicable) */}
      <Modal
        title={`💵 Remesa ${remesaDetalle?.codigo || ''}`}
        open={!!remesaDetalle}
        onCancel={() => setRemesaDetalle(null)}
        footer={<Button onClick={() => setRemesaDetalle(null)}>Cerrar</Button>}
      >
        {remesaDetalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_ESTADO_REMESA[remesaDetalle.estado]}>
                {NOMBRE_ESTADO_REMESA[remesaDetalle.estado] || remesaDetalle.estado}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Cliente">{remesaDetalle.cliente?.nombre_completo}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{remesaDetalle.destinatario?.nombre_completo}</Descriptions.Item>
            <Descriptions.Item label="Domicilio">
              {remesaDetalle.destinatario?.domicilio_exacto}, {remesaDetalle.destinatario?.reparto_display || remesaDetalle.destinatario?.municipio_display || ''}
            </Descriptions.Item>
            <Descriptions.Item label="Monto">${Number(remesaDetalle.monto_usd || 0).toFixed(2)}</Descriptions.Item>
            {remesaDetalle.moneda_entrega === 'mn' && remesaDetalle.monto_entregado_mn && (
              <Descriptions.Item label="Entrega en MN">
                <strong>{Number(remesaDetalle.monto_entregado_mn).toLocaleString('es-ES')} CUP</strong>
                {remesaDetalle.tasa_toque ? ` (tasa elToque: ${Number(remesaDetalle.tasa_toque).toLocaleString('es-ES')})` : ''}
              </Descriptions.Item>
            )}
            {remesaDetalle.fecha_entrega && (
              <Descriptions.Item label="Entregada">{fmtFechaHora(remesaDetalle.fecha_entrega) || '—'}</Descriptions.Item>
            )}
            {remesaDetalle.foto_entrega && (
              <Descriptions.Item label="Constancia">
                {/* urlMedia: el backend devuelve ruta /media/... relativa */}
                <Image src={urlMedia(remesaDetalle.foto_entrega)} alt="Constancia" style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 8 }} />
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>

      {/* Detalle de orden de combo (código clicable) */}
      <Modal
        title={`🎁 Combo ${comboDetalle?.combo?.nombre || ''} (${comboDetalle?.codigo || ''})`}
        open={!!comboDetalle}
        onCancel={() => setComboDetalle(null)}
        footer={<Button onClick={() => setComboDetalle(null)}>Cerrar</Button>}
      >
        {comboDetalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_ESTADO_COMBO[comboDetalle.estado]}>
                {NOMBRE_ESTADO_COMBO[comboDetalle.estado] || comboDetalle.estado}
              </Tag>
            </Descriptions.Item>
            {comboDetalle.combo?.items?.length > 0 && (
              <Descriptions.Item label="Productos">
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {comboDetalle.combo.items.map((i) => (
                    <span key={i.id ?? i.nombre}>
                      <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 6 }} />
                      {i.cantidad} {i.unidad === 'u' ? '' : `${(i.unidad_display || i.unidad).split(' (')[0]} de `}{i.nombre}
                    </span>
                  ))}
                </div>
              </Descriptions.Item>
            )}
            <Descriptions.Item label="Cliente">{comboDetalle.cliente?.nombre_completo}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{comboDetalle.destinatario?.nombre_completo}</Descriptions.Item>
            <Descriptions.Item label="Domicilio">
              {comboDetalle.destinatario?.domicilio_exacto}, {comboDetalle.destinatario?.reparto_display || comboDetalle.destinatario?.municipio_display || ''}
            </Descriptions.Item>
            {comboDetalle.costo_compra_usd != null && (
              <Descriptions.Item label="Costo en Cuba">${Number(comboDetalle.costo_compra_usd).toFixed(2)}</Descriptions.Item>
            )}
            {comboDetalle.fecha_entrega && (
              <Descriptions.Item label="Entregado">{fmtFechaHora(comboDetalle.fecha_entrega) || '—'}</Descriptions.Item>
            )}
            {comboDetalle.foto_entrega && (
              <Descriptions.Item label="Constancia">
                <Image src={urlMedia(comboDetalle.foto_entrega)} alt="Constancia" style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 8 }} />
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>
    </div>
  );
};

export default Dashboard;
