// frontend/src/config/media.js
//
// Base URL de los archivos multimedia servidos por Django (fotos de bultos,
// recepciones y entregas: rutas /media/...).
//
// Externalizada en VITE_MEDIA_BASE (igual que VITE_API_URL) para que en
// producción apunte al dominio real sin tocar código: define la variable
// en frontend/.env antes de `npm run build`. El default coincide con el
// backend local de desarrollo.
export const MEDIA_BASE = import.meta.env.VITE_MEDIA_BASE || 'http://127.0.0.1:8000';

/**
 * Convierte una ruta relativa de media (p. ej. /media/fotos/x.jpg) en URL
 * absoluta. Las URLs que ya son absolutas (empiezan por http) pasan intactas;
 * devuelve null si no hay ruta.
 */
export const urlMedia = (ruta) =>
  ruta ? (ruta.startsWith('http') ? ruta : `${MEDIA_BASE}${ruta}`) : null;
