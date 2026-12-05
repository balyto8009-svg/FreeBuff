/** @type &patch: segui-bultos-reuse-detalle
 * Reutiliza DetalleBultoModal compartido en lugar del modal de detalle inline.
 */
import { useEffect, useState } from 'react';
import { Table, Button, Card, Tag, Space, Modal, message, Typography, Tooltip } from 'antd';
import { ReloadOutlined, SendOutlined, StopOutlined, PrinterOutlined } from '@ant-design/icons';
import QRCode from 'qrcode';
import {
  getBultos, getBulto, getEtiquetaBulto, salirVuelo, cancelarBulto,
} from '../api/apiService';
import { CodigoClicable } from '../components/common/DetallePaqueteModal';
import { formatearLb } from '../utils/peso';
import DetalleBultoModal from '../components/common/DetalleBultoModal';
import { useAuth } from '../context/AuthContext';
import { fmtFechaHora } from '../utils/fechas';

const { Text, Title } = Typography;

const ESTADO_BULTO = {
  consolidado: { color: 'purple', label: '📦 Consolidado' },
  en_curso: { color: 'orange', label: '✈️ En tránsito' },
  completado: { color: 'green', label: '✅ Completado' },
  cancelado: { color: 'red', label: '❌ Cancelado' },
};

const SeguimientoBultosPage = ({ comoPestana = false } = {}) => {
  // Mensajeros (sin confeccionarBultos) ven la pestaña en SOLO LECTURA:
  // sin «Salida», «Cancelar» ni acciones dentro del detalle.
  const { permisos } = useAuth();
  const puedeOperar = !!permisos?.confeccionarBultos;
  const [bultos, setBultos] = useState([]);
  const [loading, setLoading] = useState(false);
  const [detalle, setDetalle] = useState(null);
  const [detalleLoading, setDetalleLoading] = useState(false);
  // Reimpresión de la etiqueta del bulto (por si no se imprimió al crearlo)
  const [etiqueta, setEtiqueta] = useState(null);
  const [qrEtiqueta, setQrEtiqueta] = useState('');

  const cargarBultos = async () => {
    setLoading(true);
    try {
      const data = await getBultos();
      setBultos(data.results || data || []);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar los bultos');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    cargarBultos();
  }, []);

  const verDetalle = async (bulto) => {
    setDetalleLoading(true);
    try {
      const data = await getBulto(bulto.id);
      setDetalle(data);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar el detalle del bulto');
    } finally {
      setDetalleLoading(false);
    }
  };

  const handleMarcarSalida = async (bulto) => {
    try {
      const res = await salirVuelo(bulto.id);
      message.success(res.message || `Bulto ${bulto.codigo_bulto} En tránsito`);
      cargarBultos();
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo marcar la salida');
    }
  };

  // Trae el detalle imprimible del bulto y abre el modal con la etiqueta
  const abrirEtiqueta = async (bulto) => {
    try {
      const data = await getEtiquetaBulto(bulto.id);
      setEtiqueta(data);
      QRCode.toDataURL(data.codigo_bulto, { margin: 1, width: 440, errorCorrectionLevel: 'M' })
        .then(setQrEtiqueta)
        .catch(() => setQrEtiqueta(''));
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo cargar la etiqueta del bulto');
    }
  };

  // Imprime nombrando el documento con el código (BUL-2026-XXXX) y restaura
  // después el título original de la pestaña.
  const imprimirEtiqueta = () => {
    const codigo = etiqueta?.codigo_bulto || 'bulto';
    const original = document.title;
    document.title = codigo;
    window.print();
    setTimeout(() => { document.title = original; }, 1500);
  };

  const handleCancelar = async (bulto) => {
    try {
      const res = await cancelarBulto(bulto.id);
      message.success(res.message || `Bulto ${bulto.codigo_bulto} cancelado`);
      cargarBultos();
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo cancelar el bulto');
    }
  };

  const columns = [
    { title: 'Código', dataIndex: 'codigo_bulto', key: 'codigo',
      render: (t, r) => <CodigoClicable codigo={t} titulo={`${r.aerolinea || 'Bulto'} · ${r.cantidad_paquetes} paquetes`} estado={r.estado_display || r.estado} onClick={() => verDetalle(r)} /> },
    {
      title: 'Estado',
      dataIndex: 'estado',
      key: 'estado',
      render: (e) => {
        const info = ESTADO_BULTO[e] || { color: 'default', label: e };
        return <Tag color={info.color}>{info.label}</Tag>;
      },
    },
    { title: 'Aerolínea / Vuelo', key: 'vuelo', render: (_, r) => `${r.aerolinea || '—'} ${r.numero_vuelo ? `/ ${r.numero_vuelo}` : ''}` },
    {
      title: 'Salida del vuelo',
      dataIndex: 'fecha_hora_salida',
      key: 'salida',
      render: (fh, r) => {
        if (fh) return fmtFechaHora(fh) || '—';
        if (r.fecha_salida) return new Date(r.fecha_salida).toLocaleDateString('es-ES') + ' (sin hora)';
        return '—';
      },
    },
    { title: 'Paquetes', dataIndex: 'cantidad_paquetes', key: 'paquetes', align: 'center' },
    {
      // Paquetes del bulto aún sin desembalar en Holguín. En rojo ⏰ cuando
      // el bulto fue recibido hace más de 24 h y sigue con pendientes.
      title: 'Sin desembalar', key: 'sin_desembalar', width: 115, align: 'center',
      render: (_, r) => (r.paquetes_sin_desembalar > 0
        ? <Tooltip title={r.sin_desembalar_24h
          ? `Recibido hace más de 24 h y aún con ${r.paquetes_sin_desembalar} paquete(s) sin desembalar`
          : undefined}>
            <Tag color={r.sin_desembalar_24h ? 'red' : 'gold'} style={{ fontSize: 11 }}>
              {r.sin_desembalar_24h ? '⏰' : '📦'} {r.paquetes_sin_desembalar}
            </Tag>
          </Tooltip>
        : <Text type="secondary" style={{ fontSize: 12 }}>0</Text>),
    },
    { title: 'Peso (Lb)', dataIndex: 'peso_total', key: 'peso', render: v => formatearLb(v) },
    {
      title: 'Acciones',
      key: 'acciones',
      width: 200,
      render: (_, r) => (
        <Space size={4}>
          <Button size="small" type="primary" ghost onClick={() => verDetalle(r)} loading={detalleLoading && detalle?.id === r.id}>
            Detalle
          </Button>
          {r.estado === 'consolidado' && (
            <>
              <Button size="small" icon={<PrinterOutlined />} title="Imprimir (o reimprimir) el código del bulto" onClick={() => abrirEtiqueta(r)}>
                Imprimir
              </Button>
              {puedeOperar && (
                <>
                  <Button size="small" icon={<SendOutlined />} title="Marcar salida del vuelo ahora" onClick={() => handleMarcarSalida(r)}>
                    Salida
                  </Button>
                  <Button size="small" danger icon={<StopOutlined />} title="Cancelar el envío: los paquetes vuelven a Recibido" onClick={() => handleCancelar(r)}>
                    Cancelar
                  </Button>
                </>
              )}
            </>
          )}
        </Space>
      ),
    },
  ];


  return (
    <div style={{ padding: 24, backgroundColor: '#f4f6f9', minHeight: '100vh' }}>
      {/* Cabecera propia SOLO como página independiente; dentro de la pestaña
          "Seguimiento de Bultos" de Gestión no se repite */}
      {!comoPestana && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
          <div>
            <h2 style={{ margin: 0, fontWeight: 700, color: '#001529' }}>🧳 Seguimiento de Bultos</h2>
            <p style={{ color: '#666', margin: 0 }}>
              Bultos consolidados y en tránsito. A la hora de salida declarada, el bulto y sus paquetes pasan a En tránsito automáticamente.
            </p>
          </div>
          <Button icon={<ReloadOutlined />} onClick={cargarBultos} loading={loading}>
            Actualizar
          </Button>
        </div>
      )}

      <Card style={{ borderRadius: 8 }}>
        <Table
          columns={columns}
          dataSource={bultos}
          rowKey="id"
          loading={loading}
          pagination={{ pageSize: 10, showTotal: (t) => `Total ${t} bultos` }}
        />
      </Card>

      {/* DETALLE DEL BULTO: redirigido al componente compartido DetalleBultoModal. */}
      <DetalleBultoModal
        bultoId={detalle?.id ?? null}
        onClose={() => setDetalle(null)}
        acciones={puedeOperar}
        onSuccess={cargarBultos}
      />

      {/* ETIQUETA IMPRIMIBLE: reimpresión del código de un bulto consolidado */}
      <Modal
        title="🏷️ Etiqueta de Identificación de Bulto"
        open={!!etiqueta}
        onCancel={() => setEtiqueta(null)}
        footer={[
          <Button key="print" type="primary" size="large" icon={<PrinterOutlined />} onClick={imprimirEtiqueta}>
            Imprimir Etiqueta
          </Button>,
          <Button key="close" size="large" onClick={() => setEtiqueta(null)}>
            Cerrar
          </Button>,
        ]}
      >
        {etiqueta && (
          <div id="etiqueta-bulto" style={{ border: '3px solid #001529', borderRadius: 8, padding: 24, textAlign: 'center', backgroundColor: '#fff' }}>
            <h2 style={{ margin: 0, color: '#001529' }}>MIAMI 305 TRAVEL</h2>

            <div style={{ margin: '16px 0', padding: 12, backgroundColor: '#e6f7ff', borderRadius: 6 }}>
              <Title level={2} style={{ margin: 0, color: '#1890ff', letterSpacing: 2 }}>{etiqueta.codigo_bulto}</Title>
            </div>

            {qrEtiqueta ? (
              <img
                src={qrEtiqueta}
                alt={`QR del bulto ${etiqueta.codigo_bulto}`}
                width={220}
                height={220}
                style={{ imageRendering: 'pixelated', margin: '0 auto', display: 'block' }}
              />
            ) : (
              <div style={{ height: 220, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <span style={{ color: '#999' }}>Generando QR…</span>
              </div>
            )}

            <div style={{ marginTop: 16, textAlign: 'left', fontSize: 14 }}>
              <p><strong>Peso Total:</strong> {formatearLb(etiqueta.peso_total)}</p>
              <p><strong>Paquetes:</strong> {etiqueta.cantidad_paquetes}</p>
              <p><strong>Aerolínea / Vuelo:</strong> {etiqueta.aerolinea || '—'} - {etiqueta.numero_vuelo || '—'}</p>
              {etiqueta.fecha_hora_salida && (
                <p><strong>Salida del vuelo:</strong> {fmtFechaHora(etiqueta.fecha_hora_salida)}</p>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};

export default SeguimientoBultosPage;
