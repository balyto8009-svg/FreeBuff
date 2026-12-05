/**
 * frontend/src/api/registros.js
 * Registros (bitácora): envíos, entregas y estadísticas de mensajeros.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// REGISTROS (BITÁCORA #15)
// ==========================================

/**
 * Corrección #15: historial de cambios de estado de los paquetes.
 * Filtros: { fecha: 'YYYY-MM-DD', estado: 'en_transito' }
 */
export const getRegistros = async (filtros = {}) => {
    try {
        const response = await api.get('/registros/', { params: filtros });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener registros:', error);
        throw error;
    }
};

/**
 * Corrección #15: entregas realizadas (con constancia fotográfica).
 * Filtro: { fecha: 'YYYY-MM-DD' }
 */
export const getRegistrosEntregas = async (filtros = {}) => {
    try {
        const response = await api.get('/registros/entregas/', { params: filtros });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener entregas:', error);
        throw error;
    }
};

/**
 * Estadísticas tipo dashboard del desempeño de los mensajeros.
 * Filtros: { desde: 'YYYY-MM-DD', hasta: 'YYYY-MM-DD' }
 */
export const getEstadisticasMensajeros = async (filtros = {}) => {
    try {
        const response = await api.get('/estadisticas/mensajeros/', { params: filtros });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener estadísticas de mensajeros:', error);
        throw error;
    }
};
