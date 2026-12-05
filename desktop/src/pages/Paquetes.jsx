import { useMemo, useState } from 'react';
import { db } from '../lib/db.js';
import { useApp } from '../state/store.jsx';
import { ESTADOS_PAQUETE, listarClientes, listarDestinatarios, listarPaquetes } from '../lib/repo.js';
import {
  Aviso, Boton, Buscador, Campo, Chip, Modal, Panel, Tabla, dinero, fecha,
} from '../components/ui.jsx';
import { IconMas } from '../components/icons.jsx';

export function Paquetes() {
  const { revision, encolarAccion } = useApp();
  const [busqueda, setBusqueda] = useState('');
  const [estado, setEstado] = useState('');
  const [seleccion, setSeleccion] = useState(null);
  const [nuevo, setNuevo] = useState(false);

  const datos = useMemo(() => {
    const local = db();
    return {
      filas: listarPaquetes(local, { busqueda, estado }),
      total: local.one('SELECT COUNT(*) AS n FROM paquetes')?.n ?? 0,
    };
  }, [revision, busqueda, estado]);

  return (
    <div className="grid" style={{ gap: 14 }}>
      <div className="toolbar">
        <Buscador valor={busqueda} onChange={setBusqueda} placeholder="Código, cliente, destinatario…" />
        <select
          className="boton ghost"
          value={estado}
          onChange={(e) => setEstado(e.target.value)}
          style={{ paddingRight: 24 }}
        >
          <option value="">Todos los estados</option>
          {ESTADOS_PAQUETE.map((e) => (
            <option key={e.valor} value={e.valor}>{e.etiqueta}</option>
          ))}
        </select>
        <div className="der">
          <span style={{ color: 'var(--texto-3)', fontSize: 11.5 }}>
            {datos.filas.length} de {datos.total}
          </span>
          <Boton variante="primario" onClick={() => setNuevo(true)}>
            <IconMas /> Nuevo paquete
          </Boton>
        </div>
      </div>

      <Panel titulo="Paquetes" extra="click en una fila para ver el detalle">
        <Tabla
          onFila={setSeleccion}
          columnas={[
            { clave: 'codigo', titulo: 'Código', clase: 'mono' },
            { clave: 'cliente', titulo: 'Cliente', clase: 'recorte' },
            { clave: 'destinatario', titulo: 'Destinatario', clase: 'recorte' },
            { clave: 'municipio', titulo: 'Municipio' },
            {
              clave: 'estado',
              titulo: 'Estado',
              render: (f) => <Chip estado={f.estado}>{f.estado_display}</Chip>,
            },
            { clave: 'bulto_codigo', titulo: 'Bulto', clase: 'mono tenue', render: (f) => f.bulto_codigo || '—' },
            { clave: 'peso', titulo: 'Kg', alinear: 'right', render: (f) => Number(f.peso).toFixed(2) },
            { clave: 'tarifa', titulo: 'Tarifa', alinear: 'right', render: (f) => dinero(f.tarifa) },
            {
              clave: 'fecha_recepcion',
              titulo: 'Recibido',
              render: (f) => <span className="tenue">{fecha(f.fecha_recepcion)}</span>,
            },
          ]}
          filas={datos.filas}
          vacio={{ titulo: 'Sin paquetes', texto: 'Prueba con otro estado o limpia la búsqueda.' }}
        />
      </Panel>

      {seleccion && (
        <DetallePaquete
          paquete={seleccion}
          onCerrar={() => setSeleccion(null)}
          onCambiarEstado={async (nuevoEstado) => {
            await encolarAccion('paquete.estado', { id: seleccion.id, estado: nuevoEstado });
            db().run('UPDATE paquetes SET estado = ? WHERE id = ?', [nuevoEstado, seleccion.id]);
            setSeleccion({ ...seleccion, estado: nuevoEstado });
          }}
        />
      )}

      {nuevo && <NuevoPaquete onCerrar={() => setNuevo(false)} onGuardar={encolarAccion} />}
    </div>
  );
}

function DetallePaquete({ paquete, onCerrar, onCambiarEstado }) {
  const [estado, setEstado] = useState(paquete.estado);
  return (
    <Modal
      titulo={`Paquete ${paquete.codigo}`}
      onCerrar={onCerrar}
      pie={
        <>
          <Boton variante="ghost" onClick={onCerrar}>Cerrar</Boton>
          <Boton
            variante="primario"
            disabled={estado === paquete.estado}
            onClick={() => onCambiarEstado(estado)}
          >
            Registrar cambio de estado
          </Boton>
        </>
      }
    >
      <dl className="detalle ancho" style={{ gridColumn: '1 / -1' }}>
        <div><dt>Cliente</dt><dd>{paquete.cliente}</dd></div>
        <div><dt>Teléfono cliente</dt><dd>{paquete.cliente_telefono || '—'}</dd></div>
        <div><dt>Destinatario</dt><dd>{paquete.destinatario}</dd></div>
        <div><dt>Teléfono destino</dt><dd>{paquete.destinatario_telefono || '—'}</dd></div>
        <div><dt>Municipio / reparto</dt><dd>{paquete.municipio} · {paquete.reparto || '—'}</dd></div>
        <div><dt>Bulto</dt><dd>{paquete.bulto_codigo || 'Sin consolidar'}</dd></div>
        <div><dt>Peso</dt><dd>{Number(paquete.peso).toFixed(2)} kg</dd></div>
        <div><dt>Tarifa</dt><dd>{dinero(paquete.tarifa)}</dd></div>
        <div><dt>Recibido</dt><dd>{fecha(paquete.fecha_recepcion, { conHora: true })}</dd></div>
        <div><dt>Entregado</dt><dd>{fecha(paquete.fecha_entrega_real, { conHora: true })}</dd></div>
      </dl>

      <div className="ancho">
        <Aviso>
          El cambio se guarda en la cola local y se envía al servidor en la
          próxima sincronización. Así puedes registrar entregas sin señal.
        </Aviso>
      </div>

      <Campo label="Nuevo estado">
        <select value={estado} onChange={(e) => setEstado(e.target.value)}>
          {ESTADOS_PAQUETE.map((e) => (
            <option key={e.valor} value={e.valor}>{e.etiqueta}</option>
          ))}
        </select>
      </Campo>

      <Campo label="Descripción">
        <input value={paquete.descripcion || ''} readOnly />
      </Campo>
    </Modal>
  );
}

function NuevoPaquete({ onCerrar, onGuardar }) {
  const { revision } = useApp();
  const { clientes, destinatarios, categorias } = useMemo(
    () => ({
      clientes: listarClientes(db()),
      destinatarios: listarDestinatarios(db()),
      categorias: db().all('SELECT * FROM categorias ORDER BY nombre'),
    }),
    [revision]
  );

  const [clienteId, setClienteId] = useState(clientes[0]?.id ?? '');
  const [destinatarioId, setDestinatarioId] = useState('');
  const [categoriaId, setCategoriaId] = useState(categorias[0]?.id ?? '');
  const [kg, setKg] = useState('1');
  const [descripcion, setDescripcion] = useState('');

  const opcionesDestino = destinatarios.filter(
    (d) => String(d.cliente_id) === String(clienteId)
  );

  async function guardar() {
    const peso = Number(kg);
    if (!clienteId || !destinatarioId || !categoriaId || !(peso > 0)) return;
    await onGuardar('paquete.crear', {
      cliente_id: Number(clienteId),
      destinatario_id: Number(destinatarioId),
      descripcion: descripcion || 'Paquete',
      pesos_categoria: { [String(categoriaId)]: peso },
    });
    onCerrar();
  }

  return (
    <Modal
      titulo="Nuevo paquete"
      onCerrar={onCerrar}
      pie={
        <>
          <Boton variante="ghost" onClick={onCerrar}>Cancelar</Boton>
          <Boton variante="primario" onClick={guardar} disabled={!destinatarioId}>
            Guardar en cola
          </Boton>
        </>
      }
    >
      <Campo label="Cliente">
        <select
          value={clienteId}
          onChange={(e) => {
            setClienteId(e.target.value);
            setDestinatarioId('');
          }}
        >
          {clientes.map((c) => (
            <option key={c.id} value={c.id}>{c.nombre}</option>
          ))}
        </select>
      </Campo>

      <Campo label="Destinatario">
        <select value={destinatarioId} onChange={(e) => setDestinatarioId(e.target.value)}>
          <option value="">Selecciona…</option>
          {opcionesDestino.map((d) => (
            <option key={d.id} value={d.id}>{d.nombre} · {d.municipio}</option>
          ))}
        </select>
      </Campo>

      <Campo label="Categoría">
        <select value={categoriaId} onChange={(e) => setCategoriaId(e.target.value)}>
          {categorias.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nombre} ({dinero(c.precio_por_kg)}/kg)
            </option>
          ))}
        </select>
      </Campo>

      <Campo label="Peso (kg)">
        <input type="number" min="0.1" step="0.1" value={kg} onChange={(e) => setKg(e.target.value)} />
      </Campo>

      <Campo label="Descripción">
        <input value={descripcion} onChange={(e) => setDescripcion(e.target.value)} placeholder="Ropa y calzado" />
      </Campo>

      <div className="ancho">
        <Aviso>
          El código de seguimiento y la tarifa los calcula el servidor al
          recibir el paquete: no se inventan en el cliente.
        </Aviso>
      </div>
    </Modal>
  );
}
