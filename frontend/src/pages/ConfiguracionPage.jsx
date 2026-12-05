// frontend/src/pages/ConfiguracionPage.jsx
// Ubicación: Miami305/frontend/src/pages/ConfiguracionPage.jsx
//
// DESCRIPCIÓN:
// Panel de configuración para administradores y supervisores:
//  - Categorías: crear/editar/desactivar y su precio por kg
//  - Provincias: costo fijo de envío por provincia
//  - Remesas: porcentaje de envío del módulo de remesas
//  - Usuarios del personal: gestión de cuentas (antes página aparte)
// Estos valores son los que usa el calculador de tarifas de cada paquete.

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Tabs, Table, Button, Modal, Form, Input, InputNumber, Switch,
  Space, message, Popconfirm, Tag, Card, Select, Tooltip, Divider, Empty,
} from 'antd';
import {
  PlusOutlined, EditOutlined, DeleteOutlined, ReloadOutlined, TeamOutlined,
} from '@ant-design/icons';
import {
  getCategoriasConfig, createCategoria, updateCategoria, deleteCategoria,
  getProvincias, updateProvincia, sembrarProvincias, clasificarTextoPreview,
  getConfigRemesas, actualizarConfigRemesas,
  getTasaToque, actualizarTasaToque, getHistorialTasaToque, sincronizarTasaToque,
  adminProductosCombos, crearProductoCombo, eliminarProductoCombo,
} from '../api/apiService';
import UsuariosPage from './UsuariosPage';
import { fmtFechaHora } from '../utils/fechas';
import ImportadorPage from './ImportadorPage';
import { useAuth } from '../context/AuthContext';

// ==========================================
// TAB: COSTO DE ENVÍO DE REMESAS + TASA ELTOQUE
// ==========================================
const RemesasConfigTab = () => {
  const [porcentaje, setPorcentaje] = useState('15');
  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState(false);

  // Tasa elToque (USD→MN) + su historial
  const [tasa, setTasa] = useState(null);
  const [tasaActualizada, setTasaActualizada] = useState(null);
  const [tasaInput, setTasaInput] = useState('');
  const [historial, setHistorial] = useState([]);
  const [guardandoTasa, setGuardandoTasa] = useState(false);
  const [sincronizando, setSincronizando] = useState(false);

  const cargarHistorial = useCallback(async () => {
    try {
      const lista = await getHistorialTasaToque();
      setHistorial(Array.isArray(lista) ? lista : []);
    } catch (e) {
      /* noop: sin historial simplemente no se muestra la gráfica */
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const cfg = await getConfigRemesas();
        setPorcentaje(String(cfg?.porcentaje_envio ?? '15'));
        const t = await getTasaToque();
        setTasa(t?.tasa ?? null);
        setTasaActualizada(t?.actualizado ?? null);
      } catch (e) {
        /* noop */
      } finally {
        setCargando(false);
      }
    })();
    cargarHistorial();
  }, [cargarHistorial]);

  const guardar = async () => {
    setGuardando(true);
    try {
      await actualizarConfigRemesas(porcentaje);
      message.success('Costo de envío de remesas actualizado');
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudo actualizar');
    } finally {
      setGuardando(false);
    }
  };

  const sincronizar = async () => {
    setSincronizando(true);
    try {
      const res = await sincronizarTasaToque();
      message.success(res?.message || 'Tasa sincronizada desde elToque');
      const t = await getTasaToque();
      setTasa(t?.tasa ?? null);
      setTasaActualizada(t?.actualizado ?? null);
      cargarHistorial();
    } catch (e) {
      message.error(e?.response?.data?.error
        || 'No se pudo sincronizar con elToque. Cargue la tasa manualmente.');
    } finally {
      setSincronizando(false);
    }
  };

  const guardarTasa = async () => {
    const valor = parseFloat(String(tasaInput).replace(',', '.'));
    if (!valor || valor <= 0) {
      message.error('Escribe una tasa válida (mayor que cero)');
      return;
    }
    setGuardandoTasa(true);
    try {
      await actualizarTasaToque(valor);
      message.success(`Tasa elToque actualizada: 1 USD = ${valor} MN`);
      setTasa(String(valor));
      setTasaInput('');
      const t = await getTasaToque();
      setTasaActualizada(t?.actualizado ?? null);
      cargarHistorial();
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudo actualizar la tasa');
    } finally {
      setGuardandoTasa(false);
    }
  };

  // Serie para la gráfica: más antiguo → más reciente (últimos 30 cambios)
  const serie = [...historial].reverse().slice(-30).map((h) => ({
    fecha: h.fecha,
    tasa: Number(h.tasa),
    variacion: h.variacion === null || h.variacion === undefined
      ? null : Number(h.variacion),
  }));
  const maxTasa = serie.length ? Math.max(...serie.map((s) => s.tasa)) : 0;
  const minTasa = serie.length ? Math.min(...serie.map((s) => s.tasa)) : 0;
  const fmtFecha = (iso) => fmtFechaHora(iso,
    { dateStyle: 'short', timeStyle: 'short' }) || '—';

  return (
    <div style={{ maxWidth: 720 }}>
      <p style={{ color: '#666' }}>
        Porcentaje que se cobra sobre el monto enviado en cada remesa
        (por defecto 15%). Afecta solo a las remesas nuevas.
      </p>
      <Space.Compact style={{ width: '100%' }}>
        <InputNumber
          min={0} max={50} step={0.5}
          value={porcentaje}
          onChange={(v) => setPorcentaje(v)}
          addonAfter="%"
          style={{ width: '100%' }}
          disabled={cargando}
        />
        <Button type="primary" loading={guardando} onClick={guardar}>Guardar</Button>
      </Space.Compact>

      <Divider style={{ margin: '24px 0 16px' }} />
      <h3 style={{ marginBottom: 4 }}>💱 Tasa elToque (USD → MN)</h3>
      <p style={{ color: '#666', marginBottom: 12 }}>
        Tasa informal de cambio con la que se calcula la entrega en Moneda
        Nacional. Cada cambio queda registrado en el historial con su fecha.
      </p>
      <Space align="center" wrap style={{ marginBottom: 12 }}>
        <InputNumber
          min={0.01} step={0.5} placeholder="Nueva tasa"
          value={tasaInput || undefined}
          onChange={(v) => setTasaInput(v)}
          addonAfter="MN/USD"
          style={{ width: 200 }}
        />
        <Button type="primary" loading={guardandoTasa} onClick={guardarTasa}>
          Actualizar tasa
        </Button>
        <Tooltip title="Descarga la tasa actual desde eltoque.com/tasas-de-cambio-cuba">
          <Button loading={sincronizando} onClick={sincronizar}>
            🔄 Sincronizar elToque
          </Button>
        </Tooltip>
        <span style={{ color: '#666' }}>
          Vigente: <strong>{tasa ? Number(tasa).toLocaleString('es-ES') : '—'} MN</strong>
          {tasaActualizada ? ` · desde ${fmtFecha(tasaActualizada)}` : ''}
        </span>
      </Space>

      {serie.length >= 2 && (() => {
        const W = 660; const H = 160; const padX = 30; const padY = 20;
        const xs = (i) => padX + (i * (W - padX * 2)) / (serie.length - 1);
        const ys = (t) => (maxTasa === minTasa
          ? H / 2
          : padY + (1 - (t - minTasa) / (maxTasa - minTasa)) * (H - padY * 2));
        const puntos = serie.map((p, i) => `${xs(i)},${ys(p.tasa)}`).join(' ');
        return (
          <div style={{
            border: '1px solid #e8e8e8', borderRadius: 8,
            padding: 12, marginBottom: 16, background: '#fafafa',
          }}>
            <div style={{ fontSize: 12, color: '#666', marginBottom: 6 }}>
              📈 Variación de la tasa (últimos {serie.length} cambios)
              <span style={{ marginLeft: 12, color: '#52c41a' }}>
                ▲ máx {maxTasa.toLocaleString('es-ES')}
              </span>
              <span style={{ marginLeft: 12, color: '#cf1322' }}>
                ▼ mín {minTasa.toLocaleString('es-ES')}
              </span>
            </div>
            <svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
              <polyline fill="none" stroke="#722ed1" strokeWidth="2" points={puntos} />
              {serie.map((p, i) => (
                <circle key={i} cx={xs(i)} cy={ys(p.tasa)} r={3.5} fill="#722ed1">
                  <title>
                    {`${fmtFecha(p.fecha)} — ${p.tasa.toLocaleString('es-ES')} MN/USD`}
                    {p.variacion !== null
                      ? ` (${p.variacion >= 0 ? '+' : ''}${p.variacion.toLocaleString('es-ES')})`
                      : ''}
                  </title>
                </circle>
              ))}
            </svg>
          </div>
        );
      })()}

      {serie.length >= 2 && (
        <Table
          size="small"
          rowKey="id"
          dataSource={historial.slice(0, 10)}
          pagination={false}
          columns={[
            {
              title: 'Fecha', key: 'fecha', width: 170,
              render: (h) => fmtFecha(h.fecha),
            },
            {
              title: 'Tasa (MN/USD)', dataIndex: 'tasa', key: 'tasa',
              width: 130, align: 'right',
              render: (v) => <strong>{Number(v).toLocaleString('es-ES')}</strong>,
            },
            {
              title: 'Variación', dataIndex: 'variacion', key: 'var',
              width: 110, align: 'right',
              render: (v) => {
                if (v === null || v === undefined) return <Tag>—</Tag>;
                const n = Number(v);
                const subio = n >= 0;
                return (
                  <Tag color={subio ? 'green' : 'red'}>
                    {subio ? '▲' : '▼'} {Math.abs(n).toLocaleString('es-ES')}
                  </Tag>
                );
              },
            },
            {
              title: 'Registrada por', key: 'por', width: 180,
              render: (_, h) => (h.fuente === 'eltoque'
                ? <Tag color="geekblue">🔄 elToque</Tag>
                : (h.registrado_por || <Tag>—</Tag>)),
            },
          ]}
        />
      )}
    </div>
  );
};

const dinero = (valor) => `$${Number(valor ?? 0).toFixed(2)}`;

// ==========================================
// TAB: CATEGORÍAS
// ==========================================
const CategoriasTab = () => {
  const [categorias, setCategorias] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [modalAbierto, setModalAbierto] = useState(false);
  const [editando, setEditando] = useState(null);
  const [form] = Form.useForm();

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      setCategorias(await getCategoriasConfig());
    } catch (e) {
      message.error('No se pudieron cargar las categorías');
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { cargar(); }, [cargar]);

  const abrirModal = (categoria = null) => {
    setEditando(categoria);
    form.setFieldsValue(
      categoria
        ? {
            nombre: categoria.nombre,
            precio_por_kg: Number(categoria.precio_por_kg),
            // Se precargan las palabras efectivas (propias o por defecto) para
            // que el administrador las vea y pueda ajustarlas.
            palabras_clave: categoria.palabras_clave_efectivas || categoria.palabras_clave || [],
          }
        : { nombre: '', precio_por_kg: 5, palabras_clave: [] }
    );
    setModalAbierto(true);
  };

  const guardar = async () => {
    try {
      const valores = await form.validateFields();
      if (editando) {
        await updateCategoria(editando.id, valores);
        message.success('Categoría actualizada');
      } else {
        await createCategoria(valores);
        message.success('Categoría creada');
      }
      setModalAbierto(false);
      cargar();
    } catch (e) {
      if (e?.errorFields) return; // validación del formulario
      message.error(e?.response?.data?.error || 'No se pudo guardar la categoría');
    }
  };

  const eliminar = async (categoria) => {
    try {
      const resp = await deleteCategoria(categoria.id);
      if (resp?.desactivada) {
        message.warning(resp.detalle || 'Categoría desactivada (tiene paquetes asociados)');
      } else {
        message.success('Categoría eliminada');
      }
      cargar();
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudo eliminar');
    }
  };

  const columnas = [
    { title: 'Nombre', dataIndex: 'nombre', key: 'nombre', render: (t) => <strong>{t}</strong> },
    {
      title: 'Precio por kg',
      dataIndex: 'precio_por_kg',
      key: 'precio',
      render: (v) => dinero(v),
    },
    {
      title: 'Palabras clave (clasificación)',
      key: 'palabras',
      render: (_, cat) => {
        const lista = cat.palabras_clave_efectivas || cat.palabras_clave || [];
        if (!lista.length) return <span style={{ color: '#bbb' }}>— sin palabras —</span>;
        const propias = (cat.palabras_clave || []).length > 0;
        return (
          <Tooltip title={lista.join(' · ')}>
            <Tag color={propias ? 'geekblue' : 'default'} style={{ cursor: 'help' }}>
              {lista.length} palabra(s){propias ? '' : ' (por defecto)'}
            </Tag>
          </Tooltip>
        );
      },
    },
    {
      title: 'Estado',
      dataIndex: 'activo',
      key: 'activo',
      render: (activo) => (activo
        ? <Tag color="green">Activa</Tag>
        : <Tag color="default">Inactiva</Tag>),
    },
    {
      title: 'Acciones',
      key: 'acciones',
      render: (_, cat) => (
        <Space>
          <Button size="small" icon={<EditOutlined />} onClick={() => abrirModal(cat)}>
            Editar
          </Button>
          <Popconfirm
            title="¿Eliminar esta categoría?"
            description="Si tiene paquetes asociados se desactivará."
            onConfirm={() => eliminar(cat)}
          >
            <Button size="small" danger icon={<DeleteOutlined />}>Eliminar</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <span style={{ color: '#666' }}>
          El precio por kg se multiplica por el peso declarado de cada categoría del paquete.
          Las <strong>palabras clave</strong> definen en qué categoría el importador de facturas
          clasifica cada artículo.
        </span>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={cargar}>Refrescar</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => abrirModal()}>
            Nueva Categoría
          </Button>
        </Space>
      </div>

      <Table
        rowKey="id"
        columns={columnas}
        dataSource={categorias}
        loading={cargando}
        pagination={false}
        size="middle"
      />

      <Modal
        title={editando ? `Editar: ${editando.nombre}` : 'Nueva Categoría'}
        open={modalAbierto}
        onOk={guardar}
        onCancel={() => setModalAbierto(false)}
        okText="Guardar"
        cancelText="Cancelar"
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="nombre"
            label="Nombre de la categoría"
            rules={[{ required: true, message: 'Indica el nombre' }]}
          >
            <Input placeholder="Ej: Alimentos, Medicamentos, Ropa..." />
          </Form.Item>
          <Form.Item
            name="precio_por_kg"
            label="Precio por kg ($)"
            rules={[{ required: true, message: 'Indica el precio' }]}
          >
            <InputNumber min={0} step={0.5} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item
            name="palabras_clave"
            label="Palabras clave de clasificación"
            extra="El importador de facturas asigna un artículo a esta categoría si su nombre contiene alguna de estas palabras. Escriba una palabra y pulse Enter (o sepárelas con comas)."
          >
            <Select
              mode="tags"
              placeholder="Ej: arroz, frijol, queso, atún, cafe…"
              tokenSeparators={[',', ';']}
              style={{ width: '100%' }}
              notFoundContent="Escriba una palabra y pulse Enter"
            />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
};

// ==========================================
// TAB: CLASIFICADOR (vista previa)
// ==========================================
const ClasificadorTab = () => {
  const [texto, setTexto] = useState('');
  const [resultados, setResultados] = useState(null);
  const [cargando, setCargando] = useState(false);

  const clasificar = async () => {
    if (!texto.trim()) {
      message.warning('Escriba algunos artículos de ejemplo');
      return;
    }
    setCargando(true);
    try {
      const resp = await clasificarTextoPreview(texto);
      setResultados(resp.resultados || []);
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudo clasificar el texto');
    } finally {
      setCargando(false);
    }
  };

  const conteo = {};
  (resultados || []).forEach((r) => {
    conteo[r.categoria] = (conteo[r.categoria] || 0) + 1;
  });

  return (
    <>
      <div style={{ marginBottom: 12, color: '#666' }}>
        Pegue una lista de artículos (como aparecen en una factura, uno por línea)
        para ver en qué categoría los clasifica el sistema con las <strong>palabras clave
        actuales</strong>. Si acaba de modificar palabras clave, guarde primero los cambios.
      </div>

      <Input.TextArea
        rows={8}
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        placeholder={'2 LATAS DE ATUN\n1 PAQUETE DE ARROZ\nPARACETAMOL 500 MG\n1 VENTILADOR\nCAMISETA'}
        style={{ fontFamily: 'monospace' }}
      />

      <Space style={{ marginTop: 12 }} wrap>
        <Button type="primary" loading={cargando} onClick={clasificar}>Clasificar</Button>
        <Button icon={<ReloadOutlined />} onClick={clasificar} disabled={!texto.trim()}>
          Volver a clasificar
        </Button>
        <Button onClick={() => { setTexto(''); setResultados(null); }}>Limpiar</Button>
      </Space>

      {resultados && (
        <>
          {Object.keys(conteo).length > 0 && (
            <div style={{ marginTop: 16 }}>
              <span style={{ color: '#666', marginRight: 8 }}>Resumen:</span>
              {Object.entries(conteo).map(([cat, n]) => (
                <Tag key={cat} color={cat === 'Miscelaneas' ? 'default' : 'geekblue'} style={{ marginBottom: 6 }}>
                  {cat}: {n}
                </Tag>
              ))}
            </div>
          )}
          <Table
            style={{ marginTop: 12 }}
            rowKey="_id"
            size="small"
            pagination={false}
            dataSource={resultados.map((r, i) => ({ ...r, _id: i }))}
            columns={[
              { title: 'Artículo', dataIndex: 'articulo', key: 'articulo' },
              {
                title: 'Clasificado como', dataIndex: 'categoria', key: 'categoria', width: 220,
                render: (c) => <Tag color={c === 'Miscelaneas' ? 'default' : 'geekblue'}>{c}</Tag>,
              },
            ]}
            locale={{ emptyText: 'No se detectaron artículos' }}
          />
        </>
      )}
    </>
  );
};

// ==========================================
// TAB: PROVINCIAS (tarifa fija de envío)
// ==========================================
const ProvinciasTab = () => {
  const [provincias, setProvincias] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [editando, setEditando] = useState(null);
  const [form] = Form.useForm();

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      setProvincias(await getProvincias());
    } catch (e) {
      message.error('No se pudieron cargar las provincias');
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { cargar(); }, [cargar]);

  const sembrar = async () => {
    try {
      const resp = await sembrarProvincias();
      message.success(resp.creadas ? `Provincias creadas: ${resp.creadas}` : 'Ya están todas cargadas');
      cargar();
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudieron crear las provincias');
    }
  };

  const guardar = async () => {
    try {
      const valores = await form.validateFields();
      await updateProvincia(editando.id, valores);
      message.success(`Tarifa de ${editando.nombre} actualizada`);
      setEditando(null);
      cargar();
    } catch (e) {
      if (e?.errorFields) return;
      message.error(e?.response?.data?.error || 'No se pudo actualizar la tarifa');
    }
  };

  const columnas = [
    { title: 'Código', dataIndex: 'codigo', key: 'codigo', width: 90 },
    { title: 'Provincia', dataIndex: 'nombre', key: 'nombre', render: (t) => <strong>{t}</strong> },
    {
      title: 'Costo de envío fijo',
      dataIndex: 'costo_envio',
      key: 'costo',
      render: (v) => dinero(v),
    },
    {
      title: 'Estado',
      dataIndex: 'activo',
      key: 'activo',
      render: (activo) => (activo
        ? <Tag color="green">Activa</Tag>
        : <Tag color="default">Inactiva</Tag>),
    },
    {
      title: 'Acciones',
      key: 'acciones',
      render: (_, prov) => (
        <Button
          size="small"
          icon={<EditOutlined />}
          onClick={() => {
            setEditando(prov);
            form.setFieldsValue({
              costo_envio: Number(prov.costo_envio),
              activo: prov.activo,
            });
          }}
        >
          Editar
        </Button>
      ),
    },
  ];

  return (
    <>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <span style={{ color: '#666' }}>
          Este costo fijo se suma a la tarifa base por peso de cada paquete enviado a la provincia.
        </span>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={cargar}>Refrescar</Button>
          <Button onClick={sembrar}>Cargar provincias de Cuba</Button>
        </Space>
      </div>

      <Table
        rowKey="id"
        columns={columnas}
        dataSource={provincias}
        loading={cargando}
        pagination={false}
        size="middle"
      />

      <Modal
        title={`Tarifa de envío: ${editando?.nombre || ''}`}
        open={!!editando}
        onOk={guardar}
        onCancel={() => setEditando(null)}
        okText="Guardar"
        cancelText="Cancelar"
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="costo_envio"
            label="Costo fijo de envío ($)"
            rules={[{ required: true, message: 'Indica el costo' }]}
          >
            <InputNumber min={0} step={0.5} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="activo" label="Provincia activa" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
};

// ==========================================
// TAB: PALABRAS CLAVE Y PRODUCTOS DE COMBOS
// ==========================================
const PalabrasClaveTab = () => {
  const [productos, setProductos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [nuevo, setNuevo] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const busquedaTimer = useRef(null);
  useEffect(() => () => clearTimeout(busquedaTimer.current), []);
  const [guardando, setGuardando] = useState(false);

  const cargar = useCallback(async (q = '') => {
    setCargando(true);
    try {
      setProductos(await adminProductosCombos(q));
    } catch (e) {
      message.error('No se pudieron cargar los productos de combos');
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { cargar(); }, [cargar]);

  const agregar = async () => {
    const nombre = (nuevo || '').trim();
    if (!nombre) {
      message.warning('Escriba el nombre del producto');
      return;
    }
    setGuardando(true);
    try {
      await crearProductoCombo(nombre);
      message.success(`Producto "${nombre}" añadido a la lista de combos`);
      setNuevo('');
      cargar(busqueda);
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudo añadir el producto');
    } finally {
      setGuardando(false);
    }
  };

  const eliminar = async (p) => {
    try {
      const resp = await eliminarProductoCombo(p.id);
      message.success(resp?.message || 'Producto eliminado');
      cargar(busqueda);
    } catch (e) {
      message.error(e?.response?.data?.error || 'No se pudo eliminar');
    }
  };

  return (
    <div>
      <p style={{ color: '#666' }}>
        Las <strong>palabras clave de las categorías</strong> deciden cómo se
        clasifican los artículos de los paquetes (facturas e importador).
        Edítelas en la pestaña <strong>🏷️ Categorías y precio por kg</strong>.
      </p>
      <p style={{ color: '#666', marginTop: 0 }}>
        La <strong>lista de productos de combos</strong> alimenta el
        autocompletado al confeccionar combos de alimentos; escribir un
        producto nuevo al crear un combo también lo añade aquí.
      </p>

      <Card
        size="small"
        title="🧺 Lista de productos para combos"
        style={{ borderRadius: 8 }}
        extra={
          <Space wrap>
            <Input.Search
              size="small" placeholder="Buscar producto…" allowClear
              style={{ width: 200 }}
              value={busqueda}
              onChange={(e) => {
                const v = e.target.value;
                setBusqueda(v);
                clearTimeout(busquedaTimer.current);
                busquedaTimer.current = setTimeout(() => cargar(v), 300);
              }}
              onSearch={(v) => { clearTimeout(busquedaTimer.current); setBusqueda(v); cargar(v); }}
            />
            <Space.Compact>
              <Input
                size="small" placeholder="Nuevo producto" style={{ width: 200 }}
                value={nuevo} onChange={(e) => setNuevo(e.target.value)}
                onPressEnter={agregar}
              />
              <Button size="small" type="primary" icon={<PlusOutlined />}
                loading={guardando} onClick={agregar}>
                Añadir
              </Button>
            </Space.Compact>
          </Space>
        }
      >
        <Table
          rowKey="id"
          size="small"
          dataSource={productos}
          loading={cargando}
          pagination={{ pageSize: 15, showTotal: (t) => `${t} productos` }}
          locale={{ emptyText: <Empty description="Sin productos" /> }}
          columns={[
            { title: 'Producto', dataIndex: 'nombre', key: 'nombre',
              render: (t) => <strong>{t}</strong> },
            {
              title: '', key: 'acc', width: 110, align: 'right',
              render: (_, p) => (
                <Popconfirm
                  title="¿Eliminar este producto de la lista?"
                  onConfirm={() => eliminar(p)}
                  okText="Eliminar" cancelText="Cancelar"
                >
                  <Button size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>
              ),
            },
          ]}
        />
      </Card>
    </div>
  );
};

// ==========================================
// PÁGINA
// ==========================================
const ConfiguracionPage = () => {
  const { permisos } = useAuth();
  // "Importar Facturas" vive AQUÍ (solo superusuario): herramienta de
  // pruebas de terreno, se usará y luego se eliminará.
  const verImportador = !!permisos?.esSuperusuario;

  return (
  <div>
    <h1 style={{ marginBottom: 4 }}>⚙️ Configuración</h1>
    <p style={{ color: '#666', marginBottom: 24 }}>
      Administra las categorías, tarifas, usuarios y el costo de envío de remesas.
      Solo administradores y supervisores pueden modificar estos valores.
    </p>

    <Card>
      <Tabs
        defaultActiveKey="categorias"
        items={[
          {
            key: 'categorias',
            label: '🏷️ Categorías y precio por kg',
            children: <CategoriasTab />,
          },
          {
            key: 'palabras',
            label: '🔤 Palabras clave y productos',
            children: <PalabrasClaveTab />,
          },
          {
            key: 'provincias',
            label: '🗺️ Tarifas por provincia',
            children: <ProvinciasTab />,
          },
          {
            key: 'remesas',
            label: '💵 Costo de envío de remesas',
            children: <RemesasConfigTab />,
          },
          {
            key: 'usuarios',
            label: <span><TeamOutlined /> Usuarios del personal</span>,
            children: <UsuariosPage />,
          },
          ...(verImportador ? [{
            key: 'importar',
            label: '🖨️ Importar Facturas',
            children: <ImportadorPage />,
          }] : []),
        ]}
      />
    </Card>
  </div>
  );
};

export default ConfiguracionPage;
