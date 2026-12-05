/**
 * frontend/src/api/bultos.js
 * Bultos/maletines (Sede Miami): consolidación, etiquetas y salida de vuelo.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// BULTOS / MALETINES (SEDE MIAMI)
// ==========================================

/**
 * Obtiene los paquetes 'recibidos' listos para consolidar en bultos.
 */
export const getPaquetesParaBulto = async () => {
    try {
        const response = await api.get('/bultos/para-bulto/');
        return response.data || response;
    } catch (error) {
        console.error('❌ Error al obtener paquetes para bulto:', error);
        throw error;
    }
};

/**
 * Crea un bulto/maletín con los paquetes seleccionados, foto documental y
 * genera su código imprimible (los paquetes heredan el código).
 */
export const crearBulto = async (formData) => {
    try {
        const response = await api.post('/bultos/crear/', formData, {
            headers: { 'Content-Type': 'multipart/form-data' }
        });
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear bulto:', error);
        throw error;
    }
};

/**
 * Obtiene el detalle imprimible de la etiqueta de un bulto.
 */
export const getEtiquetaBulto = async (envioId) => {
    try {
        const response = await api.get(`/bultos/${envioId}/etiqueta/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener etiqueta del bulto ${envioId}:`, error);
        throw error;
    }
};

/**
 * Cambia manualmente el estado de un bulto desde Operaciones Destino,
 * antes de escanearlo: 'en_curso' (salida confirmada) o 'completado'
 * (recibido en Holguín sin escaneo).
 */
export const cambiarEstadoBulto = async (envioId, estado) => {
    try {
        const response = await api.post(`/bultos/${envioId}/cambiar-estado/`, { estado });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al cambiar estado del bulto ${envioId}:`, error);
        throw error;
    }
};

/**
 * Corrección #15: lista TODOS los bultos (seguimiento).
 * Filtro opcional: { estado: 'consolidado' | 'en_curso' | ... }
 */
export const getBultos = async (filtros = {}) => {
    try {
        const response = await api.get('/bultos/', { params: filtros });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener bultos:', error);
        throw error;
    }
};

/**
 * Corrección #15: detalle completo de un bulto (con paquetes y foto).
 */
export const getBulto = async (envioId) => {
    try {
        const response = await api.get(`/bultos/${envioId}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener bulto ${envioId}:`, error);
        throw error;
    }
};

/**
 * Corrección #10: marca manualmente la salida del vuelo (En tránsito).
 */
export const salirVuelo = async (envioId) => {
    try {
        const response = await api.post(`/bultos/${envioId}/salir/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al marcar salida del bulto ${envioId}:`, error);
        throw error;
    }
};

/**
 * Corrección #10: cancela el envío de un bulto (los paquetes vuelven a Recibido).
 */
export const cancelarBulto = async (envioId) => {
    try {
        const response = await api.post(`/bultos/${envioId}/cancelar/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al cancelar bulto ${envioId}:`, error);
        throw error;
    }
};
