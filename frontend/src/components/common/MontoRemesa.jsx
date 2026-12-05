// frontend/src/components/common/MontoRemesa.jsx
// Ubicación: Miami305/frontend/src/components/common/MontoRemesa.jsx
//
// DESCRIPCIÓN:
// Muestra el monto de una remesa con color según la MONEDA DE ENTREGA:
//   - USD  → verde
//   - CUP  → carmelita (marrón)
// Se usa igual en Gestión de Remesas y en Registros para que el monto se
// lea de un vistazo en cualquier tabla.

const VERDE_USD = '#2e7d32';
const CARMELITA_CUP = '#8d4b1f';

/** Color del monto según la moneda de entrega de la remesa. */
export const colorMontoRemesa = (monedaEntrega) =>
  (monedaEntrega === 'mn' ? CARMELITA_CUP : VERDE_USD);

/** Texto del monto: en la moneda de entrega (CUP usa la tasa elToque). */
export const textoMontoRemesa = (remesa, tasaToque) => {
  const monto = Number(remesa?.monto_usd || 0);
  if (remesa?.moneda_entrega === 'mn') {
    const mn = Number(remesa?.monto_entregado_mn || monto * (parseFloat(tasaToque) || 720));
    return `${mn.toLocaleString('es-ES')} CUP`;
  }
  return `${monto.toLocaleString('es-ES')} USD`;
};

/**
 * <MontoRemesa remesa={r} tasaToque={tasa} /> → monto en su moneda y color.
 */
const MontoRemesa = ({ remesa, tasaToque }) => (
  <strong style={{ color: colorMontoRemesa(remesa?.moneda_entrega) }}>
    {textoMontoRemesa(remesa, tasaToque)}
  </strong>
);

export default MontoRemesa;
