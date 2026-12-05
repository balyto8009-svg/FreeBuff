/**
 * frontend/src/api/mapa.js
 * Teselas del mapa (caché offline en el servidor).
 *
 * Extraído de apiService.jsx en la división por dominios.
 * La instancia Axios (api) y API_URL viven en ./client.
 */
import { API_URL } from './client';

// ==========================================
// TESELAS DEL MAPA (caché offline en el servidor)
// ==========================================

/**
 * URL del servidor de teselas del mapa. El backend (GET /api/tiles/<z>/<x>/<y>.png)
 * sirve primero la copia local (frontend/public/tiles) y, si no existe,
 * descarga la tesela online y LA GUARDA en la carpeta para el uso offline.
 * La base se resuelve UNA sola vez por sesión del navegador: si el usuario
 * se queda sin internet a mitad de sesión, la URL ya está fijada y el mapa
 * sigue funcionando con las teselas guardadas.
 */
export const tileUrl = () => {
    const guardada = sessionStorage.getItem('tilesBase');
    if (guardada) return guardada;
    let base = API_URL;                       // p. ej. http://localhost:8000/api/
    try { if (!new URL(base).host) base = '/'; } catch { base = '/'; }
    base = base.endsWith('/') ? base : `${base}/`;
    sessionStorage.setItem('tilesBase', base);
    return base;
};
