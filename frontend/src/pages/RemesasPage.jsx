/**
 * frontend/src/pages/RemesasPage.jsx
 * Ubicación: Miami305/frontend/src/pages/RemesasPage.jsx
 *
 * DESCRIPCIÓN:
 * Módulo Remesas (envío de dinero Miami -> Holguín), con el MISMO formato de
 * la pestaña Paquetes (cabecera + búsqueda + filtro + total):
 *  - Tabla de remesas: código CLICABLE (azul, abre el detalle), estados
 *    unificados (Solicitada, Pagada, Por Entregar, Entregada, Cancelada).
 *  - Acciones: factura PDF, editar (monto/moneda/método/destinatario) y
 *    cancelar. El pago se confirma desde "Confirmar pago" (solicitadas).
 *  - Botón "Nueva remesa": cliente + destinatario (o creación en el acto);
 *    el costo de envío (15% configurable) se calcula en vivo.
 *  - Cambio del % de envío (solo administración) con InlineForm en la cabecera.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert, Button, Descriptions, Drawer, Empty, Form, Image, Input, InputNumber,
  message, Modal, Popconfirm, Select, Space, Table, Tag, Typography,
} from 'antd';
import {
  DollarOutlined, PlusOutlined, ReloadOutlined,
  StopOutlined, SoundOutlined, SearchOutlined, EditOutlined,
  FilePdfOutlined, EyeOutlined,
} from '@ant-design/icons';
import {
  getRemesas, crearRemesa, confirmarPagoRemesa, cancelarRemesa, editarRemesa,
  buscarClientesRemesas,
  getDestinatariosPorCliente,
  getFacturaRemesaUrl,
} from '../api/apiService';
import { useAuth } from '../context/AuthContext';
import { fmtFechaHora } from '../utils/fechas';
import { urlMedia } from '../config/media';
import { CodigoClicable } from '../components/common/DetallePaqueteModal';
import MontoRemesa from '../components/common/MontoRemesa';
import BotonDescargaFoto from '../components/common/BotonDescargaFoto';
import { ModalCrearCliente, ModalCrearDestinatario } from '../components/common/FormulariosContacto';

const { Text } = Typography;

// Estados unificados en TODO el sistema (keys = Remesa.ESTADOS del backend)
const NOMBRE_ESTADO_REMESA = {
  solicitada: 'Solicitada',
  pagada: 'Por Entregar',
  entregada: 'Entregada',
  cancelada: 'Cancelada',
};
const COLOR_ESTADO_REMESA = {
  solicitada: 'gold',
  pagada: 'blue',
  entregada: 'green',
  cancelada: 'default',
};

const METODOS = [
  { value: 'efectivo', label: 'Efectivo en la agencia' },
  { value: 'zelle', label: 'Zelle' },
  { value: 'transferencia', label: 'Transferencia bancaria' },
  { value: 'tarjeta', label: 'Tarjeta' },
];

const RemesasPage = () => {
  // Miami opera (registrar/pagar/editar/cancelar); Holguín CONSULTA en solo
  // lectura para saber qué remesas hay por entregar.
  const { permisos } = useAuth();
  const esMiami = !!permisos?.esMiami;

  const [remesas, setRemesas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [estado, setEstado] = useState('');
  const [search, setSearch] = useState('');
  const [total, setTotal] = useState(0);
  const [porcentaje, setPorcentaje] = useState('15');
  const [tasaToque, setTasaToque] = useState('720');

  // Drawer de nueva remesa
  const [drawerAbierto, setDrawerAbierto] = useState(false);
  const [form] = Form.useForm();
  const [guardando, setGuardando] = useState(false);
  const [clientes, setClientes] = useState([]);
  const [buscandoClientes, setBuscandoClientes] = useState(false);
  const [clienteId, setClienteId] = useState(null);
  const [destinatarios, setDestinatarios] = useState([]);
  const [cargandoDestinatarios, setCargandoDestinatarios] = useState(false);
  const [modalNuevoCliente, setModalNuevoCliente] = useState(false);
  const [modalNuevoDestinatario, setModalNuevoDestinatario] = useState(false);
  const [monto, setMonto] = useState(null);

  // Confirmación de pago
  const [remesaPagar, setRemesaPagar] = useState(null);
  const [metodo, setMetodo] = useState('efectivo');
  const [referencia, setReferencia] = useState('');
  const [confirmando, setConfirmando] = useState(false);

  // Edición (drawer reutilizado con la remesa cargada)
  const [remesaEditar, setRemesaEditar] = useState(null);

  // Detalle (código clicable)
  const [detalle, setDetalle] = useState(null);
  // Descarte de respuestas obsoletas cuando la búsqueda va rápido
  const cargarSeq = useRef(0);

  const cargar = useCallback(async (e = estado, s = search) => {
    const seq = ++cargarSeq.current;
    setCargando(true);
    try {
      const params = {};
      if (e) params.estado = e;
      if (s) params.search = s;
      const data = await getRemesas(params);
      if (seq !== cargarSeq.current) return; // llegó una búsqueda más nueva
      setRemesas(data?.resultados || []);
      setTotal(data?.total ?? (data?.resultados || []).length);
      if (data?.porcentaje_envio) setPorcentaje(data.porcentaje_envio);
      if (data?.tasa_toque) setTasaToque(data.tasa_toque);
    } catch (err) {
      if (seq !== cargarSeq.current) return;
      try { message.error('Error al cargar las remesas'); } catch (e2) { /* noop */ }
    } finally {
      if (seq === cargarSeq.current) setCargando(false);
    }
  }, [estado, search]);

  useEffect(() => { cargar(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Búsqueda de clientes al escribir (debounce 300 ms); ignoramos respuestas
  // tardías para que el listado siempre corresponda al último texto tecleado.
  const buscarClientesTimer = useRef(null);
  const buscarClientesSeq = useRef(0);
  const cargarClientes = useCallback(async (texto = '') => {
    const seq = ++buscarClientesSeq.current;
    setBuscandoClientes(true);
    try {
      const resultados = await buscarClientesRemesas(texto);
      if (seq === buscarClientesSeq.current) setClientes(resultados);
    } catch (err) {
      if (seq === buscarClientesSeq.current) setClientes([]);
    } finally {
      if (seq === buscarClientesSeq.current) setBuscandoClientes(false);
    }
  }, []);

  const buscarClientesEnVivo = useCallback((texto) => {
    clearTimeout(buscarClientesTimer.current);
    buscarClientesTimer.current = setTimeout(() => cargarClientes(texto), 300);
  }, [cargarClientes]);

  useEffect(() => () => clearTimeout(buscarClientesTimer.current), []);

  // Búsqueda del listado EN VIVO: filtra al escribir (debounce 300 ms).
  // El primer montaje no relanza la carga (ya la hace el efecto inicial).
  const montadoRef = useRef(false);
  useEffect(() => {
    if (!montadoRef.current) { montadoRef.current = true; return; }
    const t = setTimeout(() => cargar(), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const cargarDestinatarios = async (idCliente) => {
    setClienteId(idCliente);
    setDestinatarios([]);
    form.setFieldValue('destinatario_id', undefined);
    if (!idCliente) return;
    setCargandoDestinatarios(true);
    try {
      const res = await getDestinatariosPorCliente(idCliente);
      setDestinatarios(Array.isArray(res) ? res : res?.resultados || []);
    } catch (err) {
      setDestinatarios([]);
    } finally {
      setCargandoDestinatarios(false);
    }
  };

  // ================= nueva remesa / edición =================
  const abrirDrawer = () => {
    form.resetFields();
    setRemesaEditar(null);
    setClienteId(null);
    setDestinatarios([]);
    setMonto(null);
    cargarClientes();
    setDrawerAbierto(true);
  };

  const abrirEdicion = (r) => {
    setRemesaEditar(r);
    setClienteId(r.cliente?.id || null);
    setMonto(r.monto_usd ? parseFloat(r.monto_usd) : null);
    form.setFieldsValue({
      monto_usd: r.monto_usd ? parseFloat(r.monto_usd) : undefined,
      moneda_entrega: r.moneda_entrega || 'usd',
      metodo_pago: r.metodo_pago || undefined,
      destinatario_id: r.destinatario?.id,
    });
    cargarClientes();
    // Los destinatarios del cliente se cargan sin limpiar el seleccionado
    (async () => {
      if (r.cliente?.id) {
        setCargandoDestinatarios(true);
        try {
          const res = await getDestinatariosPorCliente(r.cliente.id);
          setDestinatarios(Array.isArray(res) ? res : res?.resultados || []);
        } catch (err) {
          setDestinatarios([]);
        } finally {
          setCargandoDestinatarios(false);
        }
      }
    })();
    setDrawerAbierto(true);
  };

  const guardarRemesa = async () => {
    if (!clienteId) {
      try { message.warning('Seleccione o cree el cliente (remitente)'); } catch (e) { /* noop */ }
      return;
    }
    const valores = await form.validateFields();
    setGuardando(true);
    try {
      if (remesaEditar) {
        // EDICIÓN: monto, moneda, método y (opcional) destinatario
        const payload = {
          monto_usd: valores.monto_usd,
          moneda_entrega: valores.moneda_entrega || 'usd',
          metodo_pago: valores.metodo_pago || '',
        };
        if (valores.destinatario_id && valores.destinatario_id !== remesaEditar.destinatario?.id) {
          payload.destinatario_id = valores.destinatario_id;
        }
        const res = await editarRemesa(remesaEditar.id, payload);
        try { message.success(res?.message || 'Remesa actualizada'); } catch (e) { /* noop */ }
      } else {
        // clienteId vive en estado (el Select no es campo del Form): enviarlo explicitamente
        const res = await crearRemesa({ ...valores, cliente_id: clienteId, moneda_entrega: valores.moneda_entrega || 'usd' });
        try { message.success(res?.message || 'Remesa registrada'); } catch (e) { /* noop */ }
      }
      setDrawerAbierto(false);
      setRemesaEditar(null);
      cargar();
    } catch (err) {
      const detalle = err?.response?.data?.error || 'No se pudo guardar la remesa';
      try { message.error(detalle); } catch (e) { /* noop */ }
    } finally {
      setGuardando(false);
    }
  };

  // ================= pago / cancelación =================
  const abrirPago = (r) => {
    setRemesaPagar(r);
    setMetodo(r.metodo_pago || 'efectivo');
    setReferencia(r.referencia_pago || '');
  };

  const confirmarPago = async () => {
    if (!remesaPagar) return;
    setConfirmando(true);
    const codigo = remesaPagar.codigo;
    try {
      const res = await confirmarPagoRemesa(remesaPagar.id, { metodo_pago: metodo, referencia_pago: referencia });
      // Cerrar antes de avisar (antd v6: message estático puede fallar)
      setRemesaPagar(null);
      try { message.success(res?.message || `Pago de ${codigo} confirmado`); } catch (e) { /* noop */ }
      cargar();
    } catch (err) {
      setRemesaPagar(null);
      try { message.error(err?.response?.data?.error || 'No se pudo confirmar el pago'); } catch (e) { /* noop */ }
    } finally {
      setConfirmando(false);
    }
  };

  const cancelar = async (r) => {
    try {
      const res = await cancelarRemesa(r.id);
      try { message.success(res?.message || 'Remesa cancelada'); } catch (e) { /* noop */ }
      cargar();
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo cancelar'); } catch (e) { /* noop */ }
    }
  };

  const costoDe = (m) => {
    const p = parseFloat(porcentaje) || 0;
    return m ? (m * p / 100) : 0;
  };

  const columnas = [
    {
      title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 140, fixed: 'left',
      render: (c, r) => (
        <CodigoClicable codigo={c}
          cliente={r.cliente?.nombre_completo}
          destinatario={r.destinatario?.nombre_completo}
          estado={NOMBRE_ESTADO_REMESA[r.estado] || r.estado_display || r.estado}
          onClick={() => setDetalle(r)} />
      ),
    },
    {
      title: 'Cliente (Miami)', key: 'cliente',
      render: (_, r) => r.cliente?.nombre_completo || '—',
    },
    {
      title: 'Destinatario', key: 'dest',
      render: (_, r) => (
        <div>
          <strong>{r.destinatario?.nombre_completo || '—'}</strong>
          <div><Text type="secondary" style={{ fontSize: 12 }}>
            {r.destinatario?.reparto_display || r.destinatario?.municipio_display || ''}
          </Text></div>
        </div>
      ),
    },
    {
      title: 'Monto', dataIndex: 'monto_usd', key: 'monto', width: 120, align: 'right',
      render: (_, r) => <MontoRemesa remesa={r} tasaToque={tasaToque} />,
    },
    {
      title: 'Estado', key: 'estado', width: 130,
      render: (_, r) => (
        <Tag color={COLOR_ESTADO_REMESA[r.estado] || 'default'}>
          {NOMBRE_ESTADO_REMESA[r.estado] || r.estado_display || r.estado}
        </Tag>
      ),
    },
    {
      title: 'Fecha', key: 'fecha', width: 110,
      render: (_, r) => (r.fecha_creacion ? new Date(r.fecha_creacion).toLocaleDateString('es-ES') : 'N/A'),
    },
    {
      title: 'Acciones', key: 'acciones', width: 160, fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Button
            type="primary" icon={<EyeOutlined />} size="small" title="Ver detalle"
            onClick={() => setDetalle(r)}
          />
          {esMiami && r.estado === 'solicitada' && (
            <Button
              type="default" icon={<DollarOutlined />} size="small"
              title="Confirmar pago" onClick={() => abrirPago(r)}
            />
          )}
          {esMiami && r.estado !== 'entregada' && (
            <Button
              type="default" icon={<EditOutlined />} size="small" title="Editar remesa"
              onClick={() => abrirEdicion(r)}
            />
          )}
          <Button
            type="default" icon={<FilePdfOutlined />} size="small" title="Descargar Factura PDF"
            onClick={() => window.open(getFacturaRemesaUrl(r.id), '_blank')}
          />
          {esMiami && r.estado !== 'entregada' && (
            <Popconfirm
              title="¿Cancelar esta remesa?"
              onConfirm={() => cancelar(r)}
              okText="Cancelar remesa" cancelText="No"
              okButtonProps={{ danger: true }}
            >
              <Button type="default" danger icon={<StopOutlined />} size="small" title="Cancelar remesa" />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div style={{ padding: '24px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <h2>Remesas</h2>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => cargar()}>Actualizar</Button>
          {esMiami && (
            <Button type="primary" icon={<PlusOutlined />} onClick={abrirDrawer}>
              Nueva Remesa
            </Button>
          )}
        </Space>
      </div>

      {/* Búsqueda + filtro + total (mismo formato que Paquetes) */}
      <div style={{ marginBottom: 16, display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        <Input
          placeholder="Buscar por código, cliente, destinatario..."
          prefix={<SearchOutlined />}
          style={{ width: 300 }}
          allowClear
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select
          placeholder="Filtrar por estado"
          style={{ width: 200 }}
          onChange={(v) => { setEstado(v || ''); cargar(v || '', search); }}
          value={estado || undefined}
          allowClear
          options={[
            { value: 'solicitada', label: 'Solicitada' },
            { value: 'pagada', label: 'Por Entregar' },
            { value: 'entregada', label: 'Entregada' },
            { value: 'cancelada', label: 'Cancelada' },
          ]}
        />
        <span style={{ marginLeft: 'auto', color: '#666' }}>
          Total: {total} remesas
        </span>
      </div>

      <Table
        rowKey="id"
        columns={columnas}
        dataSource={remesas}
        loading={cargando}
        size="small"
        scroll={{ x: 1100 }}
        pagination={{ pageSize: 20, showSizeChanger: true, showTotal: (t) => `Total ${t} remesas` }}
        locale={{ emptyText: <Empty description="Sin remesas" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
      />

      {/* Drawer: nueva remesa / edición */}
      <Drawer
        title={remesaEditar ? `✏️ Editar remesa ${remesaEditar.codigo}` : '💵 Nueva remesa'}
        open={drawerAbierto}
        onClose={() => { setDrawerAbierto(false); setRemesaEditar(null); }}
        width={520}
        footer={(
          <Space style={{ float: 'right' }}>
            <Button onClick={() => { setDrawerAbierto(false); setRemesaEditar(null); }}>Cancelar</Button>
            <Button type="primary" loading={guardando} onClick={guardarRemesa}>
              {remesaEditar ? 'Guardar cambios' : 'Registrar solicitud'}
            </Button>
          </Space>
        )}
      >
        <Form form={form} layout="vertical">
          {remesaEditar && (
            <Alert
              type="info" showIcon style={{ marginBottom: 12 }}
              message={`Cliente: ${remesaEditar.cliente?.nombre_completo || '—'} · Destinatario: ${remesaEditar.destinatario?.nombre_completo || '—'}`}
              description="El cliente (remitente) no se cambia; sí el monto, la moneda, el método y el destinatario."
            />
          )}
          {!remesaEditar && (
            <Form.Item label="Cliente (remitente en Miami)" required style={{ marginBottom: 8 }}>
              <Space.Compact style={{ width: '100%' }}>
                <Select
                  showSearch placeholder="Buscar por nombre o teléfono…"
                  style={{ width: 'calc(100% - 32px)' }}
                  value={clienteId ?? undefined}
                  onSearch={buscarClientesEnVivo}
                  filterOption={false}
                  notFoundContent={buscandoClientes ? <Text type="secondary">Buscando…</Text> : null}
                  onChange={(v) => cargarDestinatarios(v)}
                  options={clientes.map(c => ({ value: c.id, label: `${c.nombre_completo}${c.telefono ? ` · ${c.telefono}` : ''}` }))}
                />
                <Button icon={<PlusOutlined />} onClick={() => setModalNuevoCliente(true)} title="Nuevo cliente" />
              </Space.Compact>
            </Form.Item>
          )}

          <Form.Item
            label="Destinatario (Holguín)" required
            style={{ marginBottom: 8 }}
          >
            <Space.Compact style={{ width: '100%' }}>
              <Form.Item name="destinatario_id" noStyle>
                <Select
                  showSearch placeholder={clienteId ? 'Seleccionar destinatario…' : 'Primero seleccione el cliente'}
                  disabled={!clienteId}
                  loading={cargandoDestinatarios}
                  optionFilterProp="label"
                  options={destinatarios.map(d => ({
                    value: d.id,
                    label: `${d.nombre_completo} — ${d.reparto_display || d.domicilio_exacto || ''}`,
                  }))}
                />
              </Form.Item>
              {!remesaEditar && (
                <Button
                  icon={<PlusOutlined />} disabled={!clienteId}
                  onClick={() => setModalNuevoDestinatario(true)} title="Nuevo destinatario"
                />
              )}
            </Space.Compact>
          </Form.Item>

          <Form.Item
            name="monto_usd" label="Monto a enviar (USD)" required
            rules={[{ required: true, message: 'Indique el monto' }]}
          >
            <InputNumber
              min={1} max={100000} style={{ width: '100%' }} step={10}
              onChange={(v) => setMonto(v)}
              addonBefore="$"
            />
          </Form.Item>

          {/* Moneda de entrega: USD o MN con la tasa informal de elToque */}
          <Form.Item name="moneda_entrega" label="El destinatario recibe" initialValue="usd">
            <Select
              options={[
                { value: 'usd', label: 'Dólares (USD)' },
                { value: 'mn', label: 'Moneda Nacional (MN) — tasa elToque' },
              ]}
            />
          </Form.Item>

          <Form.Item name="metodo_pago" label="Método de pago (opcional)">
            <Select allowClear placeholder="Se puede fijar al confirmar el pago" options={METODOS} />
          </Form.Item>

          {!remesaEditar && (
            <Form.Item noStyle shouldUpdate={(a, b) => a.moneda_entrega !== b.moneda_entrega}>
              {({ getFieldValue }) => {
                const esMn = getFieldValue('moneda_entrega') === 'mn';
                const tasa = parseFloat(tasaToque) || 720;
                return (
                  <Alert
                    type="info" showIcon icon={<SoundOutlined />}
                    message={`Costo de envío: ${parseFloat(porcentaje)}%${esMn ? ` · Entrega en MN con tasa elToque: ${tasa}` : ''}`}
                    description={monto
                      ? (
                        <div>
                          <div>Comisión: <strong>${costoDe(monto).toFixed(2)}</strong></div>
                          {esMn
                            ? <div>El destinatario recibe <strong>{Math.round(monto * tasa).toLocaleString('es-ES')} CUP</strong> · Total a cobrar: <strong>${(monto + costoDe(monto)).toFixed(2)}</strong></div>
                            : <div>El destinatario recibe <strong>${Number(monto).toFixed(2)}</strong> · Total a cobrar en la agencia: <strong>${(monto + costoDe(monto)).toFixed(2)}</strong></div>}
                        </div>
                      )
                      : 'Escriba el monto para calcular el total a cobrar.'}
                    style={{ marginTop: 12 }}
                  />
                );
              }}
            </Form.Item>
          )}
        </Form>
      </Drawer>

      {/* Modal nuevo cliente (MISMO formulario completo que en Clientes) */}
      <ModalCrearCliente
        open={modalNuevoCliente}
        onClose={() => setModalNuevoCliente(false)}
        onCreado={(nuevo) => {
          cargarClientes();
          if (nuevo?.id) cargarDestinatarios(nuevo.id);
        }}
      />

      {/* Modal nuevo destinatario (MISMO formulario completo que en Clientes:
          CI, reparto, teléfonos, referencias y mapa GPS) */}
      <ModalCrearDestinatario
        open={modalNuevoDestinatario}
        onClose={() => setModalNuevoDestinatario(false)}
        clienteId={clienteId}
        nombreCliente={clientes.find((c) => c.id === clienteId)?.nombre_completo || ''}
        onCreado={async (nuevo) => {
          await cargarDestinatarios(clienteId);
          if (nuevo?.id) form.setFieldValue('destinatario_id', nuevo.id);
        }}
      />

      {/* Modal confirmación de pago */}
      <Modal
        title={`💵 Confirmar pago — ${remesaPagar?.codigo || ''}`}
        open={!!remesaPagar}
        onCancel={() => setRemesaPagar(null)}
        onOk={confirmarPago}
        confirmLoading={confirmando}
        okText="Confirmar pago y notificar"
      >
        {remesaPagar && (
          <>
            <Descriptions size="small" column={1} bordered style={{ marginBottom: 14 }}>
              <Descriptions.Item label="Destinatario">
                {remesaPagar.destinatario?.nombre_completo}
                {' · '}{remesaPagar.destinatario?.reparto_display}
              </Descriptions.Item>
              <Descriptions.Item label="Monto a recibir">${Number(remesaPagar.monto_usd).toFixed(2)}</Descriptions.Item>
              {remesaPagar.moneda_entrega === 'mn' && (
                <Descriptions.Item label="Entrega en MN">
                  <strong>{Math.round(Number(remesaPagar.monto_usd) * (parseFloat(tasaToque) || 720)).toLocaleString('es-ES')} CUP</strong>
                  {' '}(tasa elToque: {Number(tasaToque).toLocaleString('es-ES')})
                </Descriptions.Item>
              )}
              <Descriptions.Item label="Total a cobrar">
                <strong>${Number(remesaPagar.total_cobrado_usd || 0).toFixed(2)}</strong>
              </Descriptions.Item>
            </Descriptions>
            <Form layout="vertical">
              <Form.Item label="Método de pago" required style={{ marginBottom: 8 }}>
                <Select value={metodo} onChange={setMetodo} options={METODOS} />
              </Form.Item>
              <Form.Item label="Referencia (opcional)" style={{ marginBottom: 0 }}>
                <Input value={referencia} onChange={(e) => setReferencia(e.target.value)}
                  placeholder="N.º de transacción / recibo" />
              </Form.Item>
            </Form>
            <Alert
              style={{ marginTop: 12 }} type="success" showIcon
              message="Al confirmar se notificará al personal de destino"
              description="La remesa entrará en la cola «Operaciones Destino» y holguín + mensajeros recibirán la notificación para entregarla con foto."
            />
          </>
        )}
      </Modal>

      {/* Modal detalle (código clicable) */}
      <Modal
        title={`💵 Remesa ${detalle?.codigo || ''}`}
        open={!!detalle}
        onCancel={() => setDetalle(null)}
        footer={<Button onClick={() => setDetalle(null)}>Cerrar</Button>}
      >
        {detalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_ESTADO_REMESA[detalle.estado]}>{NOMBRE_ESTADO_REMESA[detalle.estado] || detalle.estado_display}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Cliente">{detalle.cliente?.nombre_completo} {detalle.cliente?.telefono ? `· ${detalle.cliente.telefono}` : ''}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{detalle.destinatario?.nombre_completo}</Descriptions.Item>
            <Descriptions.Item label="Domicilio">{detalle.destinatario?.domicilio_exacto}, {detalle.destinatario?.reparto_display}, {detalle.destinatario?.municipio_display}</Descriptions.Item>
            <Descriptions.Item label="Teléfonos">
              {[detalle.destinatario?.telefono, detalle.destinatario?.telefono2].filter(Boolean).join(' · ') || '—'}
            </Descriptions.Item>
            <Descriptions.Item label="Monto">${Number(detalle.monto_usd).toFixed(2)}</Descriptions.Item>
            <Descriptions.Item label="Costo de envío">${Number(detalle.costo_envio_usd || 0).toFixed(2)} ({detalle.porcentaje_envio}%)</Descriptions.Item>
            <Descriptions.Item label="Total cobrado">${Number(detalle.total_cobrado_usd || 0).toFixed(2)}</Descriptions.Item>
            {detalle.moneda_entrega === 'mn' && detalle.monto_entregado_mn && (
              <Descriptions.Item label="Entrega en MN">
                <strong>{Number(detalle.monto_entregado_mn).toLocaleString('es-ES')} CUP</strong>
                {detalle.tasa_toque ? ` (tasa elToque: ${Number(detalle.tasa_toque).toLocaleString('es-ES')})` : ''}
              </Descriptions.Item>
            )}
            {detalle.metodo_pago && <Descriptions.Item label="Método de pago">{detalle.metodo_pago}</Descriptions.Item>}
            {detalle.referencia_pago && <Descriptions.Item label="Referencia">{detalle.referencia_pago}</Descriptions.Item>}
            {detalle.fecha_entrega && <Descriptions.Item label="Entregada">{fmtFechaHora(detalle.fecha_entrega) || '—'}</Descriptions.Item>}
            {detalle.foto_entrega && (
              <Descriptions.Item label="Constancia">
                {/* urlMedia: el backend devuelve ruta /media/... relativa */}
                {/* Image de antd: clic abre la vista ampliada con zoom */}
                <Space direction="vertical" size={6}>
                  <Image src={urlMedia(detalle.foto_entrega)} alt="Constancia de entrega" style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 8 }} />
                  <BotonDescargaFoto ruta={detalle.foto_entrega} nombre={`constancia_${detalle.codigo || detalle.id}.jpg`} />
                </Space>
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>
    </div>
  );
};

export default RemesasPage;
