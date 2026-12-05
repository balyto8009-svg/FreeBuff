import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { abrirDbLocal, db, guardarDb } from '../lib/db.js';
import { crearMotorSync } from '../lib/sync.js';
import { encolar } from '../lib/outbox-core.js';
import { aplicarSnapshot } from '../lib/snapshot-core.js';
import { demoSnapshot } from '../lib/demo.js';

const Ctx = createContext(null);

export function ProveedorApp({ children }) {
  const [info, setInfo] = useState(null);
  const [listo, setListo] = useState(false);
  const [usuario, setUsuario] = useState(null);
  const [estadoSync, setEstadoSync] = useState({
    fase: 'inactivo', ultimaVez: null, ultimoError: null,
    cola: { pendientes: 0, errores: 0, total: 0 },
  });
  const [revision, setRevision] = useState(0);
  const [toasts, setToasts] = useState([]);
  const motorRef = useRef(null);

  const avisar = useCallback((texto, tipo = 'info') => {
    const id = Math.random().toString(36).slice(2);
    setToasts((t) => [...t, { id, texto, tipo }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4200);
  }, []);

  const refrescar = useCallback(() => setRevision((r) => r + 1), []);

  const leerUsuarioLocal = useCallback(() => {
    try {
      const crudo = db().getValor('usuario');
      return crudo ? JSON.parse(crudo) : null;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    let vivo = true;

    (async () => {
      try {
        const datosApp = await window.miami.info();
        if (vivo) setInfo(datosApp);

        const local = await abrirDbLocal();

        // Modo demo: solo si la base está vacía y la app arrancó con --demo.
        if (datosApp.demo && !local.getValor('ultima_sincronizacion')) {
          aplicarSnapshot(local, demoSnapshot());
          await guardarDb(false);
        }

        if (vivo) setUsuario(leerUsuarioLocal());

        const motor = crearMotorSync({
          api: window.miami,
          intervalo: datosApp.demo ? 3600000 : 60000,
          onEstado: (estado) => {
            if (!vivo) return;
            setEstadoSync(estado);
            if (estado.fase === 'ok' || estado.fase === 'offline') {
              setUsuario(leerUsuarioLocal());
              refrescar();
            }
          },
        });
        motorRef.current = motor;
        motor.iniciar();
        if (vivo) setListo(true);
      } catch (error) {
        console.error(error);
        if (vivo) {
          setListo(true);
          avisar(`No se pudo abrir la base local: ${error.message}`, 'error');
        }
      }
    })();

    return () => {
      vivo = false;
      motorRef.current?.detener();
    };
  }, [avisar, leerUsuarioLocal, refrescar]);

  const iniciarSesion = useCallback(
    async (username, password) => {
      const resultado = await window.miami.login({ username, password });
      if (!resultado.ok) return resultado;
      const estado = await motorRef.current?.sincronizarAhora();
      const local = leerUsuarioLocal();
      setUsuario(local || resultado.user);
      refrescar();
      if (estado && estado.fase !== 'ok') {
        avisar('Sesión iniciada, pero aún no hay conexión con el servidor', 'info');
      }
      return { ok: true };
    },
    [avisar, leerUsuarioLocal, refrescar]
  );

  const cerrarSesion = useCallback(async () => {
    motorRef.current?.detener();
    await window.miami.logout();
    await window.miami.borrarDb();
    window.location.reload();
  }, []);

  const sincronizar = useCallback(async () => {
    const estado = await motorRef.current?.sincronizarAhora();
    refrescar();
    if (estado?.fase === 'ok') avisar('Sincronizado con el servidor', 'ok');
    else if (estado?.fase === 'offline') avisar('Sin conexión: sigues trabajando con los datos locales', 'error');
    return estado;
  }, [avisar, refrescar]);

  const encolarAccion = useCallback(
    async (tipo, payload) => {
      encolar(db(), tipo, payload);
      await guardarDb();
      motorRef.current?.refrescarCola();
      refrescar();
      avisar('Guardado en la cola local: se enviará al recuperar la conexión', 'ok');
      motorRef.current?.sincronizarAhora();
    },
    [avisar, refrescar]
  );

  const valor = {
    info,
    listo,
    usuario,
    estadoSync,
    revision,
    toasts,
    avisar,
    iniciarSesion,
    cerrarSesion,
    sincronizar,
    encolarAccion,
    refrescar,
  };

  return <Ctx.Provider value={valor}>{children}</Ctx.Provider>;
}

export function useApp() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useApp fuera de ProveedorApp');
  return ctx;
}
