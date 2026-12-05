/**
 * frontend/src/api/usuarios.js
 * Usuarios del personal (solo admin/supervisor).
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// USUARIOS DEL PERSONAL (solo admin/supervisor)
// ==========================================

/**
 * Lista los usuarios del personal.
 */
export const getUsuarios = async () => {
    try {
        const response = await api.get('/users/usuarios/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener usuarios:', error);
        throw error;
    }
};

/**
 * Crea un usuario del personal (solo admin/supervisor).
 */
export const createUsuario = async (data) => {
    try {
        const response = await api.post('/users/usuarios/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear usuario:', error);
        throw error;
    }
};

/**
 * Actualiza un usuario del personal (solo admin/supervisor).
 */
export const updateUsuario = async (id, data) => {
    try {
        const response = await api.put(`/users/usuarios/${id}/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar usuario ${id}:`, error);
        throw error;
    }
};

/**
 * Elimina un usuario (solo admin/supervisor). Si tiene registros asociados
 * el backend lo desactiva en lugar de borrarlo.
 */
export const deleteUsuario = async (id) => {
    try {
        const response = await api.delete(`/users/usuarios/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al eliminar usuario ${id}:`, error);
        throw error;
    }
};
