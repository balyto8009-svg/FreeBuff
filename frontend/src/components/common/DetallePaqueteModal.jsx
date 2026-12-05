/**
 * frontend/src/components/common/DetallePaqueteModal.jsx
 * Ubicación: Miami305/frontend/src/components/common/DetallePaqueteModal.jsx
 *
 * DESCRIPCIÓN:
 * Detalle reutilizable de un paquete. Exporta:
 *   - DescripcionProductos : formatea la descripción del paquete con el MISMO
 *     diseño que los productos (encabezado de categoría + artículos indentados).
 *   - ProductosAgrupados : agrupa los productos CLASIFICADOS por categoría
 *     (encabezado «Categoría - X Lb:» + artículos indentados). Es lo que se usa
 *     en el detalle para que los productos aparezcan clasificados.
 *   - CodigoPaquete : código de paquete clicable (PKG-2026-0004) que abre el
 *     detalle. Se usa en cualquier tabla donde aparezca un código.
 *   - DetallePaqueteModal (default) : el modal en sí.
 */
import { useEffect, useState } from 'react';
import { Button, Descriptions, Modal, Spin, Tag, Tooltip, Typography } from 'antd';
import { getPaquete } from '../../api/apiService';
import { formatearLb } from '../../utils/peso';

const { Text } = Typography;

const COLOR_ESTADO = {
  recibido: 'blue',
  consolidado: 'purple',
  en_transito: 'orange',
  en_cuba: 'cyan',
  entregado: 'green',
};

/**
 * Convierte la descripción del paquete en grupos { nombre, items }.
 * Reconoce los formatos reales que guarda el sistema:
 *   - "[Categoría - X Lb]: artículos" (paquetes creados en la web)
 *   - "Categoría:" en su propia línea
 *   - "A; B; C" en una línea (facturas viejas importadas)
 *   - una línea por artículo
 */
export const parsearDescripcion = (descripcion) => {
  const texto = (descripcion || '').toString().replace(/\r\n/g, '\n').trim();
  if (!texto) return [];

  const grupos = [];
  let actual = null;

  const nuevoGrupo = (nombre) => {
    actual = { nombre: nombre || null, items: [] };
    grupos.push(actual);
  };
  const empujar = (item) => {
    const limpio = (item || '').trim();
    if (!limpio) return;
    if (!actual) nuevoGrupo(null);
    actual.items.push(limpio);
  };

  texto.split('\n').forEach((linea) => {
    const l = linea.trim();
    if (!l) return;

    // "[Categoría - X Lb]: artículos"
    const m = l.match(/^\[(.+?)\]\s*:?\s*(.*)$/);
    if (m) {
      nuevoGrupo(m[1].trim());
      (m[2] || '').split(';').forEach(empujar);
      return;
    }
    // "Categoría - X Lb:" / "Categoría:"
    if (/:\s*$/.test(l)) {
      nuevoGrupo(l.replace(/[:\s]+$/, '').trim());
      return;
    }
    // Lista simple separada por ';' (facturas del sistema antiguo)
    if (l.includes(';')) {
      l.split(';').forEach(empujar);
      return;
    }
    empujar(l);
  });

  // Se descartan los encabezados que quedaron sin artículos
  return grupos.filter((g) => g.items.length > 0);
};

/** Descripción formateada igual que los productos del paquete. */
export const DescripcionProductos = ({ descripcion }) => {
  const grupos = parsearDescripcion(descripcion);
  if (!grupos.length) {
    return <Text type="secondary" style={{ fontSize: 12 }}>Sin descripción de contenido</Text>;
  }
  return (
    <>
      {grupos.map((g, gi) => (
        <div key={`${g.nombre || 'contenido'}-${gi}`} style={{ marginBottom: 12 }}>
          <div style={{
            background: '#e6f7ff',
            borderLeft: '3px solid #1677ff',
            borderRadius: 4,
            padding: '4px 10px',
          }}>
            <Text strong style={{ fontSize: 13 }}>
              {g.nombre || 'Contenido del paquete'}:
            </Text>
          </div>
          {g.items.map((it, i) => (
            <div key={`${it}-${i}`} style={{ paddingLeft: 22, marginTop: 4 }}>
              <Text style={{ fontSize: 13 }}>• {it}</Text>
            </div>
          ))}
        </div>
      ))}
    </>
  );
};

/**
 * Agrupa los productos CLASIFICADOS por categoría con el diseño pedido:
 *
 *   Alimentos - 3 Lb:
 *       1 Paquete de arroz
 *       2 Queso gouda
 *
 * El encabezado (categoría + peso) sale del desglose que envía el backend;
 * los artículos se indentan debajo. Un producto cuya categoría no esté en el
 * desglose se agrupa igualmente por el nombre de su categoría.
 */
export const agruparProductos = (productos, desglose) => {
  const grupos = [];
  const porNombre = {};
  (desglose || []).forEach((c) => {
    const clave = (c.nombre || '').toLowerCase();
    if (!clave) return;
    porNombre[clave] = { nombre: c.nombre, peso_kg: c.peso_kg, items: [] };
    grupos.push(porNombre[clave]);
  });

  const sinCategoria = [];
  (productos || []).forEach((p) => {
    const clave = (p.categoria || '').toLowerCase();
    if (!clave) { sinCategoria.push(p); return; }
    if (!porNombre[clave]) {
      porNombre[clave] = { nombre: p.categoria, peso_kg: null, items: [] };
      grupos.push(porNombre[clave]);
    }
    porNombre[clave].items.push(p);
  });

  if (sinCategoria.length) {
    grupos.push({ nombre: 'Sin categoría', peso_kg: null, items: sinCategoria });
  }
  return grupos.filter((g) => g.items.length > 0);
};

/**
 * Productos del paquete agrupados por categoría. Si el backend no trae
 * productos clasificados se cae a la descripción formateada (sin perder nada).
 */
export const ProductosAgrupados = ({ productos, categoriasDesglose, descripcion }) => {
  const grupos = agruparProductos(productos, categoriasDesglose);
  if (!grupos.length) {
    return <DescripcionProductos descripcion={descripcion} />;
  }
  return (
    <>
      {grupos.map((g, gi) => (
        <div key={`${g.nombre || 'contenido'}-${gi}`} style={{ marginBottom: 12 }}>
          <div style={{
            background: '#e6f7ff',
            borderLeft: '3px solid #1677ff',
            borderRadius: 4,
            padding: '4px 10px',
          }}>
            <Text strong style={{ fontSize: 13 }}>
              {g.nombre}{g.peso_kg != null ? ` - ${formatearLb(g.peso_kg)}` : ''}:
            </Text>
          </div>
          {g.items.map((p, i) => (
            <div key={`${p.nombre}-${i}`} style={{ paddingLeft: 22, marginTop: 4 }}>
              <Text style={{ fontSize: 13 }}>• {p.nombre}</Text>
            </div>
          ))}
        </div>
      ))}
    </>
  );
};

/** Modal de detalle de un paquete, cargado por su id. */
const DetallePaqueteModal = ({ paqueteId, codigo, open, onClose }) => {
  const [detalle, setDetalle] = useState(null);
  const [cargando, setCargando] = useState(false);

  useEffect(() => {
    if (!open || !paqueteId) return undefined;
    let activo = true;
    setCargando(true);
    setDetalle(null);
    getPaquete(paqueteId)
      .then((d) => { if (activo) setDetalle(d); })
      .catch(() => { if (activo) setDetalle(null); })
      .finally(() => { if (activo) setCargando(false); });
    return () => { activo = false; };
  }, [open, paqueteId]);

  return (
    <Modal
      title={`📦 Detalle ${codigo || detalle?.codigo_seguimiento || ''}`}
      open={open}
      onCancel={onClose}
      width={640}
      footer={[<Button key="cerrar" onClick={onClose}>Cerrar</Button>]}
    >
      {cargando && !detalle ? (
        <Spin />
      ) : detalle ? (
        <>
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Estado">
              <Tag color={COLOR_ESTADO[detalle.estado] || 'default'}>
                {detalle.estado_display || detalle.estado}
              </Tag>
              {detalle.codigo_bulto && <Tag color="geekblue">Bulto {detalle.codigo_bulto}</Tag>}
            </Descriptions.Item>
            <Descriptions.Item label="Cliente">
              {detalle.cliente?.nombre_completo || '—'}
            </Descriptions.Item>
            <Descriptions.Item label="Destinatario">
              {detalle.destinatario?.nombre_completo || '—'}
            </Descriptions.Item>
            <Descriptions.Item label="Dirección">
              {[
                detalle.destinatario?.domicilio_exacto,
                detalle.destinatario?.reparto_display,
                detalle.destinatario?.municipio_display,
                detalle.destinatario?.provincia_display,
              ].filter(Boolean).join(', ') || '—'}
            </Descriptions.Item>
            <Descriptions.Item label="Peso total">
              {formatearLb(detalle.peso_total_kg)}
            </Descriptions.Item>
            <Descriptions.Item label="Tarifa">
              ${Number(detalle.tarifa ?? 0).toFixed(2)}
            </Descriptions.Item>
          </Descriptions>

          <div style={{ marginTop: 14 }}>
            <Text strong style={{ fontSize: 13 }}>📦 Productos del paquete (por categoría)</Text>
            <div style={{ marginTop: 8 }}>
              <ProductosAgrupados
                productos={detalle.productos}
                categoriasDesglose={detalle.categorias_desglose}
                descripcion={detalle.descripcion}
              />
            </div>
          </div>
        </>
      ) : (
        <Text type="secondary">No se pudo cargar el detalle del paquete.</Text>
      )}
    </Modal>
  );
};

/**
 * Código clicable reutilizable: UN SOLO estilo para todos los códigos
 * (PKG, REM, ORD, BUL) de todas las tablas — botón link azul sin padding.
 * Es el único lugar donde se define el aspecto del código clicable
 * y el del TOOLTIP, unificado a DOS líneas en todas las páginas:
 *
 *   Cliente: María Pérez · Dest: Juan Pérez   ← lo que exista de los dos
 *   Estado: ✅ Entregado
 *
 * `cliente`, `destinatario` y `estado` (opcionales) alimentan esas dos
 * líneas. `titulo` queda como alternativa para entidades sin cliente ni
 * destinatario (p. ej. bultos: «IBERIA · 12 paquetes»), que ocupan la
 * línea 1 junto al estado. Sin ningún dato no hay Tooltip.
 */
export const CodigoClicable = ({ codigo, onClick, titulo, cliente, destinatario, estado }) => {
  if (!codigo) return <span>—</span>;
  const boton = (
    <Button type="link" size="small" style={{ padding: 0 }} onClick={onClick}>
      {codigo}
    </Button>
  );
  const identidad = [
    cliente && `Cliente: ${cliente}`,
    destinatario && `Dest: ${destinatario}`,
  ].filter(Boolean).join(' · ');
  const lineas = [identidad || titulo, estado && `Estado: ${estado}`].filter(Boolean);
  if (!lineas.length) return boton;
  return (
    <Tooltip title={<>{lineas.map((l, i) => <div key={i}>{l}</div>)}</>}>
      {boton}
    </Tooltip>
  );
};

/** Código de paquete clicable que abre su modal de detalle.
 *  Acepta cliente/destinatario/estado opcionales para mostrar el mismo
 *  tooltip unificado a dos líneas que CodigoClicable. */
export const CodigoPaquete = ({ id, codigo, cliente, destinatario, estado }) => {
  const [abierto, setAbierto] = useState(false);
  if (!codigo) return <span>—</span>;
  return (
    <>
      <CodigoClicable codigo={codigo} cliente={cliente}
        destinatario={destinatario} estado={estado}
        onClick={() => setAbierto(true)} />
      {abierto && (
        <DetallePaqueteModal
          paqueteId={id}
          codigo={codigo}
          open={abierto}
          onClose={() => setAbierto(false)}
        />
      )}
    </>
  );
};

export default DetallePaqueteModal;
