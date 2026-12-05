import { useMemo } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import {
  conteoPorEstado, entregasPorMes, municipios, proximasEntregas, stats,
} from '../lib/repo.js';
import { Barras, Chip, Kpi, Panel, Sparkline, Tabla, desde, dinero, fecha } from '../components/ui.jsx';

export function Dashboard() {
  const { revision, estadoSync, info } = useApp();

  const datos = useMemo(() => {
    const local = db();
    const { datos: s, generadoEn } = stats(local);
    const estados = conteoPorEstado(local, 'paquetes');
    const meses = entregasPorMes(local, 6);
    const top = municipios(local).slice(0, 5);
    return {
      s,
      generadoEn,
      estados,
      meses,
      top,
      ultimos: proximasEntregas(local, 7),
    };
  }, [revision]);

  const porEstado = datos.s.paquetes_por_estado ?? {};
  const totalPaquetes = datos.s.paquetes_total ?? 0;
  const entregados = porEstado.entregado ?? 0;
  const activos = Object.entries(porEstado)
    .filter(([e]) => e !== 'entregado' && e !== 'cancelado')
    .reduce((suma, [, n]) => suma + n, 0);
  const enTransito = (porEstado.en_transito ?? 0) + (porEstado.en_cuba ?? 0);

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="grid grid-kpi">
        <Kpi
          etiqueta="Paquetes activos"
          valor={activos}
          pie={<><b>{totalPaquetes}</b> registrados en total</>}
          color="var(--ambar)"
        />
        <Kpi
          etiqueta="En tránsito / Cuba"
          valor={enTransito}
          pie={<>vuelo y aduana en curso</>}
          color="var(--azul)"
        />
        <Kpi
          etiqueta="Entregados"
          valor={entregados}
          pie={<>{totalPaquetes ? Math.round((entregados / totalPaquetes) * 100) : 0}% del total</>}
          color="var(--verde)"
        />
        <Kpi
          etiqueta="Remesas por entregar"
          valor={datos.s.remesas_por_entregar ?? 0}
          pie={<>pagadas en Miami</>}
          color="var(--violeta)"
        />
        <Kpi
          etiqueta="Combos por comprar"
          valor={datos.s.combos_por_comprar ?? 0}
          pie={<>{datos.s.combos_por_entregar ?? 0} listos para entregar</>}
          color="var(--rojo)"
        />
      </div>

      <div className="grid grid-2">
        <Panel
          titulo="Volumen por estado"
          extra={`${totalPaquetes} paquetes · copia local`}
        >
          <Barras
            datos={datos.estados.map((e) => ({
              etiqueta: e.estado_display || e.estado,
              valor: e.total,
              texto: e.total,
            }))}
          />
        </Panel>

        <Panel titulo="Ingresos por mes" extra="tarifa facturada">
          {datos.meses.length ? (
            <>
              <Sparkline
                datos={datos.meses.map((m) => ({
                  etiqueta: m.mes.slice(2),
                  valor: Math.round(m.ingresos || 0),
                }))}
              />
              <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 10 }}>
                <span style={{ color: 'var(--texto-3)', fontSize: 11 }}>
                  Mes en curso
                </span>
                <span className="mono" style={{ fontFamily: 'var(--mono)', fontSize: 12 }}>
                  {dinero(datos.s.ingresos_mes ?? 0)}
                </span>
              </div>
            </>
          ) : (
            <div className="vacio">Aún no hay paquetes facturados.</div>
          )}
        </Panel>
      </div>

      <div className="grid grid-2">
        <Panel
          titulo="Carga en curso"
          extra={datos.generadoEn ? `datos del servidor: ${desde(datos.generadoEn)}` : 'solo copia local'}
        >
          <Tabla
            columnas={[
              { clave: 'codigo', titulo: 'Código', clase: 'mono' },
              { clave: 'destinatario', titulo: 'Destinatario', clase: 'recorte' },
              { clave: 'municipio', titulo: 'Municipio' },
              {
                clave: 'estado',
                titulo: 'Estado',
                render: (f) => <Chip estado={f.estado}>{f.estado_display}</Chip>,
              },
              {
                clave: 'fecha_recepcion',
                titulo: 'Recibido',
                render: (f) => <span className="tenue">{fecha(f.fecha_recepcion)}</span>,
              },
              {
                clave: 'tarifa',
                titulo: 'Tarifa',
                alinear: 'right',
                render: (f) => dinero(f.tarifa),
              },
            ]}
            filas={datos.ultimos}
            vacio={{ titulo: 'Sin carga activa', texto: 'Todo lo registrado ya fue entregado.' }}
          />
        </Panel>

        <div className="grid" style={{ gap: 14 }}>
          <Panel titulo="Repartos con más carga">
            {datos.top.length ? (
              <Barras
                color="var(--verde)"
                datos={datos.top.map((m) => ({
                  etiqueta: m.municipio || 'Sin municipio',
                  valor: m.total,
                  texto: m.total,
                }))}
              />
            ) : (
              <div className="vacio">Sin destinatarios cargados.</div>
            )}
          </Panel>

          <Panel titulo="Sincronización">
            <div className="fila-estado">
              <span className="k">Estado</span>
              <span className="v">{estadoSync.fase}</span>
            </div>
            <div className="fila-estado">
              <span className="k">Última sincronización</span>
              <span className="v">{desde(estadoSync.ultimaVez)}</span>
            </div>
            <div className="fila-estado">
              <span className="k">Escrituras en cola</span>
              <span className="v" style={{ color: estadoSync.cola.pendientes ? 'var(--ambar)' : undefined }}>
                {estadoSync.cola.pendientes}
              </span>
            </div>
            <div className="fila-estado">
              <span className="k">Modo</span>
              <span className="v">{info?.demo ? 'DEMO (datos locales)' : 'Espejo local + Django'}</span>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
