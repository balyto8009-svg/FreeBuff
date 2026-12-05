import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { listarDestinatarios, municipios } from '../lib/repo.js';
import { Barras, Buscador, Panel, Tabla } from '../components/ui.jsx';

export function Destinatarios() {
  const { revision } = useApp();
  const [busqueda, setBusqueda] = useState('');
  const [municipio, setMunicipio] = useState('');

  const datos = useMemo(() => {
    const local = db();
    return {
      filas: listarDestinatarios(local, { busqueda, municipio }),
      municipios: municipios(local),
      conCoords: local.one(
        'SELECT COUNT(*) AS n FROM destinatarios WHERE lat IS NOT NULL AND lng IS NOT NULL'
      )?.n ?? 0,
      total: local.one('SELECT COUNT(*) AS n FROM destinatarios')?.n ?? 0,
    };
  }, [revision, busqueda, municipio]);

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="toolbar">
        <Buscador valor={busqueda} onChange={setBusqueda} placeholder="Nombre, dirección, teléfono…" />
        <select className="boton ghost" value={municipio} onChange={(e) => setMunicipio(e.target.value)}>
          <option value="">Todos los municipios</option>
          {datos.municipios.map((m) => (
            <option key={m.municipio} value={m.municipio}>{m.municipio}</option>
          ))}
        </select>
        <div className="der">
          <span style={{ color: 'var(--texto-3)', fontSize: 11.5 }}>
            {datos.total} destinatarios · {datos.conCoords} con coordenadas
          </span>
        </div>
      </div>

      <div className="grid grid-2">
        <Panel titulo="Agenda de entrega">
          <Tabla
            columnas={[
              { clave: 'nombre', titulo: 'Destinatario' },
              { clave: 'cliente', titulo: 'Remitente', clase: 'recorte tenue' },
              { clave: 'municipio', titulo: 'Municipio' },
              { clave: 'reparto', titulo: 'Reparto', clase: 'recorte' },
              { clave: 'telefono', titulo: 'Teléfono', clase: 'mono' },
              {
                clave: 'lat',
                titulo: 'GPS',
                render: (f) =>
                  f.lat && f.lng ? (
                    <span className="mono tenue">
                      {Number(f.lat).toFixed(3)}, {Number(f.lng).toFixed(3)}
                    </span>
                  ) : (
                    <span className="tenue">sin GPS</span>
                  ),
              },
            ]}
            filas={datos.filas}
            vacio={{ titulo: 'Sin destinatarios', texto: 'Ajusta la búsqueda o el municipio.' }}
          />
        </Panel>

        <div className="grid" style={{ gap: 14 }}>
          <Panel titulo="Carga por municipio" extra="destinatarios registrados">
            {datos.municipios.length ? (
              <Barras
                color="var(--azul)"
                datos={datos.municipios.map((m) => ({
                  etiqueta: m.municipio,
                  valor: m.total,
                  texto: m.total,
                }))}
              />
            ) : (
              <div className="vacio">Sin datos de municipios.</div>
            )}
          </Panel>
          <Panel titulo="Cobertura">
            <div className="fila-estado">
              <span className="k">Municipios con carga</span>
              <span className="v">{datos.municipios.length}</span>
            </div>
            <div className="fila-estado">
              <span className="k">Sin coordenadas</span>
              <span className="v">{datos.total - datos.conCoords}</span>
            </div>
            <div className="fila-estado">
              <span className="k">Provincia</span>
              <span className="v">Holguín</span>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
