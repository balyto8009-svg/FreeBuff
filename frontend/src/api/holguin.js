/**
 * frontend/src/api/holguin.js
 * Operaciones Holguín: recepción/desembalaje de bultos, entregas y paquetes por reparto.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// OPERACIONES HOLGUÍN
// ==========================================

/**
 * Recepciona el bulto llegado del aeropuerto y desembala sus paquetes
 * (pasan a estado 'en_cuba', listos para reparto).
 */
export const recibirYDesembalarBulto = async (codigoBulto, horaLlegada = null) => {
    try {
        const response = await api.post('/bultos/recibir/', {
            codigo_bulto: codigoBulto,
            hora_llegada: horaLlegada,
        });
        return response.data;
    } catch (error) {
        console.error('❌ Error al recibir bulto:', error);
        throw error;
    }
};

/**
 * Paquetes pendientes de entrega agrupados por reparto.
 * Filtros opcionales: { fecha: 'YYYY-MM-DD', reparto: 'COD' }
 */
/**
 * Clasificación Ordenada de Entregas por Reparto UNIFICANDO los tres
 * módulos (paquetes + remesas + combos). Cada entrega trae `modulo`.
 */
export const getEntregasPorReparto = async (filtros = {}) => {
    try {
        const response = await api.get('/holguin/entregas-por-reparto/', { params: filtros });
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar las entregas por reparto:', error);
        throw error;
    }
};

export const getPaquetesPorReparto = async (filtros = {}) => {
    try {
        const response = await api.get('/holguin/paquetes-por-reparto/', { params: filtros });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener paquetes por reparto:', error);
        throw error;
    }
};

/**
 * Registra la entrega de un paquete con foto de constancia.
 * El backend estampa la marca de agua "ENTREGADO + fecha + hora".
 */
export const registrarEntregaConFoto = async (paqueteId, formData) => {
    try {
        const response = await api.post(`/paquetes/${paqueteId}/entrega/`, formData, {
            headers: { 'Content-Type': 'multipart/form-data' }
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al registrar entrega del paquete ${paqueteId}:`, error);
        throw error;
    }
};
