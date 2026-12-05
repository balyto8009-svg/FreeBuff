// frontend/src/components/common/FormulariosContacto.jsx
// Ubicación: Miami305/frontend/src/components/common/FormulariosContacto.jsx
//
// DESCRIPCIÓN:
// Formularios COMPLETOS de cliente y destinatario, extraídos de ClientesPage
// para reutilizarlos EXACTAMENTE IGUALES al registrar una orden (paquete,
// remesa o combo): si el cliente o el destinatario no existen, cada módulo
// abre estos mismos modales en el acto.
//
//   - PROVINCIAS_CUBA / MUNICIPIOS_HOLGUIN / REPARTOS: catálogos (exportados)
//   - FormularioDestinatarioCampos: campos del destinatario (con mapa GPS)
//   - ModalCrearCliente / ModalCrearDestinatario: modales autosuficientes
import React from 'react';
import { Modal, Form, Input, Select, Row, Col, Alert, message } from 'antd';
import { createCliente, createDestinatario } from '../../api/apiService';
import MapaUbicacion from './MapaUbicacion';

// Catálogo completo de provincias de Cuba (el backend valida contra su lista).
// Holguín va primero porque es la operación principal y queda por defecto.
export const PROVINCIAS_CUBA = [
  ['HOL', 'Holguín'],
  ['PRI', 'Pinar del Río'], ['ART', 'Artemisa'], ['MAY', 'Mayabeque'],
  ['HAB', 'La Habana'], ['MTZ', 'Matanzas'], ['CFG', 'Cienfuegos'],
  ['VCL', 'Villa Clara'], ['SSP', 'Sancti Spíritus'], ['CAV', 'Ciego de Ávila'],
  ['CMG', 'Camagüey'], ['LTU', 'Las Tunas'], ['GRM', 'Granma'],
  ['SCU', 'Santiago de Cuba'], ['GTM', 'Guantánamo'], ['IJV', 'Isla de la Juventud'],
];

// Municipios de la provincia Holguín (el backend también los valida)
export const MUNICIPIOS_HOLGUIN = [
  ['HLG', 'Holguín'], ['MAR', 'Mayarí'], ['CUT', 'Cueto'], ['BAN', 'Banes'],
  ['ANT', 'Antilla'], ['CGA', 'Calixto Garcia'], ['CAC', 'Cacocum'],
  ['GIB', 'Gibara'], ['BAG', 'Baguano'], ['MOA', 'Moa'],
  ['STA', 'Sagua de Tánamo'], ['UNO', 'Urbano Noris'], ['FPA', 'Frank Pais'],
];

// Repartos del municipio Holguín (igual que el backend), EN ORDEN ALFABÉTICO
// para que el selector muestre primero Aguas Claras y al final Vista Alegre.
export const REPARTOS = [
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
].sort((a, b) => a[1].localeCompare(b[1], 'es'));

/**
 * Conecta el mapa interactivo con el formulario de destinatario:
 * sincroniza los campos latitud/longitud al hacer clic o arrastrar el marcador.
 */
const MapaDestinatario = ({ form }) => {
  const lat = Form.useWatch('latitud', form);
  const lng = Form.useWatch('longitud', form);

  return (
    <MapaUbicacion
      latitud={lat ?? 20.88691871}
      longitud={lng ?? -76.25923043}
      onChange={(newLat, newLng) => {
        form.setFieldsValue({ latitud: newLat, longitud: newLng });
      }}
      altura={280}
    />
  );
};

/**
 * Formulario completo de destinatario (los mismos campos que la pestaña
 * Destinatarios de Clientes): nombre, CI, dirección, provincia/municipio/
 * reparto, teléfonos, referencias y ubicación GPS en el mapa.
 * Solo renderiza los campos; el <Form> lo envuelve quien lo usa.
 */
export const FormularioDestinatarioCampos = ({ form }) => {
  const provincia = Form.useWatch('provincia', form);
  const { Option } = Select;

  return (
    <>
      <Row gutter={16}>
        <Col span={12}>
          <Form.Item name="nombre_completo" label="Nombre y Apellido" rules={[{ required: true, message: 'Requerido' }]}>
            <Input placeholder="Ej: María García" autoComplete="off" />
          </Form.Item>
        </Col>
        <Col span={12}>
          <Form.Item name="ci" label="Carnet de Identidad (CI - 11 dígitos)" rules={[{ required: true, len: 11, message: 'Debe tener 11 dígitos' }]}>
            <Input placeholder="77041919291" maxLength={11} autoComplete="off" />
          </Form.Item>
        </Col>
      </Row>

      <Form.Item name="domicilio_exacto" label="Dirección Exacta (Calle, No, e/ calles)" rules={[{ required: true }]}>
        <Input placeholder="Calle 12 #45 e/ 3 y 5" autoComplete="off" />
      </Form.Item>

      <Row gutter={12}>
        <Col span={8}>
          <Form.Item name="provincia" label="Provincia" initialValue="HOL" rules={[{ required: true }]}>
            <Select
              style={{ width: '100%' }}
              onChange={(valor) => {
                // Al salir de Holguín municipio y reparto dejan de aplicar
                if (valor !== 'HOL') form.setFieldsValue({ municipio: undefined, reparto: undefined });
              }}
            >
              {PROVINCIAS_CUBA.map(([codigo, nombre]) => (
                <Option key={codigo} value={codigo}>{nombre}</Option>
              ))}
            </Select>
          </Form.Item>
        </Col>
        <Col span={8}>
          <Form.Item name="municipio" label="Municipio" initialValue="HLG" rules={[{ required: true }]}>
            <Select
              showSearch
              style={{ width: '100%' }}
              optionFilterProp="children"
              disabled={provincia && provincia !== 'HOL'}
            >
              {MUNICIPIOS_HOLGUIN.map(([codigo, nombre]) => (
                <Option key={codigo} value={codigo}>{nombre}</Option>
              ))}
            </Select>
          </Form.Item>
        </Col>
        <Col span={8}>
          <Form.Item name="reparto" label="Reparto (solo Holguín)">
            <Select
              showSearch
              style={{ width: '100%' }}
              placeholder="Escriba para filtrar los repartos…"
              allowClear
              optionFilterProp="children"
              disabled={provincia && provincia !== 'HOL'}
            >
              {REPARTOS.map(([codigo, nombre]) => (
                <Option key={codigo} value={codigo}>{nombre}</Option>
              ))}
            </Select>
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col span={12}>
          <Form.Item name="telefono" label="Teléfono Móvil (Primary)" rules={[{ required: true, message: 'Teléfono obligatorio' }]}>
            <Input placeholder="53556701" maxLength={8} autoComplete="off" />
          </Form.Item>
        </Col>
        <Col span={12}>
          <Form.Item name="telefono2" label="Teléfono Fijo / Secundario">
            <Input placeholder="24421234" maxLength={8} autoComplete="off" />
          </Form.Item>
        </Col>
      </Row>

      <Form.Item name="referencias" label="Puntos de Referencia (opcional)">
        <Input placeholder="Punto de gas, casa azul de dos plantas" autoComplete="off" />
      </Form.Item>

      <Form.Item name="latitud" hidden initialValue={20.88691871}>
        <Input />
      </Form.Item>
      <Form.Item name="longitud" hidden initialValue={-76.25923043}>
        <Input />
      </Form.Item>

      <Form.Item label="📍 Marque en el mapa la ubicación exacta del destinatario">
        <MapaDestinatario form={form} />
      </Form.Item>
    </>
  );
};

/**
 * Modal de NUEVO CLIENTE con el mismo formulario que la pestaña Clientes:
 * nombre, teléfono, domicilio y correo. `nombreInicial` precarga el nombre
 * (p. ej. con el texto de la búsqueda que no dio resultados).
 */
export const ModalCrearCliente = ({ open, onClose, onCreado, nombreInicial = '' }) => {
  const [form] = Form.useForm();

  React.useEffect(() => {
    if (open) {
      form.resetFields();
      if (nombreInicial) form.setFieldsValue({ nombre_completo: nombreInicial });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, nombreInicial]);

  const guardar = async () => {
    try {
      const values = await form.validateFields();
      const nuevo = await createCliente(values);
      onClose();
      message.success('Cliente guardado exitosamente');
      if (onCreado) onCreado(nuevo);
    } catch (err) {
      if (!err?.errorFields) {
        const detalle = err?.response?.data;
        const msg = detalle
          ? Object.values(detalle).flat().join(' · ')
          : 'Error al crear el cliente';
        message.error(msg || 'Error al crear el cliente');
      }
    }
  };

  return (
    <Modal
      title="👤 Registrar Cliente"
      open={open}
      onCancel={onClose}
      onOk={guardar}
      okText="Guardar Cliente"
      cancelText="Cancelar"
    >
      <Form form={form} layout="vertical" autoComplete="off">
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
  );
};

/**
 * Modal de NUEVO DESTINATARIO con el mismo formulario completo de la pestaña
 * Destinatarios (CI, reparto, teléfonos, mapa GPS…). Requiere el cliente
 * (remitente) ya seleccionado; `nombreInicial` precarga el nombre.
 */
export const ModalCrearDestinatario = ({ open, onClose, onCreado, clienteId, nombreCliente = '', nombreInicial = '' }) => {
  const [form] = Form.useForm();

  React.useEffect(() => {
    if (open) {
      form.resetFields();
      if (nombreInicial) form.setFieldsValue({ nombre_completo: nombreInicial });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, nombreInicial]);

  const guardar = async () => {
    try {
      const values = await form.validateFields();
      const payload = { cliente_id: clienteId, ...values };
      const nuevo = await createDestinatario(payload);
      onClose();
      message.success('Destinatario vinculado exitosamente');
      if (onCreado) onCreado(nuevo);
    } catch (err) {
      if (!err?.errorFields) {
        const detalle = err?.response?.data;
        if (detalle?.cliente || detalle?.cliente_id) {
          message.error('Indique a qué cliente (remitente) pertenece el destinatario');
        } else {
          const msg = detalle
            ? Object.values(detalle).flat().join(' · ')
            : 'Error al registrar el destinatario';
          message.error(msg || 'Error al registrar el destinatario');
        }
      }
    }
  };

  return (
    <Modal
      title="📍 Registrar Destinatario"
      open={open}
      onCancel={onClose}
      onOk={guardar}
      okText="Guardar Destinatario"
      cancelText="Cancelar"
      width={720}
    >
      <Alert
        type="info" showIcon style={{ marginBottom: 12 }}
        message={`Destinatario para el cliente: ${nombreCliente || '—'}`}
      />
      <Form form={form} layout="vertical" autoComplete="off">
        <FormularioDestinatarioCampos form={form} />
      </Form>
    </Modal>
  );
};

const FormulariosContacto = { PROVINCIAS_CUBA, MUNICIPIOS_HOLGUIN, REPARTOS };
export default FormulariosContacto;
