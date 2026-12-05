// frontend/src/pages/PaquetesPage.jsx
// Gestión de Paquetes (Miami).
// Corrección #6: edición de paquetes + selección para consolidar.
// Corrección #9: sin acción "En tránsito" manual (solo vía bulto/vuelo).
// Corrección #11: el detalle muestra la foto de recepción y la de entrega.
// Corrección #16: filtro por defecto "no entregados".
import { useEffect, useRef, useState } from 'react';
import { Table, Button, Space, Tag, Input, Select, Badge, Modal, Descriptions, Image, message, Alert, Popconfirm } from 'antd';
import { CodigoClicable } from '../components/common/DetallePaqueteModal';
import DetalleBultoModal from '../components/common/DetalleBultoModal';
import { PlusOutlined, EyeOutlined, EditOutlined, SearchOutlined, FilePdfOutlined, ShoppingOutlined, StopOutlined, ReloadOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { getPaquetes, getPaquete, deletePaquete, getFacturaUrl } from '../api/apiService';
import { ProductosAgrupados } from '../components/common/DetallePaqueteModal';
import { fmtFechaHora } from '../utils/fechas';
import { MEDIA_BASE } from '../config/media';
import { useAuth } from '../context/AuthContext';
import NuevoPaqueteModal from './NuevoPaqueteModal';
import { formatearLb } from '../utils/peso';

const { Option } = Select;

const PaquetesPage = () => {
  const { permisos } = useAuth();
  // Holguín y mensajeros entran en SOLO LECTURA: ven los paquetes y pueden
  // abrir el detalle/factura, pero no crean, editan ni consolidan
  const puedeOperar = !!permisos?.recibirPaquetes;
  const [paquetes, setPaquetes] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [filtroEstado, setFiltroEstado] = useState('activos'); // #16: solo no entregados por defecto
  const [modalNuevoVisible, setModalNuevoVisible] = useState(false);
  const [paqueteEditar, setPaqueteEditar] = useState(null);
  const [paqueteDetalle, setPaqueteDetalle] = useState(null);
  const [detalleLoading, setDetalleLoading] = useState(false);
  // Detalle de bulto (columna Bulto y etiqueta del modal de detalle):
  // el fetch y el render viven en DetalleBultoModal (compartido con Holguín)
  const [bultoIdDetalle, setBultoIdDetalle] = useState(null);
  const [total, setTotal] = useState(0);

  // Descarte de respuestas obsoletas cuando la búsqueda va rápido
  const peticionIdRef = useRef(0);

  const cargarPaquetes = async () => {
    const peticionId = ++peticionIdRef.current;
    setLoading(true);
    try {
      const params = {};
      if (searchTerm) params.search = searchTerm;
      if (filtroEstado && filtroEstado !== 'activos' && filtroEstado !== 'todos') params.estado = filtroEstado;

      const data = await getPaquetes(params);
      if (peticionId !== peticionIdRef.current) return;
      let lista = data.results || data || [];
      if (filtroEstado === 'activos') {
        lista = lista.filter(p => p.estado !== 'entregado');
      }
      setPaquetes(lista);
      setTotal(data.count ?? lista.length);
    } catch (error) {
      if (peticionId !== peticionIdRef.current) return;
      console.error('❌ Error al cargar paquetes:', error);
      message.error('Error al cargar paquetes');
    } finally {
      if (peticionId === peticionIdRef.current) setLoading(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(cargarPaquetes, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchTerm, filtroEstado]);

  const cancelarPaquete = async (record) => {
    try {
      await deletePaquete(record.id);
      message.success(`Paquete ${record.codigo_seguimiento} eliminado`);
      cargarPaquetes();
    } catch (error) {
      console.error('❌ Error al eliminar el paquete:', error);
      message.error(error?.response?.data?.error || 'Error al eliminar el paquete');
    }
  };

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

  const columns = [
    {
      title: 'Código',
      dataIndex: 'codigo_seguimiento',
      key: 'codigo',
      fixed: 'left',
      width: 150,
      render: (t, record) => (
        <CodigoClicable codigo={t}
          cliente={record.cliente?.nombre_completo}
          destinatario={record.destinatario?.nombre_completo}
          estado={record.estado_display || record.estado}
          onClick={() => verDetalle(record.id)} />
      ),
    },
    {
      title: 'Cliente',
      dataIndex: ['cliente', 'nombre_completo'],
      key: 'cliente',
      render: (text) => text || 'N/A',
    },
    {
      title: 'Destinatario',
      dataIndex: ['destinatario', 'nombre_completo'],
      key: 'destinatario',
      render: (text) => text || 'N/A',
    },
    {
      title: 'Bulto',
      dataIndex: 'codigo_bulto',
      key: 'bulto',
      render: (bulto, record) => bulto
        ? <CodigoClicable codigo={bulto}
            cliente={record.cliente?.nombre_completo}
            destinatario={record.destinatario?.nombre_completo}
            estado={record.estado_display || record.estado}
            onClick={() => record.bulto_id && setBultoIdDetalle(record.bulto_id)} />
        : <span style={{ color: '#bbb' }}>—</span>,
    },
    {
      title: 'Peso (Lb)',
      dataIndex: 'peso_total_kg',
      key: 'peso',
      render: (peso) => formatearLb(peso),
    },
    {
      title: 'Tarifa ($)',
      dataIndex: 'tarifa',
      key: 'tarifa',
      render: (tarifa) => `$${Number(tarifa ?? 0).toFixed(2)}`,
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
      render: (fecha) => fecha ? new Date(fecha).toLocaleDateString('es-ES') : 'N/A',
    },
    {
      title: 'Acciones',
      key: 'acciones',
      fixed: 'right',
      width: 170,
      render: (_, record) => (
        <Space size={4}>
          <Button
            type="primary"
            icon={<EyeOutlined />}
            size="small"
            title="Ver detalle"
            loading={detalleLoading && paqueteDetalle?.id === record.id}
            onClick={() => verDetalle(record.id)}
          />
          {puedeOperar && record.estado === 'recibido' && (
            <Button
              type="default"
              icon={<EditOutlined />}
              size="small"
              title="Editar paquete"
              onClick={() => setPaqueteEditar(record)}
            />
          )}
          <Button
            type="default"
            icon={<FilePdfOutlined />}
            size="small"
            title="Factura PDF del paquete"
            onClick={() => window.open(getFacturaUrl(record.id), '_blank')}
          />
          {puedeOperar && record.estado !== 'entregado' && (
            <Popconfirm
              title="¿Eliminar este paquete?"
              description="El paquete se elimina junto con su factura y seguimiento."
              onConfirm={() => cancelarPaquete(record)}
              okText="Eliminar" cancelText="No"
              okButtonProps={{ danger: true }}
            >
              <Button type="default" danger icon={<StopOutlined />} size="small" title="Cancelar / eliminar paquete" />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  const verDetalle = async (id) => {
    setDetalleLoading(true);
    try {
      const data = await getPaquete(id);
      setPaqueteDetalle(data);
    } catch (error) {
      console.error('❌ Error al cargar detalle:', error);
      message.error('Error al cargar el detalle del paquete');
    } finally {
      setDetalleLoading(false);
    }
  };

  const urlMedia = (ruta) => {
    if (!ruta) return null;
    return ruta.startsWith('http') ? ruta : `${MEDIA_BASE}${ruta}`;
  };

  const navigate = useNavigate();

  return (
    <div style={{ padding: '24px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <h2>Gestión de Paquetes</h2>
        <Space>
          {puedeOperar ? (
            <>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setModalNuevoVisible(true)}
              >
                Nuevo Paquete
              </Button>
              <Button
                type="primary"
                ghost
                icon={<ShoppingOutlined />}
                onClick={() => navigate('/gestion?tab=bultos')}
                title="Confección de Bultos & Maletines (consolidación de paquetes)"
              >
                Bultos & Maletines
              </Button>
            </>
          ) : (
            <Tag color="cyan" style={{ fontSize: 13, padding: '6px 12px' }}>
              👁 Modo consulta: el personal de destino solo puede ver los paquetes y su factura
            </Tag>
          )}
          <Button icon={<ReloadOutlined />} onClick={cargarPaquetes}>Actualizar</Button>
        </Space>
      </div>

      {!puedeOperar && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="Vista de solo lectura"
          description="Como personal de destino o mensajero puede consultar los paquetes y su factura, pero la creación y edición se realiza en la sede de Miami."
        />
      )}

      <div style={{ marginBottom: 16, display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        <Input
          placeholder="Buscar por código, cliente..."
          prefix={<SearchOutlined />}
          style={{ width: 300 }}
          onChange={(e) => setSearchTerm(e.target.value)}
          value={searchTerm}
          allowClear
        />
        <Select
          placeholder="Filtrar por estado"
          style={{ width: 220 }}
          onChange={setFiltroEstado}
          value={filtroEstado}
        >
          <Option value="activos">🔄 No entregados (en curso)</Option>
          <Option value="todos">Todos</Option>
          <Option value="recibido">📋 Recibido</Option>
          <Option value="consolidado">📦 Consolidado</Option>
          <Option value="en_transito">✈️ En Tránsito</Option>
          <Option value="en_cuba">🌴 En Cuba</Option>
          <Option value="entregado">✅ Entregado</Option>
        </Select>
        <span style={{ marginLeft: 'auto', color: '#666' }}>
          Total: {total} paquetes
        </span>
      </div>

      <Table
        columns={columns}
        dataSource={paquetes}
        loading={loading}
        rowKey="id"
        scroll={{ x: 1200 }}
        pagination={{
          total: total,
          pageSize: 20,
          showSizeChanger: true,
          showTotal: (t) => `Total ${t} paquetes`,
        }}
      />

      {/* ALTA / EDICIÓN DE PAQUETE */}
      <NuevoPaqueteModal
        open={modalNuevoVisible || !!paqueteEditar}
        onClose={() => {
          setModalNuevoVisible(false);
          setPaqueteEditar(null);
        }}
        onSuccess={cargarPaquetes}
        paqueteEditar={paqueteEditar}
      />

      {/* DETALLE CON FOTOS (#11) */}
      <Modal
        title={`📦 Detalle ${paqueteDetalle?.codigo_seguimiento || ''}`}
        open={!!paqueteDetalle}
        onCancel={() => setPaqueteDetalle(null)}
        width={720}
        footer={[
          <Button key="pdf" type="primary" icon={<FilePdfOutlined />} onClick={() => window.open(getFacturaUrl(paqueteDetalle.id), '_blank')}>
            Factura PDF
          </Button>,
          <Button key="paquete" type="default" icon={<EyeOutlined />} onClick={() => setPaqueteDetalle(null)}>

            Volver al paquete

          </Button>,
          paqueteDetalle?.bulto_id && (
            <Button key="bulto" icon={<EyeOutlined />} onClick={() => setBultoIdDetalle(paqueteDetalle.bulto_id)}>
              Ver bulto
            </Button>
          ),
          <Button key="cerrar" onClick={() => setPaqueteDetalle(null)}>Cerrar</Button>,
        ]}
      >
        {paqueteDetalle && (
          <div>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="Estado" span={2}>
                <Tag color={getEstadoColor(paqueteDetalle.estado)}>{paqueteDetalle.estado_display}</Tag>
                {paqueteDetalle.codigo_bulto && (
                  <CodigoClicable codigo={`Bulto ${paqueteDetalle.codigo_bulto}`}
                    cliente={paqueteDetalle.cliente?.nombre_completo}
                    destinatario={paqueteDetalle.destinatario?.nombre_completo}
                    estado={paqueteDetalle.estado_display || paqueteDetalle.estado}
                    onClick={() => paqueteDetalle.bulto_id && setBultoIdDetalle(paqueteDetalle.bulto_id)} />
                )}
                <Button
                  size="small"
                  ghost
                  icon={<EyeOutlined />}
                  onClick={() => setBultoIdDetalle(paqueteDetalle.bulto_id)}
                  style={{ marginLeft: 8 }}
                >
                  Ver bulto
                </Button>
                <Button
                  size="small"
                  ghost
                  icon={<EyeOutlined />}
                  onClick={() => setPaqueteDetalle(null)}
                  style={{ marginLeft: 8 }}
                >
                  Volver al paquete
                </Button>
                {paqueteDetalle.fecha_salida_vuelo && (
                  <Tag>Salida vuelo: {fmtFechaHora(paqueteDetalle.fecha_salida_vuelo)}</Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="Cliente">
                {paqueteDetalle.cliente?.nombre_completo}{' '}
                {paqueteDetalle.cliente?.telefono && (
                  <a href={`tel:${paqueteDetalle.cliente.telefono}`}>({paqueteDetalle.cliente.telefono})</a>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="Destinatario">
                {paqueteDetalle.destinatario?.nombre_completo}{' '}
                {paqueteDetalle.destinatario?.telefono && (
                  <a href={`tel:${paqueteDetalle.destinatario.telefono}`}>({paqueteDetalle.destinatario.telefono})</a>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="Dirección" span={2}>
                {paqueteDetalle.destinatario?.domicilio_exacto}
                {paqueteDetalle.destinatario?.reparto_display ? `, ${paqueteDetalle.destinatario.reparto_display}` : ''}
                {paqueteDetalle.destinatario?.municipio_display ? `, ${paqueteDetalle.destinatario.municipio_display}` : ''}
              </Descriptions.Item>
              <Descriptions.Item label="Peso total">{formatearLb(paqueteDetalle.peso_total_kg)}</Descriptions.Item>
              <Descriptions.Item label="Tarifa">${Number(paqueteDetalle.tarifa ?? 0).toFixed(2)}</Descriptions.Item>
              <Descriptions.Item label="Entrega estimada">
                {paqueteDetalle.fecha_entrega_estimada || '—'}
              </Descriptions.Item>
              <Descriptions.Item label="Entrega real">
                {paqueteDetalle.fecha_entrega_real
                  ? fmtFechaHora(paqueteDetalle.fecha_entrega_real)
                  : '—'}
              </Descriptions.Item>
            </Descriptions>

            {/* FOTOS: recepción (paquete listo) y entrega (#11) */}
            <div style={{ marginTop: 16 }}>
              <h4 style={{ marginBottom: 8 }}>📸 Fotografías</h4>
              <Space size="large" wrap>
                <div style={{ textAlign: 'center' }}>
                  <p style={{ margin: 0, fontSize: 12, color: '#666' }}>Recepción (paquete listo)</p>
                  {urlMedia(paqueteDetalle.foto) ? (
                    <Image
                      src={urlMedia(paqueteDetalle.foto)}
                      alt="Foto del paquete"
                      width={180}
                      style={{ borderRadius: 6, border: '1px solid #eee' }}
                    />
                  ) : (
                    <div style={{
                      width: 180, height: 120, display: 'flex', alignItems: 'center', justifyContent: 'center',
                      background: '#fafafa', border: '1px dashed #ddd', borderRadius: 6, color: '#bbb', fontSize: 12,
                    }}>
                      Sin foto de recepción
                    </div>
                  )}
                </div>
                <div style={{ textAlign: 'center' }}>
                  <p style={{ margin: 0, fontSize: 12, color: '#666' }}>Constancia de entrega</p>
                  {paqueteDetalle.foto_entrega && urlMedia(paqueteDetalle.foto_entrega) ? (
                    <Image
                      src={urlMedia(paqueteDetalle.foto_entrega)}
                      alt="Constancia de entrega"
                      width={180}
                      style={{ borderRadius: 6, border: '1px solid #eee' }}
                    />
                  ) : (
                    <div style={{
                      width: 180, height: 120, display: 'flex', alignItems: 'center', justifyContent: 'center',
                      background: '#fafafa', border: '1px dashed #ddd', borderRadius: 6, color: '#bbb', fontSize: 12,
                    }}>
                      {paqueteDetalle.estado === 'entregado'
                        ? 'Sin constancia registrada'
                        : 'Disponible al entregar'}
                    </div>
                  )}
                </div>
              </Space>
            </div>

            <div style={{ marginTop: 16 }}>
              <p style={{ marginBottom: 8 }}>
                <strong>📦 Productos del paquete (por categoría):</strong>
              </p>
              <ProductosAgrupados
                productos={paqueteDetalle.productos}
                categoriasDesglose={paqueteDetalle.categorias_desglose}
                descripcion={paqueteDetalle.descripcion}
              />
            </div>
          </div>
        )}
      </Modal>

      {/* DETALLE DEL BULTO (código clicable de la columna Bulto) */}
      <DetalleBultoModal
        bultoId={bultoIdDetalle}
        onClose={() => setBultoIdDetalle(null)}
        onVerPaquete={(p) => { setBultoIdDetalle(null); verDetalle(p.id); }}
      />
    </div>
  );
};

export default PaquetesPage;
