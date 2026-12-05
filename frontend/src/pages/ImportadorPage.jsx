/**
 * frontend/src/pages/ImportadorPage.jsx
 * Ubicación: Miami305/frontend/src/pages/ImportadorPage.jsx
 *
 * DESCRIPCIÓN:
 * Revisión de facturas escaneadas (formato viejo) antes de importarlas a la
 * base de datos. El backend analiza la carpeta en segundo plano (OCR +
 * parser, tarda minutos); esta página consulta el progreso, muestra los
 * datos extraídos junto a la imagen original y permite corregirlos
 * (nombre, CI, reparto, coordenadas en el mapa, peso, precio, fecha) antes
 * de confirmar la importación: la importación es COMPLETA y crea Cliente,
 * Destinatario, Paquete (con el estado elegido), evento de tracking y
 * factura histórica pagada.
 */
import React, { useState, useEffect, useCallback } from 'react';
import {
  Alert, Button, Card, Col, Descriptions, Form, Image, Input, InputNumber,
  Modal, Popconfirm, Row, Select, Space, Spin, Statistic, Switch, Table, Tag,
} from 'antd';
import {
  CheckOutlined, FolderOpenOutlined,
  RedoOutlined, ReloadOutlined, ScanOutlined, SearchOutlined,
} from '@ant-design/icons';
import {
  escanearCarpeta, subirFacturas, getFacturasRevision, getFacturaRevision,
  confirmarFactura, descartarFactura, reintentarFactura, api,
} from '../api/apiService';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import MapaUbicacion from '../components/common/MapaUbicacion';
import { CodigoPaquete } from '../components/common/DetallePaqueteModal';

// Catálogos (mismos códigos que el backend valida)
// Todas las provincias de Cuba (Destinatario.PROVINCIAS_CUBA). La provincia es
// editable para envíos que no van a Holguín.
const PROVINCIAS_CUBA = [
  ['PRI', 'Pinar del Río'], ['ART', 'Artemisa'], ['MAY', 'Mayabeque'],
  ['HAB', 'La Habana'], ['MTZ', 'Matanzas'], ['CFG', 'Cienfuegos'],
  ['VCL', 'Villa Clara'], ['SSP', 'Sancti Spíritus'], ['CAV', 'Ciego de Ávila'],
  ['CMG', 'Camagüey'], ['LTU', 'Las Tunas'], ['HOL', 'Holguín'],
  ['GRM', 'Granma'], ['SCU', 'Santiago de Cuba'], ['GTM', 'Guantánamo'],
  ['IJV', 'Isla de la Juventud'],
];

const MUNICIPIOS_HOLGUIN = [
  ['HLG', 'Holguín'], ['MAR', 'Mayarí'], ['CUT', 'Cueto'], ['BAN', 'Banes'],
  ['ANT', 'Antilla'], ['CGA', 'Calixto Garcia'], ['CAC', 'Cacocum'],
  ['GIB', 'Gibara'], ['BAG', 'Baguano'], ['MOA', 'Moa'],
  ['STA', 'Sagua de Tánamo'], ['UNO', 'Urbano Noris'], ['FPA', 'Frank Pais'],
];
const REPARTOS = [
  ['VAL', 'Vista Alegre'], ['PBL', 'Piedra Blanca'], ['HAR', 'Harlem'], ['LEN', 'Lenin'],
  ['PAR', 'Parera'], ['CJA', 'Ciudad Jardin'], ['ELL', 'El Llano'], ['NLL', 'Nuevo Llano'],
  ['API', 'Alcides Pino'], ['LGU', 'Los Guillenes'], ['LLI', 'Los Lirios'], ['ZAY', 'Zayas'],
  ['LQU', 'La Quinta'], ['SNF', 'Dagoberto Sanfield'], ['PER', 'Peralta'], ['LIB', 'Libertad'],
  ['PNU', 'Pueblo Nuevo'], ['VN1', 'Villa Nueva'], ['VN2', 'Villa Nueva 2'], ['HTO', 'Hilda Torres'],
  ['26J', '26 de Julio'], ['RQU', 'Ramon Quintana'], ['EBA', 'Emilio Barsenas'], ['SAN', 'Santiesteban'],
  ['LAD', 'La Aduana'], ['NHO', 'Nuevo Holguin'], ['PDC', 'Pedro Diaz Coello'], ['HAG', 'Hermanos Aguilera'],
  ['PIT', 'Pitaluga'], ['MAB', 'Mayabe'], ['CMA', 'El Cayo de Mayabe'], ['SRA', 'San Rafael'],
  ['LBI', 'Las Biajacas'], ['SAR', 'Sao Arriba'], ['ACL', 'Aguas Claras'], ['EPA', 'El Paraiso'],
  ['SAD', 'San Andres'], ['LUZ', 'Luz'], ['CC', 'Centro Ciudad'], ['JD', 'Jose Diaz'],
  ['SSA', 'Salida San Andres'], ['EP', 'Edecio Perez'], ['YAR', 'Yareyal'], ['ELC', 'El Coco'],
  ['GUI', 'Guirabo'], ['18S', '18 de Septiembre'], ['AU', 'Alex Urquiola'], ['IBE', 'Iberoamericano'],
];
const nombreReparto = (codigo) =>
  (REPARTOS.find(([c]) => c === codigo) || [])[1] || '';

// Catálogos en ORDEN ALFABÉTICO (sin distinguir mayúsculas ni acentos) para
// que los selectores de la revisión sean fáciles de recorrer; los tres
// buscan mientras se escribe (showSearch + optionFilterProp="label").
const porNombre = (a, b) => a[1].localeCompare(b[1], 'es', { sensitivity: 'base' });
const PROVINCIAS_ORD = [...PROVINCIAS_CUBA].sort(porNombre);
const MUNICIPIOS_ORD = [...MUNICIPIOS_HOLGUIN].sort(porNombre);
const REPARTOS_ORD = [...REPARTOS].sort(porNombre);

// Estados con los que se puede importar el paquete. Por defecto 'recibido'
// (permite confeccionar bultos); 'en_cuba' es para envíos ya llegados.
const ESTADOS_IMPORTACION = [
  { value: 'recibido', label: 'Recibido en Miami (recibido)' },
  { value: 'en_cuba', label: 'Llegó a Cuba (en_cuba)' },
  { value: 'consolidado', label: 'Consolidado en bulto' },
  { value: 'en_transito', label: 'En tránsito aéreo' },
  { value: 'entregado', label: 'Entregado al destinatario' },
];

const ESTADO_TAG = {
  pendiente_ocr: { color: 'processing', text: 'Analizando…' },
  listo: { color: 'warning', text: 'Por revisar' },
  error_ocr: { color: 'error', text: 'Error OCR' },
  importada: { color: 'success', text: 'Importada' },
  descartada: { color: 'default', text: 'Descartada' },
};

/**
 * La imagen del escaneo vive en otra origen (API :8000), así que la cookie
 * de sesión no viaja con <img src>; se descarga como blob autenticado.
 */
const useImagenFactura = (hash) => {
  const [src, setSrc] = useState(null);
  useEffect(() => {
    if (!hash) return undefined;
    let url = null;
    api.get(`importador/facturas/${hash}/imagen/`, { responseType: 'blob' })
      .then((r) => { url = URL.createObjectURL(r.data); setSrc(url); })
      .catch(() => setSrc(null));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [hash]);
  return src;
};

const ImportadorPage = () => {
  // Página reservada al superusuario (el backend también lo exige)
  const { user, permisos } = useAuth();

  // Avisos en línea: los toasts estáticos de antd v6 dependen de un contexto
  // que esta app no monta; un Alert propio no puede fallar.
  const [aviso, setAviso] = useState(null); // {tipo, texto}
  const mostrarAviso = (tipo, texto) => {
    setAviso({ tipo, texto });
    setTimeout(() => setAviso(null), 5000);
  };
  const [carpeta, setCarpeta] = useState('');
  const [facturas, setFacturas] = useState([]);
  const [resumen, setResumen] = useState({});
  // Paquetes creados por el importador + el último (enlace a su detalle)
  const [paquetesImportados, setPaquetesImportados] = useState(0);
  const [ultimoPaquete, setUltimoPaquete] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [escaneando, setEscaneando] = useState(false);
  const [hashAbierto, setHashAbierto] = useState(null);
  const [detalle, setDetalle] = useState(null);
  const [guardando, setGuardando] = useState(false);
  const [errorModal, setErrorModal] = useState(null);
  // Nombre del destinatario existente en BD (su ubicación precarga el mapa)
  const [destinatarioBd, setDestinatarioBd] = useState(null);
  // Geolocalización automática (reparto + Nominatim): activada por defecto;
  // el interruptor del mapa permite desactivarla antes de importar.
  const [usarNominatim, setUsarNominatim] = useState(true);
  const [form] = Form.useForm();

  const lat = Form.useWatch('latitud', form);
  const lng = Form.useWatch('longitud', form);
  const municipioSel = Form.useWatch('dest_municipio', form);
  const provinciaSel = Form.useWatch('dest_provincia', form);
  const imgSrc = useImagenFactura(hashAbierto);

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      const data = await getFacturasRevision();
      setFacturas(data.facturas || []);
      setResumen(data.resumen || {});
      setPaquetesImportados(data.paquetes_importados || 0);
      setUltimoPaquete(data.ultimo_paquete || null);
    } catch (e) {
      // silencioso: el sondeo periódico reintenta
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    cargar();
    const t = setInterval(cargar, 5000); // progreso del análisis en vivo
    return () => clearInterval(t);
  }, [cargar]);

  // Subida directa: el navegador abre el selector de CARPETA
  // (webkitdirectory) y manda todas las imágenes que contenga.
  const inputCarpetaRef = React.useRef(null);
  const [subiendo, setSubiendo] = useState(false);
  const handleCarpetaElegida = async (e) => {
    const archivos = Array.from(e.target.files || [])
      .filter(f => /\.(jpe?g|png|webp|bmp)$/i.test(f.name));
    e.target.value = ''; // permite re-seleccionar la misma carpeta
    if (!archivos.length) {
      mostrarAviso('warning', 'La carpeta no contiene imágenes de facturas');
      return;
    }
    setSubiendo(true);
    try {
      const r = await subirFacturas(archivos);
      mostrarAviso('success', r.mensaje || `${archivos.length} imagen(es) recibidas`);
      cargar();
    } catch (err) {
      mostrarAviso('error', err?.response?.data?.error || 'Error al subir las facturas');
    } finally {
      setSubiendo(false);
    }
  };

  const handleEscanear = async () => {
    if (!carpeta.trim()) {
      mostrarAviso('warning', 'Escribe la ruta de la carpeta con las facturas');
      return;
    }
    setEscaneando(true);
    try {
      const r = await escanearCarpeta(carpeta.trim());
      mostrarAviso('success', r.mensaje || 'Carpeta encolada');
      cargar();
    } catch (e) {
      mostrarAviso('error', e?.response?.data?.error || 'Error al escanear la carpeta');
    } finally {
      setEscaneando(false);
    }
  };

  const abrirRevisar = async (hash) => {
    setErrorModal(null);
    try {
      const d = await getFacturaRevision(hash, usarNominatim);
      setDetalle(d);
      setHashAbierto(hash);
      // El backend avisa cuando el destinatario ya existe en la BD: el mapa
      // arranca en la ubicación guardada (coords.fuente === 'bd')
      setDestinatarioBd(d.coords?.destinatario || null);
      const dest = d.datos?.destinatario || {};
      const rem = d.datos?.remitente || {};
      form.setFieldsValue({
        dest_nombre: dest.nombre, dest_ci: dest.ci,
        dest_domicilio: dest.domicilio, dest_reparto: dest.reparto || undefined,
        dest_provincia: dest.provincia || 'HOL',
        dest_municipio: dest.municipio || 'HLG', dest_telefono: dest.telefono,
        dest_telefono2: dest.telefono2,
        rem_nombre: rem.nombre, rem_telefono: rem.telefono, rem_domicilio: rem.domicilio,
        fecha: d.datos?.fecha || undefined,
        referencia: d.datos?.numero_envio || undefined,
        peso_kg: d.datos?.peso_kg, precio: d.datos?.precio,
        estado: 'recibido',
        latitud: d.coords?.lat, longitud: d.coords?.lon,
      });
    } catch (e) {
      mostrarAviso('error', e?.response?.data?.error || 'No se pudo abrir la factura');
    }
  };

  const cerrarModal = () => {
    setDetalle(null);
    setHashAbierto(null);
    setDestinatarioBd(null);
    form.resetFields();
  };

  // Enciende/apaga Nominatim mientras la factura está abierta: refresca las
  // coordenadas sugeridas en el mapa, salvo que el usuario ya haya movido
  // el marcador a mano (entonces manda lo manual).
  const cambiarNominatim = async (valor) => {
    setUsarNominatim(valor);
    if (!hashAbierto) return;
    try {
      const previo = detalle?.coords || {};
      const v = form.getFieldsValue();
      const movio = Math.abs((v.latitud ?? 0) - (previo.lat ?? 0)) > 1e-6
        || Math.abs((v.longitud ?? 0) - (previo.lon ?? 0)) > 1e-6;
      const d = await getFacturaRevision(hashAbierto, valor);
      setDetalle((prev) => (prev ? { ...prev, coords: d.coords } : prev));
      setDestinatarioBd(d.coords?.destinatario || null);
      if (!movio) {
        form.setFieldsValue({ latitud: d.coords?.lat, longitud: d.coords?.lon });
      }
    } catch {
      // silencioso: el mapa conserva las coordenadas actuales
    }
  };

  const handleConfirmar = async () => {
    const v = await form.validateFields();
    setGuardando(true);
    try {
      // Solo se envían coordenadas si el usuario MOVIÓ el marcador; si no,
      // el backend geolocaliza con el reparto/nominatim de siempre.
      const ini = detalle.coords || {};
      const movio = Math.abs((v.latitud ?? 0) - (ini.lat ?? 0)) > 1e-6
        || Math.abs((v.longitud ?? 0) - (ini.lon ?? 0)) > 1e-6;
      const esHolguin = (v.dest_provincia || 'HOL') === 'HOL';
      const r = await confirmarFactura(detalle.hash, {
        destinatario: {
          nombre: v.dest_nombre, ci: v.dest_ci, domicilio: v.dest_domicilio,
          provincia: v.dest_provincia || 'HOL',
          reparto: esHolguin ? (v.dest_reparto || '') : '',
          reparto_nombre: esHolguin ? nombreReparto(v.dest_reparto) : '',
          municipio: esHolguin ? v.dest_municipio : '',
          telefono: v.dest_telefono,
          telefono2: v.dest_telefono2 || '',
        },
        remitente: {
          nombre: v.rem_nombre, telefono: v.rem_telefono, domicilio: v.rem_domicilio,
        },
        fecha: v.fecha || null,
        referencia: v.referencia || '',
        peso_kg: v.peso_kg, precio: v.precio,
        coords: movio ? { lat: v.latitud, lon: v.longitud } : {},
      }, usarNominatim, v.estado || 'recibido');
      if (r.omitido) {
        // Verificación anti-duplicados: el destinatario ya existe en la BD
        // (mismo cliente, nombre y dirección) → la factura NO se importó.
        if (r.destinatario_existe) {
          mostrarAviso('warning', r.mensaje
            || `El destinatario ${r.destinatario || ''} ya existe en la base de datos: factura no importada`);
        } else {
          mostrarAviso('info', r.mensaje || 'La factura ya estaba importada');
        }
      } else if (r.solo_contactos) {
        // Compatibilidad: respuesta sin paquete (ya no ocurre en la
        // importación completa de hoy)
        mostrarAviso('success', `${r.mensaje || 'Cliente y destinatario importados'} — ${r.cliente || ''} / ${r.destinatario || ''}`);
      } else {
        mostrarAviso('success', `Importada como paquete ${r.paquete}`);
      }
      cerrarModal();
      cargar();
    } catch (e) {
      const d = e?.response?.data || {};
      // El backend también avisa por 4xx cuando el destinatario ya existe
      if (d.destinatario_existe || (d.error || '').includes('ya existe')) {
        setErrorModal(d.error || `El destinatario ${d.destinatario || ''} ya existe en la base de datos: factura no importada`);
      } else {
        setErrorModal(d.error || 'Error al importar la factura');
      }
    } finally {
      setGuardando(false);
    }
  };

  const handleDescartar = async (hash) => {
    try {
      await descartarFactura(hash);
      mostrarAviso('info', 'Factura descartada');
      if (hashAbierto === hash) cerrarModal();
      cargar();
    } catch (e) {
      mostrarAviso('error', 'No se pudo descartar');
    }
  };

  const handleReintentar = async (hash) => {
    try {
      await reintentarFactura(hash);
      mostrarAviso('success', 'Reanálisis en cola');
      cargar();
    } catch (e) {
      mostrarAviso('error', 'No se pudo reintentar');
    }
  };

  const columnas = [
    { title: 'Archivo', dataIndex: 'archivo', key: 'archivo', ellipsis: true },
    {
      title: 'Estado', dataIndex: 'estado', key: 'estado', width: 130,
      render: (e) => <Tag color={ESTADO_TAG[e]?.color}>{ESTADO_TAG[e]?.text || e}</Tag>,
    },
    {
      title: 'Destinatario detectado', key: 'dest', ellipsis: true,
      render: (_, r) => {
        const d = r.datos?.destinatario;
        if (!d) return r.error ? <span style={{ color: '#cf1322' }}>{r.error}</span> : '—';
        return `${d.nombre || '—'} · CI ${d.ci || '—'} · ${d.reparto_nombre || d.reparto || ''}`;
      },
    },
    {
      title: 'Resumen', key: 'resumen', width: 260,
      render: (_, r) => {
        const d = r.datos;
        if (!d) return '—';
        return `${d.productos?.length || 0} productos · ${d.peso_kg ?? '—'} kg · $${d.precio ?? '—'} · ${d.fecha || '—'}${d.numero_envio ? ` · Ref: ${d.numero_envio}` : ''}`;
      },
    },
    {
      title: 'Acciones', key: 'acciones', width: 260,
      render: (_, r) => (
        <Space>
          {r.estado === 'listo' && (
            <Button size="small" type="primary" icon={<SearchOutlined />}
                    onClick={() => abrirRevisar(r.hash)}>
              Revisar
            </Button>
          )}
          {r.estado === 'pendiente_ocr' && <Spin size="small" />}
          {r.estado === 'error_ocr' && (
            <Button size="small" icon={<RedoOutlined />}
                    onClick={() => handleReintentar(r.hash)}>
              Reintentar
            </Button>
          )}
          {['listo', 'error_ocr'].includes(r.estado) && (
            <Popconfirm title="¿Descartar esta factura? No se importará."
                        onConfirm={() => handleDescartar(r.hash)}>
              <Button size="small" danger>Descartar</Button>
            </Popconfirm>
          )}
          {r.estado === 'importada' && (
            <Tag color="success">{r.paquete || '✓'}</Tag>
          )}
        </Space>
      ),
    },
  ];

  // El guard de permisos va DESPUÉS de todos los hooks: React exige el mismo
  // orden de hooks en cada render (regla rules-of-hooks).
  if (!(permisos?.esSuperusuario || user?.is_superuser)) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <div>
      {aviso && (
        <Alert type={aviso.tipo === 'error' ? 'error' : aviso.tipo === 'warning' ? 'warning'
                     : aviso.tipo === 'info' ? 'info' : 'success'}
               showIcon style={{ marginBottom: 12 }}
               message={aviso.texto} closable onClose={() => setAviso(null)} />
      )}
      <Card style={{ marginBottom: 16 }}>
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <Space wrap>
            <Input style={{ width: 420 }} placeholder="Carpeta del servidor con los escaneos (ej. D:/Facturas)"
                   value={carpeta} onChange={(e) => setCarpeta(e.target.value)}
                   onPressEnter={handleEscanear} />
            <Button type="primary" icon={<ScanOutlined />} loading={escaneando}
                    onClick={handleEscanear}>
              Escanear carpeta del servidor
            </Button>
            <Button icon={<FolderOpenOutlined />} loading={subiendo}
                    onClick={() => inputCarpetaRef.current?.click()}>
              Seleccionar carpeta…
            </Button>
            <input ref={inputCarpetaRef} type="file" multiple hidden
                   webkitdirectory="" directory=""
                   onChange={handleCarpetaElegida} />
            <Button icon={<ReloadOutlined />} onClick={cargar}>Actualizar</Button>
          </Space>
          <Row gutter={16}>
            <Col span={6}><Statistic title="Por revisar" value={resumen.listo || 0} /></Col>
            <Col span={6}><Statistic title="Analizando" value={resumen.pendiente_ocr || 0} /></Col>
            <Col span={6}><Statistic title="Importadas" value={resumen.importada || 0} /></Col>
            <Col span={6}><Statistic title="Errores" value={resumen.error_ocr || 0} /></Col>
          </Row>
          <Row gutter={16}>
            <Col span={6}>
              <Statistic title="Paquetes importados" value={paquetesImportados} />
            </Col>
            <Col span={18}>
              <div style={{ fontSize: 14, lineHeight: '22px',
                            color: 'rgba(0, 0, 0, 0.45)', marginBottom: 4 }}>
                Último paquete creado
              </div>
              {ultimoPaquete ? (
                <CodigoPaquete
                  id={ultimoPaquete.id}
                  codigo={ultimoPaquete.codigo_seguimiento}
                  cliente={ultimoPaquete.cliente}
                  destinatario={ultimoPaquete.destinatario}
                  estado={ultimoPaquete.estado_display} />
              ) : (
                <span style={{ color: '#bbb' }}>—</span>
              )}
            </Col>
          </Row>
          <Alert type="info" showIcon
                 message="El análisis OCR corre en segundo plano (tarda unos minutos por lote). La lista se actualiza sola cada 5 segundos." />
          <Alert type="info" showIcon
                 message="Importación completa:"
                 description="Al confirmar, la factura crea el cliente y el destinatario (si ya existen se completan solo los datos que faltan, nunca se duplican), el paquete con su código de seguimiento, su evento de tracking según el estado elegido y su factura histórica pagada." />
        </Space>
      </Card>

      <Card title="Facturas escaneadas">
        <Table rowKey="hash" columns={columnas} dataSource={facturas}
               loading={cargando} pagination={{ pageSize: 10 }} size="middle" />
      </Card>

      <Modal title={detalle ? `Revisar: ${detalle.archivo}` : 'Revisar'}
             open={!!detalle} onCancel={cerrarModal} width={1050}
             footer={[
               <Button key="desc" danger
                       onClick={() => handleDescartar(detalle.hash)}>
                 Descartar
               </Button>,
               <Button key="ok" type="primary" icon={<CheckOutlined />}
                       loading={guardando} onClick={handleConfirmar}>
                 Confirmar e importar
               </Button>,
             ]}>
        {!detalle ? <Spin /> : (
          <>
            {errorModal && (
              <Alert type="error" showIcon style={{ marginBottom: 12 }}
                     message={errorModal} closable onClose={() => setErrorModal(null)} />
            )}
          <Row gutter={16}>
            {/* ---------------- Imagen original ---------------- */}
            <Col span={11}>
              {imgSrc
                ? <Image src={imgSrc} style={{ maxHeight: 640, objectFit: 'contain' }} />
                : <Spin tip="Cargando imagen…" />}
              <Descriptions size="small" column={1} style={{ marginTop: 12 }}
                            title="Productos detectados (clasificados por categoría)">
                {(detalle.datos?.productos || []).map((p, i) => (
                  <Descriptions.Item key={i} label={String(p.cantidad ?? '')}>
                    {p.nombre}
                    {p.categoria && (
                      <Tag color="geekblue" style={{ marginLeft: 6 }}>{p.categoria}</Tag>
                    )}
                  </Descriptions.Item>
                ))}
              </Descriptions>
              {(() => {
                const prods = detalle.datos?.productos || [];
                const conteo = {};
                prods.forEach((p) => {
                  const c = p.categoria || 'Miscelaneas';
                  conteo[c] = (conteo[c] || 0) + (p.cantidad || 1);
                });
                const entradas = Object.entries(conteo);
                if (!entradas.length) return null;
                return (
                  <div style={{ fontSize: 12, color: '#555', marginTop: 4 }}>
                    🏷️ <strong>Clasificación:</strong>{' '}
                    {entradas.map(([c, n]) => `${c} (${n})`).join(' · ')}
                  </div>
                );
              })()}
            </Col>

            {/* ---------------- Formulario editable ---------------- */}
            <Col span={13}>
              <Form form={form} layout="vertical" size="small">
                <Row gutter={12}>
                  <Col span={16}><Form.Item name="dest_nombre" label="Destinatario"
                          rules={[{ required: true }]}>
                    <Input /></Form.Item></Col>
                  <Col span={8}><Form.Item name="dest_ci" label="CI">
                    <Input /></Form.Item></Col>
                  <Col span={24}><Form.Item name="dest_domicilio" label="Domicilio">
                    <Input /></Form.Item></Col>
                  <Col span={8}><Form.Item name="dest_provincia" label="Provincia"
                          tooltip="Cambie la provincia si el envío no va a Holguín.">
                    <Select showSearch optionFilterProp="label"
                            options={PROVINCIAS_ORD.map(([v, t]) => ({ value: v, label: t }))} />
                  </Form.Item></Col>
                  <Col span={8}><Form.Item name="dest_municipio" label="Municipio"
                          tooltip="Solo aplica cuando la provincia es Holguín.">
                    <Select allowClear showSearch optionFilterProp="label"
                            disabled={provinciaSel !== 'HOL'}
                            options={MUNICIPIOS_ORD.map(([v, t]) => ({ value: v, label: t }))} />
                  </Form.Item></Col>
                  <Col span={8}><Form.Item name="dest_reparto" label="Reparto"
                          rules={[({ getFieldValue }) => ({
                            validator: (_, val) => (
                              getFieldValue('dest_provincia') === 'HOL'
                              && getFieldValue('dest_municipio') === 'HLG' && !val
                                ? Promise.reject(new Error('Requerido en Holguín'))
                                : Promise.resolve()),
                          })]}>
                    <Select allowClear showSearch optionFilterProp="label"
                            disabled={provinciaSel !== 'HOL' || municipioSel !== 'HLG'}
                            options={REPARTOS_ORD.map(([v, t]) => ({ value: v, label: t }))} />
                  </Form.Item></Col>
                  <Col span={8}><Form.Item name="dest_telefono" label="Teléfono Cuba">
                    <Input /></Form.Item></Col>
                  <Col span={8}><Form.Item name="dest_telefono2" label="Teléfono Cuba 2 (opcional)">
                    <Input /></Form.Item></Col>

                  <Col span={16}><Form.Item name="rem_nombre" label="Remitente (cliente en Miami)">
                    <Input /></Form.Item></Col>
                  <Col span={8}><Form.Item name="rem_telefono" label="Teléfono US">
                    <Input /></Form.Item></Col>
                  <Col span={24}><Form.Item name="rem_domicilio" label="Domicilio Miami">
                    <Input /></Form.Item></Col>

                  <Col span={8}><Form.Item name="fecha" label="Fecha de la factura"
                          rules={[{ pattern: /^\d{4}-\d{2}-\d{2}$/, message: 'Formato: AAAA-MM-DD' }]}>
                    <Input placeholder="AAAA-MM-DD" /></Form.Item></Col>
                  <Col span={8}><Form.Item name="referencia" label="Referencia (envío)">
                    <Input placeholder="Ej: 12-1" /></Form.Item></Col>
                  <Col span={8}><Form.Item name="peso_kg" label="Peso (kg)"
                          tooltip="Se registra en el paquete importado.">
                    <InputNumber style={{ width: '100%' }} min={0} max={500} step={0.01} />
                  </Form.Item></Col>
                  <Col span={8}><Form.Item name="precio" label="Precio ($)"
                          tooltip="Se registra en el paquete importado y en su factura.">
                    <InputNumber style={{ width: '100%' }} min={0} step={0.01} />
                  </Form.Item></Col>
                  {/* Estado del paquete que se creará al importar (la
                      importación es completa: paquete + tracking + factura) */}
                  <Col span={8}><Form.Item name="estado" label="Estado al importar"
                          tooltip="Estado inicial del paquete y de su evento de tracking.">
                    <Select options={ESTADOS_IMPORTACION} />
                  </Form.Item></Col>

                  {/* Corrección de coordenadas sobre el mapa */}
                  <Form.Item noStyle name="latitud" hidden><Input /></Form.Item>
                  <Form.Item noStyle name="longitud" hidden><Input /></Form.Item>
                  {destinatarioBd && (
                    <Col span={24}>
                      <Alert
                        type="success" showIcon
                        message="Destinatario existente en la base de datos"
                        description={`El mapa muestra la ubicación guardada de ${destinatarioBd}. Ajústela si es necesario antes de importar.`}
                        style={{ marginBottom: 8 }}
                      />
                    </Col>
                  )}
                  <Col span={24}>
                    <Space size="small" style={{ marginBottom: 6 }}>
                      <Switch
                        size="small"
                        checked={usarNominatim}
                        onChange={cambiarNominatim}
                        aria-label="Geolocalización automática (Nominatim)"
                      />
                      <span style={{ fontSize: 12, color: '#555' }}>
                        Geolocalización automática (Nominatim){' '}
                        {usarNominatim
                          ? 'activada: la dirección se refina con OpenStreetMap.'
                          : 'desactivada: solo se usa el centro del reparto (sin red).'}
                      </span>
                    </Space>
                    <MapaUbicacion
                      latitud={lat ?? 20.88691871}
                      longitud={lng ?? -76.25923043}
                      onChange={(newLat, newLng) =>
                        form.setFieldsValue({ latitud: newLat, longitud: newLng })}
                      altura={260} />
                  </Col>
                </Row>
              </Form>
            </Col>
          </Row>
          </>
        )}
      </Modal>
    </div>
  );
};

export default ImportadorPage;
