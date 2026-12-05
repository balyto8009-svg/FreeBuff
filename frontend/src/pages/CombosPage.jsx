/**
 * frontend/src/pages/CombosPage.jsx
 * Ubicación: Miami305/frontend/src/pages/CombosPage.jsx
 *
 * DESCRIPCIÓN:
 * Módulo Combos de Alimentos (mismo formato de la pestaña Paquetes):
 *  - Catálogo de combos publicados ENCIMA de la tabla (clic = editar el
 *    combo original del catálogo para próximas órdenes).
 *  - Edición POR ORDEN (botón ✏️ de la fila): crea una copia «X
 *    Personalizado» (ej. «Familiar Personalizado») SOLO para esa orden/
 *    cliente; el combo original y las demás órdenes quedan intactos.
 *  - Órdenes de compra: código CLICABLE (azul, abre el detalle), nombre del
 *    combo SIN los productos en la tabla (están en el detalle), estados
 *    unificados (Solicitado, Pendiente de Compra, Pendiente de Entrega,
 *    Entrega Parcial, Entregado, Cancelado).
 *  - Acciones por orden: factura PDF, editar combo (adicionar/eliminar
 *    productos) y cancelar.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert, AutoComplete, Button, Descriptions, Drawer, Empty, Form, Image, Input, InputNumber,
  message, Modal, Popconfirm, Select, Space, Table, Tag, Typography,
  Upload,
} from 'antd';
import {
  GiftOutlined, PlusOutlined, ReloadOutlined, CheckCircleOutlined,
  StopOutlined, DollarOutlined, MinusCircleOutlined, PictureOutlined,
  SearchOutlined, EditOutlined, FilePdfOutlined, EyeOutlined,
} from '@ant-design/icons';
import {
  getCombos, crearCombo, actualizarCombo, eliminarCombo, editarComboOrden,
  getOrdenesCombos, crearOrdenCombo, confirmarPagoCombo, cancelarOrdenCombo,
  buscarClientesRemesas, getDestinatariosPorCliente,
  getProductosCombos, getFacturaComboUrl,
} from '../api/apiService';
import { useAuth } from '../context/AuthContext';
import { fmtFechaHora } from '../utils/fechas';
import api from '../api/apiService';
import { urlMedia } from '../config/media';
import { CodigoClicable } from '../components/common/DetallePaqueteModal';
import BotonDescargaFoto from '../components/common/BotonDescargaFoto';
import { ModalCrearCliente, ModalCrearDestinatario } from '../components/common/FormulariosContacto';

const { Text } = Typography;

/** Crea un producto nuevo en la lista de sugerencias de combos. */
const apiCrearProductoCombo = async (nombre) => {
  try {
    await api.post('/combos/productos/', { nombre });
  } catch (e) { /* noop */ }
};

const METODOS = [
  { value: 'efectivo', label: 'Efectivo en la agencia' },
  { value: 'zelle', label: 'Zelle' },
  { value: 'transferencia', label: 'Transferencia bancaria' },
  { value: 'tarjeta', label: 'Tarjeta' },
];

// Unidades alineadas con ComboItem.UNIDADES del backend ('litro', no 'lt')
const UNIDADES = [
  { value: 'u', label: 'Unidad' },
  { value: 'lb', label: 'Libra (lb)' },
  { value: 'kg', label: 'Kilogramo (kg)' },
  { value: 'paquete', label: 'Paquete' },
  { value: 'bolsa', label: 'Bolsa' },
  { value: 'caja', label: 'Caja' },
  { value: 'lata', label: 'Lata' },
  { value: 'botella', label: 'Botella' },
  { value: 'litro', label: 'Litro' },
  { value: 'gallon', label: 'Galón' },
  { value: 'docena', label: 'Docena' },
  { value: 'sobre', label: 'Sobre' },
  { value: 'bulto', label: 'Bulto' },
  { value: 'saco', label: 'Saco' },
];

// Estados unificados en TODO el sistema (keys = OrdenCombo.ESTADOS backend)
const NOMBRE_ESTADO_COMBO = {
  solicitada: 'Solicitado',
  pagada: 'Pendiente de Compra',
  consolidada: 'Pendiente de Entrega',
  entregada_parcial: 'Entrega Parcial',
  entregada: 'Entregado',
  cancelada: 'Cancelado',
};
const COLOR_ESTADO_COMBO = {
  solicitada: 'gold',
  pagada: 'blue',
  consolidada: 'purple',
  entregada_parcial: 'orange',
  entregada: 'green',
  cancelada: 'default',
};

const CombosPage = () => {
  const { permisos } = useAuth();
  const puedePublicar = !!permisos?.esAdmin;
  const esMiami = !!permisos?.esMiami;

  const [ordenes, setOrdenes] = useState([]);
  const [combos, setCombos] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [estado, setEstado] = useState('');
  const [search, setSearch] = useState('');
  const [total, setTotal] = useState(0);

  // Drawer: nueva orden
  const [drawerOrden, setDrawerOrden] = useState(false);
  const [formOrden] = Form.useForm();
  const [comboElegido, setComboElegido] = useState(null);
  const [guardandoOrden, setGuardandoOrden] = useState(false);
  const [clientes, setClientes] = useState([]);
  const [buscandoClientes, setBuscandoClientes] = useState(false);
  const [clienteId, setClienteId] = useState(null);
  const [destinatarios, setDestinatarios] = useState([]);
  const [cargandoDestinatarios, setCargandoDestinatarios] = useState(false);
  const [modalNuevoCliente, setModalNuevoCliente] = useState(false);
  const [modalNuevoDestinatario, setModalNuevoDestinatario] = useState(false);

  // Drawer: nuevo/editar combo (catálogo o copia por ORDEN)
  const [drawerCombo, setDrawerCombo] = useState(false);
  const [comboEditando, setComboEditando] = useState(null);
  // Si se edita desde una fila de orden, esta queda aquí: la edición crea
  // una copia «X Personalizado» SOLO para esa orden (cliente específico).
  const [ordenEditando, setOrdenEditando] = useState(null);
  const [formCombo] = Form.useForm();
  const [guardandoCombo, setGuardandoCombo] = useState(false);
  const [fotoCombo, setFotoCombo] = useState([]);
  const [productosSugeridos, setProductosSugeridos] = useState([]);

  // Confirmación de pago
  const [ordenPagar, setOrdenPagar] = useState(null);
  const [metodo, setMetodo] = useState('efectivo');
  const [referencia, setReferencia] = useState('');
  const [confirmando, setConfirmando] = useState(false);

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
      const data = await getOrdenesCombos(params);
      if (seq !== cargarSeq.current) return; // llegó una búsqueda más nueva
      setOrdenes(data?.resultados || []);
      setTotal(data?.total ?? (data?.resultados || []).length);
    } catch (err) {
      if (seq !== cargarSeq.current) return;
      try { message.error('Error al cargar las órdenes de combos'); } catch (e2) { /* noop */ }
    } finally {
      if (seq === cargarSeq.current) setCargando(false);
    }
  }, [estado, search]);

  const cargarCombos = useCallback(async () => {
    try {
      const data = await getCombos({});
      setCombos(data?.resultados || []);
    } catch (err) {
      setCombos([]);
    }
  }, []);

  useEffect(() => { cargar(); cargarCombos(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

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
    formOrden.setFieldValue('destinatario_id', undefined);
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

  // ================= nueva orden =================
  const abrirDrawerOrden = () => {
    formOrden.resetFields();
    setClienteId(null);
    setDestinatarios([]);
    setComboElegido(null);
    cargarClientes();
    cargarCombos();
    setDrawerOrden(true);
  };

  const registrarOrden = async () => {
    if (!clienteId) {
      try { message.warning('Seleccione o cree el cliente (remitente)'); } catch (e) { /* noop */ }
      return;
    }
    const valores = await formOrden.validateFields();
    setGuardandoOrden(true);
    try {
      const res = await crearOrdenCombo({ ...valores, cliente_id: clienteId });
      try { message.success(res?.message || 'Orden registrada'); } catch (e) { /* noop */ }
      setDrawerOrden(false);
      cargar();
    } catch (err) {
      const detalle = err?.response?.data?.error || 'No se pudo registrar la orden';
      try { message.error(detalle); } catch (e) { /* noop */ }
    } finally {
      setGuardandoOrden(false);
    }
  };

  // ================= catálogo =================
  const cargarProductosSugeridos = async (searchTxt = '') => {
    const lista = await getProductosCombos(searchTxt);
    setProductosSugeridos(lista);
  };

  const abrirNuevoCombo = () => {
    setComboEditando(null);
    setOrdenEditando(null);
    formCombo.resetFields();
    setFotoCombo([]);
    cargarProductosSugeridos();
    setDrawerCombo(true);
  };

  const abrirEditarCombo = (c, orden = null) => {
    setComboEditando(c);
    setOrdenEditando(orden);
    formCombo.setFieldsValue({
      nombre: c.nombre,
      precio_usd: parseFloat(c.precio_usd),
      descripcion: c.descripcion,
      items: (c.items || []).map(i => ({ nombre: i.nombre, cantidad: i.cantidad, unidad: i.unidad || 'u' })),
    });
    setFotoCombo([]);
    cargarProductosSugeridos();
    setDrawerCombo(true);
  };

  const guardarCombo = async () => {
    const valores = await formCombo.validateFields();
    setGuardandoCombo(true);
    try {
      const itemsLimpios = (valores.items || []).filter(i => i?.nombre?.trim());
      // Los productos escritos que no existan se añaden a la lista de sugerencias
      await Promise.all(itemsLimpios.map(i => getProductosCombos(i.nombre.trim()).then(lista => {
        if (!lista.some(p => p.nombre.toLowerCase() === i.nombre.trim().toLowerCase())) {
          return apiCrearProductoCombo(i.nombre.trim());
        }
        return null;
      })));

      let res;
      // Edición desde una ORDEN: copia personalizada de ese cliente en el
      // backend; el combo original del catálogo no se toca.
      const esPorOrden = !!ordenEditando;
      const enviar = (datos) => (esPorOrden
        ? editarComboOrden(ordenEditando.id, datos)
        : comboEditando
          ? actualizarCombo(comboEditando.id, datos)
          : crearCombo(datos));
      if (fotoCombo.length && fotoCombo[0].originFileObj) {
        // Con foto promocional: multipart/form-data
        const fd = new FormData();
        fd.append('nombre', valores.nombre);
        fd.append('precio_usd', valores.precio_usd);
        if (valores.descripcion) fd.append('descripcion', valores.descripcion);
        fd.append('items', JSON.stringify(itemsLimpios));
        fd.append('foto', fotoCombo[0].originFileObj);
        res = await enviar(fd);
      } else {
        const payload = { ...valores, items: itemsLimpios };
        res = await enviar(payload);
      }
      try { message.success(res?.message || 'Combo guardado'); } catch (e) { /* noop */ }
      setDrawerCombo(false);
      setFotoCombo([]);
      setOrdenEditando(null);
      cargarCombos();
      // Al editar (catálogo o por orden) se refrescan las órdenes: la copia
      // «Personalizado» aparece en su fila.
      if (comboEditando) cargar();
    } catch (err) {
      const detalle = err?.response?.data?.error || 'No se pudo guardar el combo';
      try { message.error(detalle); } catch (e) { /* noop */ }
    } finally {
      setGuardandoCombo(false);
    }
  };

  const retirarCombo = async (c) => {
    try {
      const res = await eliminarCombo(c.id);
      try { message.success(res?.message || 'Combo retirado'); } catch (e) { /* noop */ }
      cargarCombos();
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo retirar el combo'); } catch (e) { /* noop */ }
    }
  };

  // ================= pago / cancelación =================
  const abrirPago = (o) => {
    setOrdenPagar(o);
    setMetodo(o.metodo_pago || 'efectivo');
    setReferencia(o.referencia_pago || '');
  };

  const confirmarPago = async () => {
    if (!ordenPagar) return;
    setConfirmando(true);
    const codigo = ordenPagar.codigo;
    try {
      const res = await confirmarPagoCombo(ordenPagar.id, { metodo_pago: metodo, referencia_pago: referencia });
      setOrdenPagar(null);
      try { message.success(res?.message || `Pago de ${codigo} confirmado`); } catch (e) { /* noop */ }
      cargar();
    } catch (err) {
      setOrdenPagar(null);
      try { message.error(err?.response?.data?.error || 'No se pudo confirmar el pago'); } catch (e) { /* noop */ }
    } finally {
      setConfirmando(false);
    }
  };

  const cancelar = async (o) => {
    try {
      const res = await cancelarOrdenCombo(o.id);
      try { message.success(res?.message || 'Orden cancelada'); } catch (e) { /* noop */ }
      cargar();
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo cancelar'); } catch (e) { /* noop */ }
    }
  };

  const abrirDetalle = async (o) => {
    // Detalle fresco por si cambió desde otra pantalla
    try {
      const { getOrdenCombo } = await import('../api/apiService');
      setDetalle(await getOrdenCombo(o.id));
    } catch (err) {
      setDetalle(o);
    }
  };

  const columnas = [
    {
      title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 140, fixed: 'left',
      render: (c, o) => (
        <CodigoClicable codigo={c}
          cliente={o.cliente?.nombre_completo}
          destinatario={o.destinatario?.nombre_completo}
          estado={NOMBRE_ESTADO_COMBO[o.estado] || o.estado_display || o.estado}
          onClick={() => abrirDetalle(o)} />
      ),
    },
    {
      // Solo el NOMBRE del combo (con «Personalizado» si fue editado);
      // la composición completa vive en el DETALLE, no en la tabla.
      title: 'Combo', key: 'combo', width: 200,
      render: (_, o) => (
        <strong>{o.combo?.nombre_display || o.combo?.nombre || '—'}</strong>
      ),
    },
    {
      title: 'Cliente (Miami)', key: 'cliente',
      render: (_, o) => o.cliente?.nombre_completo || '—',
    },
    {
      title: 'Destinatario', key: 'dest',
      render: (_, o) => (
        <div>
          <strong>{o.destinatario?.nombre_completo || '—'}</strong>
          <div><Text type="secondary" style={{ fontSize: 12 }}>
            {o.destinatario?.reparto_display || o.destinatario?.municipio_display || ''}
          </Text></div>
        </div>
      ),
    },
    {
      title: 'Precio ($)', dataIndex: 'precio_usd', key: 'precio', width: 100, align: 'right',
      render: (p) => `$${Number(p ?? 0).toFixed(2)}`,
    },
    {
      title: 'Estado', key: 'estado', width: 140,
      render: (_, o) => {
        // ⚠ Entrega parcial: productos que faltan por entregar (llegan
        // calculados del backend en productos_faltantes).
        const faltantes = (o.productos_faltantes || [])
          .map((f) => f.replace('Falta por entregar el producto ', ''));
        return (
          <div>
            <Tag color={COLOR_ESTADO_COMBO[o.estado] || 'default'}>
              {NOMBRE_ESTADO_COMBO[o.estado] || o.estado_display || o.estado}
            </Tag>
            {o.estado === 'entregada_parcial' && (
              <div style={{ fontSize: 11, color: '#ad6800', marginTop: 4 }}>
                ⚠ Faltan: {faltantes.slice(0, 2).join(', ')}
                {faltantes.length > 2 ? ` +${faltantes.length - 2} más` : ''}
              </div>
            )}
          </div>
        );
      },
    },
    {
      title: 'Fecha', key: 'fecha', width: 110,
      render: (_, o) => (o.fecha_creacion ? new Date(o.fecha_creacion).toLocaleDateString('es-ES') : 'N/A'),
    },
    {
      title: 'Acciones', key: 'acciones', width: 160, fixed: 'right',
      render: (_, o) => (
        <Space size={4}>
          <Button
            type="primary" icon={<EyeOutlined />} size="small" title="Ver detalle"
            onClick={() => abrirDetalle(o)}
          />
          {esMiami && o.estado === 'solicitada' && (
            <Button
              type="default" icon={<DollarOutlined />} size="small" title="Confirmar pago"
              onClick={() => abrirPago(o)}
            />
          )}
          {esMiami && (
            <Button
              type="default" icon={<EditOutlined />} size="small"
              title={o.estado === 'entregada'
                ? 'La orden ya está ENTREGADA: no se puede editar'
                : 'Editar el combo de ESTA orden: crea una copia «Personalizado» '
                  + 'para este cliente; el catálogo no cambia'}
              onClick={() => abrirEditarCombo(o.combo || {}, o)}
              disabled={!o.combo?.id || o.estado === 'entregada'}
            />
          )}
          <Button
            type="default" icon={<FilePdfOutlined />} size="small" title="Descargar Factura PDF"
            onClick={() => window.open(getFacturaComboUrl(o.id), '_blank')}
          />
          {esMiami && o.estado !== 'entregada' && o.estado !== 'cancelada' && (
            <Popconfirm
              title="¿Cancelar esta orden?"
              onConfirm={() => cancelar(o)}
              okText="Cancelar orden" cancelText="No"
              okButtonProps={{ danger: true }}
            >
              <Button type="default" danger icon={<StopOutlined />} size="small" title="Cancelar orden" />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div style={{ padding: '24px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <h2>Combos de Alimentos</h2>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => { cargar(); cargarCombos(); }}>Actualizar</Button>
          {puedePublicar && (
            <Button icon={<GiftOutlined />} onClick={abrirNuevoCombo}>Nuevo Combo</Button>
          )}
          {esMiami && (
            <Button type="primary" icon={<PlusOutlined />} onClick={abrirDrawerOrden}>
              Nueva Orden
            </Button>
          )}
        </Space>
      </div>

      {/* Catálogo ENCIMA de la tabla (visible para el personal de Miami;
          clic en un combo = editarlo para próximas órdenes; la edición
          personalizada de UNA orden se hace desde su fila ✏️) */}
      <div
        style={{
          marginBottom: 12, borderRadius: 12, border: '1px solid #f0f0f0',
          padding: '12px 16px', background: '#fafafa',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
          <strong>🎁 Catálogo publicado</strong>
          <Text type="secondary" style={{ fontSize: 12 }}>
            Haga clic en un combo para editarlo (adicionar o eliminar productos)
          </Text>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: 12 }}>
          {combos.map(c => (
            <div
              key={c.id}
              onClick={() => esMiami && abrirEditarCombo(c)}
              style={{
                border: '1px solid #f0f0f0', borderRadius: 8, padding: 10,
                cursor: esMiami ? 'pointer' : 'default', background: '#fff',
                opacity: c.activo ? 1 : 0.55,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{c.nombre}</strong>
                <Tag color="purple">${Number(c.precio_usd).toFixed(2)}</Tag>
              </div>
              <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>
                {c.items_texto || c.descripcion || 'Sin composición'}
              </div>
              {!c.activo && <Tag style={{ marginTop: 6 }}>Inactivo</Tag>}
            </div>
          ))}
          {combos.length === 0 && <Text type="secondary">Aún no hay combos publicados.</Text>}
        </div>
      </div>

      {/* Búsqueda + filtro + total (mismo formato que Paquetes) */}
      <div style={{ marginBottom: 16, display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        <Input
          placeholder="Buscar por código, cliente, destinatario o combo..."
          prefix={<SearchOutlined />}
          style={{ width: 300 }}
          allowClear
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select
          placeholder="Filtrar por estado"
          style={{ width: 190 }}
          onChange={(v) => { setEstado(v || ''); cargar(v || '', search); }}
          value={estado || undefined}
          allowClear
          options={[
            { value: 'solicitada', label: 'Solicitado' },
            { value: 'pagada', label: 'Pendiente de Compra' },
            { value: 'consolidada', label: 'Pendiente de Entrega' },
            { value: 'entregada_parcial', label: 'Entrega Parcial' },
            { value: 'entregada', label: 'Entregado' },
            { value: 'cancelada', label: 'Cancelado' },
          ]}
        />
        <span style={{ marginLeft: 'auto', color: '#666' }}>
          Total: {total} órdenes
        </span>
      </div>

      <Table
        rowKey="id"
        columns={columnas}
        dataSource={ordenes}
        loading={cargando}
        size="small"
        scroll={{ x: 1250 }}
        pagination={{ pageSize: 20, showSizeChanger: true, showTotal: (t) => `Total ${t} órdenes` }}
        locale={{ emptyText: <Empty description="Sin órdenes de combos" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
      />

      {/* Drawer: nueva orden */}
      <Drawer
        title="🎁 Nueva orden de combo"
        open={drawerOrden}
        onClose={() => setDrawerOrden(false)}
        width={520}
        footer={(
          <Space style={{ float: 'right' }}>
            <Button onClick={() => setDrawerOrden(false)}>Cancelar</Button>
            <Button type="primary" loading={guardandoOrden} onClick={registrarOrden}>
              Registrar orden
            </Button>
          </Space>
        )}
      >
        <Form form={formOrden} layout="vertical">
          <Form.Item
            name="combo_id" label="Combo del catálogo" required
            rules={[{ required: true, message: 'Seleccione el combo' }]}
          >
            <Select
              placeholder="Elija el combo que compra el cliente…"
              showSearch optionFilterProp="label"
              onChange={(v) => setComboElegido(combos.find(c => c.id === v) || null)}
              options={combos.filter(c => c.activo).map(c => ({
                value: c.id, label: `${c.nombre} — $${Number(c.precio_usd).toFixed(2)}`,
              }))}
            />
          </Form.Item>

          {comboElegido && (
            <Alert
              type="info" showIcon
              message={`${comboElegido.nombre}: $${Number(comboElegido.precio_usd).toFixed(2)}`}
              description={comboElegido.items_texto || comboElegido.descripcion || 'Sin composición'}
              style={{ marginBottom: 12 }}
            />
          )}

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

          <Form.Item label="Destinatario (Holguín)" required style={{ marginBottom: 8 }}>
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
              <Button
                icon={<PlusOutlined />} disabled={!clienteId}
                onClick={() => setModalNuevoDestinatario(true)} title="Nuevo destinatario"
              />
            </Space.Compact>
          </Form.Item>

          <Form.Item name="metodo_pago" label="Método de pago (opcional)">
            <Select allowClear placeholder="Se puede fijar al confirmar el pago" options={METODOS} />
          </Form.Item>
        </Form>
      </Drawer>

      {/* Drawer: nuevo combo / editar catálogo / copia personalizada por orden */}
      <Drawer
        title={comboEditando
          ? (ordenEditando
            ? `✏️ Editar combo de esta orden: ${comboEditando.nombre} (copia Personalizado)`
            : `✏️ Editar combo: ${comboEditando.nombre}`)
          : '🎁 Nuevo combo'}
        open={drawerCombo}
        onClose={() => setDrawerCombo(false)}
        width={640}
        footer={(
          <Space style={{ float: 'right' }}>
            {comboEditando && !ordenEditando && (
              <Popconfirm title="¿Retirar del catálogo? Las órdenes existentes no se afectan."
                onConfirm={() => { retirarCombo(comboEditando); setDrawerCombo(false); }}
                okText="Retirar" cancelText="No">
                <Button danger>Retirar del catálogo</Button>
              </Popconfirm>
            )}
            <Button onClick={() => setDrawerCombo(false)}>Cancelar</Button>
            <Button type="primary" loading={guardandoCombo} onClick={guardarCombo}>
              {comboEditando ? 'Guardar cambios' : 'Publicar combo'}
            </Button>
          </Space>
        )}
      >
        {comboEditando && (
          <Alert
            type="warning" showIcon style={{ marginBottom: 12 }}
            message={ordenEditando
              ? `Se guardará como copia «${comboEditando.nombre} Personalizado» SOLO para esta orden. El combo original del catálogo y las demás órdenes quedan como están.`
              : 'Esto modifica el combo del catálogo para las PRÓXIMAS órdenes. Para editar el combo de una orden sin tocar el catálogo, use el botón ✏️ de su fila.'}
          />
        )}
        <Form form={formCombo} layout="vertical">
          <Form.Item name="nombre" label="Nombre del combo" rules={[{ required: true, message: 'Indique el nombre' }]}>
            <Input placeholder="Ej: Combo Familiar" />
          </Form.Item>
          <Form.Item name="precio_usd" label="Precio (USD)" rules={[{ required: true, message: 'Indique el precio' }]}>
            <InputNumber min={1} max={100000} step={5} style={{ width: '100%' }} addonBefore="$" />
          </Form.Item>
          <Form.Item name="descripcion" label="Descripción (opcional)">
            <Input.TextArea rows={2} placeholder="Texto publicitario…" />
          </Form.Item>
          <Form.Item label="Foto promocional del combo">
            <Upload
              beforeUpload={() => false}
              maxCount={1}
              accept="image/*"
              fileList={fotoCombo}
              onChange={({ fileList }) => setFotoCombo(fileList)}
              listType="picture"
            >
              <Button icon={<PictureOutlined />}>Adjuntar foto del combo</Button>
            </Upload>
          </Form.Item>
          <Form.Item label="Composición del combo (producto, cantidad y unidad)" required style={{ marginBottom: 4 }}>
            <Form.List name="items" initialValue={[{ nombre: '', cantidad: 1, unidad: 'u' }]}>
              {(campos, { add, remove }) => (
                <>
                  {campos.map(({ key, name, ...resto }) => (
                    // Sin wrap: producto + cantidad + unidad caben en una sola
                    // fila gracias al ancho del drawer (640 px).
                    <Space key={key} align="baseline" style={{ display: 'flex', marginBottom: 4 }}>
                      <Form.Item
                        name={[name, 'nombre']} {...resto}
                        rules={[{ required: true, message: 'Producto' }]}
                        style={{ marginBottom: 0 }}
                      >
                        <AutoComplete
                          options={productosSugeridos.map(p => ({ value: p.nombre }))}
                          onSearch={(t) => cargarProductosSugeridos(t)}
                          placeholder="Producto (ej: Arroz)"
                          style={{ width: 240 }}
                          filterOption={false}
                        />
                      </Form.Item>
                      <Form.Item name={[name, 'cantidad']} initialValue={1} style={{ marginBottom: 0 }}>
                        <InputNumber min={1} max={999} style={{ width: 80 }} addonBefore="x" />
                      </Form.Item>
                      <Form.Item name={[name, 'unidad']} initialValue="u" style={{ marginBottom: 0 }}>
                        <Select options={UNIDADES} style={{ width: 140 }} placeholder="Unidad" />
                      </Form.Item>
                      {campos.length > 1 && (
                        <Button type="text" danger icon={<MinusCircleOutlined />} onClick={() => remove(name)} />
                      )}
                    </Space>
                  ))}
                  <Button type="dashed" icon={<PlusOutlined />} onClick={() => add({ nombre: '', cantidad: 1, unidad: 'u' })}
                    style={{ width: '100%', marginTop: 8 }}>
                    Añadir producto
                  </Button>
                  <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 4 }}>
                    Los productos se sugieren de la lista; si escribe uno nuevo se añade automáticamente.
                  </Text>
                </>
              )}
            </Form.List>
          </Form.Item>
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
          if (nuevo?.id) formOrden.setFieldValue('destinatario_id', nuevo.id);
        }}
      />

      {/* Modal confirmación de pago */}
      <Modal
        title={`💵 Confirmar pago — ${ordenPagar?.codigo || ''}`}
        open={!!ordenPagar}
        onCancel={() => setOrdenPagar(null)}
        onOk={confirmarPago}
        confirmLoading={confirmando}
        okText="Confirmar pago y notificar"
      >
        {ordenPagar && (
          <>
            <Descriptions size="small" column={1} bordered style={{ marginBottom: 14 }}>
              <Descriptions.Item label="Combo">{ordenPagar.combo?.nombre_display || ordenPagar.combo?.nombre}</Descriptions.Item>
              <Descriptions.Item label="Destinatario">
                {ordenPagar.destinatario?.nombre_completo}
                {' · '}{ordenPagar.destinatario?.reparto_display}
              </Descriptions.Item>
              <Descriptions.Item label="Precio del combo">
                <strong>${Number(ordenPagar.precio_usd).toFixed(2)}</strong>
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
              description="La orden entrará en la cola «Operaciones Destino»: Holguín comprará los productos y entregará el combo con foto de constancia."
            />
          </>
        )}
      </Modal>

      {/* Modal detalle de la orden (código clicable) */}
      <Modal
        title={`🎁 Orden ${detalle?.codigo || ''}`}
        open={!!detalle}
        onCancel={() => setDetalle(null)}
        width={640}
        footer={<Button onClick={() => setDetalle(null)}>Cerrar</Button>}
      >
        {detalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_ESTADO_COMBO[detalle.estado]}>
                {NOMBRE_ESTADO_COMBO[detalle.estado] || detalle.estado_display}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Combo">
              {detalle.combo?.nombre_display || detalle.combo?.nombre}
              {detalle.combo?.personalizado && (
                <Tag color="purple" style={{ marginLeft: 6 }}>Personalizado</Tag>
              )}
              {detalle.combo?.foto && (
                <Image src={urlMedia(detalle.combo.foto)} alt={detalle.combo.nombre}
                  style={{ display: 'block', maxWidth: 200, borderRadius: 8, marginTop: 6 }} />
              )}
            </Descriptions.Item>
            {detalle.combo?.items?.length > 0 && (
              <Descriptions.Item label="Productos del combo">
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {detalle.combo.items.map(i => (
                    <span key={i.id ?? i.nombre}>
                      <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 6 }} />
                      {i.cantidad} {i.unidad === 'u' ? '' : `${(i.unidad_display || i.unidad).split(' (')[0]} de `}{i.nombre}
                    </span>
                  ))}
                </div>
              </Descriptions.Item>
            )}
            <Descriptions.Item label="Cliente">{detalle.cliente?.nombre_completo} {detalle.cliente?.telefono ? `· ${detalle.cliente.telefono}` : ''}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{detalle.destinatario?.nombre_completo}</Descriptions.Item>
            <Descriptions.Item label="Domicilio">{detalle.destinatario?.domicilio_exacto}, {detalle.destinatario?.reparto_display}, {detalle.destinatario?.municipio_display}</Descriptions.Item>
            <Descriptions.Item label="Teléfonos">
              {[detalle.destinatario?.telefono, detalle.destinatario?.telefono2].filter(Boolean).join(' · ') || '—'}
            </Descriptions.Item>
            {detalle.costo_compra_usd != null && (
              <Descriptions.Item label="Costo de la compra">
                ${Number(detalle.costo_compra_usd).toFixed(2)}
                {detalle.nota_compra ? ` — ${detalle.nota_compra}` : ''}
              </Descriptions.Item>
            )}
            {detalle.metodo_pago && <Descriptions.Item label="Método de pago">{detalle.metodo_pago}</Descriptions.Item>}
            {detalle.referencia_pago && <Descriptions.Item label="Referencia">{detalle.referencia_pago}</Descriptions.Item>}
            {detalle.fecha_entrega && (
              <Descriptions.Item label="Entregado">
                {fmtFechaHora(detalle.fecha_entrega) || '—'}
                {detalle.observacion_entrega ? ` — ${detalle.observacion_entrega}` : ''}
              </Descriptions.Item>
            )}
            {detalle.foto_entrega && (
              <Descriptions.Item label="Constancia 1 (entrega)">
                {/* urlMedia: el backend devuelve ruta /media/... relativa */}
                <Space direction="vertical" size={6}>
                  <Image src={urlMedia(detalle.foto_entrega)} alt="Constancia de entrega" style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 8 }} />
                  <BotonDescargaFoto ruta={detalle.foto_entrega} nombre={`constancia_${detalle.codigo || detalle.id}.jpg`} />
                </Space>
              </Descriptions.Item>
            )}
            {detalle.foto_entrega_parcial && (
              <Descriptions.Item label="Constancia 2 (completación)">
                <Space direction="vertical" size={6}>
                  <Image src={urlMedia(detalle.foto_entrega_parcial)} alt="Completación de la entrega" style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 8 }} />
                  <BotonDescargaFoto ruta={detalle.foto_entrega_parcial} nombre={`constancia_completacion_${detalle.codigo || detalle.id}.jpg`} />
                </Space>
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>
    </div>
  );
};

export default CombosPage;
