/**
 * frontend/src/api/reportes.js
 * Reportes: resumen, series, exportaciones (CSV/Excel/GPX), repartos, envíos mensuales e ingresos.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api } from './client';

// ==========================================
// REPORTES
// ==========================================

/**
 * Obtiene resumen general de reportes
 * @param {string} [periodo] dia|semana|mes|anio|total (default: total)
 * @returns {Promise<Object>} Resumen
 */
export const getReporteResumen = async (periodo) => {
    try {
        const response = await api.get('/reports/resumen/',
            periodo ? { params: { periodo } } : {});
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener resumen de reportes:', error);
        throw error;
    }
};

/**
 * Series para las GRÁFICAS de Reportes (ingresos y comparativas por módulo).
 * @param {string} periodo dia (últimos 30 días)|mes (últimos 12 meses)|anio (histórico por año)
 * @returns {Promise<Object>} { periodo, series: [{clave, paquetes, remesas,
 *   combos, total, ingresos, ingresos_paquetes, ingresos_remesas,
 *   ingresos_combos}], ingresos_totales }
 */
export const getReporteSeries = async (periodo = 'mes') => {
    try {
        const response = await api.get('/reports/series/', { params: { periodo } });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener las series de reportes:', error);
        throw error;
    }
};

/**
 * Descarga el resumen de reportes en PDF o Excel respetando el período
 * seleccionado en la página.
 * @param {'pdf'|'excel'} formato
 * @param {string} periodo dia|semana|mes|anio|total
 * @returns {Promise<string>} Nombre del archivo descargado
 */
export const exportarResumenReportes = async (formato, periodo = 'total') => {
    try {
        const response = await api.get('/reports/resumen/export/', {
            params: { formato, periodo },
            responseType: 'blob',
        });
        const disp = response.headers?.['content-disposition'] || '';
        const m = disp.match(/filename="?([^";]+)"?/i);
        const nombre = m ? m[1]
            : `resumen_reportes.${formato === 'excel' ? 'xlsx' : 'pdf'}`;
        const url = window.URL.createObjectURL(new Blob([response.data]));
        const link = document.createElement('a');
        link.href = url;
        link.download = nombre;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
        return nombre;
    } catch (error) {
        console.error('❌ Error al exportar el resumen de reportes:', error);
        throw error;
    }
};

/**
 * Descarga el GPX de entregas pendientes por reparto (GPS del mensajero).
 * @param {string} periodo dia|semana|mes|anio|total
 * @param {Object} opciones {} → todos los repartos en un GPX;
 *   { reparto: 'Vista Alegre' } → solo la ruta de ese reparto;
 *   { modulo: 'remesas' } → solo entregas de ese módulo (paquetes|remesas|combos);
 *   { zip: true } → ZIP con un GPX por reparto (uno para cada mensajero).
 * @returns {Promise<string>} Nombre del archivo descargado
 */
export const exportarEntregasGpx = async (periodo = 'total', opciones = {}) => {
    try {
        const params = { periodo };
        if (opciones.reparto) params.reparto = opciones.reparto;
        if (opciones.modulo) params.modulo = opciones.modulo;
        if (opciones.zip) params.zip = 1;
        const response = await api.get('/reports/resumen/export-gpx/', {
            params,
            responseType: 'blob',
        });
        const disp = response.headers?.['content-disposition'] || '';
        const m = disp.match(/filename="?([^";]+)"?/i);
        const nombre = m ? m[1] : 'entregas_reparto.gpx';
        const url = window.URL.createObjectURL(new Blob([response.data]));
        const link = document.createElement('a');
        link.href = url;
        link.download = nombre;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
        return nombre;
    } catch (error) {
        // Con responseType 'blob' el JSON de error del backend llega como
        // Blob: se relee para mostrar el motivo (p. ej. sin entregas GPS).
        let mensaje = 'No se pudo exportar el GPX';
        try {
            if (error?.response?.data instanceof Blob) {
                const datos = JSON.parse(await error.response.data.text());
                if (datos?.error) mensaje = datos.error;
            }
        } catch { /* se mantiene el mensaje genérico */ }
        console.error('❌ Error al exportar el GPX de entregas por reparto:', error);
        throw new Error(mensaje);
    }
};

/**
 * Repartos con entregas pendientes CON coordenadas (para el selector de
 * «ruta de un reparto» en Reportes).
 * @param {string} periodo dia|semana|mes|anio|total
 * @returns {Promise<Array>} [{ reparto: 'Vista Alegre', total: 4 }, ...]
 */
export const getRepartosEntregas = async (periodo = 'total') => {
    const response = await api.get('/reports/resumen/entregas-repartos/', {
        params: { periodo },
    });
    return response.data?.repartos || [];
};

/**
 * Obtiene reporte de envíos por mes
 * @returns {Promise<Object>} Datos mensuales
 */
export const getReporteEnviosMensual = async () => {
    try {
        const response = await api.get('/reports/envios-mensual/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener envíos mensuales:', error);
        throw error;
    }
};

/**
 * Obtiene reporte de ingresos detallado
 * @param {string} fechaInicio - Fecha inicio (YYYY-MM-DD)
 * @param {string} fechaFin - Fecha fin (YYYY-MM-DD)
 * @returns {Promise<Object>} Datos de ingresos
 */
export const getReporteIngresos = async (fechaInicio, fechaFin) => {
    try {
        const params = {};
        if (fechaInicio) params.fecha_inicio = fechaInicio;
        if (fechaFin) params.fecha_fin = fechaFin;
        const response = await api.get('/reports/ingresos-detalle/', { params });
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener ingresos:', error);
        throw error;
    }
};
