/**
 * frontend/src/App.jsx
 * Ubicación: Miami305/frontend/src/App.jsx
 * 
 * DESCRIPCIÓN:
 * Configuración principal con autenticación y control de acceso por rol.
 *
 * ROLES:
 *  - admin / supervisor: acceso total (Configuración y Reportes)
 *  - empleado: operaciones de Miami (clientes, paquetes, bultos)
 *  - holguin: Operaciones Holguín y edición de destinatarios
 *  - público: /tracking (localizador de paquetes, sin iniciar sesión)
 */

import { Spin } from 'antd';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { Provider } from 'react-redux';
import store from './store';
import { AuthProvider, useAuth } from './context/AuthContext';
import { hogarPorRol } from './components/common/RoleRoute';

// Páginas
import LoginPage from './pages/LoginPage';
import Dashboard from './pages/Dashboard';
import ClientesPage from './pages/ClientesPage';
import EnviosPage from './pages/EnviosPage';
import PaquetesPage from './pages/PaquetesPage';
import BultosPage from './pages/BultosPage';
import SeguimientoBultosPage from './pages/SeguimientoBultosPage';
import MapaDestinatariosPage from './pages/MapaDestinatariosPage';
import HolguinPage from './pages/HolguinPage';
import RegistrosPage from './pages/RegistrosPage';
import MensajerosPage from './pages/MensajerosPage';
import ReportesPage from './pages/ReportesPage';
import TrackingPage from './pages/TrackingPage';
import ConfiguracionPage from './pages/ConfiguracionPage';
import UsuariosPage from './pages/UsuariosPage';
import ImportadorPage from './pages/ImportadorPage';
import RemesasPage from './pages/RemesasPage';
// Reorganización por módulos: páginas contenedoras con pestañas
import GestionPage from './pages/GestionPage';

// Componentes
import PrivateRoute from './components/common/PrivateRoute';
import RoleRoute from './components/common/RoleRoute';
import Layout from './components/common/Layout';

import './index.css';

const ROLES_TODOS = ['admin', 'supervisor', 'empleado', 'holguin', 'mensajero'];
const ROLES_MIAMI = ['admin', 'supervisor', 'empleado'];
const ROLES_ADMIN = ['admin', 'supervisor'];
const ROLES_DESTINO = ['admin', 'supervisor', 'holguin', 'mensajero'];

const AppRoutes = () => {
    const { user, loading } = useAuth();

    // Mientras se restaura la sesión (localStorage) no se redirige: si no, un
    // usuario de Holguín aterrizaría en /dashboard (vacío) antes de cargar su
    // rol. Con la sesión lista, la raíz lo lleva a Operaciones Destino.
    if (loading) {
        return (
            <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
                <Spin size="large" />
            </div>
        );
    }

    return (
        <Routes>
            {/* RUTAS PÚBLICAS (sin iniciar sesión) */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/tracking" element={<TrackingPage />} />

            {/* RUTAS PRIVADAS (personal de la agencia) */}
            <Route element={<PrivateRoute />}>
                <Route element={<Layout />}>
                    {/* El Panel Principal es de Miami; el personal de destino
                        (holguín) y los mensajeros trabajan en Operaciones Destino */}
                    <Route element={<RoleRoute roles={ROLES_MIAMI} />}>
                        <Route path="/dashboard" element={<Dashboard />} />
                    </Route>
                    {/* Directorio de clientes y destinatarios: Miami y Holguín */}
                    <Route element={<RoleRoute roles={['admin', 'supervisor', 'empleado', 'holguin']} />}>
                        <Route path="/clientes" element={<ClientesPage />} />
                    </Route>

                    {/* Gestión (reorganización por módulos): Paquetes, Remesas,
                        Combos e Importar facturas como pestañas; guarda interna
                        por permisos dentro de la página */}
                    <Route element={<RoleRoute roles={ROLES_TODOS} />}>
                        <Route path="/gestion" element={<GestionPage />} />
                    </Route>

                    {/* La página "Seguimiento" se eliminó: el estado de remesas
                        y combos se ve en sus detalles, en Gestión y en Reportes */}
                    <Route path="/seguimiento" element={<Navigate to="/gestion" replace />} />

                    {/* Operaciones de Miami (compatibilidad: accesibles también
                        como pestañas desde /gestion) */}
                    <Route element={<RoleRoute roles={ROLES_MIAMI} />}>
                        <Route path="/bultos" element={<BultosPage />} />
                        <Route path="/envios" element={<EnviosPage />} />
                        {/* Remesas: el personal de Miami recibe la solicitud y el pago */}
                        <Route path="/remesas" element={<RemesasPage />} />
                    </Route>

                    {/* Importador de facturas escaneadas: SOLO superusuario
                        (ahora vive como pestaña de /configuracion; la ruta
                        se mantiene por compatibilidad) */}
                    <Route element={<RoleRoute roles={['admin']} /> }>
                        <Route path="/importador" element={<ImportadorPage />} />
                    </Route>

                    {/* Gestión de Paquetes: Miami opera; Holguín y mensajeros
                        solo VISUALIZAN los paquetes y su factura */}
                    <Route element={<RoleRoute roles={ROLES_TODOS} />}>
                        <Route path="/paquetes" element={<PaquetesPage />} />
                    </Route>

                    {/* Seguimiento de bultos y Registros: Miami y Holguín (#15) */}
                    <Route element={<RoleRoute roles={ROLES_TODOS} />}>
                        <Route path="/seguimiento-bultos" element={<SeguimientoBultosPage />} />
                        <Route path="/mapa-destinatarios" element={<MapaDestinatariosPage />} />
                        <Route path="/registros" element={<RegistrosPage />} />
                    </Route>

                    {/* Operaciones de Destino (Miami supervisa, mensajeros entregan) */}
                    <Route element={<RoleRoute roles={ROLES_DESTINO} />}>
                        <Route path="/holguin" element={<HolguinPage />} />
                    </Route>

                    {/* Estadísticas de mensajeros: los mensajeros, el personal
                        de destino y la administración (superusuario) */}
                    <Route element={<RoleRoute roles={['admin', 'holguin', 'mensajero']} />}>
                        <Route path="/mensajeros" element={<MensajerosPage />} />
                    </Route>
                    <Route element={<RoleRoute roles={ROLES_ADMIN} />}>
                        <Route path="/reportes" element={<ReportesPage />} />
                        <Route path="/configuracion" element={<ConfiguracionPage />} />
                        <Route path="/usuarios" element={<UsuariosPage />} />
                    </Route>
                </Route>
            </Route>

            {/* Raíz → panel según el rol */}
            <Route path="/" element={<Navigate to={hogarPorRol(user)} replace />} />

            {/* Ruta por defecto */}
            <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
    );
};

const App = () => {
    return (
        <Provider store={store}>
            <Router>
                <AuthProvider>
                    <AppRoutes />
                </AuthProvider>
            </Router>
        </Provider>
    );
};

export default App;