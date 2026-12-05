import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { listarBultos, listarPaquetes } from '../lib/repo.js';
import { Boton, Chip, Panel, Tabla, fecha } from '../components/ui.jsx';

const ESTADOS_BULTO = [
  { valor: '', etiqueta: 'Todos' },
  { valor: 'pendiente', etiqueta: 'Pendientes' },
  { valor: 'consolidado', etiqueta: 'Consolidados' },
  { valor: 'en_curso', etiqueta: 'En tránsito' },
  { valor: 'completado', etiqueta: 'Completados' },
];

export function Holguin() {
  const { revision, encolarAccion } = useApp();
  const [estadoBulto, setEstadoBulto] = useState('');

  const datos = useMemo(() => {
    const local = db();
    return {
      bultos: listarBultos(local, { estado: estadoBulto }),
      enReparto: listarPaquetes(local, { estado: 'en_reparto', limite: 60 }),
      enCuba: listarPaquetes(local, { estado: 'en_cuba', limite: 60 }),
      entregados: local.all(
        `SELECT * FROM paquetes WHERE estado = 'entregado'
         ORDER BY fecha_entrega_real DESC LIMIT 8`
      ),
    };
  }, [revision, estadoBulto]);

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="toolbar">
        <select className="boton ghost" value={estadoBulto} onChange={(e) => setEstadoBulto(e.target.value)}>
          {ESTADOS_BULTO.map((e) => (
            <option key={e.valor} value={e.valor}>{e.etiqueta}</option>
          ))}
        </select>
        <div className="der">
          <span style={{ color: 'var(--texto-3)', fontSize: 11.5 }}>
            {datos.bultos.length} bultos · {datos.enReparto.length} en reparto
          </span>
        </div>
      </div>

      <Panel titulo="Bultos y vuelos">
        <Tabla
          columnas={[
            { clave: 'codigo', titulo: 'Bulto', clase: 'mono' },
            {
              clave: 'estado',
              titulo: 'Estado',
              render: (f) => <Chip estado={f.estado}>{f.estado_display}</Chip>,
            },
            { clave: 'cantidad_paquetes', titulo: 'Paquetes', alinear: 'right' },
            { clave: 'peso_total', titulo: 'Kg', alinear: 'right', render: (f) => Number(f.peso_total).toFixed(1) },
            { clave: 'aerolinea', titulo: 'Aerolínea', clase: 'tenue' },
            { clave: 'numero_vuelo', titulo: 'Vuelo', clase: 'mono' },
            { clave: 'fecha_salida', titulo: 'Salida', render: (f) => <span className="tenue">{fecha(f.fecha_salida)}</span> },
            { clave: 'fecha_llegada', titulo: 'Llegada', render: (f) => <span className="tenue">{fecha(f.fecha_llegada)}</span> },
          ]}
          filas={datos.bultos}
          vacio={{ titulo: 'Sin bultos', texto: 'Crea bultos desde el sistema web; aparecerán aquí al sincronizar.' }}
        />
      </Panel>

      <div className="dos-columnas">
        <Panel titulo="Pendientes de reparto" extra={`${datos.enReparto.length} paquetes`}>
          <Tabla
            columnas={[
              { clave: 'codigo', titulo: 'Código', clase: 'mono' },
              { clave: 'destinatario', titulo: 'Destinatario', clase: 'recorte' },
              { clave: 'municipio', titulo: 'Municipio' },
              {
                clave: 'accion',
                titulo: '',
                alinear: 'right',
                render: (f) => (
                  <Boton
                    className="mini"
                    onClick={() =>
                      encolarAccion('paquete.estado', { id: f.id, estado: 'entregado' })
                    }
                  >
                    Marcar entregado
                  </Boton>
                ),
              },
            ]}
            filas={datos.enReparto}
            vacio={{ titulo: 'Nada en reparto', texto: 'No hay paquetes marcados en reparto.' }}
          />
        </Panel>

        <Panel titulo="Últimas entregas">
          <Tabla
            columnas={[
              { clave: 'codigo', titulo: 'Código', clase: 'mono' },
              { clave: 'destinatario', titulo: 'Destinatario', clase: 'recorte' },
              { clave: 'municipio', titulo: 'Municipio' },
              {
                clave: 'fecha_entrega_real',
                titulo: 'Entregado',
                render: (f) => <span className="tenue">{fecha(f.fecha_entrega_real, { conHora: true })}</span>,
              },
            ]}
            filas={datos.entregados}
            vacio={{ titulo: 'Sin entregas', texto: 'Aún no hay paquetes entregados en la copia local.' }}
          />
        </Panel>
      </div>

      {datos.enCuba.length > 0 && (
        <Panel titulo="En Cuba, pendientes de clasificar" extra={`${datos.enCuba.length} paquetes`}>
          <Tabla
            columnas={[
              { clave: 'codigo', titulo: 'Código', clase: 'mono' },
              { clave: 'destinatario', titulo: 'Destinatario', clase: 'recorte' },
              { clave: 'bulto_codigo', titulo: 'Bulto', clase: 'mono tenue' },
              { clave: 'municipio', titulo: 'Municipio' },
              {
                clave: 'accion',
                titulo: '',
                alinear: 'right',
                render: (f) => (
                  <Boton
                    className="mini"
                    onClick={() => encolarAccion('paquete.estado', { id: f.id, estado: 'en_reparto' })}
                  >
                    Pasar a reparto
                  </Boton>
                ),
              },
            ]}
            filas={datos.enCuba}
          />
        </Panel>
      )}
    </div>
  );
}
