/**
 * frontend/src/api/auth.js
 * Autenticación: login, logout, usuario actual y sesión.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// AUTENTICACIÓN
// ==========================================

/**
 * Inicia sesión con credenciales
 * @param {string} username - Nombre de usuario
 * @param {string} password - Contraseña
 * @returns {Promise<Object>} Datos del usuario y token
 */
export const login = async (username, password) => {
    try {
        console.log('🔐 Intentando login con:', { username });
        
        // ✅ Garantiza la cookie csrftoken ANTES de mutar datos
        // (evita el 403 de CSRF en el POST de login y en las mutaciones posteriores)
        await api.get('/csrf/', { _sinReintento: true }).catch(() => {});
        
        const response = await api.post('/login/', { username, password });
        console.log('📥 Respuesta del servidor:', response.data);
        
        if (response.data && response.data.success) {
            // ✅ Guardar token (si existe)
            if (response.data.token) {
                localStorage.setItem('access_token', response.data.token);
                console.log('✅ Token guardado:', response.data.token);
            } else {
                console.warn('⚠️ No se recibió token, usando dummy');
                // Para desarrollo, crear token dummy si no viene
                const dummyToken = 'dummy-token-' + Date.now();
                localStorage.setItem('access_token', dummyToken);
                console.log('✅ Token dummy guardado:', dummyToken);
            }
            
            // ✅ Guardar usuario
            if (response.data.user) {
                localStorage.setItem('user', JSON.stringify(response.data.user));
                console.log('✅ Usuario guardado:', response.data.user);
            }
            
            // ✅ Verificar que se guardó
            console.log('🔍 Verificando localStorage:');
            console.log('  Token:', localStorage.getItem('access_token'));
            console.log('  User:', localStorage.getItem('user'));
            
            return {
                success: true,
                ...response.data
            };
        } else {
            console.warn('⚠️ Login falló:', response.data);
            return { 
                success: false, 
                error: response.data?.error || 'Credenciales inválidas' 
            };
        }
    } catch (error) {
        console.error('❌ Error en login:', error);
        
        let errorMessage = 'Error al iniciar sesión';
        if (error.response) {
            console.error('  Status:', error.response.status);
            console.error('  Data:', error.response.data);
            errorMessage = error.response.data?.error || 
                          error.response.data?.message || 
                          `Error ${error.response.status}`;
        } else if (error.request) {
            errorMessage = 'No se pudo conectar con el servidor';
        }
        
        return { 
            success: false, 
            error: errorMessage 
        };
    }
};

/**
 * Cierra sesión
 */
export const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    window.location.href = '/login';
};

/**
 * Obtiene el usuario actual
 * @returns {Object|null} Usuario o null
 */
export const getCurrentUser = () => {
    const user = localStorage.getItem('user');
    return user ? JSON.parse(user) : null;
};

/**
 * Verifica si el usuario está autenticado
 * @returns {boolean} True si está autenticado
 */
export const isAuthenticated = () => {
    const token = localStorage.getItem('access_token');
    const user = localStorage.getItem('user');
    return !!token && !!user;
};
