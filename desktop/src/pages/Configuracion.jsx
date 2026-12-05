import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { Aviso, Boton, FilaEstado, Panel, Tabla, desde, fecha } from '../components/ui.jsx';

export function Configuracion() {
  const {
    info, usuario, estadoSync, revision, sincronizar, encolarAccion, cerrarSesion, avisar, refrescar,
  } = useApp();
  const [ocupado, setOcupado] = useState(false);

  const cola = useMemo(
    () => db().all('SELECT * FROM outbox ORDER BY id DESC LIMIT 25'),
    [revision]
  );
  const meta = useMemo(
    () => ({
      ultima: db().getValor('ultima_sincronizacion'),
      generado: db().getValor('generado_en'),
      usuario: db().getValor('usuario'),
    }),
    [revision]
  );

  async function reintentarTodo() {
    setOcupado(true);
    db().run("UPDATE outbox SET estado = 'pendiente', intentos = 0, ultimo_error = NULL WHERE estado = 'error'");
    await sincronizar();
    setOcupado(false);
  }

  async function borrarCopia() {
    if (!window.confirm('Se borrará la copia local (incluidas las escrituras pendientes). ¿Continuar?')) return;
    await window.miami.borrarDb();
    window.location.reload();
  }

  async function ejecutarTasa() {
    await encolarAccion('remesa.sincronizar_tasa', {});
  }

  const conError = cola.filter((c) => c.estado === 'error').length;

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="dos-columnas">
        <Panel titulo="Conexión con el servidor">
          <FilaEstado k="API" v={info?.apiUrl ?? '—'} />
          <FilaEstado k="Modo de datos" v={info?.demo ? 'Demo (sin servidor)' : 'Espejo local + Django'} />
          <FilaEstado k="PowerSync" v={info?.powersyncUrl || 'no configurado'} />
          <FilaEstado k="Versión de la app" v={info?.version ?? '—'} />
          <FilaEstado k="Electron" v={info?.electron ?? '—'} />
          <FilaEstado k="Datos locales" v={info?.userData ?? '—'} />
          <div style={{ marginTop: 12 }}>
            <Aviso>
              La consola lee de su copia local y envía las escrituras a Django.
              PowerSync se activa con credenciales (ver <b>desktop/powersync/README.md</b>);
              sin ellas, la sincronización la hace el motor local cada minuto.
            </Aviso>
          </div>
        </Panel>

        <Panel titulo="Sincronización">
          <FilaEstado k="Estado" v={estadoSync.fase} />
          <FilaEstado k="Última sincronización" v={desde(estadoSync.ultimaVez)} />
          <FilaEstado k="Datos del servidor" v={desde(meta.generado || meta.ultima)} />
          <FilaEstado k="Escrituras pendientes" v={estadoSync.cola.pendientes} />
          <FilaEstado k="Errores" v={estadoSync.cola.errores} />
          {estadoSync.ultimoError && (
            <div style={{ marginTop: 10 }}>
              <Aviso tipo="error">{estadoSync.ultimoError}</Aviso>
            </div>
          )}
          <div className="toolbar" style={{ marginTop: 12, marginBottom: 0 }}>
            <Boton variante="primario" onClick={sincronizar} disabled={ocupado}>
              Sincronizar ahora
            </Boton>
            <Boton onClick={reintentarTodo} disabled={ocupado || conError === 0}>
              Reintentar errores ({conError})
            </Boton>
            <Boton onClick={ejecutarTasa}>Actualizar tasa elToque</Boton>
          </div>
        </Panel>
      </div>

      <Panel
        titulo="Cola de escrituras"
        extra={`${cola.length} registro(s)`}
      >
        {cola.length === 0 ? (
          <div className="vacio">
            <strong>Sin escrituras en cola</strong>
            Todo lo registrado en este equipo ya llegó al servidor.
          </div>
        ) : (
          <Tabla
            columnas={[
              { clave: 'id', titulo: '#', clase: 'mono', ancho: 46 },
              { clave: 'tipo', titulo: 'Acción', clase: 'mono' },
              { clave: 'creado_en', titulo: 'Encolada', render: (f) => <span className="tenue">{fecha(f.creado_en, { conHora: true })}</span> },
              { clave: 'intentos', titulo: 'Intentos', alinear: 'right' },
              {
                clave: 'estado',
                titulo: 'Estado',
                render: (f) => (
                  <span className={`chip ${f.estado === 'error' ? 'rojo' : 'ambar'}`}>{f.estado}</span>
                ),
              },
              { clave: 'ultimo_error', titulo: 'Último error', clase: 'recorte tenue', render: (f) => f.ultimo_error || '—' },
              {
                clave: 'acciones',
                titulo: '',
                alinear: 'right',
                render: (f) => (
                  <span style={{ display: 'inline-flex', gap: 6 }}>
                    <Boton
                      className="mini"
                      onClick={() => {
                        db().run("DELETE FROM outbox WHERE id = ?", [f.id]);
                        refrescar();
                      }}
                    >
                      Descartar
                    </Boton>
                  </span>
                ),
              },
            ]}
            filas={cola}
          />
        )}
      </Panel>

      <div className="dos-columnas">
        <Panel titulo="Sesión">
          <FilaEstado k="Usuario" v={usuario?.username ?? '—'} />
          <FilaEstado k="Nombre" v={usuario?.nombre ?? '—'} />
          <FilaEstado k="Roles" v={(usuario?.roles ?? []).join(', ') || '—'} />
          <div className="toolbar" style={{ marginTop: 12, marginBottom: 0 }}>
            <Boton onClick={cerrarSesion}>Cerrar sesión y borrar copia</Boton>
          </div>
        </Panel>

        <Panel titulo="Datos locales">
          <FilaEstado k="Paquetes" v={db().one('SELECT COUNT(*) AS n FROM paquetes')?.n ?? 0} />
          <FilaEstado k="Clientes" v={db().one('SELECT COUNT(*) AS n FROM clientes')?.n ?? 0} />
          <FilaEstado k="Destinatarios" v={db().one('SELECT COUNT(*) AS n FROM destinatarios')?.n ?? 0} />
          <FilaEstado k="Bultos" v={db().one('SELECT COUNT(*) AS n FROM bultos')?.n ?? 0} />
          <div className="toolbar" style={{ marginTop: 12, marginBottom: 0 }}>
            <Boton
              onClick={async () => {
                await sincronizar();
                avisar('Copia local actualizada', 'ok');
              }}
            >
              Recargar desde el servidor
            </Boton>
            <Boton onClick={borrarCopia}>Borrar copia local</Boton>
          </div>
        </Panel>
      </div>
    </div>
  );
}
