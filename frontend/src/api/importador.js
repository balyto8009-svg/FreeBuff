/**
 * frontend/src/api/importador.js
 * Importador de facturas escaneadas: subida, revisión, confirmación y descarte.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api, API_URL } from './client';

// ==========================================
// IMPORTADOR DE FACTURAS ESCANEADAS (revisión antes de guardar)
// ==========================================

/**
 * Sube imágenes seleccionadas desde el navegador (input webkitdirectory)
 * y las encola en el análisis. formData: clave 'imagenes'.
 */
export const subirFacturas = async (archivos) => {
    try {
        const formData = new FormData();
        archivos.forEach(a => formData.append('imagenes', a));
        const response = await api.post('/importador/subir/', formData, {
            headers: { 'Content-Type': 'multipart/form-data' },
        });
        return response.data;
    } catch (error) {
        console.error('❌ Error al subir facturas:', error);
        throw error;
    }
};

/**
 * Escanea una carpeta del servidor y encola su análisis (OCR + parser).
 * Responde al instante; el análisis corre en segundo plano.
 */
export const escanearCarpeta = async (carpeta) => {
    try {
        const response = await api.post('/importador/escanear/', { carpeta });
        return response.data;
    } catch (error) {
        console.error('❌ Error al escanear carpeta:', error);
        throw error;
    }
};

/**
 * Lista las facturas en revisión con su estado y resumen de la cola.
 */
export const getFacturasRevision = async () => {
    try {
        const response = await api.get('/importador/facturas/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al obtener facturas en revisión:', error);
        throw error;
    }
};

/**
 * Detalle de una factura (datos extraídos por el OCR/parser + coordenadas).
 * usarNominatim: activa la geolocalización automática (reparto + Nominatim)
 * para el mapa de revisión; si está en false solo se usa la base del reparto.
 */
export const getFacturaRevision = async (hash, usarNominatim = true) => {
    try {
        const response = await api.get(`/importador/facturas/${hash}/`, {
            params: { nominatim: usarNominatim ? 1 : 0 },
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener la factura ${hash}:`, error);
        throw error;
    }
};

/** URL de la imagen escaneada (para la vista previa). */
export const imagenFacturaUrl = (hash) => `${API_URL}importador/facturas/${hash}/imagen/`;

/**
 * Confirma la factura: la importa a la BD con las correcciones del formulario.
 */
export const confirmarFactura = async (hash, datos, usarNominatim = false, estado = 'en_cuba') => {
    try {
        const response = await api.post(`/importador/facturas/${hash}/confirmar/`, {
            datos, usar_nominatim: usarNominatim, estado,
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al confirmar la factura ${hash}:`, error);
        throw error;
    }
};

/** Descarta una factura (no se importa). */
export const descartarFactura = async (hash) => {
    try {
        const response = await api.post(`/importador/facturas/${hash}/descartar/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al descartar la factura ${hash}:`, error);
        throw error;
    }
};

/** Reintenta el análisis OCR de una factura que falló. */
export const reintentarFactura = async (hash) => {
    try {
        const response = await api.post(`/importador/facturas/${hash}/reintentar/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al reintentar la factura ${hash}:`, error);
        throw error;
    }
};
