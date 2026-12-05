/**
 * frontend/src/api/remesas.js
 * Remesas (Miami -> Holguín): CRUD, pagos, entrega, configuración y tasa de Toque.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api, API_URL } from './client';

// ==========================================
// REMESAS (envío de dinero Miami -> Holguín)
// ==========================================

/** Lista de remesas (filtros: estado, search) + % de envío vigente. */
export const getRemesas = async (params = {}) => {
    try {
        const response = await api.get('/remesas/', { params });
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar remesas:', error);
        throw error;
    }
};

/** Registra la solicitud de remesa (cliente, destinatario, monto, método). */
export const crearRemesa = async (data) => {
    try {
        const response = await api.post('/remesas/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al registrar la remesa:', error);
        throw error;
    }
};

/** Detalle de una remesa. */
export const getRemesa = async (id) => {
    try {
        const response = await api.get(`/remesas/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al cargar la remesa ${id}:`, error);
        throw error;
    }
};

/** Confirma el pago: pasa a 'pagada' y notifica al personal de destino. */
export const confirmarPagoRemesa = async (id, data = {}) => {
    try {
        const response = await api.post(`/remesas/${id}/confirmar-pago/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al confirmar el pago de la remesa ${id}:`, error);
        throw error;
    }
};

/** Cola de Operaciones Destino: remesas por entregar + entregadas hoy. */
export const getRemesasPendientes = async () => {
    try {
        const response = await api.get('/remesas/pendientes/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar remesas pendientes:', error);
        throw error;
    }
};

/** Entrega una remesa con foto de constancia (multipart/form-data). */
export const entregarRemesa = async (id, formData) => {
    try {
        const response = await api.post(`/remesas/${id}/entregar/`, formData, {
            headers: { 'Content-Type': 'multipart/form-data' },
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al entregar la remesa ${id}:`, error);
        throw error;
    }
};

/** Cancela una remesa no entregada. */
export const cancelarRemesa = async (id) => {
    try {
        const response = await api.post(`/remesas/${id}/cancelar/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al cancelar la remesa ${id}:`, error);
        throw error;
    }
};

/** Edita una remesa (Miami): monto, moneda, método, referencia, destinatario. */
export const editarRemesa = async (id, data) => {
    try {
        const response = await api.patch(`/remesas/${id}/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al editar la remesa ${id}:`, error);
        throw error;
    }
};

/**
 * Obtiene la URL de la factura PDF de una remesa
 * (link directo: el navegador lo abre/descarga con la sesión de cookies).
 */
export const getFacturaRemesaUrl = (remesaId) => `${API_URL}remesas/${remesaId}/factura/`;



/** Configuración del % de envío (lectura para todos; cambio solo admins). */
export const getConfigRemesas = async () => {
    try {
        const response = await api.get('/remesas/config/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar la configuración de remesas:', error);
        throw error;
    }
};

export const actualizarConfigRemesas = async (porcentaje) => {
    try {
        const response = await api.put('/remesas/config/', { porcentaje_envio: porcentaje });
        return response.data;
    } catch (error) {
        console.error('❌ Error al actualizar el costo de envío:', error);
        throw error;
    }
};

/** Tasa informal elToque USD→MN (lectura para todos; cambio solo admins). */
export const getTasaToque = async () => {
    try {
        const response = await api.get('/remesas/config/tasa-toque/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar la tasa elToque:', error);
        throw error;
    }
};

/** Actualiza la tasa elToque vigente (solo admins); registra el historial. */
export const actualizarTasaToque = async (tasa) => {
    try {
        const response = await api.put('/remesas/config/tasa-toque/', { tasa });
        return response.data;
    } catch (error) {
        console.error('❌ Error al actualizar la tasa elToque:', error);
        throw error;
    }
};

/** Sincroniza la tasa elToque desde elToque.com (solo admins). */
export const sincronizarTasaToque = async () => {
    try {
        const response = await api.post('/remesas/config/tasa-toque/sincronizar/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al sincronizar la tasa elToque:', error);
        throw error;
    }
};

/** Histórico de tasas elToque (más reciente primero) para la gráfica. */
export const getHistorialTasaToque = async () => {
    try {
        const response = await api.get('/remesas/config/tasa-toque/historial/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar el historial de tasas elToque:', error);
        throw error;
    }
};

/** Búsqueda rápida de clientes para el formulario de remesas. */
export const buscarClientesRemesas = async (search = '') => {
    try {
        const response = await api.get('/remesas/clientes/', { params: { search } });
        return response.data?.resultados || [];
    } catch (error) {
        console.error('❌ Error al buscar clientes:', error);
        throw error;
    }
};
