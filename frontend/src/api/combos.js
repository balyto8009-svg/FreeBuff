/**
 * frontend/src/api/combos.js
 * Combos de alimentos: catálogo, productos, órdenes, facturas y entregas parciales.
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { api, API_URL } from './client';

// ==========================================
// COMBOS DE ALIMENTOS (catálogo + órdenes)
// ==========================================

/** Catálogo de combos. Con { activo: 1 } solo devuelve los activos. */
export const getCombos = async (params = {}) => {
    try {
        const response = await api.get('/combos/', { params });
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar los combos:', error);
        throw error;
    }
};

/** Publica un nuevo combo en el catálogo (admin/supervisor). */
export const crearCombo = async (data) => {
    try {
        const response = await api.post('/combos/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear el combo:', error);
        throw error;
    }
};

/** Detalle de un combo del catálogo. */
export const getCombo = async (id) => {
    try {
        const response = await api.get(`/combos/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener el combo ${id}:`, error);
        throw error;
    }
};

/** Edita un combo del catálogo (admin/supervisor). */
export const actualizarCombo = async (id, data) => {
    try {
        const response = await api.put(`/combos/${id}/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al actualizar el combo ${id}:`, error);
        throw error;
    }
};

/**
 * Edita el combo de UNA orden concreta: el backend crea (o reutiliza) una
 * copia «X Personalizado» ligada a esa orden y el combo original del
 * catálogo queda intacto.
 */
export const editarComboOrden = async (ordenId, data) => {
    try {
        const response = await api.put(`/combos/ordenes/${ordenId}/editar-combo/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al editar el combo de la orden ${ordenId}:`, error);
        throw error;
    }
};

/** Retira un combo del catálogo (borrado suave: activo=false). */
export const eliminarCombo = async (id) => {
    try {
        const response = await api.delete(`/combos/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al eliminar el combo ${id}:`, error);
        throw error;
    }
};

/** Lista de órdenes de combos (filtros: estado, search, desde, hasta). */
export const getOrdenesCombos = async (params = {}) => {
    try {
        const response = await api.get('/combos/ordenes/', { params });
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar las órdenes de combos:', error);
        throw error;
    }
};

/** Detalle de una orden de combo. */
export const getOrdenCombo = async (id) => {
    try {
        const response = await api.get(`/combos/ordenes/${id}/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al obtener la orden ${id}:`, error);
        throw error;
    }
};

/** Registra una orden de combo (Miami): combo + cliente + destinatario. */
export const crearOrdenCombo = async (data) => {
    try {
        const response = await api.post('/combos/ordenes/', data);
        return response.data;
    } catch (error) {
        console.error('❌ Error al registrar la orden de combo:', error);
        throw error;
    }
};

/** Cola de Operaciones Destino: combos por entregar + entregados hoy. */
export const getCombosPendientes = async () => {
    try {
        const response = await api.get('/combos/ordenes/pendientes/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar los combos pendientes:', error);
        throw error;
    }
};

/** Confirma el pago de una orden (pasa a por entregar y notifica a destino). */
export const confirmarPagoCombo = async (id, data = {}) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/confirmar-pago/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al confirmar el pago de la orden ${id}:`, error);
        throw error;
    }
};

/** Productos disponibles para confeccionar combos (autocompletado). */
export const getProductosCombos = async (search = '') => {
    try {
        const response = await api.get('/combos/productos/', { params: search ? { search } : {} });
        return response.data?.resultados || [];
    } catch (error) {
        console.error('❌ Error al cargar los productos de combos:', error);
        return [];
    }
};

/** Lista completa de productos de combos (admin: CRUD desde Configuración). */
export const adminProductosCombos = async (search = '') => {
    try {
        const response = await api.get('/combos/productos/', { params: search ? { search } : {} });
        return response.data?.resultados || [];
    } catch (error) {
        console.error('❌ Error al cargar los productos de combos:', error);
        throw error;
    }
};

/** Crea un producto de combo (admin). */
export const crearProductoCombo = async (nombre) => {
    try {
        const response = await api.post('/combos/productos/', { nombre });
        return response.data;
    } catch (error) {
        console.error('❌ Error al crear el producto de combo:', error);
        throw error;
    }
};

/** Elimina un producto de combo (admin). */
export const eliminarProductoCombo = async (id) => {
    try {
        const response = await api.delete(`/combos/productos/${id}/`);
        return response.data;
    } catch (error) {
        console.error('❌ Error al eliminar el producto de combo:', error);
        throw error;
    }
};

/** Marca un producto del combo como en almacén o comprado (checklist). */
export const marcarProductoCombo = async (id, data) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/checklist/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al marcar el producto de la orden ${id}:`, error);
        throw error;
    }
};

/** Registra la compra real de los productos en Holguín (pasa a 'comprada'). */
export const registrarCompraCombo = async (id, data) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/registrar-compra/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al registrar la compra de la orden ${id}:`, error);
        throw error;
    }
};

/**
 * «Pasar a Entrega»: mueve la orden de «Combos por Comprar» a «Combos».
 * Con { entrega_parcial: true } y productos sin marcar, el backend crea la
 * orden HEREDADA (COM-2026-0009-1) que se queda en «Combos por Comprar»
 * solo con los faltantes (notificación diaria hasta comprarlos).
 */
export const pasarAEntregaCombo = async (id, data = {}) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/pasar-a-entrega/`, data);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al pasar a entrega la orden ${id}:`, error);
        throw error;
    }
};

/** Entrega un combo con foto de constancia estampada. */
export const entregarCombo = async (id, formData) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/entregar/`, formData, {
            headers: { 'Content-Type': 'multipart/form-data' },
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al entregar el combo ${id}:`, error);
        throw error;
    }
};

/** Cancela una orden de combo no entregada. */
export const cancelarOrdenCombo = async (id) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/cancelar/`);
        return response.data;
    } catch (error) {
        console.error(`❌ Error al cancelar la orden ${id}:`, error);
        throw error;
    }
};

/** Puntos de combos por entregar para el Mapa de Destinatarios. */
export const getCombosMapa = async () => {
    try {
        const response = await api.get('/combos/ordenes/mapa/');
        return response.data;
    } catch (error) {
        console.error('❌ Error al cargar los combos del mapa:', error);
        throw error;
    }
};
/**
 * Obtiene la URL de la factura PDF de una orden de combo
 * (link directo: el navegador lo abre/descarga con la sesión de cookies).
 */
export const getFacturaComboUrl = (ordenId) => `${API_URL}combos/ordenes/${ordenId}/factura/`;
/** Completa una entrega PARCIAL de combo con la segunda foto estampada. */
export const completarEntregaCombo = async (id, formData) => {
    try {
        const response = await api.post(`/combos/ordenes/${id}/completar/`, formData, {
            headers: { 'Content-Type': 'multipart/form-data' },
        });
        return response.data;
    } catch (error) {
        console.error(`❌ Error al completar la entrega del combo ${id}:`, error);
        throw error;
    }
};
