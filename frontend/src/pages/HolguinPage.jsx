// frontend/src/pages/HolguinPage.jsx
//
// Operaciones Destino · Holguín.
// Mejoras de esta versión:
//  - Clasificación por reparto: las tarjetas muestran SOLO los datos del
//    destinatario; al hacer clic se abre un modal con los productos
//    desglosados por categoría y la opción de registrar la entrega con foto.
//  - Las secciones 1 y 2 se vuelven compactas cuando no hay bultos
//    (consolidados o en vuelo) para no ocupar espacio.
//  - El teléfono 2 solo se muestra cuando el destinatario lo tiene.
import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { urlMedia } from '../config/media';
import { fmtFechaHora } from '../utils/fechas';
import {
  Card, Input, Button, Tabs, Tag, Upload, Modal, Row, Col, Badge, Space,
  message, List, Typography, DatePicker, Table, Tooltip, Empty, Descriptions, Divider,
  Form, InputNumber, Checkbox, Image,
} from 'antd';
import {
  ScanOutlined, CameraOutlined, CheckCircleOutlined, EnvironmentOutlined,
  PhoneOutlined, SafetyCertificateOutlined, ReloadOutlined, EyeOutlined,
  SendOutlined, DownloadOutlined, UserOutlined, HomeOutlined, IdcardOutlined,
  InboxOutlined, CloseOutlined, AimOutlined, DollarOutlined, ShoppingOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import {
  getPaquetesPorReparto, getEntregasPorReparto, registrarEntregaConFoto,
  recibirYDesembalarBulto, getBultos, cambiarEstadoBulto,
  updateDestinatario, getRemesasPendientes, entregarRemesa,
  getCombosPendientes, entregarCombo, pasarAEntregaCombo, marcarProductoCombo,
  completarEntregaCombo, exportarEntregasGpx,
} from '../api/apiService';

// Pestañas por módulo (Bultos y paquetes / Remesas / Combos): el contenido
// actual vive en la primera; las otras entran al construir esos módulos.
const { TabPane } = Tabs;
import MapaUbicacion from '../components/common/MapaUbicacion';
import { CodigoClicable } from '../components/common/DetallePaqueteModal';
import { useAuth } from '../context/AuthContext';
import DetalleBultoModal from '../components/common/DetalleBultoModal';
import { EncabezadoPagina, MARCA } from '../brand/Brand';
import { formatearLb } from '../utils/peso';

const { Text, Title } = Typography;

// Abreviaturas de las unidades de medida (ComboItem.UNIDADES en el backend).
// La unidad 'u' se muestra tal cual (30 u de pan); el resto usa su símbolo.
const ABREV_UNIDAD = {
  u: 'u', lb: 'lb', kg: 'kg', paquete: 'paq', bolsa: 'bolsa', caja: 'caja',
  lata: 'lata', botella: 'bot', litro: 'L', gallon: 'gal', docena: 'doc',
  sobre: 'sobre', bulto: 'bulto', saco: 'saco',
};
const abrevUnidad = (item) =>
  ABREV_UNIDAD[item.unidad] || ((item.unidad_display || item.unidad || '').split(' (')[0] || 'u');

/**
 * Agrupa los productos del paquete por categoría con el diseño pedido:
 *
 *   Alimentos - 3 Lb:
 *       1 Paquete de arroz
 *       2 Queso gouda
 *       3 Lata de frijoles
 *
 * El encabezado (categoría + peso) sale del desglose que envía el backend; los
 * artículos se indentan debajo. Los productos sin categoría reconocida se
 * agrupan al final para no perder ninguno.
 */
const agruparProductos = (paquete) => {
  const productos = paquete?.productos || [];
  const desglose = paquete?.categorias_desglose || [];
  const grupos = [];
  const porNombre = {};

  desglose.forEach((c) => {
    const clave = (c.nombre || '').toLowerCase();
    porNombre[clave] = { nombre: c.nombre, peso_kg: c.peso_kg, items: [] };
    grupos.push(porNombre[clave]);
  });

  const sinCategoria = [];
  productos.forEach((p) => {
    const clave = (p.categoria || '').toLowerCase();
    if (!clave) {
      sinCategoria.push(p);
      return;
    }
    if (!porNombre[clave]) {
      // Categoría del producto que no venía en el desglose: se agrupa aparte
      porNombre[clave] = { nombre: p.categoria, peso_kg: null, items: [] };
      grupos.push(porNombre[clave]);
    }
    porNombre[clave].items.push(p);
  });

  if (sinCategoria.length) {
    grupos.push({ nombre: 'Sin categoría', peso_kg: null, items: sinCategoria });
  }
  return grupos;
};

const HolguinPage = () => {
  const { permisos } = useAuth();
  // Solo el personal de Holguín (y administración) registra la compra de un
  // combo: los mensajeros ven las tarjetas de «Combos por Comprar» pero sin
  // acceso al modal de compra (el backend también lo exige con 403).
  const puedeComprar = !!(permisos?.esHolguin || permisos?.esAdmin
    || permisos?.esSuperusuario);
  const [codigoBultoInput, setCodigoBultoInput] = useState('');
  const [, setRepartos] = useState([]); // solo se usa el setter (carga al abrir)
  // Entregas por reparto UNIFICADAS (paquetes + remesas + combos)
  const [entregasReparto, setEntregasReparto] = useState([]);
  const [loading, setLoading] = useState(false);
  const [paqueteEntrega, setPaqueteEntrega] = useState(null);
  const [fileList, setFileList] = useState([]);
  const [observacionEntrega, setObservacionEntrega] = useState('');
  const [fechaFiltro, setFechaFiltro] = useState(null);

  // Bultos en vuelo: visibles y gestionables antes del escaneo
  const [bultosVuelo, setBultosVuelo] = useState([]);
  const [bultoEscaneo, setBultoEscaneo] = useState(null);  // bulto seleccionado en Lectura y Escaneo
  // Detalle de bulto: el fetch y las acciones viven en DetalleBultoModal
  // (componente compartido con PaquetesPage)
  const [bultoIdDetalle, setBultoIdDetalle] = useState(null);
  // Mapa interno para "Ver en mapa" (sin abrir el navegador)
  const [destinatarioMapa, setDestinatarioMapa] = useState(null);
  // Modal de detalle del paquete (productos por categoría + entrega)
  const [paqueteDetalle, setPaqueteDetalle] = useState(null);
  // Corrección de la ubicación del destinatario desde el mapa (#solicitud):
  // mapa interactivo + guardado vía PUT /destinatarios/<id>/
  const [coordsEdit, setCoordsEdit] = useState(null);
  const [guardandoUbicacion, setGuardandoUbicacion] = useState(false);
  // Remesas por entregar (Módulo Remesas): confirmadas con pago en Miami
  const [remesasPend, setRemesasPend] = useState([]);
  const [remesaEntrega, setRemesaEntrega] = useState(null);
  const [fileRemesa, setFileRemesa] = useState([]);
  const [entregandoRemesa, setEntregandoRemesa] = useState(false);

  // Combos por COMPRAR (pendientes de compra: estado 'pagada') y combos con
  // la compra COMPLETA, pendientes de entrega (pestaña Combos).
  const [combosPend, setCombosPend] = useState([]);
  const [combosPorComprar, setCombosPorComprar] = useState([]);
  const [comboEntrega, setComboEntrega] = useState(null);
  const [fileCombo, setFileCombo] = useState([]);
  const [entregandoCombo, setEntregandoCombo] = useState(false);
  const [comboCompra, setComboCompra] = useState(null);
  // «Entrega parcial»: al pasar a entrega con productos SIN marcar, el
  // backend crea la orden HEREDADA (COM-2026-0009-1) que se queda en
  // «Combos por Comprar» solo con los faltantes (con notificación diaria).
  const [entregaParcial, setEntregaParcial] = useState(false);
  const [pasandoEntrega, setPasandoEntrega] = useState(false);
  const [itemMarcando, setItemMarcando] = useState(null);
  const [precioItem, setPrecioItem] = useState({});  // item_id -> precio CUP temporal
  const [observacionCombo, setObservacionCombo] = useState('');
  // Entrega PARCIAL: modal de COMPLETACIÓN con la segunda foto de constancia
  const [modalCompletar, setModalCompletar] = useState(null);   // orden abierta
  const [fileCompletar, setFileCompletar] = useState([]);
  const [observacionCompletar, setObservacionCompletar] = useState('');
  const [completando, setCompletando] = useState(false);

  const guardarUbicacionDestinatario = async () => {
    if (!destinatarioMapa || !coordsEdit) return;
    setGuardandoUbicacion(true);
    const nombre = destinatarioMapa.nombre_completo;
    try {
      await updateDestinatario(destinatarioMapa.id, {
        latitud: parseFloat(coordsEdit.lat),
        longitud: parseFloat(coordsEdit.lng),
      });
      // Cerrar primero: los avisos estáticos de antd v6 pueden fallar y no
      // debe impedir el cierre del modal ni la recarga.
      setDestinatarioMapa(null);
      setCoordsEdit(null);
      cargarPaquetesPorReparto(fechaFiltro ? { fecha: fechaFiltro.format('YYYY-MM-DD') } : {});
      try { message.success(`Ubicación de ${nombre} actualizada`); } catch (e) { /* noop */ }
    } catch (err) {
      console.error(err);
      setGuardandoUbicacion(false);
      try { message.error(err?.response?.data?.error || 'No se pudo actualizar la ubicación'); } catch (e) { /* noop */ }
      return;
    }
    setGuardandoUbicacion(false);
  };

  // ===== Remesas por entregar =====
  const cargarRemesas = async () => {
    try {
      const res = await getRemesasPendientes();
      setRemesasPend(res?.por_entregar || []);
    } catch (err) {
      setRemesasPend([]);
    }
  };

  // ===== Combos de Operaciones Destino, separados en las dos pestañas =====
  // 'pagada'      → Pendiente de Compra (pestaña «Combos por Comprar»)
  // 'consolidada' → Pendiente de Entrega (checklist completo; pestaña «Combos»)
  // 'entregada_parcial' → sigue pendiente de entregar lo que faltaba.
  const cargarCombos = async () => {
    try {
      const res = await getCombosPendientes();
      setCombosPorComprar(res?.por_comprar || []);
      setCombosPend(res?.por_entregar || []);
    } catch (err) {
      setCombosPorComprar([]);
      setCombosPend([]);
    }
  };

  // Abre el modal de COMPRA (checklist en CUP + pasar a entrega) de una orden.
  const abrirCompraCombo = (orden) => {
    setComboCompra(orden);
    setEntregaParcial(false);
  };

  // ===== Checklist de compra: marca un producto como en almacén o comprado =====
  const marcarItem = async (orden, item, cambios) => {
    setItemMarcando(item.id);
    try {
      const res = await marcarProductoCombo(orden.id, { item_id: item.id, ...cambios });
      // Refrescar la orden abierta (checklist + estado) con la respuesta
      if (comboEntrega?.id === orden.id) setComboEntrega(res.orden);
      if (comboCompra?.id === orden.id) setComboCompra(res.orden);
      cargarCombos();
      try { message.success(res?.message || 'Producto actualizado'); } catch (e) { /* noop */ }
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo actualizar el producto'); } catch (e) { /* noop */ }
    } finally {
      setItemMarcando(null);
    }
  };

  // «Pasar a Entrega»: mueve la tarjeta de «Combos por Comprar» a «Combos».
  // Con la casilla «Entrega parcial» y productos sin marcar, el backend
  // crea la orden heredada (COM-2026-0009-1) con esos faltantes.
  const pasarEntregaCombo = async () => {
    if (!comboCompra) return;
    setPasandoEntrega(true);
    const codigo = comboCompra.codigo;
    try {
      const res = await pasarAEntregaCombo(comboCompra.id, {
        entrega_parcial: entregaParcial,
      });
      // Cerrar primero: los avisos estáticos de antd v6 pueden fallar
      setComboCompra(null);
      setEntregaParcial(false);
      cargarCombos();
      try { message.success(res?.message || `${codigo} pasa a entrega`); } catch (e) { /* noop */ }
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo pasar a entrega'); } catch (e) { /* noop */ }
    } finally {
      setPasandoEntrega(false);
    }
  };

  // ===== COMPLETACIÓN de una entrega parcial (segunda foto estampada) =====
  const abrirModalCompletar = (orden) => {
    setModalCompletar(orden);
    setFileCompletar([]);
    setObservacionCompletar('');
  };

  const completarEntregaConFoto = async () => {
    if (!modalCompletar) return;
    if (!fileCompletar.length) {
      try { message.error('Adjunte la foto de constancia de la completación'); } catch (e) { /* noop */ }
      return;
    }
    setCompletando(true);
    const codigo = modalCompletar.codigo;
    try {
      const fd = new FormData();
      fd.append('foto', fileCompletar[0].originFileObj);
      if (observacionCompletar) fd.append('observacion', observacionCompletar);
      const res = await completarEntregaCombo(modalCompletar.id, fd);
      // Cerrar primero: los avisos estáticos de antd v6 pueden fallar
      setModalCompletar(null);
      setFileCompletar([]);
      setObservacionCompletar('');
      cargarCombos();
      try { message.success(res?.message || `Entrega de ${codigo} completada`); } catch (e) { /* noop */ }
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo completar la entrega'); } catch (e) { /* noop */ }
    } finally {
      setCompletando(false);
    }
  };

  const entregarComboConFoto = async () => {
    if (!comboEntrega) return;
    if (!fileCombo.length) {
      try { message.error('Adjunte la foto de constancia de entrega'); } catch (e) { /* noop */ }
      return;
    }
    setEntregandoCombo(true);
    const codigo = comboEntrega.codigo;
    try {
      const fd = new FormData();
      fd.append('foto', fileCombo[0].originFileObj);
      if (observacionCombo) fd.append('observacion', observacionCombo);
      const res = await entregarCombo(comboEntrega.id, fd);
      // Cerrar primero: los avisos estáticos de antd v6 pueden fallar
      setComboEntrega(null);
      setFileCombo([]);
      setObservacionCombo('');
      cargarCombos();
      // La entrega puede ser completa o PARCIAL (faltan productos)
      if (res?.orden?.estado === 'entregada_parcial') {
        try { message.warning(res.message || `Entrega PARCIAL de ${codigo} registrada`); } catch (e) { /* noop */ }
      } else {
        try { message.success(res?.message || `Combo ${codigo} entregado con constancia fotográfica`); } catch (e) { /* noop */ }
      }
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo registrar la entrega'); } catch (e) { /* noop */ }
    } finally {
      setEntregandoCombo(false);
    }
  };

  const entregarRemesaConFoto = async () => {
    if (!remesaEntrega) return;
    if (!fileRemesa.length) {
      try { message.error('Adjunte la foto de constancia de entrega'); } catch (e) { /* noop */ }
      return;
    }
    setEntregandoRemesa(true);
    const codigo = remesaEntrega.codigo;
    try {
      const fd = new FormData();
      fd.append('foto', fileRemesa[0].originFileObj);
      await entregarRemesa(remesaEntrega.id, fd);
      // Cerrar primero: los avisos estáticos de antd v6 pueden fallar
      setRemesaEntrega(null);
      setFileRemesa([]);
      cargarRemesas();
      try { message.success(`Remesa ${codigo} entregada con constancia fotográfica`); } catch (e) { /* noop */ }
    } catch (err) {
      try { message.error(err?.response?.data?.error || 'No se pudo registrar la entrega'); } catch (e) { /* noop */ }
    } finally {
      setEntregandoRemesa(false);
    }
  };

  const bultosConsolidados = bultosVuelo.filter(b => b.estado === 'consolidado');
  const bultosEnTransito = bultosVuelo.filter(b => b.estado === 'en_curso');
  // Bultos ya recibidos en la sede pero aún sin desembalar (tienen paquetes
  // en 'consolidado'/'en_transito' esperando "Desembalar y Clasificar")
  const bultosRecibidos = bultosVuelo.filter(b => b.estado === 'completado' && b.paquetes_sin_desembalar > 0);

  useEffect(() => {
    cargarPaquetesPorReparto();
    cargarRemesas();
    cargarCombos();
  }, []);

  // Contadores de pendientes siempre frescos: refresco automático cada
  // minuto en modo silencioso (sin spinner ni avisos de error) y en pausa
  // mientras haya un modal de operación abierto o una acción en curso;
  // al cerrarse, el próximo tick vuelve a sincronizar. Se usa un ref para
  // que el intervalo (montado una sola vez) lea SIEMPRE el estado actual.
  const operacionEnCursoRef = useRef(false);
  operacionEnCursoRef.current =
    !!comboEntrega || !!comboCompra || !!remesaEntrega || !!modalCompletar ||
    entregandoCombo || entregandoRemesa || itemMarcando !== null;

  useEffect(() => {
    const id = setInterval(() => {
      if (operacionEnCursoRef.current) return;
      cargarPaquetesPorReparto({ silencioso: true });
      cargarRemesas();
      cargarCombos();
    }, 60000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cargarPaquetesPorReparto = async (filtros = {}) => {
    // Modo silencioso (refresco automático): sin spinner ni aviso de error
    // para no molestar mientras el usuario trabaja; el resto de las
    // llamadas se comporta igual que siempre.
    const { silencioso, ...f } = filtros;
    if (!silencioso) setLoading(true);
    try {
      const res = await getEntregasPorReparto(f);
      setEntregasReparto(res || []);
      // Vista legacy (solo paquetes) por si otra sección la usa
      const soloP = await getPaquetesPorReparto(f);
      setRepartos(soloP || []);
    } catch (err) {
      console.error('Error al cargar repartos:', err);
      if (!silencioso) message.error('Error al cargar las entregas por reparto');
    } finally {
      if (!silencioso) setLoading(false);
    }
  };

  const cargarBultosVuelo = useCallback(async () => {
    try {
      const res = await getBultos({});
      // En vuelo, consolidados y recibidos-sin-desembalar (para Lectura y Escaneo)
      setBultosVuelo((res || []).filter(b =>
        b.estado === 'consolidado' || b.estado === 'en_curso' || b.estado === 'completado'
      ));
    } catch (err) {
      console.error('Error al cargar bultos en vuelo:', err);
    }
  }, []);

  useEffect(() => { cargarBultosVuelo(); }, [cargarBultosVuelo]);

  // Solo marca el id: DetalleBultoModal carga el detalle y gestiona las
  // acciones (salida del vuelo / llegada a la sede)
  const verBulto = (id) => setBultoIdDetalle(id);

  // Cambio rápido de estado desde las tablas de bultos (las mismas acciones
  // existen dentro de DetalleBultoModal)
  const cambiarEstado = async (bulto, estado) => {
    try {
      const res = await cambiarEstadoBulto(bulto.id, estado);
      message.success(res.message || 'Estado actualizado');
      cargarBultosVuelo();
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo cambiar el estado');
    }
  };

  const handleDesembalarBulto = async (codigoDirecto = null) => {
    const codigo = (typeof codigoDirecto === 'string' ? codigoDirecto : codigoBultoInput).trim();
    if (!codigo) {
      message.warning('Ingrese o escanee el código del bulto');
      return;
    }

    try {
      setLoading(true);
      const res = await recibirYDesembalarBulto(codigo);
      message.success(res.message || 'Bulto desembalado exitosamente');
      setCodigoBultoInput('');
      cargarPaquetesPorReparto();
      cargarBultosVuelo();
    } catch (err) {
      console.error(err);
      const detalle = err.response?.data?.error;
      message.error(detalle || 'Error al desembalar el bulto');
    } finally {
      setLoading(false);
    }
  };

  const handleFiltroFecha = (fecha) => {
    setFechaFiltro(fecha);
    cargarPaquetesPorReparto(fecha ? { fecha: fecha.format('YYYY-MM-DD') } : {});
  };

  // ===== Entrega con foto (dentro del modal de detalle del paquete) =====
  const abrirModalEntrega = (paquete) => {
    setPaqueteEntrega(paquete);
    setFileList([]);
    setObservacionEntrega('');
  };

  const handleConfirmarEntrega = async () => {
    if (fileList.length === 0) {
      message.warning('La foto de constancia de entrega es obligatoria');
      return;
    }

    try {
      setLoading(true);
      const formData = new FormData();
      formData.append('foto_entrega', fileList[0].originFileObj);
      formData.append('observacion', observacionEntrega);

      await registrarEntregaConFoto(paqueteEntrega.id, formData);
      message.success(`Paquete ${paqueteEntrega.codigo_seguimiento} entregado con constancia fotográfica estampada`);
      setPaqueteEntrega(null);
      setPaqueteDetalle(null);
      cargarPaquetesPorReparto(fechaFiltro ? { fecha: fechaFiltro.format('YYYY-MM-DD') } : {});
    } catch (err) {
      console.error(err);
      const detalle = err.response?.data?.error;
      message.error(detalle || 'Error al registrar entrega');
    } finally {
      setLoading(false);
    }
  };

  // ============================================================
  // TARJETAS DE ENTREGA — un MISMO diseño para los tres módulos
  // (igual que Entregas por Reparto): icono del módulo + marco de
  // color + etiqueta identificadora, destinatario arriba.
  // ============================================================
  const telefonosDe = (dest) => [dest?.telefono, dest?.telefono2].filter(Boolean);

  const TarjetaPaquete = ({ p }) => {
    const dest = p.destinatario || {};
    return (
      <List.Item>
        <Card
          hoverable size="small"
          onClick={() => setPaqueteDetalle(p)}
          style={{ borderRadius: 10, borderColor: MARCA.azulStereo, height: '100%' }}
          styles={{ body: { padding: '10px 14px' } }}
        >
          <Space align="start" style={{ width: '100%' }}>
            <InboxOutlined style={{ fontSize: 22, color: MARCA.azulStereo, marginTop: 2 }} />
            <div style={{ flex: 1 }}>
              <Text strong style={{ fontSize: 15 }}>{dest.nombre_completo || '—'}</Text>
              <div>
                <CodigoClicable codigo={p.codigo_seguimiento}
                  cliente={p.cliente?.nombre_completo}
                  destinatario={dest.nombre_completo}
                  estado={p.estado_display || p.estado}
                  onClick={(e) => { e?.stopPropagation?.(); setPaqueteDetalle(p); }} />
              </div>
              <div><Text type="secondary" style={{ fontSize: 12 }}>
                <HomeOutlined /> {dest.domicilio_exacto || '—'}
              </Text></div>
              <div style={{ marginTop: 4 }}>
                {telefonosDe(dest).map(t => (
                  <a key={t} href={`tel:${t.replace(/\s/g, '')}`} onClick={e => e.stopPropagation()}>
                    <Tag color="gold" style={{ fontSize: 11 }}><PhoneOutlined /> {t}</Tag>
                  </a>
                ))}
              </div>
            </div>
            <Tag color="blue" style={{ marginLeft: 'auto' }}>📦 Paquete</Tag>
          </Space>
        </Card>
      </List.Item>
    );
  };

  // Tarjeta de REMESA (mismo diseño que paquetes y combos)
  const TarjetaRemesa = ({ r }) => {
    const dest = r.destinatario || {};
    return (
      <List.Item>
        <Card
          hoverable size="small"
          onClick={() => { setRemesaEntrega(r); setFileRemesa([]); }}
          style={{ borderRadius: 10, borderColor: MARCA.coral, height: '100%' }}
          styles={{ body: { padding: '10px 14px' } }}
        >
          <Space align="start" style={{ width: '100%' }}>
            <DollarOutlined style={{ fontSize: 22, color: MARCA.coral, marginTop: 2 }} />
            <div style={{ flex: 1 }}>
              <Text strong style={{ fontSize: 15 }}>{dest.nombre_completo || '—'}</Text>
              <div>
                <CodigoClicable codigo={r.codigo}
                  cliente={r.cliente?.nombre_completo}
                  destinatario={dest.nombre_completo}
                  estado={r.estado_display || r.estado}
                  onClick={(e) => { e?.stopPropagation?.(); setRemesaEntrega(r); setFileRemesa([]); }} />
              </div>
              <div><Text type="secondary" style={{ fontSize: 12 }}>
                <HomeOutlined /> {dest.domicilio_exacto || '—'}
              </Text></div>
              <div style={{ marginTop: 4 }}>
                {telefonosDe(dest).map(t => (
                  <a key={t} href={`tel:${t.replace(/\s/g, '')}`} onClick={e => e.stopPropagation()}>
                    <Tag color="gold" style={{ fontSize: 11 }}><PhoneOutlined /> {t}</Tag>
                  </a>
                ))}
              </div>
              <div style={{ marginTop: 6 }}>
                <Text strong style={{ color: MARCA.coral }}>${Number(r.monto_usd || 0).toFixed(2)}</Text>
                <Text type="secondary" style={{ fontSize: 12 }}> · De: {r.cliente?.nombre_completo || '—'}</Text>
              </div>
            </div>
            <Tag color="orange" style={{ marginLeft: 'auto' }}>💵 Remesa</Tag>
          </Space>
        </Card>
      </List.Item>
    );
  };

  // Abre el modal de ENTREGA de combo. Si la entrega queda PARCIAL (quedan
  // productos sin marcar) muestra el listado de productos a entregar y
  // los productos pendientes como información de referencia; NO los incluye
  // en las observaciones de la entrega (el backend solo recibe el campo
  // observacion si el usuario escribe algo explícito).
  const abrirModalEntregaCombo = (o) => {
    setComboEntrega(o);
    setFileCombo([]);
    // Mostrar productos a entregar y pendientes como referencia, sin cargarlos
    // en el campo observacion del formulario.
    setObservacionCombo('');
  };

  // Fila de producto dentro del modal de ENTREGA de combo: la usan el
  // listado «a entregar» y el de «pendientes» (que quedan en una orden
  // heredada; NO se anotan en las observaciones de la entrega).
  const FilaProductoEntrega = (item) => (
    <List.Item>
      <Text style={{ fontSize: 13 }}>
        {item.listo
          ? <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 6 }} />
          : <CloseOutlined style={{ color: '#faad14', marginRight: 6 }} />}
        <strong>{item.cantidad} {item.unidad === 'u' ? 'x' : `${abrevUnidad(item)} de`}</strong> {item.nombre}
        {/* Precio UNITARIO × cantidad = total del producto */}
        {item.comprado && item.precio_compra_usd != null && (
          <Text type="secondary" style={{ fontSize: 12, marginLeft: 8 }}>
            (${Number(item.precio_compra_usd).toFixed(2)} × {item.cantidad} = <strong>${(Number(item.precio_compra_usd) * (item.cantidad || 1)).toFixed(2)}</strong>)
          </Text>
        )}
        {item.en_almacen && <Tag color="green" style={{ marginLeft: 8 }}>Almacén</Tag>}
      </Text>
    </List.Item>
  );


  // Cuerpo de la tarjeta de COMBO (compartido por Reparto, la pestaña Combos
  // y «Combos por Comprar»). `alAbrir` (opcional):
  //   undefined → abre el modal de ENTREGA (comportamiento por defecto)
  //   función   → abre lo que decida la pestaña (p. ej. la compra)
  //   null      → tarjeta de SOLO LECTURA, sin modal (mensajeros en
  //               «Combos por Comprar»: solo ven las tarjetas)
  const TarjetaComboBody = ({ o, alAbrir }) => {
    const dest = o.destinatario || {};
    const abrir = alAbrir === undefined
      ? () => abrirModalEntregaCombo(o)
      : alAbrir;
    return (
      <Card
        hoverable={!!abrir} size="small"
        onClick={abrir || undefined}
        style={{ borderRadius: 10, borderColor: '#722ed1', height: '100%' }}
        styles={{ body: { padding: '10px 14px' } }}
      >
        <Space align="start" style={{ width: '100%' }}>
          <ShoppingOutlined style={{ fontSize: 22, color: '#722ed1', marginTop: 2 }} />
          <div style={{ flex: 1 }}>
            <Text strong style={{ fontSize: 15 }}>{dest.nombre_completo || '—'}</Text>
            <div>
              <CodigoClicable codigo={o.codigo}
                cliente={o.cliente?.nombre_completo}
                destinatario={dest.nombre_completo}
                estado={o.estado_display || o.estado}
                onClick={abrir ? (e) => { e?.stopPropagation?.(); abrir(); } : undefined} />
              {' '}
              <Text type="secondary" style={{ fontSize: 11 }}>
                {o.combo?.nombre_display || o.combo?.nombre || ''}
              </Text>
            </div>
            <div><Text type="secondary" style={{ fontSize: 12 }}>
              <HomeOutlined /> {dest.domicilio_exacto || '—'}
            </Text></div>
            <div style={{ marginTop: 4 }}>
              {telefonosDe(dest).map(t => (
                <a key={t} href={`tel:${t.replace(/\s/g, '')}`} onClick={e => e.stopPropagation()}>
                  <Tag color="gold" style={{ fontSize: 11 }}><PhoneOutlined /> {t}</Tag>
                </a>
              ))}
            </div>
            {/* Lista de productos a entregar y productos pendientes mostrada en la tarjeta; NO se incluye en observaciones. */}
            {o.estado === 'entregada_parcial' && (
              <div style={{
                marginTop: 6, display: 'flex', flexDirection: 'column', gap: 4,
              }}>
                <div style={{
                  marginBottom: 2, fontWeight: 500, fontSize: 11,
                  color: '#ad6800',
                }}>Productos a entregar</div>
                <div style={{ fontSize: 10, color: '#666' }}>
                  {(o.productos_faltantes || []).length > 0
                    ? o.productos_faltantes
                        .map((f) => f.replace('Falta por entregar el producto ', ''))
                        .join(', ')
                    : 'ninguno'}
                </div>
                <div style={{
                  marginBottom: 2, fontWeight: 500, fontSize: 11,
                  color: '#ad6800',
                }}>Productos pendientes</div>
                <div style={{ fontSize: 10, color: '#666' }}>
                  {(o.productos_faltantes || []).length > 0
                    ? o.productos_faltantes
                        .map((f) => f.replace('Falta por entregar el producto ', ''))
                        .join(', ')
                    : 'ninguno'}
                </div>
              </div>
            )}
          </div>
          <Tag color="purple" style={{ marginLeft: 'auto' }}>🎁 Combo</Tag>
        </Space>
      </Card>
    );
  };

  // Tarjeta de COMBO (mismo diseño que paquetes y remesas)
  const TarjetaCombo = ({ o }) => (
    <List.Item>
      <TarjetaComboBody o={o} />
    </List.Item>
  );

  // Chips de filtro por módulo en «Entregas por Reparto»:
  // todos | paquetes | remesas | combos. Con 'todos' se pasan tal cual;
  // con un módulo elegido solo cambia el contador del badge del reparto
  // (las listas se filtran en el render) y los reps sin items de ese
  // módulo se ocultan para no dejar pestañas vacías.
  const [moduloFiltroReparto, setModuloFiltroReparto] = useState('todos');

  // Buscador EN VIVO de entregas por reparto: filtra por código, cliente o
  // destinatario mientras se escribe. Oculta los repartos sin coincidencias.
  const [busquedaReparto, setBusquedaReparto] = useState('');
  const _coincideEntrega = (item) => {
    if (!busquedaReparto) return true;
    const q = busquedaReparto.toLowerCase();
    return [item?.codigo, item?.cliente?.nombre_completo,
      item?.destinatario?.nombre_completo]
      .some((t) => (t || '').toString().toLowerCase().includes(q));
  };

  const repartosFiltrados = useMemo(() => {
    let lista = entregasReparto;
    if (busquedaReparto) {
      lista = lista
        .map((rep) => ({
          ...rep,
          paquetes: (rep.paquetes || []).filter(_coincideEntrega),
          remesas: (rep.remesas || []).filter(_coincideEntrega),
          combos: (rep.combos || []).filter(_coincideEntrega),
        }))
        .filter((rep) => rep.paquetes.length + rep.remesas.length + rep.combos.length > 0);
    }
    if (moduloFiltroReparto === 'todos') return lista;
    return lista
      .filter((rep) => (rep[moduloFiltroReparto] || []).length > 0)
      .map((rep) => ({
        ...rep,
        total_paquetes: (rep[moduloFiltroReparto] || []).length,
      }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entregasReparto, moduloFiltroReparto, busquedaReparto]);

  // 🛰️ GPX para el GPS del mensajero: mismas pendientes que esta pantalla
  // (paquetes 'En Cuba', remesas 'Pagada', combos pagados/parciales).
  // Respeta el filtro de módulo activo (chips Todos/Paquetes/Remesas/Combos)
  // y, si se indica `reparto`, baja SOLO la ruta de ese reparto (botón
  // dentro de cada pestaña de reparto).
  const [exportandoGpx, setExportandoGpx] = useState(false);
  const descargarGpxEntregas = async ({ reparto } = {}) => {
    try {
      setExportandoGpx(true);
      const opciones = {};
      if (reparto) opciones.reparto = reparto;
      if (moduloFiltroReparto !== 'todos') opciones.modulo = moduloFiltroReparto;
      const nombre = await exportarEntregasGpx('total', opciones);
      message.success(`GPX descargado: ${nombre}`);
    } catch (e) {
      message.error(e?.message || 'No se pudo exportar el GPX');
    } finally {
      setExportandoGpx(false);
    }
  };

  // Modal de compra del combo: total acumulado en CUP = Σ (precio ×
  // cantidad) de los productos marcados «Compra». Usa el precio tecleado
  // en CUP o el guardado. Sin conversión USD↔CUP: esa conversión es
  // exclusiva de las remesas entregadas en moneda nacional.
  const totalCompraCup = useMemo(() => {
    if (!comboCompra) return 0;
    return (comboCompra.combo?.items || [])
      .filter((i) => i.comprado)
      .reduce((acc, i) => {
        const precio = precioItem[i.id]
          ?? (i.precio_compra_cup != null ? Number(i.precio_compra_cup) : 0);
        return acc + precio * (Number(i.cantidad) || 1);
      }, 0);
  }, [comboCompra, precioItem]);

  // Productos del combo SIN marcar (ni en almacén ni comprados): lo que
  // quedará pendiente si se entrega ya con «Entrega parcial».
  const pendientesCompra = useMemo(() => {
    if (!comboCompra) return [];
    return (comboCompra.combo?.items || []).filter((i) => !i.listo);
  }, [comboCompra]);

  // «Pasar a Entrega» se activa con TODO comprado/en almacén, o con la
  // casilla «Entrega parcial» activada.
  const puedePasarEntrega = pendientesCompra.length === 0 || entregaParcial;

  return (
    <div style={{ padding: 24, minHeight: '100vh' }}>
      <EncabezadoPagina
        icono="🌴"
        titulo="Operaciones Destino · Holguín"
        subtitulo="Recepción de Bultos, Remesas y Combos. Entregas por Reparto."
      />

      <Tabs defaultActiveKey="reparto" type="line" style={{ marginBottom: 16 }}>
      {/* ============== PESTAÑA ENTREGAS POR REPARTO ============== */}
      <TabPane tab={(
        <Space size={6}>
          📍 Entregas por Reparto
          <Badge count={entregasReparto.reduce((n, rep) => n + (rep.total_paquetes || 0), 0)} style={{ backgroundColor: '#52c41a' }} />
        </Space>
      )} key="reparto">
      {/* CLASIFICACIÓN ORDENADA POR REPARTO: paquetes + remesas + combos */}
      <Card
        title="📍 Clasificación Ordenada de Entregas por Reparto"
        style={{ borderRadius: 8 }}
        extra={
          <Space wrap>
            <Space size={4} wrap>
              {[
                ['todos', 'Todos', null],
                ['paquetes', 'Paquetes', <InboxOutlined key="i" />],
                ['remesas', 'Remesas', <DollarOutlined key="d" />],
                ['combos', 'Combos', <ShoppingOutlined key="s" />],
              ].map(([valor, etiqueta, icono]) => (
                <Tag.CheckableTag
                  key={valor}
                  checked={moduloFiltroReparto === valor}
                  onChange={() => setModuloFiltroReparto(valor)}
                  style={moduloFiltroReparto === valor ? { background: MARCA.azulStereo, color: '#fff' } : undefined}
                >
                  {icono} {etiqueta}
                </Tag.CheckableTag>
              ))}
            </Space>
            <Input
              placeholder="Buscar código, cliente o destinatario…"
              prefix={<SearchOutlined />}
              allowClear
              style={{ width: 250 }}
              value={busquedaReparto}
              onChange={(e) => setBusquedaReparto(e.target.value)}
            />
            <DatePicker
              placeholder="Filtrar por fecha"
              value={fechaFiltro}
              onChange={handleFiltroFecha}
              allowClear
            />
            <Button
              icon={<ReloadOutlined />} onClick={() => cargarPaquetesPorReparto(fechaFiltro ? { fecha: fechaFiltro.format('YYYY-MM-DD') } : {})}>
              Actualizar
            </Button>
            <Button
              loading={exportandoGpx}
              onClick={() => descargarGpxEntregas()}
              title="Descargar las entregas pendientes (según el filtro de módulo activo) como GPX para el GPS del mensajero (Locus Map / OsmAnd)"
              style={{ background: '#722ed1', color: '#fff', borderColor: '#722ed1' }}
            >
              🛰️ GPX
            </Button>
          </Space>
        }
      >
        {entregasReparto.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 40, color: '#888' }}>
            No hay entregas pendientes de distribución en Holguín.
          </div>
        ) : (
          <Tabs
            type="card"
            size="large"
            items={repartosFiltrados.map(rep => ({
              key: rep.codigo_reparto,
              label: (
                <Space>
                  <strong>{rep.nombre_reparto}</strong>
                  <Badge count={rep.total_paquetes} style={{ backgroundColor: '#52c41a' }} />
                </Space>
              ),
              children: (
                <div>
                  <div style={{ marginBottom: 8, textAlign: 'right' }}>
                    <Button
                      size="small"
                      loading={exportandoGpx}
                      onClick={() => descargarGpxEntregas({ reparto: rep.nombre_reparto })}
                      title="Descargar SOLO la ruta de este reparto como GPX para el GPS del mensajero (Locus Map / OsmAnd)"
                    >
                      🛰️ GPX de este reparto
                    </Button>
                  </div>
                  {[
                    ['paquetes', (p) => <TarjetaPaquete key={p.id} p={p} />],
                    ['remesas', (r) => <TarjetaRemesa key={r.id} r={r} />],
                    ['combos', (o) => <TarjetaCombo key={o.id} o={o} />],
                  ].map(([lista, render]) => (
                    (moduloFiltroReparto === 'todos' || lista === moduloFiltroReparto) && (rep[lista] || []).length > 0 && (
                      <List
                        key={lista}
                        grid={{ gutter: 12, column: 3, xs: 1, sm: 1, md: 2, lg: 3 }}
                        dataSource={rep[lista]}
                        renderItem={render}
                        style={{ marginBottom: 8 }}
                      />
                    )
                  ))}
                </div>
              ),
            }))}
          />
        )}
      </Card>
    </TabPane>

    {/* ============== PESTAÑA PAQUETES (por entregar) ============== */}
    <TabPane tab={(
      <Space size={6}>
        📦 Paquetes
        <Badge count={entregasReparto.reduce((n, rep) => n + (rep.paquetes?.length || 0), 0)} style={{ backgroundColor: '#1890ff' }} />
      </Space>
    )} key="paquetes">
      {/* PAQUETES SIN ENTREGAR (En Cuba): misma presentación que Remesas y Combos */}
      <Card
        title={(
          <Space>
            📦 Paquetes por entregar (En Cuba)
            <Badge count={entregasReparto.reduce((n, rep) => n + (rep.paquetes?.length || 0), 0)} style={{ backgroundColor: '#1890ff' }} />
          </Space>
        )}
        style={{ borderRadius: 8, marginBottom: 16 }}
        extra={(
          <Button size="small" icon={<ReloadOutlined />} onClick={() => cargarPaquetesPorReparto()}>
            Actualizar
          </Button>
        )}
      >
        {entregasReparto.every(rep => !(rep.paquetes || []).length) ? (
          <Empty description="No hay paquetes por entregar" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <List
            grid={{ gutter: 12, column: 3, xs: 1, sm: 1, md: 2, lg: 3 }}
            dataSource={entregasReparto.flatMap(rep => rep.paquetes || [])}
            renderItem={(p) => <TarjetaPaquete p={p} />}
          />
        )}
      </Card>
    </TabPane>

    {/* ================= PESTAÑA REMESAS ================= */}
    <TabPane tab={(
      <Space size={6}>
        💵 Remesas
        <Badge count={remesasPend.length} style={{ backgroundColor: MARCA.coral }} />
      </Space>
    )} key="remesas">
      {/* REMESAS POR ENTREGAR (Módulo Remesas): pagos ya confirmados en Miami */}
      <Card
        title={(
          <Space>
            💵 Remesas por entregar
            <Badge count={remesasPend.length} style={{ backgroundColor: MARCA.coral }} />
          </Space>
        )}
        style={{ borderRadius: 8, marginBottom: 16 }}
        extra={(
          <Button size="small" icon={<ReloadOutlined />} onClick={cargarRemesas}>Actualizar</Button>
        )}
      >
        {remesasPend.length === 0 ? (
          <Empty description="No hay remesas pendientes de entrega" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <List
            grid={{ gutter: 12, column: 3, xs: 1, sm: 1, md: 2, lg: 3 }}
            dataSource={remesasPend}
            renderItem={(r) => <TarjetaRemesa r={r} />}
          />
        )}
      </Card>
    </TabPane>

    {/* ================= PESTAÑA COMBOS (Pendiente de Entrega) ================= */}
    <TabPane tab={(
      <Space size={6}>
        🎁 Combos
        <Badge count={combosPend.length} style={{ backgroundColor: '#722ed1' }} />
      </Space>
    )} key="combos">
      {/* COMBOS CON LA COMPRA COMPLETA («Pendiente de Entrega»): checklist
          hecho en la pestaña «Combos por Comprar»; aquí se entregan con foto
          (completa o parcial). Visibles para TODO el personal de destino. */}
      <Card
        title={(
          <Space>
            🎁 Combos por entregar (Pendiente de Entrega)
            <Badge count={combosPend.length} style={{ backgroundColor: '#722ed1' }} />
          </Space>
        )}
        style={{ borderRadius: 8, marginBottom: 16 }}
        extra={(
          <Button size="small" icon={<ReloadOutlined />} onClick={cargarCombos}>Actualizar</Button>
        )}
      >
        {combosPend.length === 0 ? (
          <Empty description="No hay combos pendientes de entrega" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <List
            grid={{ gutter: 12, column: 3, xs: 1, sm: 1, md: 2, lg: 3 }}
            dataSource={combosPend}
            renderItem={(o) => (
              <List.Item>
                <div style={{ width: '100%' }}>
                  <TarjetaComboBody o={o} />
                  {/* Acciones del módulo Combos (bajo la tarjeta, mismo diseño) */}
                  <Space style={{ marginTop: 6 }}>
                    <Button size="small" type="primary" ghost
                      icon={<CameraOutlined />}
                      onClick={() => abrirModalEntregaCombo(o)}>
                      Entrega
                    </Button>
                    {/* Entrega PARCIAL: botón de COMPLETACIÓN (segunda foto) */}
                    {o.estado === 'entregada_parcial' && (
                      <Button size="small" ghost
                        icon={<CheckCircleOutlined />}
                        style={{ color: '#52c41a', borderColor: '#52c41a' }}
                        onClick={() => abrirModalCompletar(o)}>
                        Completar
                      </Button>
                    )}
                  </Space>
                </div>
              </List.Item>
            )}
          />
        )}
      </Card>
    </TabPane>

    {/* ============ PESTAÑA COMBOS POR COMPRAR (a la derecha de Combos) ============ */}
    <TabPane tab={(
      <Space size={6}>
        🛒 Combos por Comprar
        <Badge count={combosPorComprar.length} style={{ backgroundColor: '#fa8c16' }} />
      </Space>
    )} key="combos_comprar">
      {/* ÓRDENES PAGADAS EN MIAMI QUE FALTAN POR COMPRAR AQUÍ (estado
          «Pendiente de Compra»). SIN botón «Compra»: la tarjeta misma abre
          el modal de checklist (el combo debe quedar marcado como comprado).
          Solo el personal de Holguín puede abrirlo; los mensajeros ven
          únicamente las tarjetas de solo lectura. */}
      <Card
        title={(
          <Space>
            🛒 Combos por comprar (Pendiente de Compra)
            <Badge count={combosPorComprar.length} style={{ backgroundColor: '#fa8c16' }} />
          </Space>
        )}
        style={{ borderRadius: 8, marginBottom: 16 }}
        extra={(
          <Button size="small" icon={<ReloadOutlined />} onClick={cargarCombos}>Actualizar</Button>
        )}
      >
        <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 10 }}>
          Órdenes pagadas en Miami que aún no se han comprado en Holguín. Haga clic en la tarjeta
          para marcar cada producto. Solo al pulsar «Pasar a Entrega» pasa a la pestaña «Combos»
          (Pendiente de Entrega); el botón se activa al marcar todos los productos o al activar
          «Entrega parcial».
          {!puedeComprar && ' Solo el personal de Holguín puede registrar la compra.'}
        </Text>
        {combosPorComprar.length === 0 ? (
          <Empty description="No hay combos pendientes de compra" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <List
            grid={{ gutter: 12, column: 3, xs: 1, sm: 1, md: 2, lg: 3 }}
            dataSource={combosPorComprar}
            renderItem={(o) => (
              <List.Item>
                <div style={{ width: '100%' }}>
                  {/* Mensajeros: tarjetas de SOLO LECTURA (sin modal de compra) */}
                  <TarjetaComboBody
                    o={o}
                    alAbrir={puedeComprar ? () => abrirCompraCombo(o) : null} />
                </div>
              </List.Item>
            )}
          />
        )}
      </Card>
    </TabPane>
    {/* ============== PESTAÑA BULTOS (el resto) ============== */}
    <TabPane tab={(
      <Space size={6}>
        🧳 Bultos
        <Badge count={bultosEnTransito.length + bultosRecibidos.length} style={{ backgroundColor: '#fa8c16' }} />
      </Space>
    )} key="bultos">
      {/* SECCION 1: BULTOS CONSOLIDADOS (aún en Miami, esperando vuelo) */}
      <Card
        size={bultosConsolidados.length === 0 ? 'small' : 'default'}
        title="📦 1. Bultos Consolidados en Miami (esperando vuelo)"
        style={{
          marginBottom: 24,
          borderRadius: 8,
          borderColor: bultosConsolidados.length === 0 ? '#e8e8e8' : '#b37feb',
        }}
        extra={<Button size="small" icon={<ReloadOutlined />} onClick={cargarBultosVuelo}>Actualizar</Button>}
      >
        {bultosConsolidados.length === 0 ? (
          <Text type="secondary" style={{ fontSize: 12 }}>
            <InboxOutlined /> No hay bultos consolidados pendientes de vuelo.
          </Text>
        ) : (
          <Table
            rowKey="id"
            size="small"
            pagination={false}
            dataSource={bultosConsolidados}
            columns={[
              {
                title: 'Código', dataIndex: 'codigo_bulto', key: 'codigo',
                render: (t, b) => <CodigoClicable codigo={t} titulo={`${b.aerolinea || 'Bulto'} · ${b.cantidad_paquetes} paquetes`} estado={b.estado_display || b.estado} onClick={() => verBulto(b.id)} />,
              },
              {
                title: 'Estado', dataIndex: 'estado_display', key: 'estado', width: 130,
                render: (t, b) => (
                  <Tag color={b.estado === 'en_curso' ? 'orange' : 'purple'}>
                    {b.estado === 'en_curso' ? '✈️' : '📦'} {t}
                  </Tag>
                ),
              },
              {
                title: 'Vuelo', key: 'vuelo', render: (_, b) => `${b.aerolinea || '—'} ${b.numero_vuelo || ''}`,
              },
              {
                title: 'Salida programada', key: 'salida', width: 170,
                render: (_, b) => (b.fecha_hora_salida
                  ? fmtFechaHora(b.fecha_hora_salida)
                  : (b.fecha_salida || '—')),
              },
              { title: 'Paquetes', dataIndex: 'cantidad_paquetes', key: 'paq', width: 90, align: 'center' },
              {
                // Paquetes del bulto aún sin desembalar (consolidado/en tránsito).
                // Cada paquete se marca al desembalar y clasificar el bulto.
                title: 'Sin desembalar', key: 'sin_desembalar', width: 115, align: 'center',
                render: (_, b) => (b.paquetes_sin_desembalar > 0
                  ? <Tooltip title={b.sin_desembalar_24h
                    ? `Recibido hace más de 24 h y aún con ${b.paquetes_sin_desembalar} paquete(s) sin desembalar`
                    : undefined}>
                      <Tag color={b.sin_desembalar_24h ? 'red' : 'gold'} style={{ fontSize: 11 }}>
                        {b.sin_desembalar_24h ? '⏰' : '📦'} {b.paquetes_sin_desembalar}
                      </Tag>
                    </Tooltip>
                  : <Text type="secondary" style={{ fontSize: 12 }}>0</Text>),
              },
              { title: 'Peso', key: 'peso', width: 110, render: (_, b) => formatearLb(b.peso_total) },
              {
                title: 'Acciones', key: 'acciones', width: 210,
                render: (_, b) => (
                  <Space size={4}>
                    <Tooltip title="Ver detalle del bulto">
                      <Button size="small" icon={<EyeOutlined />} onClick={() => verBulto(b.id)} />
                    </Tooltip>
                    <Tooltip title="Confirmar salida del vuelo (pasa a En tránsito)">
                      <Button size="small" icon={<SendOutlined />} style={{ color: '#fa8c16', borderColor: '#fa8c16' }}
                        onClick={() => cambiarEstado(b, 'en_curso')} />
                    </Tooltip>
                  </Space>
                ),
              },
            ]}
          />
        )}
      </Card>

      {/* SECCION 2: BULTOS EN TRÁNSITO AÉREO (en vuelo hacia Holguín) */}
      <Card
        size={bultosEnTransito.length === 0 ? 'small' : 'default'}
        title="✈️ 2. Bultos en Tránsito Aéreo (Miami → Holguín)"
        style={{
          marginBottom: 24,
          borderRadius: 8,
          borderColor: bultosEnTransito.length === 0 ? '#e8e8e8' : '#ffd591',
        }}
      >
        {bultosEnTransito.length === 0 ? (
          <Text type="secondary" style={{ fontSize: 12 }}>
            <InboxOutlined /> No hay bultos en vuelo ahora mismo.
          </Text>
        ) : (
          <Table
            rowKey="id"
            size="small"
            pagination={false}
            dataSource={bultosEnTransito}
            columns={[
              {
                title: 'Código', dataIndex: 'codigo_bulto', key: 'codigo',
                render: (t, b) => <CodigoClicable codigo={t} titulo={`${b.aerolinea || 'Bulto'} · ${b.cantidad_paquetes} paquetes`} estado={b.estado_display || b.estado} onClick={() => verBulto(b.id)} />,
              },
              {
                title: 'Estado', dataIndex: 'estado_display', key: 'estado', width: 130,
                render: t => <Tag color="orange">✈️ {t}</Tag>,
              },
              { title: 'Vuelo', key: 'vuelo', render: (_, b) => `${b.aerolinea || '—'} ${b.numero_vuelo || ''}` },
              {
                title: 'Salida del vuelo', key: 'salida', width: 170,
                render: (_, b) => (b.fecha_hora_salida
                  ? fmtFechaHora(b.fecha_hora_salida)
                  : (b.fecha_salida || '—')),
              },
              { title: 'Paquetes', dataIndex: 'cantidad_paquetes', key: 'paq', width: 90, align: 'center' },
              {
                // Paquetes del bulto aún sin desembalar (consolidado/en tránsito).
                // Cada paquete se marca al desembalar y clasificar el bulto.
                title: 'Sin desembalar', key: 'sin_desembalar', width: 115, align: 'center',
                render: (_, b) => (b.paquetes_sin_desembalar > 0
                  ? <Tooltip title={b.sin_desembalar_24h
                    ? `Recibido hace más de 24 h y aún con ${b.paquetes_sin_desembalar} paquete(s) sin desembalar`
                    : undefined}>
                      <Tag color={b.sin_desembalar_24h ? 'red' : 'gold'} style={{ fontSize: 11 }}>
                        {b.sin_desembalar_24h ? '⏰' : '📦'} {b.paquetes_sin_desembalar}
                      </Tag>
                    </Tooltip>
                  : <Text type="secondary" style={{ fontSize: 12 }}>0</Text>),
              },
              { title: 'Peso', key: 'peso', width: 110, render: (_, b) => formatearLb(b.peso_total) },
              {
                title: 'Acciones', key: 'acciones', width: 210,
                render: (_, b) => (
                  <Space size={4}>
                    <Tooltip title="Ver detalle del bulto">
                      <Button size="small" icon={<EyeOutlined />} onClick={() => verBulto(b.id)} />
                    </Tooltip>
                    <Tooltip title="Ya llegó a la sede (equivale a escanear el bulto)">
                      <Button size="small" icon={<DownloadOutlined />} style={{ color: '#52c41a', borderColor: '#52c41a' }}
                        onClick={() => cambiarEstado(b, 'completado')} />
                    </Tooltip>
                  </Space>
                ),
              },
            ]}
          />
        )}
      </Card>

      {/* SECCION 3: LECTURA / ESCANEO DEL BULTO + LISTA CLICABLE */}
      <Card
        title="🛬 3. Lectura / Escaneo del Bulto al Llegar de Aeropuerto"
        style={{ marginBottom: 24, borderRadius: 8, borderColor: '#91d5ff' }}
      >
        <Row gutter={16} align="middle">
          <Col span={16}>
            <Input
              size="large"
              placeholder="Escanee o escriba el código del bulto (ej: BUL-2026-001)"
              prefix={<ScanOutlined style={{ color: '#1890ff' }} />}
              value={codigoBultoInput}
              onChange={e => setCodigoBultoInput(e.target.value)}
              onPressEnter={handleDesembalarBulto}
              autoComplete="off"
            />
          </Col>
          <Col span={8}>
            <Button type="primary" size="large" icon={<CheckCircleOutlined />} onClick={handleDesembalarBulto} loading={loading} block style={{ borderRadius: 6 }}>
              Desembalar & Clasificar
            </Button>
          </Col>
        </Row>

        {/* Lista de bultos en lectura y escaneo: en vuelo y los ya recibidos
            pero aún SIN desembalar (seleccionar + Desembalar y Clasificar) */}
        {(bultosEnTransito.length > 0 || bultosRecibidos.length > 0) && (
          <div style={{ marginTop: 14 }}>
            <Text type="secondary" style={{ fontSize: 12 }}>
              👆 Seleccione el bulto que acaba de llegar y oprima «Desembalar y Clasificar» para poner sus paquetes en la Clasificación Ordenada:
            </Text>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
              {bultosEnTransito.map(b => (
                <Button
                  key={b.id}
                  size="large"
                  type={bultoEscaneo === b.codigo_bulto ? 'primary' : 'dashed'}
                  icon={<ScanOutlined />}
                  onClick={() => setBultoEscaneo(bultoEscaneo === b.codigo_bulto ? null : b.codigo_bulto)}
                >
                  {b.codigo_bulto} (en vuelo)
                </Button>
              ))}
              {bultosRecibidos.map(b => (
                <Tooltip key={b.id} title={b.sin_desembalar_24h
                  ? `Recibido hace más de 24 h con ${b.paquetes_sin_desembalar} paquete(s) sin desembalar`
                  : undefined}>
                  <Button
                    size="large"
                    danger={!!b.sin_desembalar_24h}
                    type={bultoEscaneo === b.codigo_bulto ? 'primary' : 'dashed'}
                    icon={<ScanOutlined />}
                    onClick={() => setBultoEscaneo(bultoEscaneo === b.codigo_bulto ? null : b.codigo_bulto)}
                  >
                    {b.codigo_bulto} (recibido · {b.paquetes_sin_desembalar} sin desembalar{b.sin_desembalar_24h ? ' · ⏰ +24h' : ''})
                  </Button>
                </Tooltip>
              ))}
            </div>
            <Button
              type="primary"
              size="large"
              icon={<CheckCircleOutlined />}
              disabled={!bultoEscaneo}
              loading={loading}
              onClick={() => handleDesembalarBulto(bultoEscaneo)}
              style={{ marginTop: 12, borderRadius: 6 }}
            >
              Desembalar y Clasificar {bultoEscaneo || ''}
            </Button>
          </div>
        )}
      </Card>

    </TabPane>

      </Tabs>

      {/* MODAL REGISTRO DE COMPRA DEL COMBO: checklist en CUP + pasar a
          entrega (con entrega parcial y faltantes crea la heredada) */}
      <Modal
        title={`🛒 Compra del combo — ${comboCompra?.codigo || ''}`}
        open={!!comboCompra}
        onCancel={() => { setComboCompra(null); setEntregaParcial(false); }}
        width={720}
        footer={[
          <Checkbox key="parcial" checked={entregaParcial}
            disabled={pasandoEntrega || comboCompra?.estado !== 'pagada'}
            style={{ marginRight: 12 }}
            onChange={(e) => setEntregaParcial(e.target.checked)}>
            Entrega parcial
          </Checkbox>,
          <Button key="ok" type="primary" loading={pasandoEntrega}
            disabled={!puedePasarEntrega || comboCompra?.estado !== 'pagada'}
            onClick={pasarEntregaCombo}>
            Pasar a Entrega
          </Button>,
          // «Cerrar» SIEMPRE a la derecha (al final del pie)
          <Button key="cerrar"
            onClick={() => { setComboCompra(null); setEntregaParcial(false); }}>
            Cerrar
          </Button>,
        ]}
      >
        {comboCompra && (
          <>
            <Descriptions size="small" column={1} bordered style={{ marginBottom: 12 }}>
              <Descriptions.Item label="Combo">
                {comboCompra.combo?.nombre}
                {comboCompra.es_heredada && (
                  <Tag color="orange" style={{ marginLeft: 8 }}>
                    Hereda de {comboCompra.heredada_de?.codigo}
                  </Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="Destinatario">{comboCompra.destinatario?.nombre_completo}</Descriptions.Item>
              <Descriptions.Item label="Estado">
                <Tag color={comboCompra.estado === 'consolidada' ? 'purple' : 'blue'}>
                  {comboCompra.estado_display || comboCompra.estado}
                </Tag>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {comboCompra.items_listos ?? 0} de {comboCompra.items_totales ?? 0} productos listos
                </Text>
              </Descriptions.Item>
            </Descriptions>

            {/* TABLA DE COMPRA: casillas excluyentes (almacén / compra) y
                precio por unidad de medida en la misma fila */}
            <Table
              size="small"
              rowKey="id"
              pagination={false}
              dataSource={comboCompra.combo?.items || []}
              columns={[
                {
                  title: 'Productos',
                  render: (_, item) => (
                    <Text style={{ fontSize: 13 }}>
                      {item.listo
                        ? <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 6 }} />
                        : <CloseOutlined style={{ color: '#faad14', marginRight: 6 }} />}
                      <strong>{item.cantidad} {item.unidad === 'u' ? 'x' : `${abrevUnidad(item)} de`}</strong> {item.nombre}
                    </Text>
                  ),
                },
                {
                  title: 'Almacén', width: 78, align: 'center',
                  render: (_, item) => (
                    <Checkbox
                      checked={!!item.en_almacen}
                      disabled={itemMarcando === item.id}
                      onChange={(e) => marcarItem(comboCompra, item, { en_almacen: e.target.checked })}
                    />
                  ),
                },
                {
                  title: 'Compra', width: 78, align: 'center',
                  render: (_, item) => (
                    <Checkbox
                      checked={!!item.comprado}
                      disabled={itemMarcando === item.id}
                      onChange={(e) => {
                        const precio = precioItem[item.id]
                          ?? (item.precio_compra_cup != null ? Number(item.precio_compra_cup) : null);
                        marcarItem(comboCompra, item, {
                          comprado: e.target.checked,
                          ...(e.target.checked && precio != null
                            ? { precio_compra_cup: precio } : {}),
                        });
                      }}
                    />
                  ),
                },
                {
                  title: 'Precio (CUP)', width: 180, align: 'right',
                  render: (_, item) => (item.comprado ? (
                    <Space size={4}>
                      <Tooltip title="Precio real pagado por unidad de medida (CUP)">
                        <InputNumber
                          size="small" min={0} max={10000000} step={50}
                          addonBefore="CUP"
                          placeholder={abrevUnidad(item)}
                          value={precioItem[item.id] ?? (item.precio_compra_cup != null ? Number(item.precio_compra_cup) : undefined)}
                          onChange={(v) => setPrecioItem(prev => ({ ...prev, [item.id]: v }))}
                          onBlur={() => {
                            const v = precioItem[item.id];
                            if (v != null && item.comprado) {
                              marcarItem(comboCompra, item, { comprado: true, precio_compra_cup: v });
                            }
                          }}
                          style={{ width: 130 }}
                          disabled={itemMarcando === item.id}
                        />
                      </Tooltip>
                      <Text type="secondary" style={{ fontSize: 12 }}>/ {abrevUnidad(item)}</Text>
                    </Space>
                  ) : <Text type="secondary" style={{ fontSize: 12 }}>—</Text>),
                },
              ]}
            />

            {/* Total acumulado de la compra en CUP (Σ precio × cantidad) */}
            <div
              style={{
                marginTop: 10, padding: '8px 12px', borderRadius: 8,
                background: '#f6ffed', border: '1px solid #b7eb8f',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
              }}
            >
              <Text strong style={{ fontSize: 13 }}>💰 Total de la compra</Text>
              <Text strong style={{ fontSize: 16, color: '#389e0d' }}>
                {Math.round(totalCompraCup).toLocaleString('es-ES')} CUP
              </Text>
            </div>

            {/* PRODUCTOS PENDIENTES: lo que NO está marcado en Almacén ni
                Compra (antes iban «Notas»). Con «Entrega parcial» estos
                faltantes pasan a la orden heredada (código con sufijo). */}
            <div style={{ marginTop: 12 }}>
              <Text strong style={{ fontSize: 13 }}>
                📦 Productos Pendientes
                {pendientesCompra.length > 0 && (
                  <Badge count={pendientesCompra.length}
                    style={{ backgroundColor: '#faad14', marginLeft: 8 }} />
                )}
              </Text>
              {pendientesCompra.length === 0 ? (
                <Text type="success" style={{ fontSize: 12, display: 'block', marginTop: 4 }}>
                  <CheckCircleOutlined /> Todos los productos están listos (en almacén o comprados).
                </Text>
              ) : (
                <List
                  size="small"
                  style={{ marginTop: 4 }}
                  dataSource={pendientesCompra}
                  renderItem={(i) => (
                    <List.Item style={{ padding: '4px 12px' }}>
                      <Text style={{ fontSize: 13 }}>
                        <CloseOutlined style={{ color: '#faad14', marginRight: 6 }} />
                        <strong>{i.cantidad} {i.unidad === 'u' ? 'x' : `${abrevUnidad(i)} de`}</strong> {i.nombre}
                      </Text>
                    </List.Item>
                  )}
                />
              )}
            </div>
            <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 8 }}>
              Marque «Almacén» si el producto ya está disponible, o «Compra» e indique el <strong>precio por unidad de medida en CUP</strong>.
              «Pasar a Entrega» mueve el combo a la pestaña «Combos»: con todo comprado se entrega completo; con «Entrega parcial» los productos
              pendientes quedan en una orden heredada (código con sufijo, ej. -1) hasta comprarlos y entregarlos.
            </Text>
          </>
        )}
      </Modal>

      {/* MODAL ENTREGA DE COMBO con foto de constancia estampada */}
      <Modal
        title={`🎁 Entregar combo ${comboEntrega?.combo?.nombre_display || comboEntrega?.combo?.nombre || ''} (${comboEntrega?.codigo || ''})`}
        open={!!comboEntrega}
        onCancel={() => { setComboEntrega(null); setFileCombo([]); }}
        footer={[
          <Button
            key="entregar" type="primary" icon={<CameraOutlined />}
            loading={entregandoCombo} onClick={entregarComboConFoto}
          >
            Confirmar entrega con foto
          </Button>,
          // «Cerrar» SIEMPRE a la derecha (al final del pie)
          <Button key="cerrar" onClick={() => { setComboEntrega(null); setFileCombo([]); }}>
            Cerrar
          </Button>,
        ]}
      >
        {comboEntrega && (
          <>
            <Descriptions size="small" column={1} bordered style={{ marginBottom: 12 }}>
              <Descriptions.Item label="Destinatario">{comboEntrega.destinatario?.nombre_completo}</Descriptions.Item>
              <Descriptions.Item label="Dirección">
                {comboEntrega.destinatario?.domicilio_exacto}, {comboEntrega.destinatario?.reparto_display}
              </Descriptions.Item>
              <Descriptions.Item label="Teléfonos">
                <Space>
                  {[comboEntrega.destinatario?.telefono, comboEntrega.destinatario?.telefono2]
                    .filter(Boolean)
                    .map((t) => (
                      <a key={t} href={`tel:${t.replace(/\s/g, '')}`}><PhoneOutlined /> {t}</a>
                    ))}
                  {(!comboEntrega.destinatario?.telefono && !comboEntrega.destinatario?.telefono2) && '—'}
                </Space>
              </Descriptions.Item>
            </Descriptions>

            {/* 1. Productos a ENTREGAR en esta visita (los listos) */}
            <Divider style={{ margin: '12px 0 8px' }} orientation="left" orientationMargin={0}>
              <Text strong style={{ fontSize: 13 }}>✅ Productos a entregar</Text>
            </Divider>
            <List
              size="small"
              dataSource={(comboEntrega.combo?.items || []).filter((i) => i.listo)}
              locale={{ emptyText: 'Ningún producto listo para entregar' }}
              renderItem={FilaProductoEntrega}
            />

            {/* 2. Productos PENDIENTES: NO se entregan hoy y NO se anotan
                en las observaciones (el backend los deja en una orden
                heredada hasta que se compren y se entreguen) */}
            {(comboEntrega.combo?.items || []).some((i) => !i.listo) && (
              <>
                <Divider style={{ margin: '12px 0 8px' }} orientation="left" orientationMargin={0}>
                  <Text strong style={{ fontSize: 13 }}>🕓 Productos pendientes (llegan después)</Text>
                </Divider>
                <List
                  size="small"
                  dataSource={(comboEntrega.combo?.items || []).filter((i) => !i.listo)}
                  renderItem={FilaProductoEntrega}
                />
              </>
            )}

            <Descriptions size="small" column={1} bordered style={{ marginTop: 10 }}>
              <Descriptions.Item label="Estado">
                <Tag color={comboEntrega.estado === 'consolidada' ? 'purple' : 'blue'}>
                  {comboEntrega.estado_display || comboEntrega.estado}
                </Tag>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {comboEntrega.items_listos ?? 0} de {comboEntrega.items_totales ?? 0} listos
                </Text>
              </Descriptions.Item>
              {/* El «Costo de la compra» ya NO se muestra al entregar; la
                  nota de la compra (si existe) sigue visible aparte. */}
              {!!comboEntrega.nota_compra && (
                <Descriptions.Item label="Nota de la compra">
                  {comboEntrega.nota_compra}
                </Descriptions.Item>
              )}
            </Descriptions>

            <Form layout="vertical" style={{ marginTop: 10 }}>
              <Form.Item
                label="Observaciones de la entrega"
                extra="Opcional. Los productos pendientes NO se anotan aquí: quedan listados arriba y, si la entrega es parcial, el backend los deja en una orden heredada hasta entregarlos."
                style={{ marginBottom: 0 }}
              >
                <Input.TextArea
                  rows={2}
                  value={observacionCombo}
                  onChange={(e) => setObservacionCombo(e.target.value)}
                  placeholder="Ej: Entregado al hijo…"
                />
              </Form.Item>
            </Form>

            <Upload
              beforeUpload={() => false}
              maxCount={1}
              accept="image/*"
              fileList={fileCombo}
              onChange={({ fileList }) => setFileCombo(fileList)}
              style={{ marginTop: 10 }}
            >
              <Button icon={<CameraOutlined />}>Tomar / adjuntar foto de constancia</Button>
            </Upload>
            <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 6 }}>
              La foto se estampa con el código de la orden, el destinatario y la fecha/hora como constancia.
            </Text>
          </>
        )}
      </Modal>

      {/* MODAL COMPLETAR ENTREGA PARCIAL: segunda foto de constancia */}
      <Modal
        title={`✅ Completar entrega — ${modalCompletar?.combo?.nombre || ''} (${modalCompletar?.codigo || ''})`}
        open={!!modalCompletar}
        onCancel={() => { setModalCompletar(null); setFileCompletar([]); }}
        footer={[
          <Button
            key="completar" type="primary" icon={<CameraOutlined />}
            loading={completando} onClick={completarEntregaConFoto}
          >
            Confirmar completación con foto
          </Button>,
          // «Cerrar» SIEMPRE a la derecha (al final del pie)
          <Button key="cerrar" onClick={() => { setModalCompletar(null); setFileCompletar([]); }}>
            Cerrar
          </Button>,
        ]}
      >
        {modalCompletar && (
          <>
            <Descriptions size="small" column={1} bordered style={{ marginBottom: 12 }}>
              <Descriptions.Item label="Destinatario">{modalCompletar.destinatario?.nombre_completo}</Descriptions.Item>
              <Descriptions.Item label="Dirección">
                {modalCompletar.destinatario?.domicilio_exacto}, {modalCompletar.destinatario?.reparto_display}
              </Descriptions.Item>
              <Descriptions.Item label="Pendiente">
                {(modalCompletar.productos_faltantes || []).join('; ') || '—'}
              </Descriptions.Item>
              {modalCompletar.foto_entrega && (
                <Descriptions.Item label="1.ª constancia (parcial)">
                  {/* urlMedia: el backend devuelve ruta /media/... relativa */}
                  <Image src={urlMedia(modalCompletar.foto_entrega)} alt="Entrega parcial"
                    style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 8 }} />
                </Descriptions.Item>
              )}
            </Descriptions>

            <Form layout="vertical">
              <Form.Item
                label="Observaciones de la completación (opcional)"
                style={{ marginBottom: 8 }}
              >
                <Input.TextArea
                  rows={2}
                  value={observacionCompletar}
                  onChange={(e) => setObservacionCompletar(e.target.value)}
                  placeholder="Ej: se entregó el producto que faltaba…"
                />
              </Form.Item>
            </Form>
            <Upload
              beforeUpload={() => false}
              maxCount={1}
              accept="image/*"
              fileList={fileCompletar}
              onChange={({ fileList }) => setFileCompletar(fileList)}
            >
              <Button icon={<CameraOutlined />}>Tomar / adjuntar foto de la completación</Button>
            </Upload>
            <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 6 }}>
              Segunda constancia: al confirmar, la orden pasa a <strong>Entregado</strong> y la foto queda estampada con código, destinatario y fecha/hora.
            </Text>
          </>
        )}
      </Modal>

      {/* MODAL ENTREGA DE REMESA con foto de constancia estampada */}
      <Modal
        title={`💵 Entregar remesa ${remesaEntrega?.codigo || ''}`}
        open={!!remesaEntrega}
        onCancel={() => { setRemesaEntrega(null); setFileRemesa([]); }}
        footer={[
          <Button
            key="entregar" type="primary" icon={<CameraOutlined />}
            loading={entregandoRemesa} onClick={entregarRemesaConFoto}
          >
            Confirmar entrega con foto
          </Button>,
          // «Cerrar» SIEMPRE a la derecha (al final del pie)
          <Button key="cerrar" onClick={() => { setRemesaEntrega(null); setFileRemesa([]); }}>
            Cerrar
          </Button>,
        ]}
      >
        {/* Solo foto + confirmar (mismo flujo mínimo que la entrega de
            combos): los datos del destinatario ya están en la tarjeta que
            abrió el modal. */}
        {remesaEntrega && (
          <Upload
            beforeUpload={() => false}
            maxCount={1}
            accept="image/*"
            fileList={fileRemesa}
            onChange={({ fileList }) => setFileRemesa(fileList)}
          >
            <Button icon={<CameraOutlined />}>Tomar / adjuntar foto de constancia</Button>
          </Upload>
        )}
        {remesaEntrega && (
          <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 6 }}>
            La foto se estampa con el código de la remesa, el destinatario y la fecha/hora como constancia.
          </Text>
        )}
      </Modal>

      {/* MODAL DETALLE DEL PAQUETE: productos por categoría + entrega con foto */}
      <Modal
        title={null}
        open={!!paqueteDetalle}
        onCancel={() => setPaqueteDetalle(null)}
        footer={null}
        width={640}
      >
        {paqueteDetalle && (
          <>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
              <UserOutlined style={{ fontSize: 24, color: MARCA.azulStereo }} />
              <div style={{ flex: 1 }}>
                <Title level={5} style={{ margin: 0 }}>
                  {paqueteDetalle.destinatario?.nombre_completo}
                </Title>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  Paquete <strong>{paqueteDetalle.codigo_seguimiento}</strong> · Reparto{' '}
                  {paqueteDetalle.destinatario?.reparto_display || '—'}
                </Text>
              </div>
            </div>

            <Descriptions
              size="small"
              column={1}
              bordered
              style={{ marginTop: 12 }}
              items={[
                {
                  key: 'dir',
                  label: <><HomeOutlined /> Dirección</>,
                  children: (
                    <>
                      {paqueteDetalle.destinatario?.domicilio_exacto || '—'}
                      <br />
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {[paqueteDetalle.destinatario?.reparto_display,
                          paqueteDetalle.destinatario?.municipio_display,
                          paqueteDetalle.destinatario?.provincia_display].filter(Boolean).join(', ')}
                      </Text>
                      <br />
                      <Button size="small" type="link" icon={<AimOutlined />}
                              style={{ padding: 0, marginTop: 4 }}
                              onClick={() => {
                                setDestinatarioMapa(paqueteDetalle.destinatario);
                                setCoordsEdit(null);
                              }}>
                        Ver / corregir en el mapa
                      </Button>
                    </>
                  ),
                },
                {
                  key: 'ci',
                  label: <><IdcardOutlined /> CI</>,
                  children: paqueteDetalle.destinatario?.ci || '—',
                },
                {
                  key: 'tel',
                  label: <><PhoneOutlined /> Teléfonos</>,
                  children: (
                    <Space>
                      {[paqueteDetalle.destinatario?.telefono, paqueteDetalle.destinatario?.telefono2]
                        .filter(Boolean)
                        .map(t => (
                          <a key={t} href={`tel:${t.replace(/\s/g, '')}`}><PhoneOutlined /> {t}</a>
                        ))}
                      {(!paqueteDetalle.destinatario?.telefono && !paqueteDetalle.destinatario?.telefono2) && '—'}
                    </Space>
                  ),
                },
                ...(paqueteDetalle.destinatario?.referencias ? [{
                  key: 'ref',
                  label: '📝 Referencias',
                  children: paqueteDetalle.destinatario.referencias,
                }] : []),
                ...(paqueteDetalle.fecha_entrega_estimada ? [{
                  key: 'est',
                  label: '📅 Entrega estimada',
                  children: new Date(`${paqueteDetalle.fecha_entrega_estimada}T12:00:00`).toLocaleDateString('es-ES'),
                }] : []),
              ]}
            />

            {/* Productos agrupados por categoría: encabezado "Categoría - X Lb:"
                con los artículos indentados debajo */}
            <Divider style={{ margin: '14px 0 8px' }} orientation="left" orientationMargin={0}>
              <Text strong style={{ fontSize: 13 }}>📦 Productos del paquete</Text>
            </Divider>
            {(() => {
              const grupos = agruparProductos(paqueteDetalle);
              if (grupos.length === 0) {
                // Sin productos agrupados: se muestra la descripción con el
                // MISMO formato de los productos (encabezado + renglones).
                const lineas = (paqueteDetalle.descripcion || '')
                  .split(';').join('\n').split('\n')
                  .map((l) => l.trim()).filter(Boolean);
                if (lineas.length === 0) {
                  return (
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      Sin descripción de contenido
                    </Text>
                  );
                }
                return (
                  <div>
                    <div style={{
                      background: '#e6f7ff',
                      borderLeft: `3px solid ${MARCA.azulStereo}`,
                      borderRadius: 4,
                      padding: '4px 10px',
                    }}>
                      <Text strong style={{ fontSize: 13 }}>Contenido:</Text>
                    </div>
                    {lineas.map((l, i) => (
                      <div key={`${l}-${i}`} style={{ paddingLeft: 22, marginTop: 4 }}>
                        <Text style={{ fontSize: 13 }}>• {l}</Text>
                      </div>
                    ))}
                  </div>
                );
              }
              return grupos.map((g) => (
                <div key={g.nombre} style={{ marginBottom: 12 }}>
                  {/* Encabezado de la categoría con su peso */}
                  <div style={{
                    background: '#e6f7ff',
                    borderLeft: `3px solid ${MARCA.azulStereo}`,
                    borderRadius: 4,
                    padding: '4px 10px',
                  }}>
                    <Text strong style={{ fontSize: 13 }}>
                      {g.nombre}{g.peso_kg != null ? ` - ${formatearLb(g.peso_kg)}` : ''}:
                    </Text>
                  </div>
                  {/* Artículos indentados debajo de su categoría */}
                  {g.items.length > 0 ? (
                    g.items.map((p, i) => (
                      <div key={`${p.nombre}-${i}`} style={{ paddingLeft: 22, marginTop: 4 }}>
                        <Text style={{ fontSize: 13 }}>• {p.nombre}</Text>
                      </div>
                    ))
                  ) : (
                    <div style={{ paddingLeft: 22, marginTop: 4 }}>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        Sin detalle de artículos
                      </Text>
                    </div>
                  )}
                </div>
              ));
            })()}

            <div style={{ marginTop: 6 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                Peso total: {formatearLb(paqueteDetalle.peso_total_kg)}
              </Text>
            </div>

            {/* Acción de entrega */}
            <div style={{ marginTop: 16 }}>
              {paqueteDetalle.estado !== 'entregado' ? (
                <Button
                  type="primary"
                  icon={<CameraOutlined />}
                  block
                  size="large"
                  style={{ backgroundColor: '#52c41a', borderColor: '#52c41a' }}
                  onClick={() => abrirModalEntrega(paqueteDetalle)}
                >
                  Registrar Entrega con Foto
                </Button>
              ) : (
                <Tag color="success" style={{ padding: '8px 12px', width: '100%', textAlign: 'center', fontSize: 13 }}>
                  <SafetyCertificateOutlined /> Entregado con foto estampada
                </Tag>
              )}
            </div>
          </>
        )}
      </Modal>

      {/* MODAL MAPA INTERNO: ver + CORREGIR la ubicación del destinatario */}
      <Modal
        title={`🗺️ Ubicación — ${destinatarioMapa?.nombre_completo || ''}`}
        open={!!destinatarioMapa}
        onCancel={() => { setDestinatarioMapa(null); setCoordsEdit(null); }}
        footer={[
          <Button
            key="gps" icon={<EnvironmentOutlined />}
            disabled={!!coordsEdit}
            onClick={() => window.open(`geo:${destinatarioMapa.latitud},${destinatarioMapa.longitud}`, '_blank')}
          >
            Abrir GPS del móvil
          </Button>,
          <Button
            key="guardar" type="primary" icon={<AimOutlined />}
            disabled={!coordsEdit}
            loading={guardandoUbicacion}
            onClick={guardarUbicacionDestinatario}
          >
            Guardar nueva ubicación
          </Button>,
          // «Cerrar» SIEMPRE a la derecha (al final del pie)
          <Button key="cerrar" onClick={() => { setDestinatarioMapa(null); setCoordsEdit(null); }}>
            Cerrar
          </Button>,
        ]}
        width={720}
      >
        {destinatarioMapa && (
          <>
            <MapaUbicacion
              latitud={coordsEdit?.lat ?? destinatarioMapa.latitud}
              longitud={coordsEdit?.lng ?? destinatarioMapa.longitud}
              onChange={(lat, lng) => setCoordsEdit({ lat, lng })}
              altura={380}
            />
            <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 8 }}>
              {coordsEdit
                ? `📍 Nueva ubicación marcada: ${Number(coordsEdit.lat).toFixed(6)}, ${Number(coordsEdit.lng).toFixed(6)}. Oprima «Guardar nueva ubicación» para conservarla.`
                : 'Haga clic o arrastre el marcador para CORREGIR la ubicación si no es exacta.'}
            </Text>
          </>
        )}
      </Modal>

      {/* MODAL DETALLE DE BULTO (componente compartido con PaquetesPage) */}
      <DetalleBultoModal
        bultoId={bultoIdDetalle}
        onClose={() => setBultoIdDetalle(null)}
        acciones
        onSuccess={() => cargarBultosVuelo()}
        onVerPaquete={(p) => { setBultoIdDetalle(null); setPaqueteDetalle(p); }}
      />

      {/* MODAL EVIDENCIA DE ENTREGA (desde el detalle del paquete) */}
      <Modal
        title={`📸 Registrar Constancia de Entrega (${paqueteEntrega?.codigo_seguimiento})`}
        open={!!paqueteEntrega}
        onCancel={() => setPaqueteEntrega(null)}
        onOk={handleConfirmarEntrega}
        okText="Confirmar Entrega"
        cancelText="Cancelar"
        confirmLoading={loading}
      >
        <div style={{ marginBottom: 16 }}>
          <p><strong>Destinatario:</strong> {paqueteEntrega?.destinatario?.nombre_completo}</p>
          <p><strong>Dirección de Entrega:</strong> {paqueteEntrega?.destinatario?.domicilio_exacto}</p>
        </div>

        <div style={{ marginBottom: 16 }}>
          <label><strong>Fotografía de la Entrega (Obligatorio):</strong></label>
          <Upload
            beforeUpload={() => false}
            maxCount={1}
            fileList={fileList}
            onChange={({ fileList }) => setFileList(fileList)}
          >
            <Button icon={<CameraOutlined />} block size="large" style={{ marginTop: 8 }}>Capturar / Cargar Foto</Button>
          </Upload>
          <Text type="secondary" style={{ fontSize: 11, display: 'block', marginTop: 6 }}>
            ℹ️ El sistema estampará automáticamente la marca de agua con la leyenda &quot;ENTREGADO - Día Fecha Hora&quot; en la foto.
          </Text>
        </div>

        <div>
          <label><strong>Observaciones:</strong></label>
          <Input.TextArea
            rows={2}
            value={observacionEntrega}
            onChange={e => setObservacionEntrega(e.target.value)}
            placeholder="Notas sobre el estado de la entrega..."
          />
        </div>
      </Modal>
    </div>
  );
};

export default HolguinPage;
