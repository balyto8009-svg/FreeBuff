/**
 * frontend/src/api/clientes.js
 * Clientes: CRUD.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// CLIENTES
// ==========================================

/**
 * Obtiene lista de clientes
 * @param {string} search - Término de búsqueda
 * @returns {Promise<Object>} Lista de clientes
 */
export const getClientes = async (search = '') => {
    try {
        const response = await api.get('/clientes/', { params: { search } });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener clientes:', error);
        throw error;
    }
};

/**
 * Crea un nuevo cliente
 * @param {Object} data - Datos del cliente
 * @returns {Promise<Object>} Cliente creado
 */
export const createCliente = async (data) => {
    try {
        const response = await api.post('/clientes/crear/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear cliente:', error);
        throw error;
    }
};

/**
 * Elimina un cliente (solo admin/supervisor)
 * @param {number} id - ID del cliente
 * @returns {Promise<Object>} Respuesta
 */
export const deleteCliente = async (id) => {
    try {
        const response = await api.delete(`/clientes/${id}/eliminar/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al eliminar cliente ${id}:`, error);
        throw error;
    }
};

/**
 * Actualiza un cliente (Miami: admin/supervisor/empleado)
 * @param {number} id - ID del cliente
 * @param {Object} data - Datos a actualizar
 * @returns {Promise<Object>} Cliente actualizado
 */
export const updateCliente = async (id, data) => {
    try {
        const response = await api.put(`/clientes/${id}/editar/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar cliente ${id}:`, error);
        throw error;
    }
};
