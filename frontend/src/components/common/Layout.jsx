/**
 * frontend/src/components/common/Layout.jsx
 * Ubicación: Miami305/frontend/src/components/common/Layout.jsx
 * 
 * DESCRIPCIÓN:
 * Layout principal con barra de navegación y sidebar.
 * Envuelve todas las páginas privadas.
 */

import { Outlet, useLocation } from 'react-router-dom';
import Navbar from './Navbar';
import Sidebar from './Sidebar';
import ErrorBoundary from './ErrorBoundary';

const Layout = () => {
    // La ruta es la clave de reinicio del ErrorBoundary de la página:
    // si una página falla al renderizar se ve el aviso con reintento (y
    // navegar la recupera sola) sin perder sidebar ni navbar
    const location = useLocation();
    return (
        <div style={{ display: 'flex', minHeight: '100vh' }}>
            {/* Sidebar */}
            <Sidebar />

            {/* Contenido principal */}
            <div style={{ 
                flex: 1, 
                marginLeft: '260px', // Ancho del sidebar
                padding: '24px',
                paddingTop: 0,       // el navbar fijo gestiona su espacio
                background: 'var(--mui-bg)',
                minHeight: '100vh'
            }}>
                {/* Navbar FIJO (sticky): no se mueve al hacer scroll;
                    el contenido pasa por debajo sin empujarlo */}
                <Navbar />

                {/* Contenido de la página */}
                <main style={{ paddingTop: '16px' }}>
                    <ErrorBoundary resetKey={location.pathname}>
                        <Outlet />
                    </ErrorBoundary>
                </main>
            </div>
        </div>
    );
};

export default Layout;