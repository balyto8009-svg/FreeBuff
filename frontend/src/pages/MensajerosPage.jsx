/**
 * frontend/src/pages/MensajerosPage.jsx
 * Ubicación: Miami305/frontend/src/pages/MensajerosPage.jsx
 *
 * DESCRIPCIÓN:
 * Dashboard de estadísticas de los mensajeros (solo gerencia):
 *  - Tarjetas resumen: total de entregas, entregas de hoy, mensajeros
 *    activos y promedio de entregas por mensajero.
 *  - Ranking de mensajeros por cantidad de entregas, con su ruta preferida
 *    (reparto donde más entregó), repartos cubiertos y última entrega.
 *  - Entregas por reparto (todo el equipo) y serie de los últimos 15 días,
 *    con detalle de las entregas de cualquier día concreto. La card de la
 *    serie muestra además el acumulado del mes en curso comparado con el
 *    mismo periodo (día 1 → hoy) del mes anterior. Al pasar el ratón por
 *    una barra de la serie se muestra el desglose de ese día por mensajero,
 *    con los mismos colores que el modal mensual.
 *  - Modal de resumen mensual (día por día) por mensajero, con selector de
 *    mes (por defecto el actual; solo meses con registros).
 * Filtros por rango de fechas (desde - hasta).
 */
import { useEffect, useState, useCallback } from 'react';
import dayjs from 'dayjs';
import {
  Card, Row, Col, Statistic, Table, Tag, Avatar, DatePicker, Space, Button,
  Empty, Spin, message, Typography, Progress, List, Modal, Tooltip,
} from 'antd';
import {
  TeamOutlined, CheckCircleOutlined, ThunderboltOutlined, ReloadOutlined,
  UserOutlined, CrownOutlined, EnvironmentOutlined, CalendarOutlined,
  GiftOutlined, DollarOutlined, EyeOutlined,
  ArrowUpOutlined, ArrowDownOutlined,
} from '@ant-design/icons';
import { getEstadisticasMensajeros } from '../api/apiService';
import { EncabezadoPagina, MARCA, GRADIENTE_AGUA } from '../brand/Brand';
import { fmtFechaHora } from '../utils/fechas';

const { Text } = Typography;
const { RangePicker } = DatePicker;

const COLOR_ROL = {
  mensajero: 'geekblue',
  holguin: 'green',
  empleado: 'blue',
  admin: 'red',
  supervisor: 'gold',
};

const COLOR_MODULO = { paquete: 'blue', remesa: 'green', combo: 'purple' };
const NOMBRE_MODULO = { paquete: 'Paquete', remesa: 'Remesa', combo: 'Combo' };

const MensajerosPage = () => {
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [rango, setRango] = useState(null);
  // Modal de resumen mensual (día por día) por mensajero
  const [resumenAbierto, setResumenAbierto] = useState(false);
  // Mes mostrado en el modal mensual (dayjs o null = mes actual devuelto)
  const [mesModal, setMesModal] = useState(null);
  // Modal de entregas de un día concreto de la serie
  const [diaModal, setDiaModal] = useState(null);
  const [entregasDia, setEntregasDia] = useState([]);
  const [cargandoDia, setCargandoDia] = useState(false);

  const cargar = useCallback(async (r = rango, extra = {}) => {
    setCargando(true);
    try {
      const params = { ...extra };
      if (r?.[0]) params.desde = r[0].format('YYYY-MM-DD');
      if (r?.[1]) params.hasta = r[1].format('YYYY-MM-DD');
      const res = await getEstadisticasMensajeros(params);
      setDatos(res);
    } catch (err) {
      console.error(err);
      message.error('No se pudieron cargar las estadísticas de mensajeros');
    } finally {
      setCargando(false);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { cargar(); }, [cargar]);

  // Abre el modal mensual; por defecto el mes actual. Si la carga vigente
  // corresponde a otro mes (por una consulta anterior), vuelve al actual.
  const abrirModalResumen = () => {
    setMesModal(null);
    setResumenAbierto(true);
    if (datos?.mes_consultado && datos?.mes_actual
        && datos.mes_consultado !== datos.mes_actual) {
      cargar(rango);
    }
  };

  // Cambia el mes del modal (solo meses con registros, que valida el backend)
  const cambiarMesModal = (m) => {
    setMesModal(m);
    if (m) cargar(rango, { mes: m.format('YYYY-MM') });
  };

  // Modal de entregas de un día: pide el detalle al backend (?fecha=)
  const cargarDia = async (fechaIso) => {
    setDiaModal(dayjs(fechaIso));
    setEntregasDia([]);
    setCargandoDia(true);
    try {
      const res = await getEstadisticasMensajeros(
        rango?.[0] ? { desde: rango[0].format('YYYY-MM-DD'), hasta: rango[1]?.format('YYYY-MM-DD'), fecha: fechaIso }
          : { fecha: fechaIso },
      );
      setEntregasDia(res.entregas_del_dia || []);
    } catch (err) {
      console.error(err);
      message.error('No se pudo cargar el detalle del día');
      setDiaModal(null);
    } finally {
      setCargandoDia(false);
    }
  };

  const cerrarModalDia = () => {
    setDiaModal(null);
    setEntregasDia([]);
  };

  // Días de la serie con al menos una entrega
  const diasConEntregas = (datos?.por_dia || []).filter((d) => d.total > 0).map((d) => d.fecha);

  const maxTotal = datos?.ranking?.[0]?.total || 1;

  const columnasRanking = [
    {
      title: '#', key: 'pos', width: 50,
      render: (_, __, i) => (
        i === 0
          ? <CrownOutlined style={{ color: '#faad14', fontSize: 18 }} />
          : <Text type="secondary">{i + 1}</Text>
      ),
    },
    {
      title: 'Mensajero', key: 'mensajero',
      render: (_, r) => (
        <Space>
          <Avatar
            style={{ backgroundColor: GRADIENTE_AGUA, color: '#fff' }}
            icon={<UserOutlined />}
          >
            {r.nombre?.[0]?.toUpperCase()}
          </Avatar>
          <div>
            <div><strong>{r.nombre}</strong></div>
            <Text type="secondary" style={{ fontSize: 12 }}>@{r.username}</Text>
          </div>
          <Tag color={COLOR_ROL[r.rol] || 'default'} style={{ marginLeft: 6 }}>
            {r.rol === 'mensajero' ? 'Mensajero' : r.rol}
          </Tag>
        </Space>
      ),
    },
    {
      title: 'Entregas', dataIndex: 'total', key: 'total', width: 220,
      sorter: (a, b) => a.total - b.total,
      render: (t) => (
        <div style={{ minWidth: 160 }}>
          <Progress
            percent={Math.round((t / maxTotal) * 100)}
            showInfo={false}
            strokeColor={{ from: MARCA.turquesa, to: MARCA.azulStereo }}
            size={['100%', 10]}
            style={{ marginBottom: 2 }}
          />
          <Text strong style={{ fontSize: 16 }}>{t}</Text>
        </div>
      ),
    },
    {
      title: 'Ruta preferida', key: 'ruta',
      render: (_, r) => (
        r.ruta_preferida && r.ruta_preferida !== '—' ? (
          <Tag icon={<EnvironmentOutlined />} color="volcano">
            {r.ruta_preferida} ({r.ruta_preferida_cantidad})
          </Tag>
        ) : '—'
      ),
    },
    {
      title: 'Repartos cubiertos', dataIndex: 'cantidad_repartos', key: 'repartos',
      width: 130, align: 'center',
      render: (n) => <Tag color="geekblue">{n}</Tag>,
    },
    {
      title: 'Última entrega', key: 'ultima', width: 160,
      render: (_, r) => (r.ultima_entrega
        ? fmtFechaHora(r.ultima_entrega)
        : '—'),
    },
  ];

  const columnasReparto = [
    {
      title: 'Reparto', key: 'reparto',
      render: (_, r) => <strong><EnvironmentOutlined /> {r.nombre}</strong>,
    },
    {
      title: 'Entregas', dataIndex: 'total', key: 'total', width: 260,
      render: (t) => {
        const max = datos?.por_reparto?.[0]?.total || 1;
        return (
          <div style={{ minWidth: 180 }}>
            <Progress
              percent={Math.round((t / max) * 100)}
              showInfo={false}
              strokeColor={MARCA.coral}
              size={['100%', 10]}
              style={{ marginBottom: 2 }}
            />
            <Text strong>{t}</Text>
          </div>
        );
      },
    },
  ];

  const maxDia = Math.max(1, ...(datos?.por_dia || []).map(d => d.total));

  // --- Resumen mensual: gráfico de barras VERTICALES, una barra por día,
  //     segmentada por mensajero con un color distinto para cada uno ---
  const PALETA_MENSAJEROS = [
    '#1890ff', '#52c41a', '#fa8c16', '#eb2f96', '#722ed1',
    '#13c2c2', '#f5222d', '#2f54eb', '#a0d911', '#faad14',
  ];
  const colorMensajero = {};
  (datos?.resumen_mensual || []).forEach((m, i) => {
    colorMensajero[m.id] = PALETA_MENSAJEROS[i % PALETA_MENSAJEROS.length];
  });
  // Color de cada mensajero para la serie de 15 días: reutiliza el del
  // modal mensual y asigna el siguiente de la paleta a los que solo
  // aparecen en la serie (así un mismo mensajero conserva su color)
  const colorGlobal = { ...colorMensajero };
  let siguienteColor = (datos?.resumen_mensual || []).length;
  const colorDe = (id) => {
    if (!colorGlobal[id]) {
      colorGlobal[id] = PALETA_MENSAJEROS[siguienteColor % PALETA_MENSAJEROS.length];
      siguienteColor += 1;
    }
    return colorGlobal[id];
  };
  const diasMes = (datos?.resumen_mensual?.[0]?.por_dia || []).map(d => d.fecha);
  const totalMesPorDia = diasMes.map((_, idx) =>
    (datos?.resumen_mensual || []).reduce((acc, m) => acc + (m.por_dia?.[idx]?.total || 0), 0));
  const maxDiaMes = Math.max(1, ...totalMesPorDia);
  const diaCorto = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('es-ES', { day: '2-digit', month: '2-digit' });
  const fmtMes = (mesIso) => (mesIso
    ? new Date(`${mesIso}-01T12:00:00`).toLocaleDateString('es-ES', { month: 'long', year: 'numeric' })
    : '');
  const mesCons = datos?.mes_consultado || null;
  // Acumulado del mes en curso vs mismo periodo del mes anterior
  // (lo calcula el backend en comparativa_mes; días de calendario)
  const comp = datos?.comparativa_mes || null;
  const compVisible = !!comp
    && (comp.total_mes_curso > 0 || comp.total_mes_anterior > 0);
  const conteoDia = {
    paquete: entregasDia.filter((e) => e.modulo === 'paquete').length,
    remesa: entregasDia.filter((e) => e.modulo === 'remesa').length,
    combo: entregasDia.filter((e) => e.modulo === 'combo').length,
  };

  return (
    <div style={{ padding: 24, minHeight: '100vh' }}>
      <EncabezadoPagina
        icono="🛵"
        titulo="Estadísticas de Mensajeros"
        subtitulo="Desempeño del equipo de entregas: volumen por mensajero, rutas preferidas y repartos cubiertos."
      />

      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
        <Space>
          <RangePicker
            value={rango}
            onChange={(r) => { setRango(r); cargar(r); }}
            placeholder={['Desde', 'Hasta']}
            format="DD/MM/YYYY"
            allowEmpty={[true, true]}
          />
          <Button icon={<ReloadOutlined />} onClick={() => cargar()}>Actualizar</Button>
        </Space>
        {cargando && <Spin />}
      </div>

      {/* TARJETAS RESUMEN */}
      <Row gutter={[16, 16]}>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Total de entregas"
              value={datos?.total_entregas ?? 0}
              prefix={<CheckCircleOutlined style={{ color: MARCA.turquesa }} />}
            />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Entregas de hoy"
              value={datos?.entregas_hoy ?? 0}
              prefix={<CalendarOutlined style={{ color: MARCA.coral }} />}
            />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Mensajeros activos"
              value={datos?.mensajeros_activos ?? 0}
              prefix={<TeamOutlined style={{ color: MARCA.azulStereo }} />}
            />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Promedio por mensajero"
              value={datos?.promedio_por_mensajero ?? 0}
              precision={1}
              prefix={<ThunderboltOutlined style={{ color: MARCA.ambar }} />}
            />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Entregas de paquetes"
              value={datos?.entregas_paquetes ?? 0}
              prefix={<CheckCircleOutlined style={{ color: MARCA.azulStereo }} />}
            />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Entregas de remesas"
              value={datos?.entregas_remesas ?? 0}
              prefix={<DollarOutlined style={{ color: MARCA.coral }} />}
            />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small" style={{ borderRadius: 12 }}>
            <Statistic
              title="Entregas de combos"
              value={datos?.entregas_combos ?? 0}
              prefix={<GiftOutlined style={{ color: '#722ed1' }} />}
            />
          </Card>
        </Col>
      </Row>

      {/* RANKING DE MENSAJEROS */}
      <Card
        title="🏆 Ranking de mensajeros por entregas"
        style={{ marginTop: 16, borderRadius: 12 }}
        styles={{ body: { paddingTop: 8 } }}
      >
        {(!datos?.ranking || datos.ranking.length === 0) ? (
          <Empty
            description="Aún no hay entregas registradas por el personal"
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            style={{ padding: 24 }}
          />
        ) : (
          <Table
            rowKey="id"
            columns={columnasRanking}
            dataSource={datos.ranking}
            pagination={false}
            size="middle"
          />
        )}
      </Card>

      <Row gutter={16} style={{ marginTop: 16 }}>
        {/* ENTREGAS POR REPARTO */}
        <Col xs={24} lg={12}>
          <Card title="📍 Entregas por reparto (equipo completo)" style={{ borderRadius: 12 }} styles={{ body: { paddingTop: 8 } }}>
            {(!datos?.por_reparto || datos.por_reparto.length === 0) ? (
              <Empty description="Sin datos por reparto" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            ) : (
              <Table
                rowKey="codigo"
                columns={columnasReparto}
                dataSource={datos.por_reparto}
                pagination={false}
                size="small"
              />
            )}
          </Card>
        </Col>      {/* SERIE DIARIA (título clicable → resumen mensual día por día) */}
      <Col xs={24} lg={12}>
          <Card
            title={
              <>
                <Tooltip title="Clic para ver el resumen mensual de entregas por mensajero, día por día">
                  <span
                    onClick={abrirModalResumen}
                    style={{ cursor: 'pointer', userSelect: 'none' }}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => { if (e.key === 'Enter') abrirModalResumen(); }}
                  >
                    📅 Entregas de los últimos 15 días
                  </span>
                </Tooltip>
                <span style={{ fontWeight: 400 }}> — haz clic en un día para ver sus entregas</span>
              </>
            }
            style={{ borderRadius: 12 }}
            styles={{ body: { paddingTop: 8 } }}
          >
            {/* ACUMULADO DEL MES EN CURSO vs MES ANTERIOR (mismo periodo) */}
            {compVisible && (
              <div style={{
                display: 'flex', flexWrap: 'wrap', alignItems: 'center',
                gap: 16, padding: '10px 12px', marginBottom: 4,
                background: 'linear-gradient(180deg, rgba(24,144,255,0.07), rgba(24,144,255,0.02))',
                border: '1px solid #e6f4ff', borderRadius: 10,
              }}>
                {/* Mes en curso */}
                <div>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    Acumulado del mes en curso
                  </Text>
                  <div style={{ display: 'flex', alignItems: 'baseline', gap: 6 }}>
                    <Text strong style={{ fontSize: 24, color: MARCA.azulStereo }}>
                      {comp.total_mes_curso}
                    </Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {fmtMes(comp.mes_curso)}
                    </Text>
                  </div>
                  <Text type="secondary" style={{ fontSize: 11 }}>Día 1 → hoy</Text>
                </div>

                <div style={{ width: 1, alignSelf: 'stretch', background: '#d9d9d9' }} />

                {/* Mes anterior, mismo periodo (día 1 → mismo día) */}
                <div>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    Mismo periodo del mes anterior
                  </Text>
                  <div style={{ display: 'flex', alignItems: 'baseline', gap: 6 }}>
                    <Text strong style={{ fontSize: 24 }}>{comp.total_mes_anterior}</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {fmtMes(comp.mes_anterior)}
                    </Text>
                  </div>
                  <Text type="secondary" style={{ fontSize: 11 }}>
                    Día 1 → {diaCorto(comp.fin_periodo_anterior)}
                  </Text>
                </div>

                {/* Diferencia vs el mes anterior */}
                <div style={{ marginLeft: 'auto', textAlign: 'right' }}>
                  <Tag
                    icon={comp.diferencia > 0 ? <ArrowUpOutlined />
                      : comp.diferencia < 0 ? <ArrowDownOutlined /> : undefined}
                    color={comp.diferencia > 0 ? 'green'
                      : comp.diferencia < 0 ? 'red' : 'default'}
                    style={{ marginInlineEnd: 0 }}
                  >
                    {comp.diferencia > 0 ? '+' : ''}{comp.diferencia}
                    {comp.porcentaje !== null
                      ? ` (${comp.diferencia > 0 ? '+' : ''}${comp.porcentaje} %)` : ''}
                  </Tag>
                  <div>
                    <Text type="secondary" style={{ fontSize: 11 }}>
                      {comp.porcentaje !== null
                        ? `vs mismo periodo de ${fmtMes(comp.mes_anterior)}`
                        : 'el mes anterior no tenía entregas en ese periodo'}
                    </Text>
                  </div>
                </div>
              </div>
            )}
            {(!datos?.por_dia || datos.por_dia.length === 0) ? (
              <Empty description="Sin datos" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            ) : (
              <>
                {diasConEntregas.length > 0 && (
                  <div style={{ display: 'flex', justifyContent: 'flex-end', padding: '8px 4px 0' }}>
                    <DatePicker
                      value={null}
                      onChange={(d) => d && cargarDia(d.format('YYYY-MM-DD'))}
                      placeholder="Ver entregas de un día"
                      format="DD/MM/YYYY"
                      disabledDate={(d) => !diasConEntregas.some((f) => d.isSame(f, 'day'))}
                      suffixIcon={<EyeOutlined />}
                      allowClear={false}
                      style={{ width: 210 }}
                    />
                  </div>
                )}
                <div style={{ display: 'flex', alignItems: 'flex-end', gap: 6, padding: '12px 4px 0' }}>
                  {datos.por_dia.map((d) => (
                    <Tooltip
                      key={d.fecha}
                      placement="top"
                      title={
                        <div style={{ fontSize: 12 }}>
                          <div style={{ fontWeight: 700, marginBottom: 4 }}>
                            {diaCorto(d.fecha)} — {d.total} entrega{d.total === 1 ? '' : 's'}
                          </div>
                          {(d.por_mensajero || []).map((m) => (
                            <div
                              key={m.id}
                              style={{ display: 'flex', alignItems: 'center', gap: 6 }}
                            >
                              <span style={{
                                width: 10, height: 10, borderRadius: 3,
                                background: colorDe(m.id), display: 'inline-block',
                              }} />
                              <span>{m.nombre}</span>
                              <span style={{ marginLeft: 'auto', fontWeight: 700 }}>
                                {m.total}
                              </span>
                            </div>
                          ))}
                          {d.total > 0 && (
                            <div style={{ marginTop: 4, opacity: 0.75 }}>
                              Clic para ver el detalle del día
                            </div>
                          )}
                        </div>
                      }
                    >
                      <div
                        onClick={d.total > 0 ? () => cargarDia(d.fecha) : undefined}
                        style={{
                          flex: 1,
                          ...(d.total > 0 ? { cursor: 'pointer' } : {}),
                          display: 'flex', flexDirection: 'column',
                          alignItems: 'center', justifyContent: 'flex-end',
                        }}
                      >
                        {/* Cantidad de entregas ENCIMA de la barra */}
                        <span style={{ fontSize: 12, fontWeight: 700, color: MARCA.azulStereo, marginBottom: 2 }}>
                          {d.total}
                        </span>
                        <div style={{
                          width: '100%',
                          height: `${Math.max(4, (d.total / maxDia) * 150)}px`,
                          background: d.total > 0
                            ? `linear-gradient(180deg, ${MARCA.turquesa}, ${MARCA.azulStereo})`
                            : MARCA.coral,
                          borderRadius: '6px 6px 0 0',
                          minHeight: 4,
                        }} />
                        {/* Día DEBAJO de la barra */}
                        <span style={{ fontSize: 11, color: '#666', marginTop: 4, whiteSpace: 'nowrap' }}>
                          {diaCorto(d.fecha)}
                        </span>
                      </div>
                    </Tooltip>
                  ))}
                </div>
                {/* Leyenda del gráfico */}
                <div style={{
                  display: 'flex', gap: 18, flexWrap: 'wrap', alignItems: 'center',
                  marginTop: 10, padding: '6px 4px 0', borderTop: '1px solid #f0f0f0',
                  fontSize: 12,
                }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{
                      width: 14, height: 14, borderRadius: 4,
                      background: `linear-gradient(180deg, ${MARCA.turquesa}, ${MARCA.azulStereo})`,
                      display: 'inline-block',
                    }} />
                    Entregas por día
                  </span>
                  <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ width: 14, height: 4, borderRadius: 2, background: MARCA.coral, display: 'inline-block' }} />
                    Días sin entregas (barra mínima)
                  </span>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    El día aparece debajo de cada barra y la cantidad de entregas encima. Haz clic en un día (o usa el selector) para ver sus entregas.
                  </Text>
                </div>
              </>
            )}
          </Card>
        </Col>
      </Row>

      {/* DETALLE: repartos cubiertos por cada mensajero */}
      {datos?.ranking?.some(r => r.repartos?.length > 0) && (
        <Card
          title="🧭 Desglose por mensajero y reparto"
          style={{ marginTop: 16, borderRadius: 12 }}
        >
          <List
            grid={{ gutter: 16, column: 2, xs: 1, sm: 1, md: 2 }}
            dataSource={datos.ranking.filter(r => r.repartos?.length > 0)}
            renderItem={(r) => (
              <List.Item>
                <Card size="small" style={{ borderRadius: 10 }}>
                  <Space style={{ marginBottom: 8 }}>
                    <Avatar style={{ backgroundColor: MARCA.azulStereo }} icon={<UserOutlined />} />
                    <div>
                      <Text strong>{r.nombre}</Text>
                      <div><Text type="secondary" style={{ fontSize: 12 }}>{r.total} entregas</Text></div>
                    </div>
                  </Space>
                  {r.repartos.map(rep => (
                    <div key={rep.codigo} style={{ display: 'flex', justifyContent: 'space-between', padding: '2px 0' }}>
                      <Text style={{ fontSize: 12 }}><EnvironmentOutlined /> {rep.nombre}</Text>
                      <Tag color="cyan">{rep.cantidad}</Tag>
                    </div>
                  ))}
                </Card>
              </List.Item>
            )}
          />
        </Card>
      )}
      {/* MODAL: RESUMEN MENSUAL DÍA POR DÍA POR MENSAJERO */}
      <Modal
        title={`🗓️ Resumen mensual de entregas por mensajero — ${mesCons ? fmtMes(mesCons) : (datos?.mes_actual || '')}`}
        open={resumenAbierto}
        onCancel={() => setResumenAbierto(false)}
        footer={[
          <Button key="cerrar" onClick={() => setResumenAbierto(false)}>Cerrar</Button>,
        ]}
        width={860}
      >
        {/* Selector de mes: el actual por defecto; solo meses con registros */}
        <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 10, marginBottom: 12 }}>
          {cargando && <Spin size="small" />}
          <DatePicker.MonthPicker
            value={mesModal || (mesCons ? dayjs(`${mesCons}-01`) : null)}
            onChange={cambiarMesModal}
            format="MMMM YYYY"
            placeholder="Seleccionar mes"
            allowClear={false}
            disabledDate={(d) => {
              const mesIso = d.format('YYYY-MM');
              if (mesIso === (datos?.mes_actual || '')) return false;
              return !(datos?.meses_con_registros || []).includes(mesIso);
            }}
            style={{ width: 190 }}
          />
        </div>
        {(!datos?.resumen_mensual || datos.resumen_mensual.length === 0) ? (
          <Empty description="Sin entregas registradas este mes" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <>
            {/* Gráfico de barras VERTICALES: días en horizontal, cantidad de
                entregas en vertical y un color distinto por mensajero */}
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 4, padding: '8px 4px 0', overflowX: 'auto' }}>
              {diasMes.map((fecha, idx) => {
                const totalDia = totalMesPorDia[idx] || 0;
                return (
                  <div
                    key={fecha}
                    title={`${diaCorto(fecha)}: ${totalDia} entrega${totalDia === 1 ? '' : 's'}`}
                    style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', minWidth: 24 }}
                  >
                    <span style={{ fontSize: 10, fontWeight: 700, color: '#555' }}>{totalDia || ''}</span>
                    <div style={{
                      width: 18,
                      height: `${Math.max(4, (totalDia / maxDiaMes) * 170)}px`,
                      display: 'flex', flexDirection: 'column-reverse',
                      borderRadius: '4px 4px 0 0', overflow: 'hidden',
                    }}>
                      {datos.resumen_mensual.map((m) => {
                        const t = m.por_dia?.[idx]?.total || 0;
                        if (!t) return null;
                        return (
                          <div
                            key={m.id}
                            title={`${m.nombre}: ${t}`}
                            style={{ height: `${(t / (totalDia || 1)) * 100}%`, background: colorMensajero[m.id] }}
                          />
                        );
                      })}
                    </div>
                    <span style={{ fontSize: 10, color: '#888', marginTop: 2 }}>{fecha.slice(8, 10)}</span>
                  </div>
                );
              })}
            </div>

            {/* Leyenda: un color por mensajero */}
            <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', marginTop: 14, paddingTop: 10, borderTop: '1px solid #f0f0f0' }}>
              {datos.resumen_mensual.map((m) => (
                <span key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
                  <span style={{ width: 14, height: 14, borderRadius: 4, background: colorMensajero[m.id], display: 'inline-block' }} />
                  {m.nombre} <Text type="secondary">({m.total_mes})</Text>
                </span>
              ))}
            </div>

            {/* Totales por mensajero */}
            <Table
              style={{ marginTop: 16 }}
              size="small"
              pagination={false}
              rowKey="id"
              dataSource={datos.resumen_mensual}
              columns={[
                {
                  title: 'Mensajero', dataIndex: 'nombre', key: 'nombre',
                  render: (t, m) => (
                    <Space>
                      <span style={{ width: 12, height: 12, borderRadius: 3, background: colorMensajero[m.id], display: 'inline-block' }} />
                      <strong>{t}</strong> <Text type="secondary" style={{ fontSize: 12 }}>@{m.username}</Text>
                    </Space>
                  ),
                },
                {
                  title: 'Entregas en el mes', dataIndex: 'total_mes', key: 'total_mes', width: 180, align: 'center',
                  render: (t) => <Tag color="green">{t}</Tag>,
                },
              ]}
            />
          </>
        )}
      </Modal>

      {/* MODAL: entregas de un día concreto de la serie de 15 días */}
      <Modal
        title={`📦 Entregas del ${diaModal ? diaModal.format('DD/MM/YYYY') : ''}`}
        open={!!diaModal}
        onCancel={cerrarModalDia}
        footer={[
          <Button key="cerrar" onClick={cerrarModalDia}>Cerrar</Button>,
        ]}
        width={620}
      >
        {cargandoDia ? (
          <div style={{ textAlign: 'center', padding: 24 }}><Spin /></div>
        ) : (
          <>
            {entregasDia.length === 0 ? (
              <Empty description="Sin entregas ese día" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            ) : (
              <>
                <div style={{ marginBottom: 8 }}>
                  <Tag color="cyan">{entregasDia.length} entrega{entregasDia.length === 1 ? '' : 's'}</Tag>
                  {conteoDia.paquete > 0 && <Tag color="blue">{conteoDia.paquete} paquete{conteoDia.paquete === 1 ? '' : 's'}</Tag>}
                  {conteoDia.remesa > 0 && <Tag color="green">{conteoDia.remesa} remesa{conteoDia.remesa === 1 ? '' : 's'}</Tag>}
                  {conteoDia.combo > 0 && <Tag color="purple">{conteoDia.combo} combo{conteoDia.combo === 1 ? '' : 's'}</Tag>}
                </div>
                <Table
                  rowKey={(e) => `${e.modulo}-${e.codigo}`}
                  size="small"
                  pagination={false}
                  dataSource={entregasDia}
                  columns={[
                    {
                      title: 'Módulo', dataIndex: 'modulo', key: 'modulo', width: 100,
                      render: (mo) => (
                        <Tag color={COLOR_MODULO[mo] || 'default'}>{NOMBRE_MODULO[mo] || mo}</Tag>
                      ),
                    },
                    {
                      title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 150,
                      render: (c) => <Text code style={{ fontSize: 12 }}>{c}</Text>,
                    },
                    { title: 'Destinatario', dataIndex: 'destinatario', key: 'destinatario' },
                    { title: 'Mensajero', dataIndex: 'mensajero', key: 'mensajero', width: 150 },
                    { title: 'Hora', dataIndex: 'hora', key: 'hora', width: 70, align: 'center' },
                  ]}
                />
              </>
            )}
          </>
        )}
      </Modal>
    </div>
  )
};

export default MensajerosPage;
