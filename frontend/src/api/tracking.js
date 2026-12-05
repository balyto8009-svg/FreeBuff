/**
 * frontend/src/api/tracking.js
 * Tracking público de envíos.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// TRACKING
// ==========================================

/**
 * Obtiene tracking público por código
 * @param {string} codigo - Código de seguimiento
 * @returns {Promise<Object>} Datos de tracking
 */
export const getTrackingPublico = async (codigo) => {
    try {
        const response = await api.get(`/tracking/publico/${codigo}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener tracking de ${codigo}:`, error);
        throw error;
    }
};
