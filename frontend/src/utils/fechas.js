/**
 * frontend/src/utils/fechas.js
 * Formato de fechas y horas compartido por toda la UI.
 *
 * Toda hora visible en la app se muestra en formato 12 horas con
 * a. m. / p. m. (hour12), en lugar del reloj 24 h por defecto de es-ES.
 */

const OPCIONES_HORA_12 = { hour12: true };

/**
 * Fecha y hora completas en 12 h (a. m./p. m.),
 * p. ej. "18/10/2026, 3:45:12 p. m.".
 * Acepta string ISO o Date. Devuelve null si el valor falta o es inválido,
 * para que cada vista muestre su propio marcador de posición ('—', 'N/A'…).
 */
export const fmtFechaHora = (valor, opciones = {}) => {
  if (!valor) return null;
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return null;
  return fecha.toLocaleString('es-ES', { ...OPCIONES_HORA_12, ...opciones });
};

/**
 * Solo la hora en 12 h, p. ej. "3:45 p. m.".
 */
export const fmtHora = (valor, opciones = {}) => {
  if (!valor) return null;
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return null;
  return fecha.toLocaleTimeString('es-ES',
    { hour: '2-digit', minute: '2-digit', ...OPCIONES_HORA_12, ...opciones });
};
