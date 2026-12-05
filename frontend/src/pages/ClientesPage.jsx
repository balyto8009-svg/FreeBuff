// frontend/src/pages/ClientesPage.jsx
import { useState, useEffect, useRef } from 'react';
import { Table, Button, Modal, Form, Input, Select, Space, Card, Tag, message, Popconfirm, Tabs, Alert, Tooltip } from 'antd';
import { PlusOutlined, UserOutlined, PhoneOutlined, DeleteOutlined, EditOutlined, EnvironmentOutlined } from '@ant-design/icons';
import MapaSoloLectura from '../components/common/MapaDestinatario';
import {
  getClientes, createCliente, updateCliente, deleteCliente,
  getDestinatariosPorCliente, createDestinatario, updateDestinatario, deleteDestinatario,
  getDestinatarios,
} from '../api/apiService';
import { useAuth } from '../context/AuthContext';
import {
  FormularioDestinatarioCampos as FormularioDestinatario,
} from '../components/common/FormulariosContacto';

const ClientesPage = () => {
  const { permisos } = useAuth();
  const [clientes, setClientes] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [modalClienteOpen, setModalClienteOpen] = useState(false);
  const [modalDestinatarioOpen, setModalDestinatarioOpen] = useState(false);
  const [modalNuevoDestinatarioGlobal, setModalNuevoDestinatarioGlobal] = useState(false);
  const [clienteSeleccionado, setClienteSeleccionado] = useState(null);
  const [destinatarios, setDestinatarios] = useState([]);

  // Búsqueda global de destinatarios (con su cliente asociado)
  const [busqDestinatario, setBusqDestinatario] = useState('');
  const [destinatariosBusqueda, setDestinatariosBusqueda] = useState([]);
  const [cargandoDestinatariosBusq, setCargandoDestinatariosBusq] = useState(false);

  // Edición/eliminación según rol
  const [clienteEnEdicion, setClienteEnEdicion] = useState(null);
  const [destinatarioEnEdicion, setDestinatarioEnEdicion] = useState(null);

  // Solicitud #3: ver la ubicación con el mapa interno (sin abrir el navegador)
  const [destinatarioMapa, setDestinatarioMapa] = useState(null);

  // Adicionar destinatario desde la pestaña Destinatarios: cliente elegible
  const [clientesBusquedaGlobal, setClientesBusquedaGlobal] = useState([]);
  const [clienteGlobalId, setClienteGlobalId] = useState(null);

  const [formCliente] = Form.useForm();
  const [formDestinatario] = Form.useForm();
  const [formDestinatarioGlobal] = Form.useForm();
  const [formEditarCliente] = Form.useForm();
  const [formEditarDestinatario] = Form.useForm();

  // Contadores de secuencia: si el usuario escribe más rápido de lo que
  // responde el servidor, solo se acepta la respuesta del término más reciente.
  const clientesSeq = useRef(0);
  const destinatariosSeq = useRef(0);

  // Clientes: carga inicial y filtrado en vivo al escribir (debounce 300 ms)
  const buscarClientesTimer = useRef(null);
  // Destinatarios: mismo patrón, temporizador propio
  const buscarDestTimer = useRef(null);
  useEffect(() => {
    clearTimeout(buscarClientesTimer.current);
    buscarClientesTimer.current = setTimeout(() => cargarClientes(), 300);
    return () => clearTimeout(buscarClientesTimer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchTerm]);

  useEffect(() => () => {
    clearTimeout(buscarClientesTimer.current);
    clearTimeout(buscarDestTimer.current);
  }, []);

  // Lista inicial de destinatarios (búsqueda vacía = todos)
  useEffect(() => {
    buscarDestinatarios('');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const buscarDestinatarios = async (texto = busqDestinatario) => {
    const seq = ++destinatariosSeq.current;
    setCargandoDestinatariosBusq(true);
    try {
      const res = await getDestinatarios(texto ? { search: texto } : {});
      if (seq !== destinatariosSeq.current) return;
      setDestinatariosBusqueda(Array.isArray(res) ? res : (res.results || []));
    } catch (err) {
      if (seq !== destinatariosSeq.current) return;
      console.error(err);
      message.error('Error al buscar destinatarios');
    } finally {
      if (seq === destinatariosSeq.current) setCargandoDestinatariosBusq(false);
    }
  };

  const cargarClientes = async () => {
    const seq = ++clientesSeq.current;
    setLoading(true);
    try {
      const res = await getClientes(searchTerm);
      if (seq !== clientesSeq.current) return;
      setClientes(res.results || res || []);
    } catch (err) {
      if (seq !== clientesSeq.current) return;
      console.error(err);
      message.error('Error al cargar la lista de clientes');
    } finally {
      if (seq === clientesSeq.current) setLoading(false);
    }
  };

  const verDestinatarios = async (cliente) => {
    setClienteSeleccionado(cliente);
    try {
      const res = await getDestinatariosPorCliente(cliente.id);
      setDestinatarios(res || []);
      setModalDestinatarioOpen(true);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar los destinatarios asociados');
    }
  };

  const handleCrearCliente = async () => {
    try {
      const values = await formCliente.validateFields();
      setLoading(true);
      await createCliente(values);
      message.success('Cliente guardado exitosamente');
      formCliente.resetFields();
      setModalClienteOpen(false);
      cargarClientes();
    } catch (err) {
      console.error(err);
      message.error('Error al crear el cliente');
    } finally {
      setLoading(false);
    }
  };

  const handleCrearDestinatario = async (form = formDestinatario, cliente = clienteSeleccionado) => {
    try {
      const values = await form.validateFields();
      setLoading(true);

      const payload = {
        cliente_id: cliente?.id,
        ...values
      };

      await createDestinatario(payload);
      message.success('Destinatario vinculado exitosamente');
      form.resetFields();
      if (cliente) verDestinatarios(cliente);
      buscarDestinatarios();
    } catch (err) {
      console.error(err);
      const detalle = err.response?.data;
      if (detalle?.cliente || detalle?.cliente_id) {
        message.error('Indique a qué cliente (remitente) pertenece el destinatario');
      } else if (detalle?.detalle) {
        message.error(`Datos inválidos: ${JSON.stringify(detalle.detalle)}`);
      } else {
        message.error(detalle?.error || 'Error al registrar el destinatario');
      }
    } finally {
      setLoading(false);
    }
  };

  // ==========================================
  // EDITAR / ELIMINAR CLIENTE (según rol)
  // ==========================================
  const abrirEdicionCliente = (cliente) => {
    setClienteEnEdicion(cliente);
    formEditarCliente.setFieldsValue({
      nombre_completo: cliente.nombre_completo,
      telefono: cliente.telefono,
      domicilio: cliente.domicilio,
      email: cliente.email,
    });
  };

  const guardarEdicionCliente = async () => {
    try {
      const values = await formEditarCliente.validateFields();
      setLoading(true);
      await updateCliente(clienteEnEdicion.id, values);
      message.success('Cliente actualizado');
      setClienteEnEdicion(null);
      cargarClientes();
    } catch (err) {
      if (!err?.errorFields) {
        message.error(err?.response?.data?.error || 'Error al actualizar el cliente');
      }
    } finally {
      setLoading(false);
    }
  };

  const eliminarCliente = async (cliente) => {
    try {
      await deleteCliente(cliente.id);
      message.success('Cliente eliminado');
      cargarClientes();
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo eliminar el cliente');
    }
  };

  // ==========================================
  // EDITAR / ELIMINAR DESTINATARIO (según rol)
  // ==========================================
  const abrirEdicionDestinatario = (dest) => {
    setDestinatarioEnEdicion(dest);
    formEditarDestinatario.setFieldsValue({
      nombre_completo: dest.nombre_completo,
      ci: dest.ci,
      domicilio_exacto: dest.domicilio_exacto,
      provincia: dest.provincia || 'HOL',
      municipio: dest.municipio || 'HLG',
      reparto: dest.reparto,
      telefono: dest.telefono,
      telefono2: dest.telefono2,
      referencias: dest.referencias,
      latitud: dest.latitud ?? 20.88691871,
      longitud: dest.longitud ?? -76.25923043,
    });
  };

  // Recarga la lista (modal de destinatarios del cliente y/o la búsqueda)
  const recargarDestinatarios = () => {
    if (clienteSeleccionado) verDestinatarios(clienteSeleccionado);
    buscarDestinatarios();
  };

  const guardarEdicionDestinatario = async () => {
    try {
      const values = await formEditarDestinatario.validateFields();
      setLoading(true);
      await updateDestinatario(destinatarioEnEdicion.id, values);
      message.success('Destinatario actualizado');
      setDestinatarioEnEdicion(null);
      recargarDestinatarios();
    } catch (err) {
      if (!err?.errorFields) {
        message.error(err?.response?.data?.error || 'Error al actualizar el destinatario');
      }
    } finally {
      setLoading(false);
    }
  };

  const eliminarDestinatario = async (dest) => {
    try {
      await deleteDestinatario(dest.id);
      message.success('Destinatario eliminado');
      recargarDestinatarios();
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo eliminar el destinatario');
    }
  };

  // Tabla compacta (Modern UI): mismas filas de baja densidad que las de la
  // pestaña Destinatarios; las acciones pasan a iconos con tooltip.
  const columns = [
    { title: 'Cliente (Nombre y Apellidos)', dataIndex: 'nombre_completo', key: 'nombre', render: t => <strong>{t}</strong> },
    { title: 'Teléfono', dataIndex: 'telefono', key: 'telefono', render: t => t ? <a href={`tel:${t}`}><PhoneOutlined /> {t}</a> : '-' },
    { title: 'Domicilio Miami', dataIndex: 'domicilio', key: 'domicilio', ellipsis: true },
    { title: 'Email', dataIndex: 'email', key: 'email', ellipsis: true },
    {
      title: 'Acciones',
      key: 'acciones',
      width: 140,
      render: (_, record) => (
        <Space size={4} wrap={false}>
          <Tooltip title="Gestión de Destinatarios">
            <Button type="primary" size="small" icon={<UserOutlined />} onClick={() => verDestinatarios(record)} />
          </Tooltip>
          {permisos?.editarClientes && (
            <Tooltip title="Editar cliente">
              <Button size="small" icon={<EditOutlined />} onClick={() => abrirEdicionCliente(record)} />
            </Tooltip>
          )}
          {permisos?.eliminarClientes && (
            <Popconfirm
              title="¿Eliminar este cliente?"
              description="Se eliminará junto con sus destinatarios si no tienen paquetes."
              onConfirm={() => eliminarCliente(record)}
            >
              <Button size="small" danger icon={<DeleteOutlined />} title="Eliminar cliente" />
            </Popconfirm>
          )}
        </Space>
      )
    }
  ];

  return (
    <div style={{ padding: 24, backgroundColor: '#f4f6f9', minHeight: '100vh' }}>
      <div style={{ marginBottom: 20 }}>
        <h2 style={{ margin: 0, fontWeight: 700, color: '#001529' }}>👥 Directorio de Clientes y Destinatarios</h2>
        <p style={{ color: '#666', margin: 0 }}>Administre los clientes remitentes y sus destinatarios vinculados en Cuba.</p>
      </div>

      <Tabs
        defaultActiveKey="clientes"
        items={[
          {
            key: 'clientes',
            label: 'Clientes',
            children: (
              <Card
                title="Clientes"
                extra={
                  <Space wrap>
                    {permisos?.crearClientes && (
                      <Button type="primary" icon={<PlusOutlined />} onClick={() => {
                        // Si el cliente se buscó y NO existe, el nombre escrito
                        // en la búsqueda precarga el formulario de registro.
                        formCliente.resetFields();
                        if (searchTerm.trim()) formCliente.setFieldsValue({ nombre_completo: searchTerm.trim() });
                        setModalClienteOpen(true);
                      }}>
                        Registrar Nuevo Cliente
                      </Button>
                    )}
                    <Input.Search
                      placeholder="Buscar cliente por nombre, teléfono o email..."
                      allowClear
                      style={{ width: 320 }}
                      value={searchTerm}
                      onChange={(e) => setSearchTerm(e.target.value)}
                    />
                  </Space>
                }
              >
                {/* size="middle": mismo alto de fila que la tabla de
                    destinatarios (Modern UI, densidad uniforme) */}
                <Table columns={columns} dataSource={clientes} rowKey="id" loading={loading} size="middle" />
              </Card>
            ),
          },
          {
            key: 'destinatarios',
            label: 'Destinatarios',
            children: (
              <Card
                title="Destinatarios"
                extra={
                  <Space wrap>
                    {permisos?.crearDestinatarios && (
                      <Button type="primary" icon={<PlusOutlined />}
                              onClick={() => {
                                formDestinatarioGlobal.resetFields();
                                if (busqDestinatario.trim()) formDestinatarioGlobal.setFieldsValue({ nombre_completo: busqDestinatario.trim() });
                                setModalNuevoDestinatarioGlobal(true);
                              }}>
                        Adicionar Destinatario
                      </Button>
                    )}
                    <Input.Search
                      placeholder="Buscar por nombre, CI, teléfono o dirección..."
                      allowClear
                      enterButton
                      style={{ width: 320 }}
                      value={busqDestinatario}
                      onChange={(e) => {
                        const v = e.target.value;
                        setBusqDestinatario(v);
                        clearTimeout(buscarDestTimer.current);
                        buscarDestTimer.current = setTimeout(() => buscarDestinatarios(v), 300);
                      }}
                    />
                  </Space>
                }
              >
                <Table
                  dataSource={destinatariosBusqueda}
                  rowKey="id"
                  loading={cargandoDestinatariosBusq}
                  size="small"
                  pagination={{ pageSize: 10, showTotal: (t) => `Total ${t} destinatarios` }}
                  columns={[
                    {
                      title: 'Destinatario',
                      dataIndex: 'nombre_completo',
                      key: 'nombre',
                      render: (t) => <strong>{t}</strong>,
                    },
                    {
                      title: 'Cliente asociado',
                      dataIndex: 'cliente_nombre',
                      key: 'cliente',
                      render: (t) => t || <span style={{ color: '#bbb' }}>—</span>,
                    },
                    { title: 'CI', dataIndex: 'ci', key: 'ci', width: 120 },
                    {
                      title: 'Reparto',
                      key: 'reparto',
                      render: (_, r) => (r.reparto_display || r.reparto)
                        ? <Tag color="geekblue">{r.reparto_display || r.reparto}</Tag>
                        : '—',
                    },
                    { title: 'Dirección', dataIndex: 'domicilio_exacto', key: 'dir', ellipsis: true },
                    {
                      title: 'Teléfonos',
                      key: 'tels',
                      render: (_, r) => (
                        <Space size={4} wrap>
                          {r.telefono && <a href={`tel:${r.telefono}`}><PhoneOutlined /> {r.telefono}</a>}
                          {r.telefono2 && <a href={`tel:${r.telefono2}`}><PhoneOutlined /> {r.telefono2}</a>}
                          {!r.telefono && !r.telefono2 && '—'}
                        </Space>
                      ),
                    },
                    {
                      title: 'Acciones',
                      key: 'acciones',
                      width: 130,
                      render: (_, r) => (
                        <Space size={4} wrap={false}>
                          {r.latitud && r.longitud && (
                            <Button
                              size="small"
                              type="link"
                              icon={<EnvironmentOutlined />}
                              onClick={() => setDestinatarioMapa(r)}
                            />
                          )}
                          {permisos?.editarDestinatarios && (
                            <Button size="small" icon={<EditOutlined />} title="Editar destinatario" onClick={() => abrirEdicionDestinatario(r)} />
                          )}
                          {permisos?.eliminarDestinatarios && (
                            <Popconfirm
                              title="¿Eliminar este destinatario?"
                              onConfirm={() => eliminarDestinatario(r)}
                            >
                              <Button size="small" danger icon={<DeleteOutlined />} title="Eliminar destinatario" />
                            </Popconfirm>
                          )}
                        </Space>
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          },
        ]}
      />

      {/* MODAL ADICIONAR DESTINATARIO (desde la pestaña Destinatarios) */}
      <Modal
        title="📍 Adicionar Destinatario"
        open={modalNuevoDestinatarioGlobal}
        onCancel={() => setModalNuevoDestinatarioGlobal(false)}
        width={720}
        footer={null}
      >
        <Alert
          type="info" showIcon style={{ marginBottom: 12 }}
          message="Seleccione el cliente (remitente en Miami) al que pertenece el destinatario."
        />
        <Form.Item label="Cliente (remitente en Miami)" required style={{ marginBottom: 12 }}>
          <Select
            showSearch
            placeholder="Buscar cliente por nombre o teléfono…"
            filterOption={false}
            onSearch={(v) => {
              getClientes(v).then((res) => setClientesBusquedaGlobal(res.results || res || []));
            }}
            onFocus={() => {
              getClientes('').then((res) => setClientesBusquedaGlobal(res.results || res || []));
            }}
            optionFilterProp="children"
            onChange={(v) => setClienteGlobalId(v)}
            options={clientesBusquedaGlobal.map((c) => ({
              value: c.id,
              label: `${c.nombre_completo}${c.telefono ? ` · ${c.telefono}` : ''}`,
            }))}
          />
        </Form.Item>
        <Form form={formDestinatarioGlobal} layout="vertical" autoComplete="off"
              onFinish={() => handleCrearDestinatario(formDestinatarioGlobal, { id: clienteGlobalId })}>
          <FormularioDestinatario form={formDestinatarioGlobal} />
          <Button type="primary" htmlType="submit" icon={<PlusOutlined />} loading={loading} block>
            Guardar Destinatario
          </Button>
        </Form>
      </Modal>

      {/* MODAL NUEVO CLIENTE */}
      <Modal
        title="👤 Registrar Cliente"
        open={modalClienteOpen}
        onCancel={() => setModalClienteOpen(false)}
        onOk={handleCrearCliente}
        confirmLoading={loading}
        okText="Guardar Cliente"
        cancelText="Cancelar"
      >
        <Form form={formCliente} layout="vertical" autoComplete="off">
          <Form.Item name="nombre_completo" label="Nombre y Apellido" rules={[{ required: true, message: 'Ingrese nombre y apellido' }]}>
            <Input placeholder="Ej: Juan Pérez" autoComplete="off" />
          </Form.Item>
          <Form.Item name="telefono" label="Teléfono" rules={[{ required: true, message: 'Teléfono obligatorio' }]}>
            <Input placeholder="+1 (305) 555-0123" autoComplete="off" />
          </Form.Item>
          <Form.Item name="domicilio" label="Dirección Exacta">
            <Input placeholder="Ej: 123 Main St, Miami, FL 33101" autoComplete="off" />
          </Form.Item>
          <Form.Item name="email" label="Correo Electrónico">
            <Input placeholder="cliente@email.com" autoComplete="off" />
          </Form.Item>
        </Form>
      </Modal>

      {/* MODAL DESTINATARIOS VINCULADOS */}
      <Modal
        title={`🌴 Destinatarios Vinculados a: ${clienteSeleccionado?.nombre_completo}`}
        open={modalDestinatarioOpen}
        onCancel={() => setModalDestinatarioOpen(false)}
        width={850}
        footer={null}
      >
        <h3 style={{ marginTop: 8, marginBottom: 12 }}>📋 Destinatarios Registrados ({destinatarios.length}):</h3>
        <Table
          dataSource={destinatarios}
          rowKey="id"
          pagination={false}
          columns={[
            { title: 'Nombre Completo', dataIndex: 'nombre_completo', render: t => <strong>{t}</strong> },
            { title: 'CI', dataIndex: 'ci' },
            { title: 'Reparto', dataIndex: 'reparto_display', render: (t, r) => <Tag color="geekblue">{t || r.reparto}</Tag> },
            { title: 'Dirección', dataIndex: 'domicilio_exacto' },
            { title: 'Teléfonos', render: (_, r) => (
              <Space>
                {r.telefono && <a href={`tel:${r.telefono}`}><PhoneOutlined /> {r.telefono}</a>}
                {r.telefono2 && <a href={`tel:${r.telefono2}`}><PhoneOutlined /> {r.telefono2}</a>}
              </Space>
            )},
            { title: 'Mapa', render: (_, r) => r.latitud && r.longitud ? (
              <Button
                size="small"
                type="link"
                icon={<EnvironmentOutlined />}
                onClick={() => setDestinatarioMapa(r)}
              >
                📍 Ubicación
              </Button>
            ) : '-' },
            { title: 'Acciones', key: 'acciones', width: 120, render: (_, r) => (
              <Space size={4} wrap={false}>
                {permisos?.editarDestinatarios && (
                  <Button size="small" icon={<EditOutlined />} title="Editar destinatario" onClick={() => abrirEdicionDestinatario(r)} />
                )}
                {permisos?.eliminarDestinatarios && (
                  <Popconfirm
                    title="¿Eliminar este destinatario?"
                    onConfirm={() => eliminarDestinatario(r)}
                  >
                    <Button size="small" danger icon={<DeleteOutlined />} title="Eliminar destinatario" />
                  </Popconfirm>
                )}
              </Space>
            )},
          ]}
        />

        {permisos?.crearDestinatarios && (
          <Card
            title="➕ Agregar Destinatario"
            size="small"
            style={{
              marginTop: 24,
              background: 'linear-gradient(180deg, rgba(20,98,176,0.04), rgba(20,98,176,0.08))',
              borderColor: 'rgba(20,98,176,0.25)',
            }}
          >
            <Form form={formDestinatario} layout="vertical" onFinish={handleCrearDestinatario} autoComplete="off">
              <FormularioDestinatario form={formDestinatario} />
              <Button type="primary" htmlType="submit" icon={<PlusOutlined />} loading={loading} block>
                Guardar y Vincular Destinatario
              </Button>
            </Form>
          </Card>
        )}
        {!permisos?.crearDestinatarios && (
          <p style={{ color: '#999', fontStyle: 'italic', marginTop: 24 }}>
            Su rol puede consultar y editar los destinatarios existentes, pero no crear nuevos.
          </p>
        )}
      </Modal>

      {/* MODAL EDITAR CLIENTE (Miami: admin/supervisor/empleado) */}
      <Modal
        title={`✏️ Editar Cliente: ${clienteEnEdicion?.nombre_completo || ''}`}
        open={!!clienteEnEdicion}
        onCancel={() => setClienteEnEdicion(null)}
        onOk={guardarEdicionCliente}
        confirmLoading={loading}
        okText="Guardar Cambios"
        cancelText="Cancelar"
      >
        <Form form={formEditarCliente} layout="vertical" autoComplete="off">
          <Form.Item name="nombre_completo" label="Nombre y Apellido" rules={[{ required: true, message: 'Ingrese nombre y apellido' }]}>
            <Input placeholder="Ej: Juan Pérez" autoComplete="off" />
          </Form.Item>
          <Form.Item name="telefono" label="Teléfono" rules={[{ required: true, message: 'Teléfono obligatorio' }]}>
            <Input placeholder="+1 (305) 555-0123" autoComplete="off" />
          </Form.Item>
          <Form.Item name="domicilio" label="Dirección Exacta">
            <Input placeholder="Ej: 123 Main St, Miami, FL 33101" autoComplete="off" />
          </Form.Item>
          <Form.Item name="email" label="Correo Electrónico">
            <Input placeholder="cliente@email.com" autoComplete="off" />
          </Form.Item>
        </Form>
      </Modal>

      {/* MODAL MAPA INTERNO (solicitud #3) */}
      <Modal
        title={`🗺️ Ubicación — ${destinatarioMapa?.nombre_completo || ''}`}
        open={!!destinatarioMapa}
        onCancel={() => setDestinatarioMapa(null)}
        footer={[
          <Button key="cerrar" onClick={() => setDestinatarioMapa(null)}>Cerrar</Button>,
          <Button
            key="gps" type="primary" icon={<EnvironmentOutlined />}
            onClick={() => window.open(`geo:${destinatarioMapa.latitud},${destinatarioMapa.longitud}`, '_blank')}
          >
            Abrir GPS del móvil
          </Button>,
        ]}
        width={720}
      >
        {destinatarioMapa && (
          <MapaSoloLectura
            latitud={destinatarioMapa.latitud}
            longitud={destinatarioMapa.longitud}
            nombre={destinatarioMapa.nombre_completo}
          />
        )}
      </Modal>

      {/* MODAL EDITAR DESTINATARIO (Miami y Holguín) */}
      <Modal
        title={`✏️ Editar Destinatario: ${destinatarioEnEdicion?.nombre_completo || ''}`}
        open={!!destinatarioEnEdicion}
        onCancel={() => setDestinatarioEnEdicion(null)}
        onOk={guardarEdicionDestinatario}
        confirmLoading={loading}
        okText="Guardar Cambios"
        cancelText="Cancelar"
        width={720}
      >
        <Form form={formEditarDestinatario} layout="vertical">
          <FormularioDestinatario form={formEditarDestinatario} />
        </Form>
      </Modal>
    </div>
  );
};

export default ClientesPage;
