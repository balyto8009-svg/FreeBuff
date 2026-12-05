/**
 * frontend/src/api/config.js
 * Configuración (admin/supervisor): categorías, tarifas, provincias y categorías activas.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// CONFIGURACIÓN: CATEGORÍAS Y TARIFAS (solo admin/supervisor)
// ==========================================

/**
 * Lista completa de categorías (activas e inactivas) con su precio por kg.
 */
export const getCategoriasConfig = async () => {
    try {
        const response = await api.get('/categorias/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener categorías (config):', error);
        throw error;
    }
};

/**
 * Crea una categoría con su precio por kg (solo admin/supervisor).
 */
export const createCategoria = async (data) => {
    try {
        const response = await api.post('/categorias/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear categoría:', error);
        throw error;
    }
};

/**
 * Actualiza una categoría (solo admin/supervisor).
 */
export const updateCategoria = async (id, data) => {
    try {
        const response = await api.put(`/categorias/${id}/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar categoría ${id}:`, error);
        throw error;
    }
};

/**
 * Elimina/desactiva una categoría (solo admin/supervisor).
 */
export const deleteCategoria = async (id) => {
    try {
        const response = await api.delete(`/categorias/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al eliminar categoría ${id}:`, error);
        throw error;
    }
};

/**
 * Clasifica un texto de ejemplo ('1 arroz\n2 queso') con las palabras clave
 * ACTUALES de cada categoría. Devuelve { resultados: [{linea, articulo, categoria}] }.
 */
export const clasificarTextoPreview = async (texto) => {
    try {
        const response = await api.post('/categorias/clasificar/', { texto });
        return response.data;
    } catch (error) {
        console.error('❌ Error al clasificar el texto de ejemplo:', error);
        throw error;
    }
};

/**
 * Lista de provincias con su costo de envío.
 */
export const getProvincias = async () => {
    try {
        const response = await api.get('/provincias/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener provincias:', error);
        throw error;
    }
};

/**
 * Actualiza el costo de envío de una provincia (solo admin/supervisor).
 */
export const updateProvincia = async (id, data) => {
    try {
        const response = await api.put(`/provincias/${id}/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar provincia ${id}:`, error);
        throw error;
    }
};

/**
 * Crea las 16 provincias de Cuba si no existen (solo admin/supervisor).
 */
export const sembrarProvincias = async () => {
    try {
        const response = await api.post('/provincias/sembrar/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al sembrar provincias:', error);
        throw error;
    }
};
/**
 * Obtiene las categorías activas con su precio por kg.
 */
export const getCategoriasActivas = async () => {
    try {
        const response = await api.get('/categorias/activas/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener categorías:', error);
        throw error;
    }
};
