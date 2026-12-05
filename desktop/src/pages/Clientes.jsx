import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { listarClientes } from '../lib/repo.js';
import { Boton, Buscador, Campo, Modal, Panel, Tabla, fecha } from '../components/ui.jsx';
import { IconMas } from '../components/icons.jsx';

export function Clientes() {
  const { revision, encolarAccion } = useApp();
  const [busqueda, setBusqueda] = useState('');
  const [nuevo, setNuevo] = useState(false);

  const { filas, total, conDestinos } = useMemo(() => {
    const local = db();
    return {
      filas: listarClientes(local, { busqueda }),
      total: local.one('SELECT COUNT(*) AS n FROM clientes')?.n ?? 0,
      conDestinos: local.one(
        `SELECT COUNT(DISTINCT cliente_id) AS n FROM destinatarios`
      )?.n ?? 0,
    };
  }, [revision, busqueda]);

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="toolbar">
        <Buscador valor={busqueda} onChange={setBusqueda} placeholder="Nombre, teléfono, email…" />
        <div className="der">
          <span style={{ color: 'var(--texto-3)', fontSize: 11.5 }}>
            {total} clientes · {conDestinos} con destinatarios
          </span>
          <Boton variante="primario" onClick={() => setNuevo(true)}>
            <IconMas /> Nuevo cliente
          </Boton>
        </div>
      </div>

      <Panel titulo="Remitentes">
        <Tabla
          columnas={[
            { clave: 'nombre', titulo: 'Cliente' },
            { clave: 'telefono', titulo: 'Teléfono', clase: 'mono' },
            { clave: 'email', titulo: 'Email', clase: 'recorte tenue' },
            { clave: 'domicilio', titulo: 'Domicilio', clase: 'recorte' },
            {
              clave: 'fecha_registro',
              titulo: 'Alta',
              render: (f) => <span className="tenue">{fecha(f.fecha_registro)}</span>,
            },
          ]}
          filas={filas}
          vacio={{ titulo: 'Sin clientes', texto: 'Registra el primero con el botón de arriba.' }}
        />
      </Panel>

      {nuevo && (
        <NuevoCliente
          onCerrar={() => setNuevo(false)}
          onGuardar={async (payload) => {
            await encolarAccion('cliente.crear', payload);
            setNuevo(false);
          }}
        />
      )}
    </div>
  );
}

function NuevoCliente({ onCerrar, onGuardar }) {
  const [form, setForm] = useState({ nombre: '', domicilio: '', telefono: '', email: '' });
  const cambiar = (campo) => (e) => setForm({ ...form, [campo]: e.target.value });
  const valido = form.nombre.trim().length > 2;

  return (
    <Modal
      titulo="Nuevo cliente"
      onCerrar={onCerrar}
      pie={
        <>
          <Boton variante="ghost" onClick={onCerrar}>Cancelar</Boton>
          <Boton variante="primario" disabled={!valido} onClick={() => onGuardar(form)}>
            Guardar en cola
          </Boton>
        </>
      }
    >
      <div className="ancho">
        <Campo label="Nombre completo">
          <input value={form.nombre} onChange={cambiar('nombre')} placeholder="Yoel Martínez" autoFocus />
        </Campo>
      </div>
      <Campo label="Teléfono">
        <input value={form.telefono} onChange={cambiar('telefono')} placeholder="3055550141" />
      </Campo>
      <Campo label="Email">
        <input value={form.email} onChange={cambiar('email')} placeholder="cliente@correo.com" />
      </Campo>
      <div className="ancho">
        <Campo label="Domicilio en Miami">
          <input value={form.domicilio} onChange={cambiar('domicilio')} placeholder="1120 NW 21st St" />
        </Campo>
      </div>
    </Modal>
  );
}
