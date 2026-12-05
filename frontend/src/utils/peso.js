/**
 * frontend/src/utils/peso.js
 * Ubicación: Miami305/frontend/src/utils/peso.js
 *
 * Utilidades de conversión de peso.
 *
 * El backend almacena y tarifa los pesos en KILOGRAMOS (peso_total_kg,
 * pesos_categoria y peso_total de los bultos). Toda la interfaz, en cambio,
 * muestra y captura los pesos en LIBRAS (Lb), que es la unidad de medida del
 * negocio. Estas funciones hacen de frontera entre ambas unidades para no
 * tocar el modelo de datos ni el cálculo de la tarifa.
 */

// 1 kg = 2.2046226218 lb
export const KG_A_LB = 2.2046226218;

/** Convierte kilogramos a libras. */
export const kgALb = (kg) => (Number(kg) || 0) * KG_A_LB;

/** Convierte libras a kilogramos. */
export const lbAKg = (lb) => (Number(lb) || 0) / KG_A_LB;

/** Formatea un peso dado en kg como texto en libras (por defecto 2 decimales). */
export const formatearLb = (kg, decimales = 2) => `${kgALb(kg).toFixed(decimales)} Lb`;

/** Formatea un peso dado en kg sin la unidad, solo el número en libras. */
export const numeroLb = (kg, decimales = 2) => kgALb(kg).toFixed(decimales);

/** Redondea libras a 2 decimales (útil al enviar al backend). */
export const redondearLb = (lb, decimales = 2) => Number((Number(lb) || 0).toFixed(decimales));
