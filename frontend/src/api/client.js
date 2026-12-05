/**
 * frontend/src/api/client.js
 * Cliente Axios compartido: configuración base, cookie CSRF e interceptores de petición/respuesta.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */

import axios from 'axios';

// ==========================================
// CONFIGURACIÓN BASE
// ==========================================
export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/';

// Obtiene el CSRF token de las cookies (lo emite Django al hacer login)
const getCookie = (name) => {
    const match = document.cookie.match(new RegExp('(^|;\\s*)(' + name + ')=([^;]*)'));
    return match ? decodeURIComponent(match[3]) : null;
};

export const api = axios.create({
    baseURL: API_URL,
    withCredentials: true,
    headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    },
    timeout: 30000,
});

// ==========================================
// INTERCEPTOR DE SOLICITUDES
// ==========================================
api.interceptors.request.use(
    (config) => {
        // ✅ SIEMPRE ENVIAR UN TOKEN DUMMY PARA DESARROLLO
        const token = localStorage.getItem('access_token') || 'dummy-token-dev';
        config.headers.Authorization = `Bearer ${token}`;
        
        // ✅ CSRF token para peticiones que mutan datos (Django lo exige)
        const metodo = (config.method || '').toLowerCase();
        if (['post', 'put', 'patch', 'delete'].includes(metodo)) {
            const csrf = getCookie('csrftoken');
            if (csrf) {
                config.headers['X-CSRFToken'] = csrf;
            }
        }
        
        if (import.meta.env.DEV) {
            console.log(`📤 ${config.method?.toUpperCase() || 'GET'} ${config.url}`);
        }
        
        return config;
    },
    (error) => {
        console.error('❌ Error en solicitud:', error);
        return Promise.reject(error);
    }
);

// ==========================================
// INTERCEPTOR DE RESPUESTAS
// ==========================================
api.interceptors.response.use(
    (response) => {
        if (import.meta.env.DEV) {
            console.log(`📥 ${response.status} ${response.config.url}`);
        }
        return response;
    },
    (error) => {
        if (error.response) {
            console.error('❌ Error API:', {
                status: error.response.status,
                data: error.response.data,
                url: error.config?.url
            });

            // Error 401 - No autorizado
            if (error.response.status === 401) {
                localStorage.removeItem('access_token');
                localStorage.removeItem('refresh_token');
                localStorage.removeItem('user');
                if (!window.location.pathname.includes('/login')) {
                    window.location.href = '/login';
                }
            }

            // ✅ 403 por CSRF caducado/ausente: renovar cookie y reintentar UNA vez
            // (Django responde texto plano "CSRF verification failed" y DRF responde
            // JSON "CSRF Failed: ..."; ambos contienen 'CSRF')
            if (error.response.status === 403 && !error.config?._reintentoCSRF && !error.config?._sinReintento) {
                const cuerpo = typeof error.response.data === 'string'
                    ? error.response.data
                    : JSON.stringify(error.response.data || {});
                if (cuerpo.includes('CSRF')) {
                    error.config._reintentoCSRF = true;
                    return api
                        .get('/csrf/', { _sinReintento: true })
                        .then(() => api.request(error.config));
                }
            }

            // Error 403 - Prohibido
            if (error.response.status === 403) {
                console.warn('⚠️ No tienes permisos para esta acción');
            }

            // Error 500 - Servidor
            if (error.response.status >= 500) {
                console.error('🔥 Error interno del servidor:', error.response.data);
            }

        } else if (error.request) {
            console.error('❌ No se recibió respuesta del servidor');
        } else {
            console.error('❌ Error al configurar la petición:', error.message);
        }

        return Promise.reject(error);
    }
);
