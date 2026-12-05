/**
 * frontend/src/api/paquetes.js
 * Paquetes: stats del dashboard, CRUD, estados, consolidación, historial y factura PDF.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api, API_URL } from './client';

// ==========================================
// PAQUETES
// ==========================================

/**
 * Obtiene estadísticas del dashboard
 * @returns {Promise<Object>} Estadísticas
 */
export const getStats = async () => {
    try {
        const response = await api.get('/paquetes/stats/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener estadísticas:', error);
        throw error;
    }
};

/**
 * Obtiene lista de paquetes con filtros
 * @param {Object} params - Parámetros de filtro
 * @returns {Promise<Object>} Lista de paquetes
 */
export const getPaquetes = async (params = {}) => {
    try {
        const response = await api.get('/paquetes/', { params });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener paquetes:', error);
        throw error;
    }
};

/**
 * Obtiene un paquete por ID
 * @param {number} id - ID del paquete
 * @returns {Promise<Object>} Datos del paquete
 */
export const getPaquete = async (id) => {
    try {
        const response = await api.get(`/paquetes/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener paquete ${id}:`, error);
        throw error;
    }
};

/**
 * Crea un nuevo paquete
 * @param {Object} data - Datos del paquete
 * @returns {Promise<Object>} Paquete creado
 */
export const createPaquete = async (data) => {
    try {
        // Si recibimos FormData, dejamos que el navegador ponga el content-type multipart
        const esFormData = typeof FormData !== 'undefined' && data instanceof FormData;
        const response = await api.post('/paquetes/', data, esFormData ? {
            headers: { 'Content-Type': 'multipart/form-data' }
        } : undefined);
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear paquete:', error);
        throw error;
    }
};

// Alias en español mantenido por compatibilidad con NuevoPaqueteModal
export const crearPaquete = createPaquete;

/**
 * Actualiza un paquete (multipart si se envía FormData, JSON en otro caso).
 */
export const actualizarPaquete = async (id, data) => {
    try {
        const esFormData = typeof FormData !== 'undefined' && data instanceof FormData;
        const response = await api.put(`/paquetes/${id}/`, data, esFormData ? {
            headers: { 'Content-Type': 'multipart/form-data' }
        } : undefined);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar paquete ${id}:`, error);
        throw error;
    }
};

// Alias en inglés mantenido por compatibilidad
export const updatePaquete = actualizarPaquete;

/**
 * Elimina un paquete
 * @param {number} id - ID del paquete
 * @returns {Promise<Object>} Respuesta
 */
export const deletePaquete = async (id) => {
    try {
        const response = await api.delete(`/paquetes/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al eliminar paquete ${id}:`, error);
        throw error;
    }
};

/**
 * Cambia el estado de un paquete
 * @param {number} id - ID del paquete
 * @param {string} estado - Nuevo estado
 * @param {string} observacion - Observación
 * @returns {Promise<Object>} Respuesta
 */
export const cambiarEstadoPaquete = async (id, estado, observacion = '') => {
    try {
        const response = await api.post(`/paquetes/${id}/cambiar-estado/`, {
            estado,
            observacion
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al cambiar estado del paquete ${id}:`, error);
        throw error;
    }
};

/**
 * Consolida paquetes en un envío
 * @param {number[]} paqueteIds - IDs de paquetes
 * @param {Object} datosEnvio - Datos del envío
 * @returns {Promise<Object>} Envío creado
 */
export const consolidarPaquetes = async (paqueteIds, datosEnvio = {}) => {
    try {
        const response = await api.post('/paquetes/consolidar/', {
            paquete_ids: paqueteIds,
            datos_envio: datosEnvio
        });
        return response.data;
    } catch (error) {
        console.error('❌ Error al consolidar paquetes:', error);
        throw error;
    }
};

/**
 * Obtiene historial de estados de un paquete
 * @param {number} id - ID del paquete
 * @returns {Promise<Object>} Historial
 */
export const getHistorialPaquete = async (id) => {
    try {
        const response = await api.get(`/paquetes/${id}/historial/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener historial del paquete ${id}:`, error);
        throw error;
    }
};
/**
 * Obtiene la URL para descargar la factura PDF de un paquete
 * (link directo: el navegador lo abre/descarga con la sesión de cookies).
 */
export const getFacturaUrl = (paqueteId) => `${API_URL}paquete/${paqueteId}/factura/`;
