/**
 * frontend/src/pages/GestionPage.jsx
 * Ubicación: Miami305/frontend/src/pages/GestionPage.jsx
 *
 * DESCRIPCIÓN:
 * Página "Gestión": reúne en pestañas los módulos que operan desde Miami.
 *   - Paquetes   (ex página "Gestión de Paquetes")
 *   - Remesas    (ex página "Remesas")
 *   - Combos de Alimentos (catálogo + órdenes)
 *   - Confección de Bultos & Maletines (~70 Lb)
 *   - Seguimiento de Bultos (vuelos, salidas, cancelaciones)
 * "Importar Facturas" vive en Configuración (solo pruebas de terreno).
 */
import { useEffect } from 'react';
import { Tabs } from 'antd';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { EncabezadoPagina } from '../brand/Brand';
import PaquetesPage from './PaquetesPage';
import RemesasPage from './RemesasPage';
import CombosPage from './CombosPage';
import BultosPage from './BultosPage';
import SeguimientoBultosPage from './SeguimientoBultosPage';

const GestionPage = () => {
  const { permisos } = useAuth();
  const [params, setParams] = useSearchParams();
  const tabPedida = params.get('tab') || 'paquetes';
  // La pestaña combos/redirección vieja '/gestion?tab=combos' sigue válida
  const tabActiva = tabPedida === 'combos' ? 'combos' : tabPedida;

  const cambiarTab = (clave) => {
    setParams(clave === 'paquetes' ? {} : { tab: clave }, { replace: true });
  };

  // Si la pestaña pedida no existe para este rol, vuelve a la primera.
  // "Importar Facturas" pasó a Configuración (solo pruebas de terreno).
  useEffect(() => {
    const validas = ['paquetes',
      ...(permisos?.verRemesas ? ['remesas'] : []),
      ...(permisos?.verCombos ? ['combos'] : []),
      ...(permisos?.verBultos ? ['bultos', 'seguimiento-bultos'] : [])];
    if (!validas.includes(tabActiva)) cambiarTab(validas[0]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tabActiva, permisos?.verRemesas, permisos?.verCombos, permisos?.verBultos]);

  const items = [
    {
      key: 'paquetes',
      label: '📦 Paquetes',
      children: <PaquetesPage />,
      visible: permisos?.verPaquetes,
    },
    {
      key: 'remesas',
      label: '💵 Remesas',
      children: <RemesasPage />,
      visible: permisos?.verRemesas,
    },
    {
      key: 'combos',
      label: '🎁 Combos',
      children: <CombosPage />,
      visible: permisos?.verCombos,
    },
    {
      key: 'bultos',
      label: '🧳 Confección de Bultos & Maletines',
      children: <BultosPage comoPestana />,
      visible: permisos?.verBultos,
    },
    {
      key: 'seguimiento-bultos',
      label: '🛫 Seguimiento de Bultos',
      children: <SeguimientoBultosPage comoPestana />,
      visible: permisos?.verBultos,
    },
  ].filter((t) => t.visible);

  return (
    <div>
      <EncabezadoPagina
        titulo="Gestión"
        subtitulo="Paquetes, Remesas y Combos: la venta completa de la agencia en Miami."
      />
      <Tabs activeKey={tabActiva} onChange={cambiarTab} items={items} />
    </div>
  );
};

export default GestionPage;
