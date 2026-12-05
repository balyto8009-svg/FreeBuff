/**
 * frontend/src/pages/RegistrosPage.jsx
 * Ubicación: Miami305/frontend/src/pages/RegistrosPage.jsx
 *
 * Página de Registros: bitácora con el historial de cambios de estado de los
 * paquetes (quién, cuándo y por qué) y las entregas realizadas en Holguín.
 *
 * Mejoras:
 *  - Filtro por "Entregado por" (usuario) en la pestaña de entregas.
 *  - El personal de destino y los mensajeros solo ven las ENTREGAS.
 */
import { useEffect, useMemo, useState } from 'react';
import { Table, Card, Tabs, Tag, Input, Space, Select, Empty, message, Typography, Button, Modal, Image, Descriptions } from 'antd';
import { ReloadOutlined, CameraOutlined, GiftOutlined, SearchOutlined } from '@ant-design/icons';
import { getRegistros, getRegistrosEntregas, getRemesas, getOrdenesCombos, getTasaToque } from '../api/apiService';
import MontoRemesa from '../components/common/MontoRemesa';
import { CodigoPaquete, CodigoClicable } from '../components/common/DetallePaqueteModal';
import { useAuth } from '../context/AuthContext';
import { EncabezadoPagina } from '../brand/Brand';
import { fmtFechaHora } from '../utils/fechas';
import { MEDIA_BASE, urlMedia } from '../config/media';

const { Text } = Typography;

const COLOR_ESTADO = {
  recibido: 'blue',
  consolidado: 'purple',
  en_transito: 'orange',
  en_cuba: 'cyan',
  entregado: 'green',
};

const NOMBRE_ESTADO_REMESA = {
  solicitada: 'Solicitada',
  pagada: 'Por Entregar',
  entregada: 'Entregada',
  cancelada: 'Cancelada',
};const COLOR_ESTADO_REMESA = {
  solicitada: 'gold',
  pagada: 'blue',
  entregada: 'green',
  cancelada: 'red',
};
const COLOR_ESTADO_COMBO = {
  solicitada: 'gold',
  pagada: 'blue',
  consolidada: 'purple',
  entregada_parcial: 'orange',
  entregada: 'green',
  cancelada: 'default',
};
const NOMBRE_ESTADO_COMBO = {
  solicitada: 'Solicitado',
  pagada: 'Pendiente de Compra',
  consolidada: 'Pendiente de Entrega',
  entregada_parcial: 'Entrega Parcial',
  entregada: 'Entregado',
  cancelada: 'Cancelado',
};
const ETIQUETA_MODULO = {
  paquete: { texto: '📦 Paquete', color: 'blue' },
  remesa: { texto: '💵 Remesa', color: 'gold' },
  combo: { texto: '🎁 Combo', color: 'purple' },
};

// Lista de estados para el filtro de la bitácora de cambios de estado
const OPCIONES_ESTADO = [
  { value: 'recibido', label: '📋 Recibido en Miami' },
  { value: 'consolidado', label: '📦 Consolidado en bulto' },
  { value: 'en_transito', label: '✈️ En tránsito aéreo' },
  { value: 'en_cuba', label: '🌴 Llegó a Cuba' },
  { value: 'entregado', label: '✅ Entregado al destinatario' },
];

const RegistrosPage = () => {
  const { permisos } = useAuth();
  // "Entregado por": dato operativo visible solo para el personal de destino
  // (holguin y mensajeros) y el superusuario
  const verEntregadoPor = !!permisos?.verEntregadoPor;

  // Todos los usuarios ven los cambios de estado (y también las entregas)
  const [tab, setTab] = useState('entregas');
  // Reorganización por módulos: pestañas externas General/Paquetes/Remesas/Combos
  const [modulo, setModulo] = useState('general');
  const [remesas, setRemesas] = useState([]);
  const [cargandoRemesas, setCargandoRemesas] = useState(false);
  // Tasa elToque para mostrar el monto en CUP de las remesas entregadas en MN
  const [tasaToque, setTasaToque] = useState('720');
  const [ordenesCombo, setOrdenesCombo] = useState([]);
  const [cargandoCombos, setCargandoCombos] = useState(false);
  const [remesaDetalle, setRemesaDetalle] = useState(null);
  const [comboDetalle, setComboDetalle] = useState(null);
  const [registros, setRegistros] = useState([]);
  const [entregas, setEntregas] = useState([]);
  const [cargandoEstados, setCargandoEstados] = useState(false);
  const [cargandoEntregas, setCargandoEntregas] = useState(false);
  const [estado, setEstado] = useState('');
  // "Entregado por" (lista de mensajeros/personal que han entregado) y
  // "Estado" (lista fija de estados) con Select
  const [entregadoPor, setEntregadoPor] = useState('');
  const [usuariosEntrega, setUsuariosEntrega] = useState([]);
  const [fotoViendo, setFotoViendo] = useState(null);   // foto estampada en modal interno
  // Buscador EN VIVO (filtra al escribir) por código, cliente o destinatario
  const [textoBusqueda, setTextoBusqueda] = useState('');

  // Carga de cambios de estado
  const cargarRegistros = async (e = estado) => {
    setCargandoEstados(true);
    try {
      const params = {};
      if (e) params.estado = e;
      const data = await getRegistros(params);
      setRegistros(Array.isArray(data) ? data : data.results || []);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar los registros de estados');
    } finally {
      setCargandoEstados(false);
    }
  };

  // Carga de remesas (pestañas Remesas y Registro General)
  const cargarRemesas = async () => {
    setCargandoRemesas(true);
    try {
      const params = { limite: 200 };
      const data = await getRemesas(params);
      setRemesas(data?.resultados || []);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar las remesas');
    } finally {
      setCargandoRemesas(false);
    }
  };

  // Carga de órdenes de combos (pestaña Combos y Registro General)
  const cargarCombos = async () => {
    setCargandoCombos(true);
    try {
      const params = { limite: 200 };
      const data = await getOrdenesCombos(params);
      setOrdenesCombo(data?.resultados || []);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar las órdenes de combos');
    } finally {
      setCargandoCombos(false);
    }
  };

  // Carga de entregas (con filtro por usuario)
  const cargarEntregas = async (u = entregadoPor) => {
    setCargandoEntregas(true);
    try {
      const params = {};
      if (u) params.usuario = u;
      const data = await getRegistrosEntregas(params);
      let lista = Array.isArray(data) ? data : data.results || [];
      // El backend añade al final un elemento { entregadores: [...] } con la
      // lista de usuarios que han entregado (para el Select)
      let opciones = [];
      if (Array.isArray(data)) {
        const ultimo = data[data.length - 1];
        if (ultimo && ultimo.entregadores) {
          opciones = ultimo.entregadores;
          lista = data.slice(0, -1);
        }
      }
      setEntregas(lista);
      if (opciones.length) setUsuariosEntrega(opciones);
      else if (!u) {
        const set = new Set(lista.map(x => x?.usuario?.username).filter(Boolean));
        setUsuariosEntrega([...set]);
      }
    } catch (err) {
      console.error(err);
      message.error('Error al cargar las entregas');
    } finally {
      setCargandoEntregas(false);
    }
  };

  // Tasa elToque vigente (para los montos CUP de las remesas, igual que Gestión)
  useEffect(() => {
    getTasaToque().then((d) => {
      if (d?.tasa) setTasaToque(String(d.tasa));
    }).catch(() => {});
  }, []);

  // Carga según la pestaña de módulo (y subpestaña de Paquetes) activa
  useEffect(() => {
    if (modulo === 'paquetes') {
      if (tab === 'estados') cargarRegistros();
      else cargarEntregas();
    } else if (modulo === 'remesas') {
      cargarRemesas();
    } else if (modulo === 'combos') {
      cargarCombos();
    } else if (modulo === 'general') {
      cargarRegistros();
      cargarEntregas();
      cargarRemesas();
      cargarCombos();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modulo, tab]);

  const columnasEstados = [
    {
      title: 'Fecha y hora',
      dataIndex: 'fecha',
      key: 'fecha',
      width: 180,
      render: (f) => (fmtFechaHora(f) || '—'),
    },
    {
      title: 'Paquete',
      key: 'paquete',
      render: (_, r) => <CodigoPaquete id={r?.paquete?.id} codigo={r?.paquete?.codigo_seguimiento}
        cliente={r?.paquete?.cliente} destinatario={r?.paquete?.destinatario}
        estado={r?.paquete?.estado_display} />,
    },
    {
      title: 'De',
      dataIndex: 'estado_anterior',
      key: 'estado_anterior',
      width: 130,
      render: (e) => (e ? <Tag color={COLOR_ESTADO[e] || 'default'}>{e}</Tag> : <Tag>inicio</Tag>),
    },
    {
      title: 'A',
      dataIndex: 'estado_nuevo',
      key: 'estado_nuevo',
      width: 130,
      render: (e) => <Tag color={COLOR_ESTADO[e] || 'default'}>{e}</Tag>,
    },
    {
      title: 'Observación',
      dataIndex: 'observacion',
      key: 'observacion',
      ellipsis: true,
    },
  ];

  const columnasEntregas = [
    {
      title: 'Fecha y hora',
      dataIndex: 'fecha',
      key: 'fecha',
      width: 180,
      render: (f) => (fmtFechaHora(f) || '—'),
    },
    {
      title: 'Paquete',
      key: 'paquete',
      render: (_, r) => <CodigoPaquete id={r?.paquete?.id} codigo={r?.paquete?.codigo_seguimiento}
        cliente={r?.paquete?.cliente} destinatario={r?.paquete?.destinatario}
        estado={r?.paquete?.estado_display} />,
    },
    {
      title: 'Destinatario',
      key: 'destinatario',
      render: (_, r) => r?.destinatario?.nombre_completo || '—',
    },
    {
      title: 'Reparto',
      key: 'reparto',
      render: (_, r) => r?.destinatario?.reparto_display || '—',
    },
    // "Entregado por" solo para holguin, mensajeros y superusuario (#solicitud)
    ...(verEntregadoPor ? [{
      title: 'Entregado por',
      key: 'usuario',
      render: (_, r) => r?.usuario?.username || '—',
    }] : []),
    {
      title: 'Constancia',
      key: 'foto',
      render: (_, r) => {
        if (!r?.foto_entrega) return '—';
        const url = r.foto_entrega.startsWith('http')
          ? r.foto_entrega
          : `${MEDIA_BASE}${r.foto_entrega}`;
        return (
          <a
            onClick={(e) => { e.preventDefault(); setFotoViendo(url); }}
            href={url}
          >
            <CameraOutlined /> Ver foto estampada
          </a>
        );
      },
    },
  ];

  const columnasRemesas = [
    { title: 'Fecha', dataIndex: 'fecha_creacion', key: 'fecha', width: 180,
      render: (f) => (fmtFechaHora(f) || '—') },
    { title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 140,
      render: (c, r) => (
        <CodigoClicable codigo={c}
          cliente={r.cliente?.nombre_completo}
          destinatario={r.destinatario?.nombre_completo}
          estado={NOMBRE_ESTADO_REMESA[r.estado] || r.estado_display || r.estado}
          onClick={() => setRemesaDetalle(r)} />
      ) },
    { title: 'Cliente', key: 'cliente', render: (_, r) => r.cliente?.nombre_completo || '—' },
    { title: 'Destinatario', key: 'dest', render: (_, r) => r.destinatario?.nombre_completo || '—' },
    { title: 'Monto', dataIndex: 'monto_usd', key: 'monto', width: 110, align: 'right',
      render: (_, r) => <MontoRemesa remesa={r} tasaToque={tasaToque} /> },
    { title: 'Estado', dataIndex: 'estado', key: 'estado', width: 220,
      render: (e) => <Tag color={COLOR_ESTADO_REMESA[e] || 'default'}>{NOMBRE_ESTADO_REMESA[e] || e}</Tag> },
  ];

  const columnasCombos = [
    { title: 'Fecha', dataIndex: 'fecha_creacion', key: 'fecha', width: 180,
      render: (f) => (fmtFechaHora(f) || '—') },
    { title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 140,
      render: (c, o) => (
        <CodigoClicable codigo={c}
          cliente={o.cliente?.nombre_completo}
          destinatario={o.destinatario?.nombre_completo}
          estado={NOMBRE_ESTADO_COMBO[o.estado] || o.estado_display || o.estado}
          onClick={() => setComboDetalle(o)} />
      ) },
    { title: 'Combo', key: 'combo', render: (_, o) => o.combo?.nombre_display || o.combo?.nombre || '—' },
    { title: 'Cliente', key: 'cliente', render: (_, o) => o.cliente?.nombre_completo || '—' },
    { title: 'Destinatario', key: 'dest', render: (_, o) => o.destinatario?.nombre_completo || '—' },
    { title: 'Estado', dataIndex: 'estado', key: 'estado', width: 220,
      render: (e) => <Tag color={COLOR_ESTADO_COMBO[e] || 'default'}>{NOMBRE_ESTADO_COMBO[e] || e}</Tag> },
  ];

  // Columna de constancia fotográfica estampada (sub-pestaña Entregas de
  // Remesas y Combos, igual que en las entregas de paquetes)
  const colConstancia = {
    title: 'Constancia',
    key: 'foto',
    render: (_, r) => {
      if (!r?.foto_entrega) return '—';
      const url = r.foto_entrega.startsWith('http')
        ? r.foto_entrega
        : `${MEDIA_BASE}${r.foto_entrega}`;
      return (
        <a onClick={(e) => { e.preventDefault(); setFotoViendo(url); }} href={url}>
          <CameraOutlined /> Ver foto estampada
        </a>
      );
    },
  };
  const columnasRemesasEntregas = [...columnasRemesas, colConstancia];
  const columnasCombosEntregas = [...columnasCombos, colConstancia];

  const columnasGeneral = [
    { title: 'Fecha', dataIndex: 'fecha', key: 'fecha', width: 180,
      render: (f) => (fmtFechaHora(f) || '—') },
    { title: 'Módulo', dataIndex: 'modulo', key: 'modulo', width: 110,
      render: (m) => {
        const info = ETIQUETA_MODULO[m] || { texto: m, color: 'default' };
        return <Tag color={info.color}>{info.texto}</Tag>;
      } },
    { title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 150,
      render: (c, r) => {
        if (r.modulo === 'paquete') {
          return <CodigoPaquete id={r.paqueteId} codigo={c}
            cliente={r.cliente} destinatario={r.destinatario} estado={r.estado} />;
        }
        // Remesas y combos también clicables: abren su detalle (mismo estilo)
        const ref = r.modulo === 'remesa' ? r.remesaRef : r.comboRef;
        if (!ref) return c || '—';
        const nombres = r.modulo === 'remesa' ? NOMBRE_ESTADO_REMESA : NOMBRE_ESTADO_COMBO;
        return <CodigoClicable
          codigo={c}
          cliente={ref?.cliente?.nombre_completo}
          destinatario={ref?.destinatario?.nombre_completo}
          estado={nombres[ref?.estado] || ref?.estado_display || ref?.estado}
          onClick={() => (r.modulo === 'remesa' ? setRemesaDetalle(ref) : setComboDetalle(ref))} />;
      } },
    { title: 'Evento', dataIndex: 'evento', key: 'evento', width: 220 },
    { title: 'Detalle', dataIndex: 'descripcion', key: 'detalle', ellipsis: true,
      render: (t, r) => (
        <Space>
          <span>{t}</span>
          {r.montoRemesa && <MontoRemesa remesa={r.montoRemesa} tasaToque={tasaToque} />}
          {r.foto && (
            <a onClick={(e) => { e.preventDefault();
              const url = r.foto.startsWith('http') ? r.foto : `${MEDIA_BASE}${r.foto}`;
              setFotoViendo(url); }}>
              <CameraOutlined /> foto
            </a>
          )}
        </Space>
      ) },
  ];

  const recargar = () => {
    if (modulo === 'paquetes') {
      if (tab === 'estados') cargarRegistros();
      else cargarEntregas();
    } else if (modulo === 'remesas') cargarRemesas();
    else if (modulo === 'combos') cargarCombos();
    else if (modulo === 'general') {
      cargarRegistros();
      cargarEntregas();
      cargarRemesas();
      cargarCombos();
    }
  };

  // Registro General: mezcla cronológica de los tres módulos
  const registroGeneral = useMemo(() => {
    const filas = [];
    registros.forEach((r) => filas.push({
      fecha: r?.fecha,
      modulo: 'paquete',
      evento: `${r?.estado_anterior || 'inicio'} → ${r?.estado_nuevo || ''}`,
      codigo: r?.paquete?.codigo_seguimiento,
      paqueteId: r?.paquete?.id,
      // Tooltip unificado de la columna Código
      cliente: r?.paquete?.cliente,
      destinatario: r?.paquete?.destinatario,
      estado: r?.paquete?.estado_display,
      descripcion: r?.observacion || '—',
    }));
    entregas.forEach((e) => filas.push({
      fecha: e?.fecha,
      modulo: 'paquete',
      evento: 'Entregado al destinatario',
      codigo: e?.paquete?.codigo_seguimiento,
      paqueteId: e?.paquete?.id,
      // Tooltip unificado de la columna Código
      cliente: e?.paquete?.cliente,
      destinatario: e?.paquete?.destinatario,
      estado: e?.paquete?.estado_display,
      descripcion: `${e?.destinatario?.nombre_completo || '—'}${
        verEntregadoPor && e?.usuario?.username ? ` · por ${e.usuario.username}` : ''}`,
      foto: e?.foto_entrega || null,
    }));
    remesas.forEach((r) => filas.push({
      fecha: r?.fecha_entrega || r?.fecha_creacion,
      modulo: 'remesa',
      evento: NOMBRE_ESTADO_REMESA[r?.estado] || r?.estado,
      codigo: r?.codigo,
      remesaRef: r, // referencia completa para abrir el detalle desde el código
      descripcion: `${r?.destinatario?.nombre_completo || '—'} ← ${r?.cliente?.nombre_completo || '—'}`,
      montoRemesa: r, // monto coloreado USD/CUP igual que en Gestión
    }));
    ordenesCombo.forEach((o) => filas.push({
      fecha: o?.fecha_entrega || o?.fecha_creacion,
      modulo: 'combo',
      evento: NOMBRE_ESTADO_COMBO[o?.estado] || o?.estado,
      codigo: o?.codigo,
      comboRef: o, // referencia completa para abrir el detalle desde el código
      descripcion: `${o?.combo?.nombre || '—'} → ${o?.destinatario?.nombre_completo || '—'}`,
      foto: o?.foto_entrega || null,
    }));
    return filas.sort((a, b) => new Date(b.fecha || 0) - new Date(a.fecha || 0));
  }, [registros, entregas, remesas, ordenesCombo, verEntregadoPor]);

  // ================= BUSCADOR EN VIVO =================
  // Filtro de texto insensible a mayúsculas por código, cliente y
  // destinatario. Se aplica sobre las listas ya cargadas (sin petición
  // nueva): filtra al escribir sin debounce porque es memoria local.
  const _coincide = (texto) =>
    !textoBusqueda || (texto || '').toString().toLowerCase()
      .includes(textoBusqueda.toLowerCase());

  const registrosFiltrados = useMemo(
    () => registros.filter((r) =>
      _coincide(r?.paquete?.codigo_seguimiento)
      || _coincide(r?.cliente?.nombre_completo)
      || _coincide(r?.destinatario?.nombre_completo)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [registros, textoBusqueda]);

  const entregasFiltradas = useMemo(
    () => entregas.filter((r) =>
      _coincide(r?.paquete?.codigo_seguimiento)
      || _coincide(r?.cliente?.nombre_completo)
      || _coincide(r?.destinatario?.nombre_completo)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [entregas, textoBusqueda]);

  const remesasFiltradas = useMemo(
    () => remesas.filter((r) =>
      _coincide(r?.codigo)
      || _coincide(r?.cliente?.nombre_completo)
      || _coincide(r?.destinatario?.nombre_completo)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [remesas, textoBusqueda]);

  const combosFiltrados = useMemo(
    () => ordenesCombo.filter((o) =>
      _coincide(o?.codigo)
      || _coincide(o?.cliente?.nombre_completo)
      || _coincide(o?.destinatario?.nombre_completo)
      || _coincide(o?.combo?.nombre)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [ordenesCombo, textoBusqueda]);

  const registroGeneralFiltrado = useMemo(
    () => registroGeneral.filter((r) =>
      _coincide(r?.codigo)
      || _coincide(r?.descripcion)
      || _coincide(r?.evento)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [registroGeneral, textoBusqueda]);

  const filtros = (
    <Space wrap>
      {/* Buscador en vivo: código, cliente o destinatario (filtra al escribir) */}
      <Input
        placeholder="Buscar por código, cliente o destinatario…"
        prefix={<SearchOutlined />}
        allowClear
        style={{ width: 260 }}
        value={textoBusqueda}
        onChange={(e) => setTextoBusqueda(e.target.value)}
      />
      {modulo === 'paquetes' && tab === 'estados' && (
        <Select
          placeholder="Filtrar por estado"
          value={estado || undefined}
          onChange={(v) => { setEstado(v || ''); cargarRegistros(v || ''); }}
          allowClear
          style={{ width: 220 }}
          options={OPCIONES_ESTADO}
        />
      )}
      {modulo === 'paquetes' && tab === 'entregas' && verEntregadoPor && (
        <Select
          placeholder="Entregado por…"
          value={entregadoPor || undefined}
          onChange={(v) => { setEntregadoPor(v || ''); cargarEntregas(v || ''); }}
          allowClear
          showSearch
          style={{ width: 210 }}
          options={usuariosEntrega.map(u => ({ value: u, label: u }))}
        />
      )}
      <Button icon={<ReloadOutlined />} onClick={recargar}>Actualizar</Button>
      <Text type="secondary">
        {modulo === 'paquetes'
          ? (tab === 'estados'
            ? `${registrosFiltrados.length}${textoBusqueda ? ` de ${registros.length}` : ''} registros`
            : `${entregasFiltradas.length}${textoBusqueda ? ` de ${entregas.length}` : ''} entregas`)
          : modulo === 'remesas' ? `${remesasFiltradas.length}${textoBusqueda ? ` de ${remesas.length}` : ''} remesas`
          : modulo === 'combos' ? `${combosFiltrados.length}${textoBusqueda ? ` de ${ordenesCombo.length}` : ''} órdenes`
          : `${registroGeneralFiltrado.length}${textoBusqueda ? ` de ${registroGeneral.length}` : ''} registros`}
      </Text>
    </Space>
  );

  return (
    <div style={{ padding: 24, minHeight: '100vh' }}>
      <EncabezadoPagina
        icono="📖"
        titulo="Registros"
        subtitulo="Bitácora completa del sistema: cambios de estados y entregas realizadas."
      />

      <Card style={{ borderRadius: 8 }}>
        <Tabs
          activeKey={modulo}
          onChange={(m) => { setModulo(m); if (m === 'combos') { /* placeholder */ } }}
          tabBarExtraContent={filtros}
          items={[
            {
              key: 'general',
              label: '📋 Registro General',
              children: (                        <Table
                          columns={columnasGeneral}
                          dataSource={registroGeneralFiltrado}
                  rowKey={(r, i) => `${r.modulo}-${r.codigo}-${i}`}
                  loading={cargandoEstados || cargandoEntregas || cargandoRemesas}
                  size="small"
                  locale={{ emptyText: <Empty description="Sin registros" /> }}
                  pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} registros` }}
                />
              ),
            },
            {
              key: 'paquetes',
              label: '📦 Paquetes',
              children: (
                <Tabs
                  activeKey={tab}
                  onChange={setTab}
                  type="card"
                  items={[
                    {
                      key: 'entregas',
                      label: '✅ Entregas',
                      children: (
                        <Table
                          columns={columnasEntregas}
                          dataSource={entregasFiltradas}
                          rowKey={(r) => `${r?.paquete?.id || r?.paquete}-${r?.fecha}`}
                          loading={cargandoEntregas}
                          size="small"
                          locale={{ emptyText: <Empty description="Sin entregas registradas" /> }}
                          pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} entregas` }}
                        />
                      ),
                    },
                    {
                      key: 'estados',
                      label: '🔄 Cambios de estado',
                      children: (
                        <Table
                          columns={columnasEstados}
                          dataSource={registrosFiltrados}
                          rowKey={(r) => `${r?.paquete?.id || r?.paquete}-${r?.fecha}`}
                          loading={cargandoEstados}
                          size="small"
                          locale={{ emptyText: <Empty description="Sin registros de cambios de estado" /> }}
                          pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} registros` }}
                        />
                      ),
                    },
                  ]}
                />
              ),
            },
            {
              key: 'remesas',
              label: '💵 Remesas',
              children: (
                <Tabs
                  type="card"
                  items={[
                    {
                      key: 'entregas',
                      label: '✅ Entregas',
                      children: (
                        <Table
                          columns={columnasRemesasEntregas}
                          dataSource={remesasFiltradas.filter((r) => r.estado === 'entregada')}
                          rowKey="id"
                          loading={cargandoRemesas}
                          size="small"
                          locale={{ emptyText: <Empty description="Sin remesas entregadas" /> }}
                          pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} entregas` }}
                        />
                      ),
                    },
                    {
                      key: 'estados',
                      label: '🔄 Cambios de estado',
                      children: (
                        <Table
                          columns={columnasRemesas}
                          dataSource={remesasFiltradas}
                          rowKey="id"
                          loading={cargandoRemesas}
                          size="small"
                          locale={{ emptyText: <Empty description="Sin remesas registradas" /> }}
                          pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} remesas` }}
                        />
                      ),
                    },
                  ]}
                />
              ),
            },
            {
              key: 'combos',
              label: <span><GiftOutlined /> Combos</span>,
              children: (
                <Tabs
                  type="card"
                  items={[
                    {
                      key: 'entregas',
                      label: '✅ Entregas',
                      children: (
                        <Table
                          columns={columnasCombosEntregas}
                          dataSource={combosFiltrados.filter((o) => o.estado === 'entregada' || o.estado === 'entregada_parcial')}
                          rowKey="id"
                          loading={cargandoCombos}
                          size="small"
                          locale={{ emptyText: <Empty description="Sin combos entregados" /> }}
                          pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} entregas` }}
                        />
                      ),
                    },
                    {
                      key: 'estados',
                      label: '🔄 Cambios de estado',
                      children: (
                        <Table
                          columns={columnasCombos}
                          dataSource={combosFiltrados}
                          rowKey="id"
                          loading={cargandoCombos}
                          size="small"
                          locale={{ emptyText: <Empty description="Sin órdenes de combos registradas" /> }}
                          pagination={{ pageSize: 15, showTotal: (t) => `Total ${t} órdenes` }}
                        />
                      ),
                    },
                  ]}
                />
              ),
            },
          ]}
        />
      </Card>

      {/* FOTO ESTAMPADA: ventana DENTRO de la aplicación (sin pestaña nueva) */}
      <Modal
        title="📷 Constancia fotográfica de la entrega"
        open={!!fotoViendo}
        onCancel={() => setFotoViendo(null)}
        footer={[
          <Button key="cerrar" onClick={() => setFotoViendo(null)}>Cerrar</Button>,
        ]}
        width={760}
      >
        {fotoViendo && (
          <Image
            src={fotoViendo}
            alt="Foto estampada de la entrega"
            style={{ width: '100%', borderRadius: 8 }}
          />
        )}
      </Modal>

      {/* DETALLE DE REMESA (código clicable) */}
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

      {/* DETALLE DE ORDEN DE COMBO (código clicable) */}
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

export default RegistrosPage;
