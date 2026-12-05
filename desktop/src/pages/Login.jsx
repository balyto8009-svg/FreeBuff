import { useState } from 'react';
import { useApp } from '../state/store.jsx';

export function Login() {
  const { iniciarSesion, info } = useApp();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  async function enviar(e) {
    e.preventDefault();
    setError('');
    setEnviando(true);
    try {
      const resultado = await iniciarSesion(username.trim(), password);
      if (!resultado.ok) setError(resultado.error || 'No se pudo iniciar sesión');
    } catch (err) {
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="login">
      <section className="login-lado">
        <div>
          <div className="marca" style={{ padding: 0, marginBottom: 40 }}>
            <div className="marca-sello">305</div>
            <div>
              <div className="marca-nombre">Miami305</div>
              <div className="marca-sub">Consola de operaciones</div>
            </div>
          </div>
          <h1 className="login-titular">
            Carga y dinero<br />
            <em>bajo control</em>,<br />
            con o sin internet.
          </h1>
          <p className="login-texto">
            La consola guarda una copia local de paquetes, bultos, remesas y
            combos. Puedes registrar entregas en la calle sin señal y todo se
            envía al servidor cuando vuelve la conexión.
          </p>
        </div>
        <div className="login-datos">
          <div className="login-dato"><strong>Offline</strong><span>primero</span></div>
          <div className="login-dato"><strong>Django</strong><span>fuente de verdad</span></div>
          <div className="login-dato"><strong>60 s</strong><span>sincronización</span></div>
        </div>
      </section>

      <section className="login-form">
        <form className="login-caja" onSubmit={enviar}>
          <div>
            <h2>Entrar a la consola</h2>
            <p>
              Usa el mismo usuario del sistema. La primera vez necesita conexión
              con el servidor; después la sesión queda guardada en este equipo.
            </p>
          </div>

          {error && <div className="login-error">{error}</div>}

          <label className="campo">
            <span>Usuario</span>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoFocus
              autoComplete="username"
              placeholder="empleado"
            />
          </label>

          <label className="campo">
            <span>Contraseña</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              placeholder="••••••••"
            />
          </label>

          <button className="boton primario" disabled={enviando || !username || !password}>
            {enviando ? 'Conectando…' : 'Entrar'}
          </button>

          <p style={{ fontSize: 11, color: 'var(--texto-3)' }}>
            Servidor: {info?.apiUrl ?? '—'}
            {info?.demo ? ' · modo demo activo' : ''}
          </p>
        </form>
      </section>
    </div>
  );
}
