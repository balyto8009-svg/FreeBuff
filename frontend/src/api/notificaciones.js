/**
 * frontend/src/api/notificaciones.js
 * Notificaciones de la campana (web/APK).
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// NOTIFICACIONES (campana de la web / APK)
// ==========================================

/** Notificaciones del usuario conectado + conteo de no leídas. */
export const getNotificaciones = async (soloNoLeidas = false) => {
    try {
        const response = await api.get('/notificaciones/', {
            params: soloNoLeidas ? { no_leidas: 1 } : {},
        });
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar notificaciones:', error);
        throw error;
    }
};

/** Marca una notificación como leída. */
export const marcarNotificacionLeida = async (id) => {
    try {
        const response = await api.post(`/notificaciones/${id}/leida/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al marcar la notificación ${id}:`, error);
        throw error;
    }
};

/** Marca todas las notificaciones del usuario como leídas. */
export const marcarTodasNotificacionesLeidas = async () => {
    try {
        const response = await api.post('/notificaciones/leer-todas/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al marcar todas las notificaciones:', error);
        throw error;
    }
};
