import { useMemo, useState } from 'react';
import { useApp } from './state/store.jsx';
import { db } from './lib/db.js';
import { Login } from './pages/Login.jsx';
import { Dashboard } from './pages/Dashboard.jsx';
import { Paquetes } from './pages/Paquetes.jsx';
import { Clientes } from './pages/Clientes.jsx';
import { Destinatarios } from './pages/Destinatarios.jsx';
import { Holguin } from './pages/Holguin.jsx';
import { Remesas } from './pages/Remesas.jsx';
import { Combos } from './pages/Combos.jsx';
import { Reportes } from './pages/Reportes.jsx';
import { Configuracion } from './pages/Configuracion.jsx';
import {
  IconAjustes, IconAvion, IconBillete, IconCampana, IconCaja, IconCombo,
  IconGrafico, IconPanel, IconPersonas, IconPin, IconSalir, IconSync,
} from './components/icons.jsx';
import { desde } from './components/ui.jsx';

const GRUPOS = [
  {
    titulo: 'Operación Miami',
    paginas: [
      { id: 'dashboard', titulo: 'Panel de operaciones', sub: 'Estado vivo de la carga y del dinero', icono: IconPanel, vista: Dashboard },
      { id: 'paquetes', titulo: 'Paquetes', sub: 'Recepción, seguimiento y entrega', icono: IconCaja, vista: Paquetes },
      { id: 'clientes', titulo: 'Clientes', sub: 'Remitentes de Miami', icono: IconPersonas, vista: Clientes },
      { id: 'destinatarios', titulo: 'Destinatarios', sub: 'Direcciones y repartos en Holguín', icono: IconPin, vista: Destinatarios },
    ],
  },
  {
    titulo: 'Destino y dinero',
    paginas: [
      { id: 'holguin', titulo: 'Operaciones Holguín', sub: 'Bultos, vuelos y reparto', icono: IconAvion, vista: Holguin },
      { id: 'remesas', titulo: 'Remesas', sub: 'Cobros en Miami y entrega en Cuba', icono: IconBillete, vista: Remesas },
      { id: 'combos', titulo: 'Combos', sub: 'Compra y entrega de combos', icono: IconCombo, vista: Combos },
    ],
  },
  {
    titulo: 'Análisis',
    paginas: [
      { id: 'reportes', titulo: 'Reportes', sub: 'Ingresos, volumen y clientes', icono: IconGrafico, vista: Reportes },
    ],
  },
  {
    titulo: 'Sistema',
    paginas: [
      { id: 'configuracion', titulo: 'Configuración', sub: 'Sincronización, cola y sesión', icono: IconAjustes, vista: Configuracion },
    ],
  },
];

const TODAS = GRUPOS.flatMap((g) => g.paginas);

function textoConexion(estado) {
  switch (estado.fase) {
    case 'sincronizando': return 'Sincronizando…';
    case 'ok': return `Sincronizado ${desde(estado.ultimaVez)}`;
    case 'offline': return 'Sin conexión';
    case 'error': return 'Error al sincronizar';
    default: return 'Sin sincronizar';
  }
}

function Cargando() {
  return (
    <div style={{ height: '100vh', display: 'grid', placeItems: 'center' }}>
      <div style={{ textAlign: 'center' }}>
        <div className="marca-sello" style={{ margin: '0 auto 12px' }}>305</div>
        <div style={{ color: 'var(--texto-3)', fontSize: 12 }}>Abriendo la base local…</div>
      </div>
    </div>
  );
}

export function App() {
  const { listo, usuario, info, estadoSync, sincronizar, toasts, cerrarSesion, revision } = useApp();
  const [paginaId, setPaginaId] = useState('dashboard');

  const noLeidas = useMemo(() => {
    try {
      return Number(db().getValor('notificaciones') ?? 0);
    } catch {
      return 0;
    }
  }, [revision]);

  if (!listo) return <Cargando />;
  if (!usuario) return <Login />;

  const pagina = TODAS.find((p) => p.id === paginaId) ?? TODAS[0];
  const Vista = pagina.vista;
  const enCola = estadoSync.cola.pendientes + estadoSync.cola.errores;
  const sinConexion = estadoSync.fase === 'offline' || estadoSync.fase === 'error';

  return (
    <div className="app">
      <aside className="rail">
        <div className="marca">
          <div className="marca-sello">305</div>
          <div>
            <div className="marca-nombre">Miami305</div>
            <div className="marca-sub">Consola</div>
          </div>
        </div>

        <nav style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {GRUPOS.map((grupo) => (
            <div className="rail-grupo" key={grupo.titulo}>
              <div className="rail-titulo">{grupo.titulo}</div>
              {grupo.paginas.map((p) => {
                const Icono = p.icono;
                return (
                  <button
                    key={p.id}
                    className={`nav-item ${p.id === pagina.id ? 'activo' : ''}`}
                    onClick={() => setPaginaId(p.id)}
                  >
                    <Icono />
                    {p.titulo}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="rail-pie">
          {info?.demo && (
            <div className="aviso" style={{ fontSize: 10.5, padding: '6px 8px' }}>
              MODO DEMO · datos de ejemplo
            </div>
          )}
          <div className="usuario-chip">
            <div className="avatar">
              {(usuario.nombre || usuario.username || '?').slice(0, 2).toUpperCase()}
            </div>
            <div className="usuario-meta">
              <strong>{usuario.nombre || usuario.username}</strong>
              <span>{(usuario.roles ?? [usuario.rol]).join(' · ') || 'usuario'}</span>
            </div>
            <button
              className="icono-boton"
              style={{ marginLeft: 'auto', width: 26, height: 26 }}
              title="Cerrar sesión"
              onClick={cerrarSesion}
            >
              <IconSalir />
            </button>
          </div>
        </div>
      </aside>

      <div className="principal">
        <header className="cabecera">
          <div className="cabecera-titulos">
            <h1>{pagina.titulo}</h1>
            <span className="cabecera-sub">{pagina.sub}</span>
          </div>
          <div className="cabecera-acciones">
            <button className="sync-pill" onClick={sincronizar} title="Sincronizar ahora">
              <span className={`punto ${estadoSync.fase}`} />
              {textoConexion(estadoSync)}
              {enCola > 0 && <span style={{ color: 'var(--ambar)' }}>· {enCola} en cola</span>}
            </button>
            <button
              className="icono-boton"
              title={`${noLeidas} notificaciones sin leer`}
              onClick={() => setPaginaId('configuracion')}
            >
              <IconCampana />
              {noLeidas > 0 && <span className="insignia">{noLeidas}</span>}
            </button>
            <button className="icono-boton" title="Sincronizar" onClick={sincronizar}>
              <IconSync />
            </button>
          </div>
        </header>

        {(sinConexion || estadoSync.cola.pendientes > 0) && (
          <div className="banda-offline">
            <span>●</span>
            {sinConexion
              ? 'Trabajando sin conexión con la copia local.'
              : 'Hay cambios pendientes de enviar.'}
            <span style={{ opacity: 0.85 }}>
              {estadoSync.cola.pendientes} pendientes
              {estadoSync.cola.errores > 0 ? ` · ${estadoSync.cola.errores} con error` : ''}
              {estadoSync.ultimaVez ? ` · último envío ${desde(estadoSync.ultimaVez)}` : ''}
            </span>
          </div>
        )}

        <main className="contenido">
          <Vista />
        </main>
      </div>

      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.tipo}`}>{t.texto}</div>
        ))}
      </div>
    </div>
  );
}
