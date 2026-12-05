/**
 * desktop/src/lib/sync.js
 *
 * Motor de sincronización de la consola:
 *
 *   1. Si hay escrituras en la cola, las envía a Django (fuente de verdad).
 *   2. Pide la instantánea y reemplaza el espejo local.
 *   3. Repite cada `intervalo` ms y al recuperar la conexión.
 *
 * Funciona en segundo plano mientras la app está abierta (la ventana puede
 * estar minimizada: el renderer no se estrangula).
 */
import { db, guardarDb } from './db.js';
import { aplicarSnapshot } from './snapshot-core.js';
import { resumenCola, vaciarCola } from './outbox-core.js';

export function crearMotorSync({ intervalo = 60000, onEstado = () => {}, api = window.miami } = {}) {
  let temporizador = null;
  let enCurso = false;
  let estado = {
    fase: 'inactivo', // inactivo | sincronizando | ok | error | offline
    ultimaVez: null,
    ultimoError: null,
    cola: { pendientes: 0, errores: 0, total: 0 },
    generadoEn: null,
  };

  const publicar = (cambios = {}) => {
    estado = { ...estado, ...cambios };
    try {
      onEstado({ ...estado });
    } catch (error) {
      console.error('onEstado', error);
    }
  };

  async function sincronizarAhora() {
    if (enCurso) return estado;
    enCurso = true;
    publicar({ fase: 'sincronizando' });

    try {
      const local = db();
      const envio = await vaciarCola(local, (accion) => api.request(accion));

      const respuesta = await api.request({ method: 'GET', path: '/api/desktop/snapshot/' });
      if (!respuesta.ok) {
        const detalle = respuesta.datos?.error || `HTTP ${respuesta.status}`;
        publicar({
          fase: respuesta.status === 0 ? 'offline' : 'error',
          ultimoError: detalle,
          cola: resumenCola(local),
        });
        return estado;
      }

      aplicarSnapshot(local, respuesta.datos);
      await guardarDb(false);

      publicar({
        fase: 'ok',
        ultimaVez: new Date().toISOString(),
        ultimoError: null,
        generadoEn: respuesta.datos.generado_en ?? null,
        cola: resumenCola(local),
      });

      if (envio.fallidos > 0) {
        publicar({ ultimoError: `${envio.fallidos} escritura(s) pendientes de reintento` });
      }
      return estado;
    } catch (error) {
      publicar({ fase: 'offline', ultimoError: error.message });
      return estado;
    } finally {
      enCurso = false;
    }
  }

  function iniciar() {
    if (temporizador) return;
    sincronizarAhora();
    temporizador = setInterval(sincronizarAhora, intervalo);
    window.addEventListener('online', sincronizarAhora);
  }

  function detener() {
    clearInterval(temporizador);
    temporizador = null;
    window.removeEventListener('online', sincronizarAhora);
  }

  /** Refresca solo el contador de la cola (tras encolar una acción). */
  function refrescarCola() {
    try {
      publicar({ cola: resumenCola(db()) });
    } catch {
      /* base aún no abierta */
    }
  }

  return {
    iniciar,
    detener,
    sincronizarAhora,
    refrescarCola,
    get estado() {
      return { ...estado };
    },
  };
}
