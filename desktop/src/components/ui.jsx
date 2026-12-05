import { IconAlerta, IconBuscar, IconCerrar } from './icons.jsx';

export function Panel({ titulo, extra, children, className = '', style }) {
  return (
    <section className={`panel ${className}`} style={style}>
      {(titulo || extra) && (
        <header className="panel-cab">
          {titulo && <h2>{titulo}</h2>}
          {extra && <div className="der">{extra}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Kpi({ etiqueta, valor, pie, color = 'var(--ambar)' }) {
  return (
    <div className="panel kpi" style={{ '--kpi-color': color }}>
      <div className="kpi-etiqueta">{etiqueta}</div>
      <div className="kpi-valor">{valor}</div>
      {pie && <div className="kpi-pie">{pie}</div>}
    </div>
  );
}

const TONOS = {
  recibido: 'neutro',
  en_transito: 'azul',
  en_cuba: 'violeta',
  en_reparto: 'ambar',
  entregado: 'verde',
  cancelado: 'rojo',
  solicitada: 'neutro',
  pagada: 'ambar',
  consolidada: 'azul',
  entregada_parcial: 'violeta',
  entregada: 'verde',
  cancelada: 'rojo',
  pendiente: 'neutro',
  consolidado: 'azul',
  en_curso: 'ambar',
  completado: 'verde',
  activo: 'verde',
  inactivo: 'neutro',
};

export function Chip({ estado, children }) {
  return <span className={`chip ${TONOS[estado] || 'neutro'}`}>{children}</span>;
}

export function Boton({ children, variante = '', className = '', ...props }) {
  return (
    <button className={`boton ${variante} ${className}`} {...props}>
      {children}
    </button>
  );
}

export function Buscador({ valor, onChange, placeholder = 'Buscar…' }) {
  return (
    <div className="buscador">
      <IconBuscar />
      <input
        value={valor}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        spellCheck={false}
      />
    </div>
  );
}

export function Campo({ label, children }) {
  return (
    <label className="campo">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function Tabla({ columnas, filas, vacio, onFila, clave = 'id' }) {
  if (!filas?.length) {
    return (
      <div className="vacio">
        <strong>{vacio?.titulo || 'Sin registros'}</strong>
        {vacio?.texto || 'No hay datos que mostrar con estos filtros.'}
      </div>
    );
  }
  return (
    <div className="tabla-envoltura">
      <table className="tabla">
        <thead>
          <tr>
            {columnas.map((c) => (
              <th key={c.clave} style={{ textAlign: c.alinear || 'left', width: c.ancho }}>
                {c.titulo}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {filas.map((fila) => (
            <tr
              key={fila[clave]}
              className={onFila ? 'clicable' : ''}
              onClick={onFila ? () => onFila(fila) : undefined}
            >
              {columnas.map((c) => (
                <td
                  key={c.clave}
                  className={`${c.clase || ''} ${c.alinear === 'right' ? 'num' : ''}`}
                  title={typeof c.titulo === 'string' ? undefined : undefined}
                >
                  {c.render ? c.render(fila) : (fila[c.clave] ?? '—')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Barras({ datos, color = 'var(--ambar)' }) {
  const max = Math.max(1, ...datos.map((d) => d.valor));
  return (
    <div className="barras">
      {datos.map((d) => (
        <div className="barra-fila" key={d.etiqueta}>
          <div className="barra-etiqueta" title={d.etiqueta}>{d.etiqueta}</div>
          <div className="barra-pista">
            <div
              className="barra-relleno"
              style={{ width: `${Math.max(2, (d.valor / max) * 100)}%`, background: d.color || color }}
            />
          </div>
          <div className="barra-valor">{d.texto ?? d.valor}</div>
        </div>
      ))}
    </div>
  );
}

export function Sparkline({ datos, color = 'var(--ambar)' }) {
  const max = Math.max(1, ...datos.map((d) => d.valor));
  return (
    <div className="spark">
      {datos.map((d) => (
        <div className="spark-col" key={d.etiqueta} title={`${d.etiqueta}: ${d.valor}`}>
          <div
            className="spark-barra"
            style={{ height: `${Math.max(4, (d.valor / max) * 100)}%`, background: color }}
          />
          <span className="spark-mes">{d.etiqueta}</span>
        </div>
      ))}
    </div>
  );
}

export function Modal({ titulo, children, onCerrar, pie }) {
  return (
    <div className="velo" onClick={onCerrar}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header className="modal-cab">
          <h3>{titulo}</h3>
          <button className="icono-boton" style={{ marginLeft: 'auto' }} onClick={onCerrar}>
            <IconCerrar />
          </button>
        </header>
        <div className="modal-cuerpo">{children}</div>
        {pie && <footer className="modal-pie">{pie}</footer>}
      </div>
    </div>
  );
}

export function Aviso({ children, tipo = 'ambar' }) {
  const color = tipo === 'error' ? 'var(--rojo)' : 'var(--ambar)';
  return (
    <div className="aviso" style={{ borderColor: color, color }}>
      <span style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}>
        <IconAlerta /> {children}
      </span>
    </div>
  );
}

export function FilaEstado({ k, v }) {
  return (
    <div className="fila-estado">
      <span className="k">{k}</span>
      <span className="v">{v}</span>
    </div>
  );
}

export function fecha(valor, { conHora = false } = {}) {
  if (!valor) return '—';
  const d = new Date(valor);
  if (Number.isNaN(d.getTime())) return String(valor).slice(0, 10);
  const base = d.toLocaleDateString('es-ES', { day: '2-digit', month: 'short', year: '2-digit' });
  return conHora ? `${base} ${d.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}` : base;
}

export function dinero(valor) {
  return `$${Number(valor || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function desde(valor) {
  if (!valor) return 'nunca';
  const ms = Date.now() - new Date(valor).getTime();
  if (Number.isNaN(ms)) return '—';
  const min = Math.round(ms / 60000);
  if (min < 1) return 'ahora mismo';
  if (min < 60) return `hace ${min} min`;
  const h = Math.round(min / 60);
  if (h < 24) return `hace ${h} h`;
  return `hace ${Math.round(h / 24)} d`;
}
