/**
 * frontend/src/components/common/MapaRutas.jsx
 *
 * Mapa de las rutas de entrega por reparto (mismo orden de paradas que el
 * GPX exportado): una polilínea por reparto que une sus paradas en orden,
 * con marcadores numerados (1, 2, 3…) y popup con los datos de la entrega.
 * El backend entrega las paradas ya ordenadas con el mismo optimizador de
 * vecino más cercano que usa el GPX (_rutas_gpx), así que el mapa y el
 * archivo del mensajero muestran exactamente la misma ruta.
 */
import { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';

// Corrige las rutas de los iconos al empaquetar con Vite
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

// Centro por defecto: ciudad de Holguín, Cuba
const CENTRO_HOLGUIN = [20.88691871, -76.25923043];

// Un color por reparto (rotan para poder distinguirlos en el mapa)
const COLORES = ['#722ed1', '#1890ff', '#13c2c2', '#fa8c16', '#eb2f96', '#52c41a'];

// Marcador numerado: círculo con el número de parada dentro
const iconoParada = (numero, color) => L.divIcon({
  className: '',
  html: `<div style="
    background:${color};color:#fff;border:2px solid #fff;border-radius:50%;
    width:24px;height:24px;display:flex;align-items:center;justify-content:center;
    font-size:12px;font-weight:700;box-shadow:0 1px 4px rgba(0,0,0,.4);
  ">${numero}</div>`,
  iconSize: [24, 24],
  iconAnchor: [12, 12],
  popupAnchor: [0, -12],
});

const MapaRutas = ({ repartos }) => {
  const containerRef = useRef(null);
  const mapRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return undefined;

    const map = L.map(containerRef.current).setView(CENTRO_HOLGUIN, 13);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);

    const puntos = [];
    (repartos || []).forEach((rep, i) => {
      const color = COLORES[i % COLORES.length];
      const paradas = (rep.paradas || []).filter(
        (p) => p.lat != null && p.lon != null,
      );
      if (!paradas.length) return;

      const puntosRuta = paradas.map((p) => [Number(p.lat), Number(p.lon)]);
      puntos.push(...puntosRuta);

      // Línea de la ruta en el MISMO orden que el GPX (las paradas ya
      // llegan ordenadas del backend con el optimizador de vecino más
      // cercano, _rutas_gpx).
      L.polyline(puntosRuta, { color, weight: 3, opacity: 0.75 }).addTo(map);

      paradas.forEach((p, j) => {
        L.marker([Number(p.lat), Number(p.lon)], {
          icon: iconoParada(j + 1, color),
        })
          .addTo(map)
          .bindPopup(
            `<b>${j + 1}. ${p.codigo || ''}</b><br/>`
            + `${p.destinatario || ''}<br/>`
            + `${p.domicilio || ''}`
            + (p.telefono ? `<br/>📞 ${p.telefono}` : '')
            + `<br/><span style="color:${color}">${rep.reparto}`
            + ` · ${rep.total} entregas</span>`,
          );
      });
    });

    // Encuadrar todas las paradas de un solo vistazo
    if (puntos.length) {
      map.fitBounds(L.latLngBounds(puntos), { padding: [30, 30] });
    } else {
      map.setView(CENTRO_HOLGUIN, 12);
    }

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repartos]);

  return (
    <div>
      {/* Leyenda: un color por reparto, en el mismo orden del GPX */}
      <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', marginBottom: 8 }}>
        {(repartos || []).map((rep, i) => (
          <span
            key={rep.reparto}
            style={{ fontSize: 12, color: COLORES[i % COLORES.length] }}
          >
            ● {rep.reparto} ({rep.total} entregas
            {rep.km != null ? `, ${rep.km} km` : ''})
          </span>
        ))}
      </div>
      <div
        ref={containerRef}
        style={{
          height: '100%', minHeight: 480, width: '100%',
          borderRadius: 8, border: '1px solid #d9d9d9',
        }}
      />
    </div>
  );
};

MapaRutas.defaultProps = {
  repartos: [],
};

export default MapaRutas;
