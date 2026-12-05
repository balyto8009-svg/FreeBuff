// frontend/src/pages/NuevoPaqueteModal.jsx
// Modal de registro/edición de paquete (Miami).
// Corrección #7: las categorías se eligen con checkboxes clicables
// (etiqueta completa clicable) en lugar de un select desplegable.
// Corrección #6: el mismo componente edita paquetes existentes.
import { useState, useEffect } from 'react';
import { Modal, Form, Input, InputNumber, Select, Upload, Button, Row, Col, Card, Divider, Checkbox, message, Image, Space } from 'antd';
import { UploadOutlined, EnvironmentOutlined, PlusOutlined } from '@ant-design/icons';
import {
  getClientes, getDestinatariosPorCliente, getCategoriasActivas,
  crearPaquete, actualizarPaquete, getPaquete,
} from '../api/apiService';
import { kgALb, lbAKg, numeroLb } from '../utils/peso';
import { urlMedia } from '../config/media';
import { ModalCrearCliente, ModalCrearDestinatario } from '../components/common/FormulariosContacto';

const { TextArea } = Input;

const NuevoPaqueteModal = ({ open, onClose, onSuccess, paqueteEditar = null }) => {
  const [form] = Form.useForm();
  const esEdicion = !!paqueteEditar;

  const [clientes, setClientes] = useState([]);
  const [destinatarios, setDestinatarios] = useState([]);
  const [categorias, setCategorias] = useState([]);
  const [selectedCatIds, setSelectedCatIds] = useState([]);
  const [descripcionesCat, setDescripcionesCat] = useState({});
  const [loading, setLoading] = useState(false);
  const [pesosCat, setPesosCat] = useState({});
  const [pesoTotal, setPesoTotal] = useState(0);
  const [fileList, setFileList] = useState([]);
  const [fotoActual, setFotoActual] = useState(null);

  // Coordenadas seleccionadas (solo informativas: provienen del destinatario)
  const [latitud, setLatitud] = useState(20.88691871);
  const [longitud, setLongitud] = useState(-76.25923043);

  // Registro en el acto: si el cliente o el destinatario NO existen, se abren
  // los mismos formularios completos de la página Clientes (CI, reparto, mapa…)
  const [modalClienteOpen, setModalClienteOpen] = useState(false);
  const [modalDestinatarioOpen, setModalDestinatarioOpen] = useState(false);
  const [clienteSelId, setClienteSelId] = useState(null);

  useEffect(() => {
    if (!open) return;
    cargarClientes();
    cargarCategorias();
    if (esEdicion) {
      cargarPaquete(paqueteEditar.id);
    } else {
      form.resetFields();
      setSelectedCatIds([]);
      setPesosCat({});
      setDescripcionesCat({});
      setPesoTotal(0);
      setFileList([]);
      setFotoActual(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, paqueteEditar]);

  const cargarClientes = async () => {
    try {
      const res = await getClientes();
      setClientes(res.results || res || []);
    } catch (err) {
      console.error(err);
    }
  };

  const cargarCategorias = async () => {
    try {
      const res = await getCategoriasActivas();
      setCategorias(res || []);
    } catch (err) {
      console.error(err);
    }
  };

  const cargarPaquete = async (id) => {
    try {
      const p = await getPaquete(id);
      form.setFieldsValue({
        cliente_id: p.cliente?.id,
        observaciones: p.observaciones,
      });
      if (p.cliente?.id) {
        const res = await getDestinatariosPorCliente(p.cliente.id);
        setDestinatarios(res || []);
        form.setFieldsValue({ destinatario_id: p.destinatario?.id });
      }
      // Precargar categorías, pesos y descripciones desde el JSON
      const pesos = p.pesos_categoria || {};
      const claves = Object.keys(pesos);
      setSelectedCatIds(claves);
      setPesosCat(Object.fromEntries(claves.map(k => [k, parseFloat(pesos[k]) || 0])));
      setPesoTotal(claves.reduce((a, k) => a + (parseFloat(pesos[k]) || 0), 0));
      // Reconstruir descripciones por categoría desde el texto guardado
      const descs = {};
      (p.descripcion || '').split('\n').forEach(linea => {
        const m = linea.match(/^\[(.+?)\s*-\s*[\d.,]+\s*(?:kg|lb|lbs?|libras?)\]\s*:\s*(.*)$/i);
        if (m) {
          const cat = categorias.find(c => c.nombre.toLowerCase() === m[1].toLowerCase());
          if (cat) descs[cat.id] = m[2];
        }
      });
      setDescripcionesCat(descs);
      setFotoActual(p.foto || null);
      if (p.destinatario?.latitud) setLatitud(parseFloat(p.destinatario.latitud));
      if (p.destinatario?.longitud) setLongitud(parseFloat(p.destinatario.longitud));
    } catch (err) {
      console.error(err);
      message.error('Error al cargar el paquete');
    }
  };

  const handleClienteChange = async (clienteId) => {
    form.setFieldsValue({ destinatario_id: undefined });
    setClienteSelId(clienteId ?? null);
    try {
      const res = await getDestinatariosPorCliente(clienteId);
      setDestinatarios(res || []);
    } catch (err) {
      console.error(err);
    }
  };

  const handleDestinatarioChange = (destId) => {
    const dest = destinatarios.find(d => d.id === destId);
    if (dest) {
      if (dest.latitud) setLatitud(parseFloat(dest.latitud));
      if (dest.longitud) setLongitud(parseFloat(dest.longitud));
    }
  };

  const normalizarCatId = (id) => String(id);

  const handleToggleCategoria = (catId, marcado) => {
    const clave = normalizarCatId(catId);
    const nuevas = marcado
      ? [...selectedCatIds, clave]
      : selectedCatIds.filter(k => k !== clave);
    setSelectedCatIds(nuevas);
    if (!marcado) {
      const newPesos = { ...pesosCat };
      const newDesc = { ...descripcionesCat };
      delete newPesos[clave];
      delete newDesc[clave];
      setPesosCat(newPesos);
      setDescripcionesCat(newDesc);
      setPesoTotal(Object.values(newPesos).reduce((acc, curr) => acc + (parseFloat(curr) || 0), 0));
    }
  };

  const handlePesoCategoryChange = (catId, value) => {
    const clave = normalizarCatId(catId);
    const newPesos = { ...pesosCat, [clave]: value || 0 };
    setPesosCat(newPesos);
    setPesoTotal(Object.values(newPesos).reduce((acc, curr) => acc + (parseFloat(curr) || 0), 0));
  };

  const handleDescripcionCategoryChange = (catId, value) => {
    setDescripcionesCat({ ...descripcionesCat, [normalizarCatId(catId)]: value });
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      if (selectedCatIds.length === 0) {
        message.warning('Seleccione al menos una categoría para el paquete');
        return;
      }

      setLoading(true);

      // Construir la descripción unificada desglosada por categorías seleccionadas
      const lineasDescripcion = [];
      selectedCatIds.forEach(clave => {
        const catObj = categorias.find(c => String(c.id) === clave);
        const nombreCat = catObj ? catObj.nombre : `Categoría ${clave}`;
        const pesoCat = pesosCat[clave] || 0;
        const descCat = descripcionesCat[clave] || 'Sin especificar artículos';
        lineasDescripcion.push(`[${nombreCat} - ${numeroLb(pesoCat)} Lb]: ${descCat}`);
      });
      const descripcionFinal = lineasDescripcion.join('\n');

      const formData = new FormData();
      formData.append('descripcion', descripcionFinal);
      formData.append('observaciones', values.observaciones || '');
      formData.append('pesos_categoria', JSON.stringify(
        Object.fromEntries(selectedCatIds.map(clave => [clave, pesosCat[clave] || 0]))
      ));

      if (!esEdicion) {
        formData.append('cliente_id', values.cliente_id);
        formData.append('destinatario_id', values.destinatario_id);
      }
      if (fileList.length > 0) {
        formData.append('foto', fileList[0].originFileObj);
      }

      if (esEdicion) {
        await actualizarPaquete(paqueteEditar.id, formData);
        message.success('Paquete actualizado exitosamente');
      } else {
        await crearPaquete(formData);
        message.success('Paquete registrado exitosamente');
      }
      form.resetFields();
      setSelectedCatIds([]);
      setPesosCat({});
      setDescripcionesCat({});
      setPesoTotal(0);
      setFileList([]);
      setFotoActual(null);
      onSuccess();
      onClose();
    } catch (err) {
      if (!err?.errorFields) {
        console.error('Error al guardar paquete:', err);
        const detalle = err?.response?.data;
        // Mostrar el primer error de validación del backend de forma legible
        let msg = 'Error al guardar paquete';
        if (typeof detalle === 'string') {
          msg = detalle;
        } else if (detalle?.descripcion) {
          msg = `Descripción: ${Array.isArray(detalle.descripcion) ? detalle.descripcion[0] : detalle.descripcion}`;
        } else if (detalle && typeof detalle === 'object') {
          const primera = Object.entries(detalle)[0];
          if (primera) {
            const valor = Array.isArray(primera[1]) ? primera[1][0] : primera[1];
            msg = `${primera[0]}: ${valor}`;
          }
        }
        message.error(msg, 6);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal
      title={esEdicion ? `✏️ Editar Paquete ${paqueteEditar?.codigo_seguimiento || ''}` : '📦 Registrar Nuevo Paquete'}
      open={open}
      onCancel={onClose}
      onOk={handleSubmit}
      confirmLoading={loading}
      width={850}
      okText={esEdicion ? 'Guardar Cambios' : 'Registrar y Generar Código'}
      cancelText="Cancelar"
    >
      <Form form={form} layout="vertical" autoComplete="off">
        {/* PASO 1: CLIENTE Y DESTINATARIO (con registro en el acto) */}
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item label="Cliente / Remitente" required={!esEdicion} style={{ marginBottom: 8 }}>
              <Space.Compact style={{ width: '100%' }}>
                <Form.Item name="cliente_id" noStyle rules={[{ required: true, message: 'Seleccione un cliente' }]}>
                  <Select
                    placeholder="Seleccionar Cliente"
                    onChange={handleClienteChange}
                    showSearch
                    optionFilterProp="children"
                    disabled={esEdicion}
                  >
                    {clientes.map(c => (
                      <Select.Option key={c.id} value={c.id}>{c.nombre_completo} - {c.telefono}</Select.Option>
                    ))}
                  </Select>
                </Form.Item>
                {!esEdicion && (
                  <Button
                    icon={<PlusOutlined />} title="Registrar nuevo cliente (mismo formulario de Clientes)"
                    onClick={() => setModalClienteOpen(true)}
                  />
                )}
              </Space.Compact>
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item label="Destinatario" required={!esEdicion} style={{ marginBottom: 8 }}>
              <Space.Compact style={{ width: '100%' }}>
                <Form.Item name="destinatario_id" noStyle rules={[{ required: !esEdicion, message: 'Seleccione un destinatario' }]}>
                  <Select
                    placeholder={clienteSelId ? 'Seleccionar Destinatario' : 'Primero seleccione el cliente'}
                    onChange={handleDestinatarioChange}
                    showSearch
                    optionFilterProp="children"
                    disabled={esEdicion}
                  >
                    {destinatarios.map(d => (
                      <Select.Option key={d.id} value={d.id}>{d.nombre_completo} ({d.reparto_display || d.reparto || ''})</Select.Option>
                    ))}
                  </Select>
                </Form.Item>
                {!esEdicion && (
                  <Button
                    icon={<PlusOutlined />} disabled={!clienteSelId}
                    title={clienteSelId
                      ? 'Registrar nuevo destinatario (mismo formulario de Clientes)'
                      : 'Primero seleccione o cree el cliente'}
                    onClick={() => setModalDestinatarioOpen(true)}
                  />
                )}
              </Space.Compact>
            </Form.Item>
          </Col>
        </Row>

        {esEdicion && (
          <div style={{ fontSize: 12, color: '#999', marginTop: -8, marginBottom: 12 }}>
            <EnvironmentOutlined /> En la edición no se puede cambiar el cliente/destinatario. Coordenadas GPS del destinatario: {latitud}, {longitud}
          </div>
        )}

        {/* PASO 2: CATEGORÍAS CON CHECKBOX */}
        <Divider align="left">1️⃣ Categorías del Paquete (marque las que contiene)</Divider>

        {categorias.length === 0 && (
          <p style={{ color: '#999' }}>Cargando categorías…</p>
        )}

        <Row gutter={[8, 8]} style={{ marginBottom: 16 }}>
          {categorias.map(cat => (
            <Col key={cat.id} span={8}>
              <Checkbox
                checked={selectedCatIds.includes(String(cat.id))}
                onChange={e => handleToggleCategoria(cat.id, e.target.checked)}
                style={{
                  width: '100%',
                  padding: '8px 12px',
                  border: '1px solid #d9d9d9',
                  borderRadius: 6,
                  backgroundColor: selectedCatIds.includes(String(cat.id)) ? '#e6f7ff' : '#fff',
                }}
              >
                🏷️ {cat.nombre} <span style={{ color: '#888', fontSize: 12 }}>({Number(cat.precio_por_kg).toFixed(2)} $/kg)</span>
              </Checkbox>
            </Col>
          ))}
        </Row>

        {/* PASO 3: PESO Y DESCRIPCIÓN POR CATEGORÍA MARCADA */}
        {selectedCatIds.length > 0 && (
          <>
            <Divider align="left">2️⃣ Pesos y Relación de Productos por Categoría</Divider>

            {categorias
              .filter(cat => selectedCatIds.includes(String(cat.id)))
              .map(cat => (
                <Card
                  key={cat.id}
                  size="small"
                  title={<strong>🏷️ {cat.nombre}</strong>}
                  style={{ marginBottom: 12, borderColor: '#1890ff', backgroundColor: '#f0f5ff' }}
                >
                  <Row gutter={16}>
                    <Col span={8}>
                      <Form.Item label={`Peso en Lb (${cat.nombre})`} required>
                        <InputNumber
                          min={0.1}
                          step={0.1}
                          style={{ width: '100%' }}
                          placeholder="Peso (Lb)"
                          value={pesosCat[String(cat.id)] != null
                            ? Number(kgALb(pesosCat[String(cat.id)]).toFixed(2))
                            : undefined}
                          onChange={val => handlePesoCategoryChange(cat.id, lbAKg(val))}
                          autoComplete="off"
                        />
                      </Form.Item>
                    </Col>
                    <Col span={16}>
                      <Form.Item label={`Descripción de artículos (${cat.nombre})`} required>
                        <TextArea
                          rows={2}
                          placeholder={`Ej: Artículos de ${cat.nombre.toLowerCase()} (2 latas de atún, 1 paquete de arroz...)`}
                          value={descripcionesCat[String(cat.id)] || ''}
                          onChange={e => handleDescripcionCategoryChange(cat.id, e.target.value)}
                          autoComplete="off"
                        />
                      </Form.Item>
                    </Col>
                  </Row>
                </Card>
              ))}

            <Card style={{ backgroundColor: '#e6f7ff', marginBottom: 16, textAlign: 'right' }}>
              <h3 style={{ margin: 0, color: '#003366' }}>
                <strong>Peso Total Calculado: {numeroLb(pesoTotal)} Lb</strong>
              </h3>
            </Card>
          </>
        )}

        {/* FOTO Y OBSERVACIONES */}
        <Row gutter={16}>
          <Col span={16}>
            <Form.Item name="observaciones" label="Observaciones Generales (Opcional)">
              <TextArea rows={2} placeholder="Notas adicionales sobre el empaque o instrucciones de entrega..." autoComplete="off" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item label={esEdicion && fotoActual ? 'Foto actual / reemplazar' : 'Foto del Paquete Listo'}>
              {esEdicion && fotoActual && (
                <Image
                  src={urlMedia(fotoActual)}
                  alt="Foto actual"
                  height={80}
                  style={{ maxWidth: '100%', marginBottom: 8, borderRadius: 4, display: 'block' }}
                />
              )}
              <Upload
                beforeUpload={() => false}
                maxCount={1}
                fileList={fileList}
                onChange={({ fileList }) => setFileList(fileList)}
              >
                <Button icon={<UploadOutlined />}>{esEdicion && fotoActual ? 'Reemplazar Fotografía' : 'Subir Fotografía'}</Button>
              </Upload>
            </Form.Item>
          </Col>
        </Row>
      </Form>

      {/* REGISTRO EN EL ACTO: mismos formularios completos de la página Clientes */}
      <ModalCrearCliente
        open={modalClienteOpen}
        onClose={() => setModalClienteOpen(false)}
        onCreado={async (nuevo) => {
          await cargarClientes();
          if (nuevo?.id) {
            form.setFieldValue('cliente_id', nuevo.id);
            handleClienteChange(nuevo.id);
          }
        }}
      />
      <ModalCrearDestinatario
        open={modalDestinatarioOpen}
        onClose={() => setModalDestinatarioOpen(false)}
        clienteId={clienteSelId}
        nombreCliente={clientes.find((c) => c.id === clienteSelId)?.nombre_completo || ''}
        onCreado={async (nuevo) => {
          if (clienteSelId) await handleClienteChange(clienteSelId);
          if (nuevo?.id) {
            form.setFieldValue('destinatario_id', nuevo.id);
            if (nuevo.latitud) setLatitud(parseFloat(nuevo.latitud));
            if (nuevo.longitud) setLongitud(parseFloat(nuevo.longitud));
          }
        }}
      />
    </Modal>
  );
};

export default NuevoPaqueteModal;
