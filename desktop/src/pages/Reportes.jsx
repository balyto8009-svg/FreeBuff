import { useMemo } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { conteoPorEstado, entregasPorMes, municipios, topClientes } from '../lib/repo.js';
import { Barras, Kpi, Panel, Sparkline, dinero } from '../components/ui.jsx';

export function Reportes() {
  const { revision } = useApp();

  const datos = useMemo(() => {
    const local = db();
    const meses = entregasPorMes(local, 6);
    const resumen = local.one(
      `SELECT COUNT(*) AS paquetes,
              ROUND(SUM(tarifa), 2) AS ingresos,
              ROUND(AVG(tarifa), 2) AS ticket,
              ROUND(SUM(peso), 2) AS kg
       FROM paquetes`
    ) ?? {};
    return {
      meses,
      resumen,
      clientes: topClientes(local, 8),
      municipios: municipios(local).slice(0, 8),
      estados: conteoPorEstado(local, 'paquetes'),
    };
  }, [revision]);

  const ticket = Number(datos.resumen.ticket || 0);
  const kg = Number(datos.resumen.kg || 0);

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="grid grid-kpi">
        <Kpi etiqueta="Ingresos totales" valor={dinero(datos.resumen.ingresos || 0)} pie={`${datos.resumen.paquetes || 0} paquetes`} color="var(--verde)" />
        <Kpi etiqueta="Ticket promedio" valor={dinero(ticket)} pie="tarifa media por paquete" color="var(--ambar)" />
        <Kpi etiqueta="Carga total" valor={`${kg.toFixed(1)} kg`} pie={`${(kg / Math.max(1, datos.resumen.paquetes || 1)).toFixed(2)} kg por paquete`} color="var(--azul)" />
      </div>

      <div className="grid grid-2">
        <Panel titulo="Ingresos por mes" extra="últimos 6 meses con actividad">
          {datos.meses.length ? (
            <Sparkline
              datos={datos.meses.map((m) => ({
                etiqueta: m.mes.slice(2),
                valor: Math.round(m.ingresos || 0),
              }))}
            />
          ) : (
            <div className="vacio">Sin paquetes facturados todavía.</div>
          )}
          <div style={{ marginTop: 12 }}>
            <Barras
              color="var(--verde)"
              datos={datos.meses.map((m) => ({
                etiqueta: m.mes,
                valor: m.paquetes,
                texto: `${m.paquetes} · ${dinero(m.ingresos)}`,
              }))}
            />
          </div>
        </Panel>

        <Panel titulo="Clientes por facturación">
          {datos.clientes.length ? (
            <Barras
              datos={datos.clientes.map((c) => ({
                etiqueta: c.cliente,
                valor: c.ingresos,
                texto: dinero(c.ingresos),
              }))}
            />
          ) : (
            <div className="vacio">Sin datos de clientes.</div>
          )}
        </Panel>
      </div>

      <div className="dos-columnas">
        <Panel titulo="Volumen por municipio">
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
            <div className="vacio">Sin destinatarios.</div>
          )}
        </Panel>

        <Panel titulo="Distribución por estado">
          <Barras
            color="var(--violeta)"
            datos={datos.estados.map((e) => ({
              etiqueta: e.estado_display || e.estado,
              valor: e.total,
              texto: e.total,
            }))}
          />
        </Panel>
      </div>
    </div>
  );
}
