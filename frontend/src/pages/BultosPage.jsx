// frontend/src/pages/BultosPage.jsx
// Confección de Bultos & Maletines (Miami).
// Corrección #8: etiqueta limpia (sin ENVÍOS MIAMI - HOLGUÍN, sin la palabra
// "BULTO:", sin "Cantidad de Paquetes" y sin el texto de herencia).
// Corrección #10: al confeccionar el bulto se declara la fecha y la hora
// aproximada de salida del vuelo; al alcanzar esa hora el bulto y sus
// paquetes pasan a En tránsito automáticamente (salvo cancelación manual).
import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Table, Button, Card, Row, Col, Upload, Input, Tag, Modal, message, Progress, Typography, DatePicker, TimePicker, InputNumber } from 'antd';
import { UploadOutlined, PrinterOutlined, InboxOutlined } from '@ant-design/icons';
import QRCode from 'qrcode';
import { getPaquetesParaBulto, crearBulto } from '../api/apiService';
import { ArrowLeftOutlined } from '@ant-design/icons';
import { CodigoPaquete } from '../components/common/DetallePaqueteModal';
import { EncabezadoPagina } from '../brand/Brand';
import { kgALb, formatearLb } from '../utils/peso';
import { useAuth } from '../context/AuthContext';
import { fmtFechaHora } from '../utils/fechas';

// Peso máximo aproximado por bulto en libras (unidad del negocio)
const LIMITE_BULTO_LB = 70;

const { Title, Text } = Typography;

const BultosPage = ({ comoPestana = false } = {}) => {
  const navigate = useNavigate();
  // Mensajeros (y cualquier rol sin confeccionarBultos) ven la pestaña en
  // SOLO LECTURA: sin selección de paquetes ni formulario de confección.
  const { permisos } = useAuth();
  const puedeOperar = !!permisos?.confeccionarBultos;
  const [paquetes, setPaquetes] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [loading, setLoading] = useState(false);
  const [aerolinea, setAerolinea] = useState('Vuelo Regular Miami-Holguín');
  const [numeroVuelo, setNumeroVuelo] = useState('');
  const [observaciones, setObservaciones] = useState('');
  const [fechaSalida, setFechaSalida] = useState(null);   // dayjs | null
  const [horaSalida, setHoraSalida] = useState(null);     // dayjs | null
  // Duración estimada del vuelo en minutos (para la entrega estimada:
  // salida + vuelo + 3 h de aeropuerto/carretera + ventana de entrega)
  const [duracionVueloMin, setDuracionVueloMin] = useState(null);
  const [fileList, setFileList] = useState([]);
  const [bultoCreado, setBultoCreado] = useState(null);
  const [modalImprimirVisible, setModalImprimirVisible] = useState(false);
  // Solicitud #4 (vuelta): QR REAL escaneable generado con la librería qrcode
  const [qrDataUrl, setQrDataUrl] = useState('');

  useEffect(() => {
    cargarPaquetesRecibidos();
  }, []);

  const cargarPaquetesRecibidos = async () => {
    setLoading(true);
    try {
      const res = await getPaquetesParaBulto();
      setPaquetes(res.results || res || []);
    } catch (err) {
      console.error(err);
      message.error('Error al cargar paquetes recibidos');
    } finally {
      setLoading(false);
    }
  };

  const paquetesSeleccionados = paquetes.filter(p => selectedIds.includes(p.id));
  // Los paquetes llegan con su peso en kg; la interfaz trabaja en libras
  const pesoTotalKg = paquetesSeleccionados.reduce((acc, p) => acc + (parseFloat(p.peso_total_kg) || 0), 0);
  const pesoTotalAcumulado = kgALb(pesoTotalKg);

  const rowSelection = {
    selectedRowKeys: selectedIds,
    onChange: (keys) => setSelectedIds(keys),
  };

  const handleCrearBulto = async () => {
    if (selectedIds.length === 0) {
      message.warning('Debe seleccionar paquetes para formar el bulto');
      return;
    }
    if (!fechaSalida) {
      message.warning('Indique la fecha de salida del vuelo');
      return;
    }

    try {
      setLoading(true);
      const formData = new FormData();
      selectedIds.forEach(id => formData.append('paquete_ids', id));
      formData.append('aerolinea', aerolinea);
      formData.append('numero_vuelo', numeroVuelo);
      formData.append('numero_guia_aerea', numeroVuelo);
      formData.append('observaciones', observaciones);
      formData.append('fecha_salida', fechaSalida.format('YYYY-MM-DD'));
      if (horaSalida) {
        formData.append('hora_salida', horaSalida.format('HH:mm'));
      }
      if (duracionVueloMin) {
        formData.append('duracion_vuelo_min', String(duracionVueloMin));
      }

      if (fileList.length > 0) {
        formData.append('foto_bulto', fileList[0].originFileObj);
      }

      const res = await crearBulto(formData);
      setBultoCreado(res);
      // Solicitud #4: QR escaneable del código del bulto (contenido = código puro,
      // así el escáner lo inserta directo en el campo de recepción)
      QRCode.toDataURL(res.codigo_bulto, { margin: 1, width: 440, errorCorrectionLevel: 'M' })
        .then(setQrDataUrl)
        .catch(() => setQrDataUrl(''));
      setModalImprimirVisible(true);
      const salida = res.fecha_hora_salida
        ? `Salida programada: ${fmtFechaHora(res.fecha_hora_salida)}`
        : `Salida: ${res.fecha_salida}`;
      message.success(`Bulto ${res.codigo_bulto} confeccionado. ${salida}`);

      setSelectedIds([]);
      setFileList([]);
      // Los datos del vuelo (Transporte/Aerolínea, No. de Vuelo/Guía Aérea,
      // fecha y hora de salida, duración estimada) se CONSERVAN en memoria
      // para confeccionar el siguiente bulto sin reescribirlos.
      cargarPaquetesRecibidos();
    } catch (err) {
      console.error(err);
      message.error(err?.response?.data?.error || 'Error al empaquetar y generar el bulto');
    } finally {
      setLoading(false);
    }
  };

  // Imprime la etiqueta nombrando el documento con el código del bulto
  // (el nombre del archivo PDF sugerido por el navegador = BUL-2026-XXXX.pdf)
  const imprimirEtiqueta = () => {
    const codigo = bultoCreado?.codigo_bulto || 'bulto';
    const original = document.title;
    document.title = codigo;
    window.print();
    // Restaurar tras el diálogo de impresión
    setTimeout(() => { document.title = original; }, 1500);
  };

  const columns = [
    { title: 'Código', dataIndex: 'codigo_seguimiento', key: 'codigo', render: (t, r) => (
      <CodigoPaquete id={r.id} codigo={t}
        cliente={r.cliente?.nombre_completo}
        destinatario={r.destinatario?.nombre_completo}
        estado={r.estado_display || r.estado} />
    ) },
    { title: 'Cliente', dataIndex: ['cliente', 'nombre_completo'], key: 'cliente' },
    { title: 'Destinatario', dataIndex: ['destinatario', 'nombre_completo'], key: 'destinatario' },
    { title: 'Reparto', dataIndex: ['destinatario', 'reparto_display'], key: 'reparto', render: (text, r) => <Tag color="blue">{text || r.destinatario?.reparto || '—'}</Tag> },
    { title: 'Peso (Lb)', dataIndex: 'peso_total_kg', key: 'peso', render: (val) => formatearLb(val) },
  ];

  return (
    <div style={{ padding: 24, minHeight: '100vh' }}>
      {/* Cabecera propia SOLO como página independiente; dentro de la pestaña
          "Confección de Bultos & Maletines" de Gestión no se repite */}
      {!comoPestana && (
        <EncabezadoPagina
          icono="🧳"
          titulo={`Confección de Bultos & Maletines (~${LIMITE_BULTO_LB} Lb)`}
          subtitulo="Consolide los paquetes recibidos, declare la salida del vuelo y adjunte la fotografía documental. Al llegar la hora, todo pasa a En tránsito automáticamente."
          extra={(
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/gestion')}>
              Volver a Gestión
            </Button>
          )}
        />
      )}

      <Row gutter={16}>
        <Col span={puedeOperar ? 15 : 24}>
          <Card title="📦 Paquetes Listos para Empaquetar" style={{ borderRadius: 8 }}>
            <Table
              rowSelection={puedeOperar ? rowSelection : undefined}
              columns={columns}
              dataSource={paquetes}
              rowKey="id"
              loading={loading}
              pagination={{ pageSize: 8 }}
            />
          </Card>
        </Col>

        {puedeOperar && (
        <Col span={9}>
          <Card title="⚖️ Control de Peso y Salida del Vuelo" style={{ borderRadius: 8, backgroundColor: '#fafafa' }}>
            <div style={{ marginBottom: 20, textAlign: 'center' }}>
              <Progress
                type="dashboard"
                percent={Math.min(100, Math.round((pesoTotalAcumulado / LIMITE_BULTO_LB) * 100))}
                status={pesoTotalAcumulado > LIMITE_BULTO_LB ? 'exception' : 'active'}
                format={() => `${pesoTotalAcumulado.toFixed(1)} / ${LIMITE_BULTO_LB} Lb`}
                width={140}
              />
              <div style={{ marginTop: 8 }}>
                <Text type={pesoTotalAcumulado > LIMITE_BULTO_LB ? 'warning' : 'secondary'}>
                  {pesoTotalAcumulado > LIMITE_BULTO_LB
                    ? `⚠️ Límite recomendado de ${LIMITE_BULTO_LB} Lb alcanzado/superado`
                    : 'Capacidad recomendada para vuelos aéreos'}
                </Text>
              </div>
            </div>

            <div style={{ marginBottom: 12 }}>
              <label><strong>Transporte / Aerolínea:</strong></label>
              <Input value={aerolinea} onChange={e => setAerolinea(e.target.value)} placeholder="Ej: American Airlines" autoComplete="off" />
            </div>

            <div style={{ marginBottom: 12 }}>
              <label><strong>No. de Vuelo / Guía Aérea:</strong></label>
              <Input value={numeroVuelo} onChange={e => setNumeroVuelo(e.target.value)} placeholder="Ej: AA1234" autoComplete="off" />
            </div>

            {/* Corrección #10: fecha + hora aproximada de salida del vuelo */}
            <Row gutter={8} style={{ marginBottom: 12 }}>
              <Col span={12}>
                <label><strong>Fecha de salida del vuelo:</strong></label>
                <DatePicker
                  style={{ width: '100%', marginTop: 4 }}
                  value={fechaSalida}
                  onChange={setFechaSalida}
                  placeholder="Fecha de salida"
                  format="DD/MM/YYYY"
                />
              </Col>
              <Col span={12}>
                <label><strong>Hora aproximada:</strong></label>
                <TimePicker
                  style={{ width: '100%', marginTop: 4 }}
                  value={horaSalida}
                  onChange={setHoraSalida}
                  placeholder="Hora aprox."
                  format="HH:mm"
                  minuteStep={5}
                />
              </Col>
            </Row>
            {/* Duración estimada del vuelo en minutos */}
            <div style={{ marginBottom: 12 }}>
              <label><strong>Duración estimada del vuelo (minutos):</strong></label>
              <InputNumber
                style={{ width: '100%', marginTop: 4 }}
                min={0}
                max={1440}
                step={5}
                value={duracionVueloMin}
                onChange={(v) => setDuracionVueloMin(v)}
                placeholder="Ej: 90"
                addonAfter="min"
              />
              <p style={{ fontSize: 12, color: '#888', marginTop: 4 }}>
                ⏱ Con la salida declarada se calcula la llegada a la sede
                (vuelo + 3 h de aeropuerto y carretera) y la entrega estimada:
                hasta 2 días naturales en Holguín, o hasta 10 días para otras provincias.
              </p>
            </div>

            <p style={{ fontSize: 12, color: '#888', marginTop: -6 }}>
              ✈️ Al alcanzar esta fecha/hora, el bulto y sus paquetes pasan a <strong>En tránsito</strong> automáticamente
              (salvo que se cancele el envío desde <em>Seguimiento de Bultos</em>).
            </p>

            <div style={{ marginBottom: 12 }}>
              <label><strong>Fotografía del Bulto Preparado:</strong></label>
              <Upload
                beforeUpload={() => false}
                maxCount={1}
                fileList={fileList}
                onChange={({ fileList }) => setFileList(fileList)}
              >
                <Button icon={<UploadOutlined />} block>Capturar / Cargar Foto Bulto</Button>
              </Upload>
            </div>

            <div style={{ marginBottom: 16 }}>
              <label><strong>Observaciones:</strong></label>
              <Input.TextArea rows={2} value={observaciones} onChange={e => setObservaciones(e.target.value)} placeholder="Detalles de embalaje..." autoComplete="off" />
            </div>

            <Button
              type="primary"
              size="large"
              block
              icon={<InboxOutlined />}
              onClick={handleCrearBulto}
              disabled={selectedIds.length === 0}
              loading={loading}
              style={{ borderRadius: 6, height: 48, fontSize: 16 }}
            >
              Confeccionar Bulto e Imprimir Etiqueta
            </Button>
          </Card>
        </Col>
        )}
      </Row>

      {/* MODAL ETIQUETA IMPRIMIBLE (limpia según #8) */}
      <Modal
        title="🏷️ Etiqueta de Identificación de Bulto"
        open={modalImprimirVisible}
        onCancel={() => setModalImprimirVisible(false)}
        footer={[
          <Button key="print" type="primary" size="large" icon={<PrinterOutlined />} onClick={imprimirEtiqueta}>
            Imprimir Etiqueta
          </Button>,
          <Button key="close" size="large" onClick={() => setModalImprimirVisible(false)}>
            Cerrar
          </Button>
        ]}
      >
        {bultoCreado && (
          <div id="etiqueta-bulto" style={{ border: '3px solid #001529', borderRadius: 8, padding: 24, textAlign: 'center', backgroundColor: '#fff' }}>
            <h2 style={{ margin: 0, color: '#001529' }}>MIAMI 305 TRAVEL</h2>

            <div style={{ margin: '16px 0', padding: 12, backgroundColor: '#e6f7ff', borderRadius: 6 }}>
              <Title level={2} style={{ margin: 0, color: '#1890ff', letterSpacing: 2 }}>{bultoCreado.codigo_bulto}</Title>
            </div>

            {/* QR real (solicitud #4): codifica el código del bulto; cualquier
                lector de Android lo escanea y alimenta el campo del escáner */}
            {qrDataUrl ? (
              <img
                src={qrDataUrl}
                alt={`QR del bulto ${bultoCreado.codigo_bulto}`}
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
              <p><strong>Peso Total:</strong> {formatearLb(bultoCreado.peso_total)}</p>
              <p><strong>Aerolínea / Vuelo:</strong> {bultoCreado.aerolinea} - {bultoCreado.numero_vuelo}</p>
              {bultoCreado.fecha_hora_salida && (
                <p><strong>Salida del vuelo:</strong> {fmtFechaHora(bultoCreado.fecha_hora_salida)}</p>
              )}
              {!!bultoCreado.duracion_vuelo_min && (
                <p><strong>Duración estimada del vuelo:</strong> {bultoCreado.duracion_vuelo_min} min</p>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};

export default BultosPage;
