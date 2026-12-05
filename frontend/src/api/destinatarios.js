/**
 * frontend/src/api/destinatarios.js
 * Destinatarios: consulta por cliente, CRUD y URL del GPX.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api, API_URL } from './client';

// ==========================================
// DESTINATARIOS
// ==========================================

/**
 * Obtiene destinatarios por cliente
 * @param {number} clienteId - ID del cliente
 * @returns {Promise<Object>} Lista de destinatarios
 */
export const getDestinatariosPorCliente = async (clienteId) => {
    try {
        const response = await api.get(`/destinatarios/por-cliente/${clienteId}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener destinatarios del cliente ${clienteId}:`, error);
        throw error;
    }
};
// ==========================================
// DESTINATARIOS (CRUD + GPX)
// ==========================================

/**
 * Lista destinatarios, opcionalmente filtrados por cliente o búsqueda.
 */
export const getDestinatarios = async (params = {}) => {
    try {
        const response = await api.get('/destinatarios/', { params });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener destinatarios:', error);
        throw error;
    }
};

/**
 * Crea un destinatario vinculado a un cliente.
 */
export const createDestinatario = async (data) => {
    try {
        const response = await api.post('/destinatarios/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear destinatario:', error);
        throw error;
    }
};

/**
 * Actualiza un destinatario existente.
 */
export const updateDestinatario = async (id, data) => {
    try {
        const response = await api.put(`/destinatarios/${id}/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar destinatario ${id}:`, error);
        throw error;
    }
};

/**
 * Elimina un destinatario (solo si no tiene paquetes).
 */
export const deleteDestinatario = async (id) => {
    try {
        const response = await api.delete(`/destinatarios/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al eliminar destinatario ${id}:`, error);
        throw error;
    }
};

/**
 * URL para exportar los destinatarios a GPX (Locus Map / OsmAnd offline).
 */
export const getGpxUrl = (filtros = {}) => {
    const qs = new URLSearchParams(filtros).toString();
    return `${API_URL}destinatarios/gpx/${qs ? '?' + qs : ''}`;
};
