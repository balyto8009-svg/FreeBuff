/**
 * frontend/src/pages/MapaDestinatariosPage.jsx
 * Ubicación: Miami305/frontend/src/pages/MapaDestinatariosPage.jsx
 *
 * DESCRIPCIÓN:
 * Mapa operativo de Holguín con capa offline (solicitud #2 y mejoras):
 *  - Sin lista lateral: solo el mapa a pantalla completa; la búsqueda vive
 *    en un botón que abre una capa (Drawer) encima.
 *  - Rutas por reparto: traza el recorrido optimizado (vecino más cercano)
 *    de los destinatarios de un reparto, con distancia y tiempo estimado.
 *  - GPS del usuario: botón "Mi ubicación" con seguimiento en tiempo real
 *    (posicionamiento continuo) y velocidad instantánea en km/h.
 *  - Alternador para ocultar/mostrar los puntos de los destinatarios.
 *  - Los popups y el GPX muestran los teléfonos del destinatario.
 *  - Al abrir la página se centra automáticamente en el reparto con más
 *    destinatarios para que casi siempre haya puntos a la vista.
 *  - Debajo del mapa: lista de los destinatarios PENDIENTES DE ENTREGA
 *    (filtrable por reparto) con botón para ver/corregir su ubicación
 *    (se guarda vía PUT /destinatarios/<id>/ y el mapa se actualiza).
 */
import { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { Button, Drawer, Input, Tag, Typography, Empty, Space, Tooltip, Select, message, Spin, Modal, Card, Descriptions } from 'antd';
import {
  SearchOutlined, UserOutlined, PhoneOutlined, EnvironmentOutlined, SendOutlined,
  HomeOutlined, IdcardOutlined, GlobalOutlined, AimOutlined, NodeIndexOutlined,
  EyeInvisibleOutlined, EyeOutlined, CloseOutlined, ThunderboltOutlined,
  EditOutlined,
} from '@ant-design/icons';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import { getDestinatarios, updateDestinatario, tileUrl, getRemesa, getOrdenCombo, getPaquete } from '../api/apiService';
import MapaUbicacion from '../components/common/MapaUbicacion';
import { CodigoClicable, DescripcionProductos } from '../components/common/DetallePaqueteModal';
import { EncabezadoPagina, MARCA } from '../brand/Brand';

const { Text } = Typography;

// ===== pines por módulo (paquetes / remesas / combos) =====
// Color y emoji propios por módulo con pendientes; con varios módulos el
// pin lleva franja gradiente y con "Mostrar todos" los destinatarios sin
// pendientes van en gris. El CSS vive en index.css (.pin-modulo…).
const MODULO_PIN = {
  paquete: { emoji: '📦', color: MARCA.ambar, etiqueta: 'Paquetes' },
  remesa: { emoji: '💵', color: MARCA.turquesa, etiqueta: 'Remesas' },
  combo: { emoji: '🎁', color: MARCA.coral, etiqueta: 'Combos' },
};

const modulosPin = (d) => (d.modulos || []).filter((mo) => MODULO_PIN[mo]);

// Etiquetas de los pendientes que se abren como detalle (los códigos
// llegan con ?con_codigos=1 en el endpoint con_pendientes)
const COLOR_REMESA = { solicitada: 'gold', pagada: 'blue', entregada: 'green', cancelada: 'red' };
const COLOR_COMBO = { solicitada: 'gold', pagada: 'blue', consolidada: 'purple', entregada_parcial: 'orange', entregada: 'green', cancelada: 'default' };

// Códigos clicables de los pendientes de un destinatario (buscador, ficha y
// popup del mapa): abren el detalle del paquete, remesa u orden de combo.
const CodigosPendientes = ({ d, onVerPaquete, onVerRemesa, onVerCombo }) => {
  const paquetes = d.paquetes || [];
  const remesas = d.remesas || [];
  const combos = d.combos || [];
  if (!paquetes.length && !remesas.length && !combos.length) return null;
  return (
    <Space size={4} wrap style={{ marginTop: 2 }}>
      {paquetes.map((p) => (
        <CodigoClicable key={`pq-${p.id}`} codigo={`📦 ${p.codigo_seguimiento}`}
          cliente={p.cliente}
          destinatario={d.nombre_completo}
          estado={p.estado_display}
          onClick={(e) => { e?.stopPropagation?.(); onVerPaquete(p, d); }} />
      ))}
      {remesas.map((r) => (
        <CodigoClicable key={`rm-${r.id}`} codigo={`💵 ${r.codigo}`}
          cliente={r.cliente}
          destinatario={d.nombre_completo}
          estado={r.estado_display}
          onClick={(e) => { e?.stopPropagation?.(); onVerRemesa(r, d); }} />
      ))}
      {combos.map((o) => (
        <CodigoClicable key={`cb-${o.id}`} codigo={`🎁 ${o.codigo}`}
          cliente={o.cliente}
          destinatario={d.nombre_completo}
          estado={o.estado_display}
          onClick={(e) => { e?.stopPropagation?.(); onVerCombo(o, d); }} />
      ))}
    </Space>
  );
};

// ================= persistencia de la vista =================
// La última vista del mapa (zoom, centro, reparto en ruta, filtro de la
// lista y modo "mostrar todos") se guarda en localStorage y se restaura
// al volver a entrar. Escrita desde: mover/zoom del mapa, trazar/quitar
// ruta, toggle "mostrar todos" y filtro de la lista de pendientes.
const CLAVE_VISTA_MAPA = 'miami305_mapa_vista';

const leerVistaMapa = () => {
  try {
    const v = JSON.parse(localStorage.getItem(CLAVE_VISTA_MAPA) || 'null');
    return (v && typeof v === 'object') ? v : null;
  } catch (e) {
    return null;
  }
};

const guardarVistaMapa = (vista) => {
  try { localStorage.setItem(CLAVE_VISTA_MAPA, JSON.stringify(vista)); } catch (e) { /* noop */ }
};

const iconoDestinatario = (d, seleccionado) => {
  const mods = modulosPin(d);
  const clase = mods.length === 0
    ? 'pin-modulo--sin'
    : (mods.length > 1 ? 'pin-modulo--varios' : `pin-modulo--${mods[0]}`);
  const emoji = mods.length ? MODULO_PIN[mods[0]].emoji : '📍';
  return L.divIcon({
    className: `pin-modulo ${clase}${seleccionado ? ' pin-modulo--sel' : ''}`,
    html: `<div class="pin-modulo__gota"><span>${emoji}</span></div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 36],   // punta de la gota sobre la coordenada
    popupAnchor: [0, -30],
  });
};

delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

const CENTRO_DEFAULT = [20.88691871, -76.25923043];
const TILES_LOCALES = 'tiles/{z}/{x}/{y}.png';
// Backend con guardado automático: sirve la copia local y, si no existe,
// descarga online y GUARDA la tesela para el uso offline
const TILES_SERVIDOR = `${tileUrl()}tiles/{z}/{x}/{y}.png`;
const TILES_ONLINE = 'https://tile.openstreetmap.de/{z}/{x}/{y}.png';

// Capa de teselas con CADENA DE RESPALDOS por tesela:
//   1) backend /api/tiles/... (copia local; si falta, la descarga online Y LA GUARDA)
//   2) copia empaquetada tiles/... (funciona aunque el servidor no responda)
//   3) proveedor online (último recurso; se desactiva tras 8 fallos seguidos)
// usa fetch para conocer el código HTTP; Vite-dev devuelve index.html (200)
// para teselas inexistentes: exigir tipo imagen evita teselas rotas falsas.
let fallosOnline = 0;
const CapaOfflinePrimero = L.TileLayer.extend({
  initialize(urlServidor, urlLocalVite, urlOnline, opciones) {
    L.TileLayer.prototype.initialize.call(this, urlServidor, opciones);
    this._urlLocalVite = urlLocalVite;
    this._urlOnline = urlOnline;
  },
  createTile(coords, done) {
    const tile = document.createElement('img');
    tile.alt = '';
    // Con el respaldo desactivado (offline confirmado) se omite el
    // proveedor online para no esperar timeouts en vano
    const incluirOnline = CapaOfflinePrimero._respaldoActivo !== false
      && navigator.onLine !== false;
    const plantillas = [
      this._url,                               // 1) backend (sirve y guarda)
      this._urlLocalVite,                      // 2) copia empaquetada
      incluirOnline ? this._urlOnline : null,  // 3) proveedor online
    ].filter(Boolean).map((t) => L.Util.template(t, coords));
    const idxOnline = incluirOnline ? plantillas.length - 1 : -1;
    const cargar = (i) => fetch(plantillas[i], { credentials: 'include' })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.blob();
      })
      .then((blob) => {
        if (!blob.type.startsWith('image')) throw new Error('No es imagen');
        tile.src = URL.createObjectURL(blob);
        done();
      })
      .catch(() => {
        if (i + 1 < plantillas.length) { cargar(i + 1); return; }
        if (i === idxOnline) {
          fallosOnline += 1;
          if (fallosOnline > 8) CapaOfflinePrimero._respaldoActivo = false;
        }
        tile.style.visibility = 'hidden';
        done();
      });
    cargar(0);
    return tile;
  },
});

// ===== utilidades de ruta =====
const distanciaMetros = (a, b) => {
  const R = 6371000;
  const dLat = ((b[0] - a[0]) * Math.PI) / 180;
  const dLng = ((b[1] - a[1]) * Math.PI) / 180;
  const la1 = (a[0] * Math.PI) / 180;
  const la2 = (b[0] * Math.PI) / 180;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
};

/**
 * Ruta optimizada (vecino más cercano) desde un punto de partida.
 * Devuelve índices en el orden de visita.
 */
const rutaOptima = (puntos, inicio) => {
  const restantes = puntos.map((_, i) => i);
  const orden = [];
  let actual = inicio;
  while (restantes.length) {
    restantes.sort((i, j) =>
      distanciaMetros(puntos[actual], puntos[i]) - distanciaMetros(puntos[actual], puntos[j]));
    const siguiente = restantes.shift();
    orden.push(siguiente);
    actual = siguiente;
  }
  return orden;
};

/**
 * Mejora 2-opt OPCIONAL de una ruta ABIERTA (índices sobre `puntos`):
 * invierte tramos solo si eso acorta el recorrido total, conservando
 * fijas la PRIMERA y la ÚLTIMA parada. Es la misma regla que
 * _mejorar_2opt del backend (mapa de Reportes + GPX), así que la ruta
 * NUNCA empeora respecto al vecino más cercano puro. Muta y devuelve
 * el mismo array; 8 pasadas máx. como tope de coste O(n²·8).
 */
const mejorar2Opt = (puntos, camino) => {
  const n = camino.length;
  if (n < 4) return camino;
  for (let pasada = 0; pasada < 8; pasada += 1) {
    let mejorado = false;
    for (let i = 0; i <= n - 3; i += 1) {
      for (let j = i + 2; j <= n - 2; j += 1) {
        const actual = distanciaMetros(puntos[camino[i]], puntos[camino[i + 1]])
          + distanciaMetros(puntos[camino[j]], puntos[camino[j + 1]]);
        const nuevo = distanciaMetros(puntos[camino[i]], puntos[camino[j]])
          + distanciaMetros(puntos[camino[i + 1]], puntos[camino[j + 1]]);
        // Umbral de 1 mm: evita reordenos por ruido de coma flotante
        if (nuevo < actual - 0.001) {
          const trozo = camino.slice(i + 1, j + 1).reverse();
          camino.splice(i + 1, j - i, ...trozo);
          mejorado = true;
        }
      }
    }
    if (!mejorado) break;
  }
  return camino;
};

const MapaDestinatariosPage = () => {
  // Vista guardada de la última sesión (se lee una sola vez al montar)
  const vistaInicial = useRef(leerVistaMapa()).current;
  const [destinatarios, setDestinatarios] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [buscadorAbierto, setBuscadorAbierto] = useState(false);
  const [busqueda, setBusqueda] = useState('');
  const [seleccionado, setSeleccionado] = useState(null);
  const [puntosVisibles, setPuntosVisibles] = useState(true);
  const [repartos, setRepartos] = useState([]);
  const [pendientes, setPendientes] = useState([]);  // destinatarios con pendientes (paquetes/remesas)
  const [repartoRuta, setRepartoRuta] = useState(null);
  const [infoRuta, setInfoRuta] = useState(null);   // { distanciaKm, minutos }
  // Paradas de la ruta trazada en orden de visita (listado bajo el mapa)
  const [paradasRuta, setParadasRuta] = useState([]);
  const [gpsActivo, setGpsActivo] = useState(false);
  const [velocidad, setVelocidad] = useState(null); // km/h
  // Por defecto el mapa muestra SOLO los destinatarios con paquetes
  // pendientes de entrega; el resto aparece con "Mostrar todos".
  // Ambos arrancan de la última vista guardada si existe.
  const [mostrarTodos, setMostrarTodos] = useState(!!vistaInicial?.mostrarTodos);
  // Corrección de la ubicación desde la lista bajo el mapa (#solicitud):
  // modal con mapa editable + guardado vía PUT /destinatarios/<id>/
  const [modalUbicacionAbierto, setModalUbicacionAbierto] = useState(false);
  // Detalle del paquete pendiente (desde códigos clicables del mapa)
  const [paqueteDetalle, setPaqueteDetalle] = useState(null);
  // Detalle de remesa / orden de combo (se carga por id al hacer clic)
  const [remesaDetalle, setRemesaDetalle] = useState(null);
  const [comboDetalle, setComboDetalle] = useState(null);

  // Apertura de detalles desde los códigos clicables del mapa
  const verDetallePaquete = useCallback(async (p) => {
    try {
      setPaqueteDetalle(await getPaquete(p.id ?? p));
    } catch (e) {
      console.error(e);
      message.error('No se pudo cargar el detalle del paquete');
    }
  }, []);
  const verDetalleRemesa = useCallback(async (r) => {
    try {
      setRemesaDetalle(await getRemesa(r.id ?? r));
    } catch (e) {
      console.error(e);
      message.error('No se pudo cargar el detalle de la remesa');
    }
  }, []);
  const verDetalleCombo = useCallback(async (o) => {
    try {
      setComboDetalle(await getOrdenCombo(o.id ?? o));
    } catch (e) {
      console.error(e);
      message.error('No se pudo cargar el detalle del combo');
    }
  }, []);

  const [coordsEdit, setCoordsEdit] = useState(null);
  const [guardandoUbicacion, setGuardandoUbicacion] = useState(false);
  // Filtro de la lista de pendientes por reparto (restaurado de la última vista)
  const [repartoFiltro, setRepartoFiltro] = useState(vistaInicial?.repartoFiltro || null);
  // Zoom actual del mapa (se muestra en la leyenda)
  const [zoomActual, setZoomActual] = useState(14);

  const mapRef = useRef(null);
  const pendientesRef = useRef([]);   // para trazarRuta sin re-crear el callback
  const todosRef = useRef([]);        // copia completa para restaurar tras quitar la ruta
  const mostrarTodosRef = useRef(false);
  const containerRef = useRef(null);
  const capaPuntosRef = useRef(null);
  const capaRutaRef = useRef(null);
  const marcadoresRef = useRef([]);
  const marcadorGPXRef = useRef(null);
  const watchIdRef = useRef(null);
  const lineaGPXRef = useRef(null);
  const repartoRutaRef = useRef(null);

  // ================= datos =================
  useEffect(() => {
    const cargar = async () => {
      setCargando(true);
      try {
        // Todos los destinatarios con ubicación (se usan solo con
        // "Mostrar todos los destinatarios") + historial de últimas
        // entregas para la ficha del mapa
        const res = await getDestinatarios({ con_coordenadas: '1', con_historial: '1' });
        todosRef.current = res || [];
        // Repartos con paquetes POR ENTREGAR: son los que se ofrecen para
        // trazar rutas (los destinatarios ya entregados no molestan)
        try {
          const destPendientes = await getDestinatarios({ con_pendientes: '1', con_coordenadas: '1', con_codigos: '1', con_historial: '1' });
          // Combos por entregar: suma la insignia 'combo' a cada destinatario
          let puntosCombo = [];
          try {
            const { getCombosMapa } = await import('../api/apiService');
            puntosCombo = await getCombosMapa();
          } catch (e2) { /* el módulo combos puede no estar disponible */ }
          const combosPorDest = new Map((puntosCombo || []).map((c) => [c.id, c]));
          // Anotar qué módulos tienen pendiente en cada destinatario
          const conModulos = (destPendientes || []).map((d) => {
            const combo = combosPorDest.get(d.id);
            const modulos = d.modulos?.length ? [...d.modulos] : (d.tiene_pendientes ? ['paquete'] : []);
            if (combo && !modulos.includes('combo')) {
              modulos.push('combo');
            }
            return {
              ...d,
              modulos,
              combos_pendientes: combo ? (combo.combos_pendientes || (combo.combos || []).length) : 0,
              // Los códigos del endpoint (paquetes/remesas/combos) viajan
              // tal cual dentro de `...d`.
            };
          });
          setPendientes(conModulos);
          // Por defecto el mapa muestra SOLO los puntos con pendientes de
          // cualquier módulo (paquetes, remesas y combos)
          setDestinatarios(conModulos);
          const conteo = {};
          (destPendientes || []).forEach((d) => {
            const clave = d.reparto || 'SIN_REPARTO';
            conteo[clave] = (conteo[clave] || 0) + 1;
          });
          setRepartos(Object.entries(conteo)
            .map(([codigo, n]) => ({
              codigo,
              nombre: codigo === 'SIN_REPARTO' ? 'Sin reparto' : codigo,
              n,
            }))
            .sort((a, b) => b.n - a.n));
        } catch (errRutas) {
          console.error('Error al cargar repartos con pendientes:', errRutas);
          setPendientes([]);
          setRepartos([]);
          setDestinatarios(todosRef.current);
        }
      } catch (err) {
        console.error('Error al cargar destinatarios:', err);
        message.error('No se pudieron cargar los destinatarios');
      } finally {
        setCargando(false);
      }
    };
    cargar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Restaurar la última vista tras la carga de datos: modo "mostrar todos"
  // y ruta por reparto que estaba activa (silenciosa: sin mensajes).
  useEffect(() => {
    if (cargando || pendientes.length === 0) return;
    if (mostrarTodos && destinatarios.length === 0) {
      setDestinatarios(todosRef.current);
    }
    const rutaGuardada = vistaInicial?.repartoRuta;
    if (rutaGuardada && !repartoRutaRef.current
      && pendientesRef.current.some((d) => (d.reparto || 'SIN_REPARTO') === rutaGuardada)) {
      trazarRuta(rutaGuardada);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cargando, pendientes]);

  useEffect(() => { pendientesRef.current = pendientes; }, [pendientes]);

  // Refs de la vista persistida: trazarRuta y los handlers leen el estado
  // actual sin re-crear los callbacks
  const mostrarTodosVistaRef = useRef(mostrarTodos);
  const repartoFiltroVistaRef = useRef(repartoFiltro);
  useEffect(() => { mostrarTodosVistaRef.current = mostrarTodos; }, [mostrarTodos]);
  useEffect(() => { repartoFiltroVistaRef.current = repartoFiltro; }, [repartoFiltro]);

  // Guardar la vista (zoom, centro, ruta y filtros) con throttle de 500 ms
  const guardarVistaTimer = useRef(null);
  const guardarVistaAhora = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    const c = map.getCenter();
    guardarVistaMapa({
      zoom: map.getZoom(),
      centro: [c.lat, c.lng],
      repartoRuta: repartoRutaRef.current,
      mostrarTodos: mostrarTodosVistaRef.current,
      repartoFiltro: repartoFiltroVistaRef.current,
    });
  }, []);
  useEffect(() => () => clearTimeout(guardarVistaTimer.current), []);

  const filtrados = useMemo(() => {
    const q = busqueda.trim().toLowerCase();
    if (!q) return destinatarios;
    return destinatarios.filter((d) =>
      (d.nombre_completo || '').toLowerCase().includes(q)
      || (d.cliente_nombre || '').toLowerCase().includes(q)
      || (d.ci || '').toLowerCase().includes(q)
      || (d.telefono || '').includes(q)
      || (d.telefono2 || '').includes(q)
      || (d.domicilio_exacto || '').toLowerCase().includes(q)
      || (d.reparto_display || d.reparto || '').toLowerCase().includes(q)
    );
  }, [destinatarios, busqueda]);

  // Pendientes filtrados por reparto para la lista bajo el mapa
  const pendientesLista = useMemo(() => {
    if (!repartoFiltro) return pendientes;
    return pendientes.filter((d) => (d.reparto || 'SIN_REPARTO') === repartoFiltro
      || (d.reparto_display || '') === repartoFiltro);
  }, [pendientes, repartoFiltro]);
  const nombreRepartoFiltro = repartos.find((r) => r.codigo === repartoFiltro)?.nombre;
  // Desglose del total por módulo: cuántos destinatarios de la lista tienen
  // pendientes de paquetes, remesas o combos (uno puede contar en varios).
  const conteoModulos = useMemo(() => {
    const conteo = { paquete: 0, remesa: 0, combo: 0 };
    pendientes.forEach((d) => (d.modulos || []).forEach((m) => {
      if (conteo[m] != null) conteo[m] += 1;
    }));
    return conteo;
  }, [pendientes]);
  // Total de ENTREGAS pendientes (NO destinatarios) por módulo: suma los
  // pendientes de cada módulo de todos los destinatarios (un destinatario
  // con 3 paquetes cuenta 3 entregas, no 1).
  const totalesPendientes = useMemo(() => {
    const totales = { paquete: 0, remesa: 0, combo: 0 };
    pendientes.forEach((d) => {
      totales.paquete += d.paquetes_pendientes || 0;
      totales.remesa += d.remesas_pendientes || 0;
      totales.combo += d.combos_pendientes || 0;
    });
    totales.total = totales.paquete + totales.remesa + totales.combo;
    return totales;
  }, [pendientes]);
  // Id del destinatario de la ficha: al cambiar, se redibujan los pines
  // para resaltar el seleccionado (anillo turquesa)
  const seleccionadoId = seleccionado?.id ?? null;

  // ================= mapa =================
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const vista = leerVistaMapa();
    const map = L.map(containerRef.current, { zoomControl: true }).setView(
      vista?.centro || CENTRO_DEFAULT,
      vista?.zoom != null ? vista.zoom : 14,
    );
    // La vista es del USUARIO: se guarda al mover/zoom (throttle 500 ms) y
    // se respeta al volver a entrar; ya no hay auto-ajustes que la pisen.
    const programarGuardado = () => {
      clearTimeout(guardarVistaTimer.current);
      guardarVistaTimer.current = setTimeout(guardarVistaAhora, 500);
    };
    map.on('moveend', programarGuardado);
    map.on('zoomend', programarGuardado);
    // Cadena por tesela: backend (sirve/guarda) -> copia empaquetada ->
    // proveedor online. Se permite acercar hasta zoom 20 (las teselas z18 se
    // escalan por encima del zoom nativo para no romper el uso offline).
    new CapaOfflinePrimero(TILES_SERVIDOR, TILES_LOCALES, TILES_ONLINE, {
      maxZoom: 20,
      maxNativeZoom: 18,
      attribution: 'Teselas Miami305 &copy; OpenStreetMap',
    }).addTo(map);

    // Mantener la leyenda al día con el zoom actual
    setZoomActual(map.getZoom());
    map.on('zoomend', () => setZoomActual(map.getZoom()));

    capaPuntosRef.current = L.layerGroup().addTo(map);
    capaRutaRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    setTimeout(() => map.invalidateSize(), 200);
    return () => {
      if (watchIdRef.current) navigator.geolocation.clearWatch(watchIdRef.current);
      clearTimeout(guardarVistaTimer.current);
      guardarVistaAhora(); // última vista al desmontar (cambio de página)
      map.remove();
      mapRef.current = null;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ================= marcadores =================
  useEffect(() => {
    const map = mapRef.current;
    const capa = capaPuntosRef.current;
    if (!map || !capa) return;
    capa.clearLayers();
    marcadoresRef.current = [];

    if (!puntosVisibles) return;

    filtrados.forEach((d) => {
      const lat = parseFloat(d.latitud);
      const lng = parseFloat(d.longitud);
      if (isNaN(lat) || isNaN(lng)) return;

      // Pin con color/emoji por módulo con pendientes (paquete/remesa/combo)
      const mods = modulosPin(d);
      const insignias = mods.map((mo) => MODULO_PIN[mo].emoji).join(' ');
      // Códigos clicables dentro del popup de Leaflet: las etiquetas <a
      // data-modulo data-id> abren el detalle (listener global más abajo).
      const etiquetas = [
        ...(d.paquetes || []).map((p) => ({ t: 'paquete', id: p.id, codigo: p.codigo_seguimiento })),
        ...(d.remesas || []).map((r) => ({ t: 'remesa', id: r.id, codigo: r.codigo })),
        ...(d.combos || []).map((o) => ({ t: 'combo', id: o.id, codigo: o.codigo })),
      ];
      const htmlCodigos = etiquetas.length
        ? `<div style="margin-top:6px;">` + etiquetas.map((e) =>
            `<a href="#" data-modulo="${e.t}" data-id="${e.id}" ` +
            `style="text-decoration:none;font-weight:600;font-size:12px;" ` +
            `title="Ver detalle de ${e.codigo}">${e.codigo}</a>`).join(' · ') + `</div>`
        : '';
      // Historial de últimas ENTREGAS por módulo (fecha + código clicable):
      // d.historial_entregas = {'paquete': [...], 'remesa': [...], 'combo': [...]}
      const hist = d.historial_entregas || {};
      const lineasHist = [['paquete', '📦'], ['remesa', '💵'], ['combo', '🎁']]
        .map(([mo, emoji]) => {
          const items = hist[mo] || [];
          if (!items.length) return '';
          return `<div style="margin-top:3px;">` + emoji + ' ' +
            items.map((h) =>
              `<a href="#" data-modulo="${mo}" data-id="${h.id}" ` +
              `style="text-decoration:none;font-weight:600;font-size:12px;" ` +
              `title="Ver detalle de ${h.codigo}">${h.codigo}</a>` +
              (h.fecha ? ` <span style="color:#888;font-size:11px;">${h.fecha}</span>` : '')
            ).join(' · ') + `</div>`;
        }).join('');
      const htmlHistorial = lineasHist
        ? `<div style="margin-top:6px;border-top:1px solid #eee;padding-top:4px;">` +
          `<b style="font-size:11px;color:#888;">🕒 ÚLTIMAS ENTREGAS</b>` + lineasHist + `</div>`
        : '';
      const btnRuta = (
        `<div style="margin-top:8px;">` +
        `<a href="#" data-ruta-dest="${d.id}" style="display:inline-block;padding:4px 10px;` +
        `border-radius:4px;background:${MARCA.azulStereo};color:#fff;text-decoration:none;` +
        `font-size:12px;font-weight:600;" ` +
        `title="Trazar la ruta óptima del reparto terminando en este destinatario">` +
        `🧭 Trazar ruta hasta aquí</a></div>`
      );
      const m = L.marker([lat, lng], {
        icon: iconoDestinatario(d, d.id === seleccionadoId),
      }).addTo(capa).bindPopup(
        `<b>${d.nombre_completo}</b>${insignias ? ` ${insignias}` : ''}<br/>` +
        `📞 <a href="tel:${(d.telefono || '').replace(/\s/g, '')}">${d.telefono || '—'}</a>` +
        (d.telefono2 ? ` · <a href="tel:${d.telefono2.replace(/\s/g, '')}">${d.telefono2}</a>` : '') + '<br/>' +
        `${d.domicilio_exacto || ''}<br/>` +
        `${d.reparto_display || d.reparto || ''} · ${d.municipio_display || d.municipio || ''}<br/>` +
        `<i>Cliente: ${d.cliente_nombre || '—'}</i>` + htmlCodigos + htmlHistorial + btnRuta
      );
      m.on('click', () => setSeleccionado(d));
      marcadoresRef.current.push(m);
    });

    // El mapa SIEMPRE inicia en zoom 14 (sin auto-ajuste a los puntos):
    // el zoom lo controla el usuario; al trazar una ruta por reparto se fija en 16.
  }, [filtrados, puntosVisibles, seleccionadoId]);

  // Al seleccionar (desde el buscador): centrar y abrir popup
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !seleccionado) return;
    const lat = parseFloat(seleccionado.latitud);
    const lng = parseFloat(seleccionado.longitud);
    if (isNaN(lat) || isNaN(lng)) return;

    if (!puntosVisibles) setPuntosVisibles(true);
    map.setView([lat, lng], 17);
    const mk = marcadoresRef.current.find((m) => {
      const p = m.getLatLng();
      return Math.abs(p.lat - lat) < 1e-6 && Math.abs(p.lng - lng) < 1e-6;
    });
    if (mk) mk.openPopup();
  }, [seleccionado]); // eslint-disable-line react-hooks/exhaustive-deps

  // ================= rutas por reparto =================
  // Solo destinatarios con paquetes POR ENTREGAR ('en_cuba'): cargados del
  // endpoint con_pendientes; los ya entregados no se trazan ni se muestran
  // mientras la ruta esté activa.
  // `hasta` (opcional): destinatario de la ficha con el botón «Trazar ruta
  // hasta aquí» — SIEMPRE queda como última parada de la ruta optimizada.
  const trazarRuta = useCallback(async (codigoReparto, hasta = null) => {
    const map = mapRef.current;
    const capa = capaRutaRef.current;
    if (!map || !capa) return;
    capa.clearLayers();
    setInfoRuta(null);
    setParadasRuta([]);
    setRepartoRuta(codigoReparto || null);
    repartoRutaRef.current = codigoReparto || null;

    if (!codigoReparto) {
      // Ruta quitada: restaurar según el modo (pendientes o todos)
      setDestinatarios(mostrarTodosRef.current ? todosRef.current : pendientesRef.current);
      return;
    }

    // punto de partida: GPS del usuario si está activo, si no el centro del reparto
    let inicio = null;
    if (marcadorGPXRef.current) inicio = marcadorGPXRef.current.getLatLng();

    const grupo = pendientesRef.current.filter(
      (d) => (d.reparto || 'SIN_REPARTO') === codigoReparto
        || (d.reparto_display || '') === codigoReparto
    );

    // «Trazar ruta hasta aquí»: el destinatario de la ficha SIEMPRE es la
    // última parada; si no tiene pendientes se añade igualmente al final
    // para que la ruta termine en su puerta.
    let lista = grupo;
    let idxHasta = -1;
    if (hasta && hasta.id != null) {
      idxHasta = lista.findIndex((d) => d.id === hasta.id);
      if (idxHasta < 0) {
        lista = [...grupo, hasta];
        idxHasta = lista.length - 1;
      }
    }

    // El mapa muestra SOLO los puntos del reparto en ruta: los demás
    // destinatarios se ocultan para no estorbar al mensajero.
    setDestinatarios(lista);
    setPuntosVisibles(true);
    const puntos = lista.map((d) => [parseFloat(d.latitud), parseFloat(d.longitud)]);
    if (puntos.length === 0) {
      message.info('Ese reparto no tiene destinatarios con ubicación');
      return;
    }

    const puntoInicio = inicio ? [inicio.lat, inicio.lng] : puntos[0];
    const orden = rutaOptima(puntos, puntos.indexOf(puntoInicio) >= 0 ? puntos.indexOf(puntoInicio) : 0);
    // Forzar el destino de la ficha como última parada del recorrido
    if (idxHasta >= 0) {
      const pos = orden.indexOf(idxHasta);
      if (pos >= 0) {
        orden.splice(pos, 1);
        orden.push(idxHasta);
      }
    }
    // Mejora 2-opt opcional: acorta las giras de los repartos con muchas
    // paradas sin tocar la primera ni la última parada (nunca empeora)
    mejorar2Opt(puntos, orden);
    const linea = [puntoInicio, ...orden.map((i) => puntos[i])];

    let total = 0;
    for (let i = 0; i < linea.length - 1; i++) total += distanciaMetros(linea[i], linea[i + 1]);
    const distanciaKm = total / 1000;
    // a pie: ~4.5 km/h + 2 min por parada; en moto ~25 km/h
    const minutos = Math.round((distanciaKm / 4.5) * 60 + orden.length * 2);
    setInfoRuta({ distanciaKm: distanciaKm.toFixed(2), minutos, paradas: orden.length });
    // Listado de paradas en el MISMO orden en que se numeran los círculos
    // del mapa (ya con la mejora 2-opt aplicada)
    setParadasRuta(orden.map((idx) => lista[idx]));

    L.polyline(linea, {
      color: MARCA.coral, weight: 4, opacity: 0.85, dashArray: '8 6',
    }).addTo(capa);
    // círculos numerados en cada parada
    orden.forEach((idx, posicion) => {
      L.circleMarker(puntos[idx], {
        radius: 9, color: '#fff', weight: 2, fillColor: MARCA.azulStereo, fillOpacity: 1,
      }).addTo(capa).bindTooltip(`${posicion + 1}`, { permanent: true, direction: 'center' });
    });

    // Ruta por reparto: zoom FIJO 16 para todos los repartos, centrado en la ruta
    map.setView(L.latLngBounds(linea).getCenter(), 16);
    guardarVistaAhora();
  }, [guardarVistaAhora]);

  // 🧭 «Trazar ruta hasta aquí» (botón de la ficha/popup del mapa): traza
  // la ruta óptima del reparto del destinatario (vecino más cercano desde
  // el GPS si está activo) terminando SIEMPRE en ese destinatario.
  const trazarRutaHasta = useCallback((dest) => {
    if (!dest) return;
    if (isNaN(parseFloat(dest.latitud)) || isNaN(parseFloat(dest.longitud))) {
      message.error('Ese destinatario no tiene ubicación marcada');
      return;
    }
    trazarRuta(dest.reparto || 'SIN_REPARTO', dest);
  }, [trazarRuta]);

  // Clics en los códigos y en «Trazar ruta hasta aquí» dentro de los
  // POPUPS de Leaflet (delegación en document): las etiquetas
  // <a data-modulo data-id> abren el detalle correspondiente y
  // <a data-ruta-dest data-id> traza la ruta terminando en ese punto.
  // (definido DESPUÉS de trazarRutaHasta para evitar la zona muerta temporal)
  useEffect(() => {
    const onClick = (e) => {
      const a = e.target.closest('a[data-modulo]');
      if (a) {
        e.preventDefault();
        const modulo = a.getAttribute('data-modulo');
        const id = Number(a.getAttribute('data-id'));
        if (modulo === 'paquete') verDetallePaquete({ id });
        else if (modulo === 'remesa') verDetalleRemesa({ id });
        else if (modulo === 'combo') verDetalleCombo({ id });
        return;
      }
      const rb = e.target.closest('a[data-ruta-dest]');
      if (rb) {
        e.preventDefault();
        const id = Number(rb.getAttribute('data-ruta-dest'));
        const dest = pendientesRef.current.find((x) => x.id === id)
          || todosRef.current.find((x) => x.id === id);
        if (dest) trazarRutaHasta(dest);
      }
    };
    document.addEventListener('click', onClick);
    return () => document.removeEventListener('click', onClick);
  }, [verDetallePaquete, verDetalleRemesa, verDetalleCombo, trazarRutaHasta]);

  // ================= GPS en tiempo real =================
  const alternarGPS = () => {
    const map = mapRef.current;
    if (!map) return;
    if (gpsActivo) {
      if (watchIdRef.current) navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
      if (marcadorGPXRef.current) { map.removeLayer(marcadorGPXRef.current); marcadorGPXRef.current = null; }
      if (lineaGPXRef.current) { map.removeLayer(lineaGPXRef.current); lineaGPXRef.current = null; }
      setGpsActivo(false);
      setVelocidad(null);
      return;
    }
    if (!navigator.geolocation) {
      message.error('Este dispositivo no soporta geolocalización');
      return;
    }
    setGpsActivo(true);
    watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        const { latitude, longitude, speed } = pos.coords;
        const latlng = [latitude, longitude];
        if (!marcadorGPXRef.current) {
          marcadorGPXRef.current = L.circleMarker(latlng, {
            radius: 10, color: '#fff', weight: 3,
            fillColor: MARCA.turquesa, fillOpacity: 1,
          }).addTo(map).bindTooltip('Tú', { permanent: true, direction: 'center' });
          map.setView(latlng, 16);
        } else {
          marcadorGPXRef.current.setLatLng(latlng);
          // estela del recorrido recorrido en vivo
          if (!lineaGPXRef.current) {
            lineaGPXRef.current = L.polyline([latlng], {
              color: MARCA.turquesa, weight: 3, opacity: 0.7,
            }).addTo(map);
          } else {
            lineaGPXRef.current.addLatLng(latlng);
          }
        }
        // velocidad en km/h (speed viene en m/s)
        setVelocidad(speed != null ? Math.max(0, speed * 3.6) : 0);
      },
      (err) => {
        message.error(`GPS: ${err.message}`);
        setGpsActivo(false);
      },
      { enableHighAccuracy: true, maximumAge: 1000 }
    );
  };

  // Alternar entre "solo pendientes" y "todos los destinatarios".
  // Si hay una ruta activa, primero se quita y luego se aplica el modo.
  const alternarTodos = () => {
    const nuevo = !mostrarTodos;
    setMostrarTodos(nuevo);
    mostrarTodosRef.current = nuevo;
    if (repartoRuta) {
      trazarRuta(null);
      return;
    }
    setDestinatarios(nuevo ? todosRef.current : pendientesRef.current);
    guardarVistaAhora();
  };

  const irAMiUbicacion = () => {
    if (!marcadorGPXRef.current) {
      alternarGPS();
      setTimeout(() => {
        if (marcadorGPXRef.current) mapRef.current?.setView(marcadorGPXRef.current.getLatLng(), 17);
      }, 2500);
    } else {
      mapRef.current.setView(marcadorGPXRef.current.getLatLng(), 17);
    }
  };

  // ================= corrección de ubicación =================
  const abrirEdicionUbicacion = (d) => {
    setSeleccionado(d);
    setCoordsEdit(null);
    setModalUbicacionAbierto(true);
  };

  const guardarUbicacionDestinatario = async () => {
    if (!seleccionado || !coordsEdit) return;
    setGuardandoUbicacion(true);
    const nombre = seleccionado.nombre_completo;
    try {
      await updateDestinatario(seleccionado.id, {
        latitud: parseFloat(coordsEdit.lat),
        longitud: parseFloat(coordsEdit.lng),
      });
      const actualizado = {
        ...seleccionado,
        latitud: String(parseFloat(coordsEdit.lat)),
        longitud: String(parseFloat(coordsEdit.lng)),
      };
      // Cerrar primero: los avisos estáticos de antd v6 pueden fallar y no
      // debe impedir el cierre del modal
      setModalUbicacionAbierto(false);
      setCoordsEdit(null);
      setSeleccionado(actualizado);
      setPendientes((lista) => lista.map((d) => (d.id === actualizado.id ? actualizado : d)));
      setDestinatarios((lista) => lista.map((d) => (d.id === actualizado.id ? actualizado : d)));
      todosRef.current = todosRef.current.map((d) => (d.id === actualizado.id ? actualizado : d));
      try { message.success(`Ubicación de ${nombre} actualizada`); } catch (e) { /* noop */ }
    } catch (err) {
      console.error(err);
      setModalUbicacionAbierto(false);
      try { message.error(err?.response?.data?.error || 'No se pudo actualizar la ubicación'); } catch (e) { /* noop */ }
    } finally {
      setGuardandoUbicacion(false);
    }
  };

  const telefonosSel = seleccionado
    ? [seleccionado.telefono, seleccionado.telefono2].filter(Boolean)
    : [];

  return (
    <div style={{ padding: 24, minHeight: '100vh' }}>
      <EncabezadoPagina
        icono="🗺️"
        titulo="Mapa de Destinatarios"
        subtitulo="Capa offline de Holguín · rutas por reparto · GPS en tiempo real · funciona sin internet"
      />

      {/* BARRA DE HERRAMIENTAS flotante sobre el mapa */}
      <div style={{
        position: 'relative',
        borderRadius: 12,
        overflow: 'hidden',
        border: '1px solid #d9d9d9',
        boxShadow: '0 4px 14px rgba(11,34,57,0.12)',
      }}>
        <div ref={containerRef} style={{ height: 'calc(100vh - 235px)', minHeight: 480, width: '100%', zIndex: 0 }} />

        {/* Barra superior: buscador + controles */}
        <div style={{
          position: 'absolute', top: 10, left: 60, right: 10, zIndex: 500,
          display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center',
        }}>
          <Button
            type="primary"
            icon={<SearchOutlined />}
            onClick={() => setBuscadorAbierto(true)}
            style={{ boxShadow: '0 3px 10px rgba(11,34,57,0.3)' }}
          >
            Buscar destinatario o cliente
          </Button>

          <Tooltip title={puntosVisibles ? 'Ocultar los puntos de los destinatarios' : 'Mostrar los puntos de los destinatarios'}>
            <Button
              icon={puntosVisibles ? <EyeInvisibleOutlined /> : <EyeOutlined />}
              onClick={() => setPuntosVisibles(v => !v)}
            >
              {puntosVisibles ? 'Ocultar puntos' : 'Mostrar puntos'}
            </Button>
          </Tooltip>

          <Tooltip title={mostrarTodos
            ? 'Volver a mostrar solo los destinatarios con paquetes pendientes de entrega'
            : 'Mostrar también los destinatarios sin paquetes pendientes'}>
            <Button
              icon={<GlobalOutlined />}
              type={mostrarTodos ? 'primary' : 'default'}
              onClick={alternarTodos}
            >
              {mostrarTodos ? 'Ver solo pendientes' : 'Mostrar todos los destinatarios'}
            </Button>
          </Tooltip>

          <Tooltip title="Posición GPS en tiempo real (con velocidad)">
            <Button
              icon={<AimOutlined />}
              type={gpsActivo ? 'primary' : 'default'}
              onClick={irAMiUbicacion}
              style={gpsActivo ? { backgroundColor: MARCA.turquesa, borderColor: MARCA.turquesa } : undefined}
            >
              Mi ubicación
            </Button>
          </Tooltip>

          <Button
            icon={<NodeIndexOutlined />}
            danger={!!repartoRuta}
            onClick={() => trazarRuta(repartoRuta ? null : (repartos[0]?.codigo || null))}
          >
            {repartoRuta ? 'Quitar ruta' : 'Trazar ruta'}
          </Button>

          <Select
            placeholder="Ruta por reparto…"
            style={{ minWidth: 190 }}
            allowClear
            value={repartoRuta}
            onChange={(v) => trazarRuta(v || null)}
            options={repartos.map(r => ({ value: r.codigo, label: `${r.nombre} (${r.n})` }))}
          />

          {gpsActivo && velocidad != null && (
            <Tag icon={<ThunderboltOutlined />} color="processing" style={{ fontSize: 13, padding: '4px 10px' }}>
              {velocidad.toFixed(1)} km/h
            </Tag>
          )}
          {infoRuta && (
            <Tag color="volcano" style={{ fontSize: 13, padding: '4px 10px' }}>
              🛣 {infoRuta.distanciaKm} km · ⏱ ~{infoRuta.minutos} min · 📦 {infoRuta.paradas} paradas
            </Tag>
          )}
          {cargando && <Spin size="small" />}
        </div>

        {/* LEYENDA del mapa: zoom actual y puntos visibles */}
        <div style={{
          position: 'absolute', bottom: 12, left: 12, zIndex: 500,
          background: 'rgba(255,255,255,0.94)',
          border: '1px solid #d9d9d9', borderRadius: 8,
          padding: '6px 12px', fontSize: 12, color: '#333',
          boxShadow: '0 3px 10px rgba(11,34,57,0.18)',
          lineHeight: 1.6,
        }}>
          <div style={{ fontWeight: 700, marginBottom: 4 }}>Leyenda</div>
          <div>🔍 Zoom actual: <strong>{zoomActual}</strong> · 📍 {filtrados.length} destinatario(s) visible(s)</div>
          <div>🧾 {totalesPendientes.total} entregas pendientes · 📦 {totalesPendientes.paquete} · 💵 {totalesPendientes.remesa} · 🎁 {totalesPendientes.combo}</div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 2 }}>
            {Object.entries(MODULO_PIN).map(([clave, info]) => (
              <span key={clave} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <span style={{
                  width: 12, height: 12, borderRadius: '50%', background: info.color,
                  display: 'inline-block', border: '1px solid #fff',
                  boxShadow: '0 0 0 1px rgba(11,34,57,0.25)',
                }} />
                {info.emoji} {info.etiqueta}
              </span>
            ))}
            {/* Los pines «Varios módulos» y «Sin pendientes» (gotas blancas)
                siguen existiendo en el mapa, pero YA NO se listan en la
                leyenda: solo importan los colores por módulo. */}
          </div>
        </div>
      </div>

      {/* LISTADO DE PARADAS de la ruta trazada: en orden de visita con el
          mismo número que los círculos del mapa, con código y teléfono.
          Clic en la fila → ficha del destinatario; clic en un código →
          detalle del paquete, la remesa u orden de combo. */}
      {paradasRuta.length > 0 && (
        <Card
          size="small"
          style={{ marginTop: 12, borderRadius: 12 }}
          title={
            <Space wrap>
              <NodeIndexOutlined />
              <span>Paradas de la ruta{repartoRuta ? ` — ${repartoRuta}` : ''}</span>
              <Tag color="volcano">{paradasRuta.length} paradas</Tag>
              {infoRuta && (
                <span style={{ fontSize: 12, color: '#666', fontWeight: 400 }}>
                  🛣 {infoRuta.distanciaKm} km · ⏱ ~{infoRuta.minutos} min
                </span>
              )}
            </Space>
          }
          extra={
            <Button size="small" danger icon={<CloseOutlined />} onClick={() => trazarRuta(null)}>
              Quitar ruta
            </Button>
          }
        >
          <div style={{ maxHeight: 240, overflowY: 'auto' }}>
            {paradasRuta.map((d, i) => {
              const telefonos = [d.telefono, d.telefono2].filter(Boolean);
              return (
                <div
                  key={`${d.id}-${i}`}
                  onClick={() => { setSeleccionado(d); setBuscadorAbierto(false); }}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 12,
                    padding: '8px 6px', cursor: 'pointer',
                    borderBottom: '1px solid #f0f0f0',
                    background: seleccionado?.id === d.id ? '#e6fffb' : 'transparent',
                  }}
                  onMouseEnter={(e) => { if (seleccionado?.id !== d.id) e.currentTarget.style.background = '#fafafa'; }}
                  onMouseLeave={(e) => { if (seleccionado?.id !== d.id) e.currentTarget.style.background = 'transparent'; }}
                >
                  <span style={{
                    width: 22, height: 22, borderRadius: '50%', flexShrink: 0,
                    background: MARCA.azulStereo, color: '#fff',
                    display: 'inline-flex', alignItems: 'center',
                    justifyContent: 'center', fontSize: 12, fontWeight: 700,
                  }}>{i + 1}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <strong style={{ fontSize: 13 }}>{d.nombre_completo}</strong>
                    <div style={{ fontSize: 12, color: '#888' }}>
                      <EnvironmentOutlined /> {d.domicilio_exacto || '—'}
                    </div>
                    <div style={{ fontSize: 12 }}>
                      <PhoneOutlined />
                      {telefonos.length
                        ? telefonos.map((t) => (
                          <a
                            key={t}
                            href={`tel:${t.replace(/\s/g, '')}`}
                            onClick={(e) => e.stopPropagation()}
                            style={{ marginLeft: 6, fontWeight: 600 }}
                          >{t}</a>
                        ))
                        : <span style={{ color: '#888', marginLeft: 6 }}>sin teléfono</span>}
                    </div>
                  </div>
                  <CodigosPendientes
                    d={d}
                    onVerPaquete={verDetallePaquete}
                    onVerRemesa={verDetalleRemesa}
                    onVerCombo={verDetalleCombo}
                  />
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* FICHA COMPACTA del destinatario (bajo el mapa) */}
      {seleccionado && (
        <div style={{
          marginTop: 12,
          background: '#fff',
          borderRadius: 12,
          padding: '12px 18px',
          border: `1px solid ${MARCA.turquesa}`,
          boxShadow: '0 3px 12px rgba(11,34,57,0.10)',
          display: 'flex',
          gap: 18,
          alignItems: 'center',
          flexWrap: 'wrap',
        }}>
          <UserOutlined style={{ fontSize: 26, color: MARCA.azulStereo }} />
          <div style={{ minWidth: 200 }}>
            <strong style={{ fontSize: 15 }}>{seleccionado.nombre_completo}</strong>
            <div><Text type="secondary" style={{ fontSize: 12 }}>
              <HomeOutlined /> {seleccionado.domicilio_exacto || '—'}
            </Text></div>
          </div>
          <div>
            {/* Resumen de pendientes por módulo con cantidades reales (el
                endpoint con_pendientes envía *_pendientes). En «Mostrar todos»
                no hay datos de pendientes → se muestra «—». */}
            <Text type="secondary" style={{ fontSize: 12 }}><AimOutlined /> Pendientes</Text>
            <div style={{ fontSize: 13 }}>
              {Array.isArray(seleccionado.modulos) ? (
                <span style={{ fontWeight: 600 }}>
                  <Tooltip title="Paquetes por entregar (en Cuba)">
                    <span style={{ color: MARCA.ambar, cursor: 'default' }}>📦 {seleccionado.paquetes_pendientes || 0}</span>
                  </Tooltip>
                  {' · '}
                  <Tooltip title="Remesas por entregar (pagadas)">
                    <span style={{ color: MARCA.turquesa, cursor: 'default' }}>💵 {seleccionado.remesas_pendientes || 0}</span>
                  </Tooltip>
                  {' · '}
                  <Tooltip title="Combos por entregar">
                    <span style={{ color: MARCA.coral, cursor: 'default' }}>🎁 {seleccionado.combos_pendientes || 0}</span>
                  </Tooltip>
                </span>
              ) : (
                <Text type="secondary">—</Text>
              )}
            </div>
            <CodigosPendientes
              d={seleccionado}
              onVerPaquete={verDetallePaquete}
              onVerRemesa={verDetalleRemesa}
              onVerCombo={verDetalleCombo}
            />
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}><PhoneOutlined /> Teléfonos</Text>
            <div>
              {telefonosSel.length
                ? telefonosSel.map(t => (
                  <a key={t} href={`tel:${t.replace(/\s/g, '')}`} style={{ marginRight: 14, fontWeight: 600 }}>
                    <PhoneOutlined /> {t}
                  </a>
                ))
                : <Text type="secondary">sin teléfono</Text>}
            </div>
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}><IdcardOutlined /> CI</Text>
            <div>{seleccionado.ci || '—'}</div>
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}><GlobalOutlined /> Reparto</Text>
            <div>{seleccionado.reparto_display || seleccionado.reparto || '—'}</div>
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}><UserOutlined /> Cliente</Text>
            <div>{seleccionado.cliente_nombre || '—'}</div>
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}><EnvironmentOutlined /> Coordenadas</Text>
            <div>{seleccionado.latitud}, {seleccionado.longitud}</div>
          </div>
          <Space style={{ marginLeft: 'auto' }}>
            {seleccionado.latitud && (
              <Button
                size="small"
                icon={<EditOutlined />}
                onClick={() => { setCoordsEdit(null); setModalUbicacionAbierto(true); }}
              >
                Editar ubicación
              </Button>
            )}
            {seleccionado.latitud && (
              <Button
                size="small"
                icon={<SendOutlined />}
                onClick={() => window.open(`geo:${seleccionado.latitud},${seleccionado.longitud}`, '_blank')}
              >
                GPS del móvil
              </Button>
            )}
            <Button size="small" icon={<CloseOutlined />} onClick={() => setSeleccionado(null)} />
          </Space>
        </div>
      )}

      {/* LISTA DE PENDIENTES DE ENTREGA (bajo el mapa) con corrección de
          ubicación: cada fila centra el mapa en el punto y permite editar su
          ubicación si no es exacta. */}
      <Card
        size="small"
        style={{ marginTop: 12, borderRadius: 12 }}
        title={
          <Space wrap>
            <EnvironmentOutlined />
            <span>Destinatarios pendientes de entrega (paquetes, remesas y combos)</span>
            <Tag color="processing">{pendientes.length}</Tag>
            <Tooltip title="Destinatarios con pendientes por módulo (un destinatario puede tener pendientes de varios módulos)">
              <span style={{ fontSize: 12, color: '#666', cursor: 'default' }}>
                👥 📦 {conteoModulos.paquete} · 💵 {conteoModulos.remesa} · 🎁 {conteoModulos.combo}
              </span>
            </Tooltip>
            <Tooltip title="Total de ENTREGAS pendientes por módulo, sumando los pendientes de cada destinatario (paquetes_pendientes + remesas_pendientes + combos_pendientes)">
              <span style={{ fontSize: 12, fontWeight: 600, color: MARCA.azulStereo, cursor: 'default' }}>
                📦 {totalesPendientes.paquete} · 💵 {totalesPendientes.remesa} · 🎁 {totalesPendientes.combo}
                &nbsp; = {totalesPendientes.total} entregas pendientes
              </span>
            </Tooltip>
            {repartoFiltro && (
              <Tag color="geekblue" closable onClose={() => setRepartoFiltro(null)}>
                {nombreRepartoFiltro || repartoFiltro}
              </Tag>
            )}
          </Space>
        }
        extra={
          <Select
            size="small"
            placeholder="Filtrar por reparto…"
            allowClear
            style={{ minWidth: 180 }}
            value={repartoFiltro ?? undefined}
            onChange={(v) => { setRepartoFiltro(v || null); guardarVistaAhora(); }}
            options={repartos.map(r => ({ value: r.codigo, label: `${r.nombre} (${r.n})` }))}
          />
        }
      >
        {pendientesLista.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={pendientes.length === 0
              ? 'No hay destinatarios con pendientes de entrega'
              : 'Sin pendientes en ese reparto'}
            style={{ margin: '16px 0' }}
          />
        ) : (
          <div style={{ maxHeight: 260, overflowY: 'auto' }}>
            {pendientesLista.map((d) => {
              const conCoords = !isNaN(parseFloat(d.latitud)) && !isNaN(parseFloat(d.longitud));
              return (
                <div
                  key={d.id}
                  onClick={() => { setSeleccionado(d); setBuscadorAbierto(false); }}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 12,
                    padding: '8px 6px', cursor: 'pointer',
                    borderBottom: '1px solid #f0f0f0',
                    background: seleccionado?.id === d.id ? '#e6fffb' : 'transparent',
                  }}
                  onMouseEnter={(e) => { if (seleccionado?.id !== d.id) e.currentTarget.style.background = '#fafafa'; }}
                  onMouseLeave={(e) => { if (seleccionado?.id !== d.id) e.currentTarget.style.background = 'transparent'; }}
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <strong style={{ fontSize: 13 }}>{d.nombre_completo}</strong>
                    {(d.modulos || []).length > 0 && (
                      <span style={{ marginLeft: 6, display: 'inline-flex', gap: 4 }}>
                        {(d.modulos || []).map((mo) => MODULO_PIN[mo] && (
                          <Tooltip key={mo} title={MODULO_PIN[mo].etiqueta}>
                            <span style={{
                              fontSize: 11, padding: '0 6px', borderRadius: 8,
                              color: '#fff', background: MODULO_PIN[mo].color,
                            }}>{MODULO_PIN[mo].emoji}</span>
                          </Tooltip>
                        ))}
                      </span>
                    )}
                    <div style={{ fontSize: 12, color: '#888' }}>
                      <EnvironmentOutlined /> {d.domicilio_exacto || '—'}
                    </div>
                    <div style={{ fontSize: 12, color: '#888' }}>
                      <PhoneOutlined /> {[d.telefono, d.telefono2].filter(Boolean).join(' / ') || 'sin teléfono'}
                      {' · '}<UserOutlined /> {d.cliente_nombre || '—'}
                    </div>
                  </div>
                  <CodigosPendientes
                    d={d}
                    onVerPaquete={verDetallePaquete}
                    onVerRemesa={verDetalleRemesa}
                    onVerCombo={verDetalleCombo}
                  />
                  {d.reparto_display && <Tag color="geekblue" style={{ marginRight: 0 }}>{d.reparto_display}</Tag>}
                  {conCoords && (
                    <Tooltip title="Ver / corregir la ubicación en el mapa">
                      <Button
                        size="small"
                        icon={<EditOutlined />}
                        onClick={(e) => { e.stopPropagation(); abrirEdicionUbicacion(d); }}
                      />
                    </Tooltip>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* MODAL: ver / corregir la ubicación del destinatario pendiente */}
      <Modal
        title={`🗺️ Ubicación — ${seleccionado?.nombre_completo || ''}`}
        open={modalUbicacionAbierto}
        onCancel={() => { setModalUbicacionAbierto(false); setCoordsEdit(null); }}
        footer={[
          <Button key="cerrar" onClick={() => { setModalUbicacionAbierto(false); setCoordsEdit(null); }}>
            Cerrar
          </Button>,
          <Button
            key="gps" icon={<EnvironmentOutlined />}
            disabled={!!coordsEdit}
            onClick={() => window.open(`geo:${seleccionado?.latitud},${seleccionado?.longitud}`, '_blank')}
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
        ]}
        width={720}
      >
        {seleccionado && (
          <>
            <MapaUbicacion
              latitud={coordsEdit?.lat ?? seleccionado.latitud}
              longitud={coordsEdit?.lng ?? seleccionado.longitud}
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

      {/* CAPA DE BÚSQUEDA (Drawer) */}
      <Drawer
        title={
          <Input
            autoFocus
            placeholder="Buscar por destinatario, cliente, CI, teléfono o dirección…"
            prefix={<SearchOutlined style={{ color: '#999' }} />}
            allowClear
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            size="large"
          />
        }
        placement="right"
        width={420}
        open={buscadorAbierto}
        onClose={() => setBuscadorAbierto(false)}
        styles={{ body: { padding: '8px 0' } }}
      >
        {filtrados.length === 0 ? (
          <Empty
            description={destinatarios.length === 0
              ? (mostrarTodos ? 'No hay destinatarios con ubicación' : 'No hay destinatarios con pendientes')
              : 'Sin resultados'}
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            style={{ marginTop: 60 }}
          />
        ) : (
          <div style={{ maxHeight: '100%', overflowY: 'auto' }}>
            {filtrados.map((d) => (
              <div
                key={d.id}
                onClick={() => { setSeleccionado(d); setBuscadorAbierto(false); }}
                style={{
                  padding: '10px 18px',
                  cursor: 'pointer',
                  borderBottom: '1px solid #f0f0f0',
                  background: seleccionado?.id === d.id ? '#e6fffb' : 'transparent',
                }}
                onMouseEnter={(e) => { if (seleccionado?.id !== d.id) e.currentTarget.style.background = '#fafafa'; }}
                onMouseLeave={(e) => { if (seleccionado?.id !== d.id) e.currentTarget.style.background = 'transparent'; }}
              >
                <strong style={{ fontSize: 13 }}>{d.nombre_completo}</strong>
                <div style={{ fontSize: 12, color: '#888' }}>
                  <EnvironmentOutlined /> {d.domicilio_exacto}
                </div>
                <div style={{ fontSize: 12, color: '#888' }}>
                  <PhoneOutlined /> {[d.telefono, d.telefono2].filter(Boolean).join(' / ') || 'sin teléfono'}
                  {' · '}<UserOutlined /> {d.cliente_nombre || '—'}
                </div>
                <CodigosPendientes
                  d={d}
                  onVerPaquete={verDetallePaquete}
                  onVerRemesa={verDetalleRemesa}
                  onVerCombo={verDetalleCombo}
                />
                {d.reparto_display && <Tag color="geekblue" style={{ marginTop: 4 }}>{d.reparto_display}</Tag>}
              </div>
            ))}
          </div>
        )}
      </Drawer>

      {/* DETALLE DEL PAQUETE (código clicable del mapa) */}
      <Modal
        title={`📦 Paquete ${paqueteDetalle?.codigo_seguimiento || ''}`}
        open={!!paqueteDetalle}
        onCancel={() => setPaqueteDetalle(null)}
        footer={<Button onClick={() => setPaqueteDetalle(null)}>Cerrar</Button>}
      >
        {paqueteDetalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color="blue">{paqueteDetalle.estado_display || paqueteDetalle.estado}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Cliente">{paqueteDetalle.cliente?.nombre_completo || '—'}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{paqueteDetalle.destinatario?.nombre_completo || '—'}</Descriptions.Item>
            <Descriptions.Item label="Domicilio">
              {paqueteDetalle.destinatario?.domicilio_exacto || '—'}
              {paqueteDetalle.destinatario?.reparto_display
                ? ` · ${paqueteDetalle.destinatario.reparto_display}` : ''}
            </Descriptions.Item>
            {paqueteDetalle.descripcion && (
              <Descriptions.Item label="Contenido">
                <DescripcionProductos descripcion={paqueteDetalle.descripcion} />
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>

      {/* DETALLE DE LA REMESA (código clicable del mapa) */}
      <Modal
        title={`💵 Remesa ${remesaDetalle?.codigo || ''}`}
        open={!!remesaDetalle}
        onCancel={() => setRemesaDetalle(null)}
        footer={<Button onClick={() => setRemesaDetalle(null)}>Cerrar</Button>}
      >
        {remesaDetalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_REMESA[remesaDetalle.estado] || 'default'}>
                {remesaDetalle.estado_display || remesaDetalle.estado}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Cliente">{remesaDetalle.cliente?.nombre_completo || '—'}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{remesaDetalle.destinatario?.nombre_completo || '—'}</Descriptions.Item>
            <Descriptions.Item label="Monto">${Number(remesaDetalle.monto_usd || 0).toFixed(2)}</Descriptions.Item>
            {remesaDetalle.moneda_entrega === 'mn' && remesaDetalle.monto_entregado_mn && (
              <Descriptions.Item label="Entrega en MN">
                <strong>{Number(remesaDetalle.monto_entregado_mn).toLocaleString('es-ES')} CUP</strong>
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>

      {/* DETALLE DE LA ORDEN DE COMBO (código clicable del mapa) */}
      <Modal
        title={`🎁 Combo ${comboDetalle?.combo?.nombre_display || comboDetalle?.combo?.nombre || ''} (${comboDetalle?.codigo || ''})`}
        open={!!comboDetalle}
        onCancel={() => setComboDetalle(null)}
        footer={<Button onClick={() => setComboDetalle(null)}>Cerrar</Button>}
      >
        {comboDetalle && (
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_COMBO[comboDetalle.estado] || 'default'}>
                {comboDetalle.estado_display || comboDetalle.estado}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Cliente">{comboDetalle.cliente?.nombre_completo || '—'}</Descriptions.Item>
            <Descriptions.Item label="Destinatario">{comboDetalle.destinatario?.nombre_completo || '—'}</Descriptions.Item>
            {comboDetalle.combo?.items?.length > 0 && (
              <Descriptions.Item label="Productos">
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {comboDetalle.combo.items.map((i) => (
                    <span key={i.id ?? i.nombre}>
                      {i.cantidad} {i.unidad === 'u' ? '' : `${(i.unidad_display || i.unidad).split(' (')[0]} de `}{i.nombre}
                    </span>
                  ))}
                </div>
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>
    </div>
  );
};

export default MapaDestinatariosPage;
