/**
 * frontend/src/components/common/RoleRoute.jsx
 * Ubicación: Miami305/frontend/src/components/common/RoleRoute.jsx
 *
 * DESCRIPCIÓN:
 * Protege rutas por rol. Redirige a /login si no hay sesión y al panel
 * principal del usuario si su rol no tiene acceso a la ruta.
 */

import { Navigate, Outlet } from 'react-router-dom';
import { Spin } from 'antd';
import { useAuth } from '../../context/AuthContext';

// Panel inicial según el rol (también se usa tras el login y en Sidebar).
// El personal de destino (holguin) y los mensajeros entran directo a
// Operaciones Destino, sin pasar por el Dashboard (que en su caso sale vacío).
// Se consideran TODOS los roles del usuario (principal + roles_extra) para que
// un empleado que también sea personal de Holguín aterrice donde corresponde.
export const hogarPorRol = (user) => {
    const roles = Array.isArray(user?.roles) && user.roles.length
        ? user.roles
        : [user?.rol, ...(user?.roles_extra || [])].filter(Boolean);
    if (roles.includes('holguin') || roles.includes('mensajero')) return '/holguin';
    return '/dashboard';
};

const RoleRoute = ({ roles }) => {
    const { user, isAuthenticated, loading } = useAuth();

    // Esperar la restauración de la sesión guardada (localStorage) antes de
    // decidir: si no, un reload manda al login aunque haya sesión válida.
    if (loading) {
        return (
            <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '60vh' }}>
                <Spin size="large" tip="Cargando..." />
            </div>
        );
    }

    if (!isAuthenticated) {
        return <Navigate to="/login" replace />;
    }

    // Sin restricción explícita o superusuario → acceso total
    const esSuper = user?.is_superuser;
    if (roles && !esSuper && !roles.includes(user?.rol)) {
        return <Navigate to={hogarPorRol(user)} replace />;
    }

    return <Outlet />;
};

export default RoleRoute;
