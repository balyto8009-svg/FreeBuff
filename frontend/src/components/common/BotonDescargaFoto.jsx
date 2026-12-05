// frontend/src/components/common/BotonDescargaFoto.jsx
//
// Botón de descarga de una constancia fotográfica (/media/...) junto a su
// miniatura en los modales de detalle (remesas y combos).
//
// Descarga por blob para respetar el nombre sugerido del archivo (el
// atributo `download` de <a> no funciona cross-origin con el API en :8000
// y el frontend en :5173). Si el fetch falla (red/CORS), abre la imagen en
// otra pestaña para que el usuario la guarde manualmente.
import { useState } from 'react';
import { Button, Tooltip, message } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';
import { urlMedia } from '../../config/media';

const BotonDescargaFoto = ({ ruta, nombre, size = 'small', texto }) => {
  const [descargando, setDescargando] = useState(false);
  if (!ruta) return null;

  const descargar = async () => {
    const url = urlMedia(ruta);
    setDescargando(true);
    try {
      const resp = await fetch(url, { credentials: 'include' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = nombre || url.split('/').pop() || 'constancia.jpg';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(link.href);
    } catch (e) {
      // Fallback: ver la imagen para guardarla manualmente
      window.open(url, '_blank', 'noopener');
      try {
        message.info('No se pudo descargar directamente; se abrió la imagen para guardarla');
      } catch (e2) { /* noop */ }
    } finally {
      setDescargando(false);
    }
  };

  return (
    <Tooltip title="Descargar la constancia fotográfica">
      <Button size={size} icon={<DownloadOutlined />} loading={descargando} onClick={descargar}>
        {texto}
      </Button>
    </Tooltip>
  );
};

export default BotonDescargaFoto;
