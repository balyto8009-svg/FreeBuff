import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { listarCombos } from '../lib/repo.js';
import { Aviso, Boton, Chip, Kpi, Panel, Tabla, dinero, fecha } from '../components/ui.jsx';

const FILTROS = [
  { valor: '', etiqueta: 'Todas' },
  { valor: 'solicitada', etiqueta: 'Solicitadas' },
  { valor: 'pagada', etiqueta: 'Por comprar' },
  { valor: 'consolidada', etiqueta: 'Por entregar' },
  { valor: 'entregada', etiqueta: 'Entregadas' },
];

export function Combos() {
  const { revision, encolarAccion } = useApp();
  const [estado, setEstado] = useState('');

  const datos = useMemo(() => {
    const local = db();
    const todas = listarCombos(local);
    return {
      filas: estado ? todas.filter((c) => c.estado === estado) : todas,
      porComprar: todas.filter((c) => c.estado === 'pagada'),
      porEntregar: todas.filter((c) => c.estado === 'consolidada'),
      conPendientes: todas.filter((c) => Number(c.productos_pendientes || 0) > 0),
    };
  }, [revision, estado]);

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="grid grid-kpi">
        <Kpi etiqueta="Por comprar" valor={datos.porComprar.length} color="var(--ambar)" pie="pagados en Miami" />
        <Kpi etiqueta="Por entregar" valor={datos.porEntregar.length} color="var(--azul)" pie="checklist completo" />
        <Kpi etiqueta="Con productos pendientes" valor={datos.conPendientes.length} color="var(--rojo)" pie="incluye entregas parciales" />
      </div>

      {datos.conPendientes.length > 0 && (
        <Aviso>
          Hay {datos.conPendientes.length} combo(s) con productos pendientes de
          compra. La notificación diaria al equipo de Holguín se dispara desde
          el servidor.
        </Aviso>
      )}

      <div className="toolbar">
        <select className="boton ghost" value={estado} onChange={(e) => setEstado(e.target.value)}>
          {FILTROS.map((f) => (
            <option key={f.valor} value={f.valor}>{f.etiqueta}</option>
          ))}
        </select>
        <div className="der">
          <span style={{ color: 'var(--texto-3)', fontSize: 11.5 }}>
            {datos.filas.length} órdenes
          </span>
        </div>
      </div>

      <Panel titulo="Órdenes de combos">
        <Tabla
          columnas={[
            { clave: 'codigo', titulo: 'Código', clase: 'mono' },
            { clave: 'combo', titulo: 'Combo', clase: 'recorte' },
            { clave: 'cliente', titulo: 'Cliente', clase: 'recorte' },
            { clave: 'precio_usd', titulo: 'Precio', alinear: 'right', render: (f) => dinero(f.precio_usd) },
            {
              clave: 'estado',
              titulo: 'Estado',
              render: (f) => <Chip estado={f.estado}>{f.estado_display}</Chip>,
            },
            {
              clave: 'productos_pendientes',
              titulo: 'Pendientes',
              alinear: 'right',
              render: (f) =>
                Number(f.productos_pendientes || 0) > 0 ? (
                  <span style={{ color: 'var(--rojo)', fontFamily: 'var(--mono)' }}>
                    {f.productos_pendientes}
                  </span>
                ) : (
                  <span className="tenue">0</span>
                ),
            },
            {
              clave: 'fecha_creacion',
              titulo: 'Solicitado',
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
                      encolarAccion('combo.confirmar_pago', { id: f.id });
                      db().run(
                        `UPDATE combos SET estado='pagada', estado_display='Pendiente de Compra' WHERE id = ?`,
                        [f.id]
                      );
                    }}
                  >
                    Confirmar pago
                  </Boton>
                ) : null,
            },
          ]}
          filas={datos.filas}
          vacio={{ titulo: 'Sin órdenes', texto: 'No hay combos con este filtro.' }}
        />
      </Panel>
    </div>
  );
}
