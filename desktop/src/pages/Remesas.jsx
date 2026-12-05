import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { listarRemesas } from '../lib/repo.js';
import { Boton, Chip, Kpi, Panel, Tabla, dinero, fecha } from '../components/ui.jsx';

const FILTROS = [
  { valor: '', etiqueta: 'Todas' },
  { valor: 'solicitada', etiqueta: 'Solicitadas' },
  { valor: 'pagada', etiqueta: 'Por entregar' },
  { valor: 'entregada', etiqueta: 'Entregadas' },
  { valor: 'cancelada', etiqueta: 'Canceladas' },
];

export function Remesas() {
  const { revision, encolarAccion } = useApp();
  const [estado, setEstado] = useState('');

  const datos = useMemo(() => {
    const local = db();
    const todas = listarRemesas(local);
    return {
      filas: estado ? todas.filter((r) => r.estado === estado) : todas,
      porEntregar: todas.filter((r) => r.estado === 'pagada'),
      pendientesCobro: todas.filter((r) => r.estado === 'solicitada'),
      cobrado: todas
        .filter((r) => r.estado !== 'cancelada')
        .reduce((suma, r) => suma + Number(r.total_cobrado_usd || 0), 0),
    };
  }, [revision, estado]);

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="grid grid-kpi">
        <Kpi etiqueta="Por entregar" valor={datos.porEntregar.length} color="var(--ambar)" pie="pagadas en Miami" />
        <Kpi etiqueta="Pendientes de cobro" valor={datos.pendientesCobro.length} color="var(--azul)" pie="sin confirmar pago" />
        <Kpi etiqueta="Cobrado (histórico)" valor={dinero(datos.cobrado)} color="var(--verde)" pie="incluye costo de envío" />
      </div>

      <div className="toolbar">
        <select className="boton ghost" value={estado} onChange={(e) => setEstado(e.target.value)}>
          {FILTROS.map((f) => (
            <option key={f.valor} value={f.valor}>{f.etiqueta}</option>
          ))}
        </select>
        <div className="der">
          <span style={{ color: 'var(--texto-3)', fontSize: 11.5 }}>
            {datos.filas.length} remesas
          </span>
        </div>
      </div>

      <Panel titulo="Remesas">
        <Tabla
          columnas={[
            { clave: 'codigo', titulo: 'Código', clase: 'mono' },
            { clave: 'cliente', titulo: 'Cliente', clase: 'recorte' },
            { clave: 'destinatario', titulo: 'Destinatario', clase: 'recorte' },
            { clave: 'monto_usd', titulo: 'Monto', alinear: 'right', render: (f) => dinero(f.monto_usd) },
            {
              clave: 'total_cobrado_usd',
              titulo: 'Cobrado',
              alinear: 'right',
              render: (f) => dinero(f.total_cobrado_usd),
            },
            {
              clave: 'estado',
              titulo: 'Estado',
              render: (f) => <Chip estado={f.estado}>{f.estado_display}</Chip>,
            },
            {
              clave: 'fecha_creacion',
              titulo: 'Solicitada',
              render: (f) => <span className="tenue">{fecha(f.fecha_creacion)}</span>,
            },
            {
              clave: 'accion',
              titulo: '',
              alinear: 'right',
              render: (f) =>
                f.estado === 'solicitada' ? (
                  <Boton
                    className="mini"
                    onClick={() => {
                      encolarAccion('remesa.confirmar_pago', { id: f.id });
                      db().run(`UPDATE remesas SET estado='pagada', estado_display='Por Entregar' WHERE id = ?`, [f.id]);
                    }}
                  >
                    Confirmar pago
                  </Boton>
                ) : null,
            },
          ]}
          filas={datos.filas}
          vacio={{ titulo: 'Sin remesas', texto: 'No hay remesas con este filtro.' }}
        />
      </Panel>
    </div>
  );
}
