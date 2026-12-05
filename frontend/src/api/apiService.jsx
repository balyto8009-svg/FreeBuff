/**
 * frontend/src/api/apiService.jsx
 * Punto de entrada de la API: re-exporta el cliente Axios y todos los
 * módulos por dominio (auth, paquetes, remesas, combos, reportes, ...).
 *
 * Los consumidores pueden seguir haciendo:
 *   import api, { getPaquetes } from "../api/apiService";
 */

import { api } from './client';

export { api } from './client';
export * from './auth';
export * from './paquetes';
export * from './clientes';
export * from './config';
export * from './destinatarios';
export * from './tracking';
export * from './reportes';
export * from './bultos';
export * from './registros';
export * from './holguin';
export * from './usuarios';
export * from './importador';
export * from './remesas';
export * from './combos';
export * from './notificaciones';
export * from './mapa';

export default api;
