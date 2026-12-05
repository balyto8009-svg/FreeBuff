/**
 * frontend/src/context/AuthContext.jsx
 * Ubicación: Miami305/frontend/src/context/AuthContext.jsx
 * 
 * DESCRIPCIÓN:
 * Contexto para la autenticación de usuario.
 * Proporciona estado y funciones de autenticación a toda la aplicación.
 */

import { createContext, useState, useContext, useEffect } from 'react';
import { login as apiLogin, logout as apiLogout, getCurrentUser, isAuthenticated } from '../api/apiService';

// ==========================================
// CREAR CONTEXT
// ==========================================
const AuthContext = createContext(null);

// ==========================================
// ROLES Y PERMISOS (fuente única para toda la UI)
// ==========================================
export const ROLES = {
    ADMIN: 'admin',
    SUPERVISOR: 'supervisor',
    EMPLEADO: 'empleado',      // Personal de Miami
    HOLGUIN: 'holguin',        // Personal de la sede Holguín
    MENSAJERO: 'mensajero',    // Entregas en la calle (solo Operaciones Destino, Mapa y Registros)
};

// Un usuario puede desempeñar VARIOS roles (p. ej. personal de Holguín que
// también actúa como mensajero): el backend envía 'roles' (lista completa)
// y 'roles_extra' (adicionales); los permisos suman todos.
export const rolesDe = (user) => {
    const lista = Array.isArray(user?.roles) && user.roles.length
        ? user.roles
        : [user?.rol, ...(user?.roles_extra || [])].filter(Boolean);
    return new Set(lista);
};

const esAdmin = (user) => rolesDe(user).has('admin') || rolesDe(user).has('supervisor');
const esMiami = (user) => rolesDe(user).has('admin') || rolesDe(user).has('supervisor') || rolesDe(user).has('empleado');
const esHolguin = (user) => rolesDe(user).has('holguin');
const esMensajero = (user) => rolesDe(user).has('mensajero');

// Matriz de permisos que consume el resto de la interfaz
export const permisosDe = (user) => ({
    esAdmin: esAdmin(user),
    esMiami: esMiami(user),
    esHolguin: esHolguin(user),
    esMensajero: esMensajero(user),
    // El superusuario (admin) tiene acceso total, incluida la importación
    esSuperusuario: !!user?.is_superuser,
    // Categorías y tarifas (configuración): solo admin/supervisor
    gestionarConfiguracion: esAdmin(user),
    // Usuarios del personal: solo admin/supervisor
    gestionarUsuarios: esAdmin(user),
    // Clientes: crear/editar = Miami; eliminar = admin
    crearClientes: esMiami(user),
    editarClientes: esMiami(user),
    eliminarClientes: esAdmin(user),
    // Destinatarios: crear = Miami; editar = todo el personal operativo; eliminar = admin
    crearDestinatarios: esMiami(user),
    editarDestinatarios: esMiami(user) || esHolguin(user) || esMensajero(user),
    eliminarDestinatarios: esAdmin(user),
    // Operaciones
    recibirPaquetes: esMiami(user),          // Gestión de Paquetes
    verPaquetes: esMiami(user) || esHolguin(user) || esMensajero(user), // Gestión de Paquetes en SOLO LECTURA
    // Remesas y Combos: Miami opera; Holguín CONSULTA (solo lectura) para
    // saber qué hay que entregar y en qué estado van
    verRemesas: esMiami(user) || esHolguin(user) || esMensajero(user),
    verCombos: esMiami(user) || esHolguin(user) || esMensajero(user),
    confeccionarBultos: esMiami(user),       // Bultos (operar: confeccionar/salida/cancelar)
    // Pestañas de Bultos en Gestión: Holguín no las ve; el mensajero las ve
    // en SOLO LECTURA (las acciones siguen gated por confeccionarBultos)
    verBultos: esMiami(user) || esMensajero(user),
    importarFacturas: esMiami(user),         // Importador de facturas escaneadas
    operarHolguin: esHolguin(user) || esMensajero(user) || esAdmin(user), // Operaciones Destino
    // Seguimiento de Bultos y Registros: todo el personal (#15)
    verSeguimiento: esMiami(user) || esHolguin(user) || esMensajero(user),
    verRegistros: esMiami(user) || esHolguin(user) || esMensajero(user),
    // Mapa de Destinatarios (capa offline): todo el personal
    verMapaDestinatarios: esMiami(user) || esHolguin(user) || esMensajero(user),
    // Estadísticas de mensajeros: mensajeros, personal de destino y superusuario
    verEstadisticasMensajeros: !!user?.is_superuser || esHolguin(user) || esMensajero(user),
    // Columna/filtro "Entregado por" en Registros: solo personal de destino
    // (holguin y mensajeros) y superusuario
    verEntregadoPor: esHolguin(user) || esMensajero(user) || !!user?.is_superuser,
    verReportes: esAdmin(user),
});

// ==========================================
// HOOK PERSONALIZADO
// ==========================================
export const useAuth = () => {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error('useAuth debe ser usado dentro de un AuthProvider');
    }
    return context;
};

// ==========================================
// PROVIDER
// ==========================================
export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    // ==========================================
    // CARGAR USUARIO AL INICIAR
    // ==========================================
    useEffect(() => {
        const loadUser = () => {
            try {
                const currentUser = getCurrentUser();
                if (currentUser && isAuthenticated()) {
                    setUser(currentUser);
                }
            } catch (err) {
                console.error('❌ Error al cargar usuario:', err);
            } finally {
                setLoading(false);
            }
        };

        loadUser();
    }, []);

    // ==========================================
    // FUNCIÓN DE LOGIN
    // ==========================================
    const login = async (username, password) => {
        setLoading(true);
        setError(null);
        try {
            const result = await apiLogin(username, password);
            if (result && result.success) {
                setUser(result.user);
                return { success: true };
            } else {
                setError(result?.error || 'Credenciales inválidas');
                return { success: false, error: result?.error };
            }
        } catch (err) {
            const errorMessage = err.message || 'Error al iniciar sesión';
            setError(errorMessage);
            return { success: false, error: errorMessage };
        } finally {
            setLoading(false);
        }
    };

    // ==========================================
    // FUNCIÓN DE LOGOUT
    // ==========================================
    const logout = () => {
        apiLogout();
        setUser(null);
    };

    // ==========================================
    // VALOR DEL CONTEXT
    // ==========================================
    const value = {
        user,
        loading,
        error,
        login,
        logout,
        isAuthenticated: !!user && isAuthenticated(),
        permisos: permisosDe(user),
    };

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    );
};

export default AuthContext;