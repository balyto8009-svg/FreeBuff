/**
 * frontend/src/components/common/MapaDestinatario.jsx
 * Ubicación: Miami305/frontend/src/components/common/MapaDestinatario.jsx
 *
 * DESCRIPCIÓN:
 * Mapa de SOLO LECTURA que muestra la ubicación de un destinatario.
 * Solicitud #3: sustituye los enlaces que abrían OpenStreetMap en el
 * navegador — ahora la ubicación se ve dentro de la aplicación con la
 * misma capa offline-first de MapaUbicacion (teselas locales de Holguín
 * + respaldo online tesela a tesela).
 */
import { useEffect, useRef, useState } from 'react';
import { Typography } from 'antd';
import { EnvironmentOutlined } from '@ant-design/icons';
import { tileUrl } from '../../api/apiService';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';

const { Text } = Typography;

delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
    iconRetinaUrl: markerIcon2x,
    iconUrl: markerIcon,
    shadowUrl: markerShadow,
});

const CENTRO_DEFAULT = [20.88691871, -76.25923043];
const TILES_LOCALES = 'tiles/{z}/{x}/{y}.png';
// Backend con guardado automático: sirve la copia local y, si no existe,
// descarga online y GUARDA la tesela para el uso offline
const TILES_SERVIDOR = `${tileUrl()}tiles/{z}/{x}/{y}.png`;
const TILES_ONLINE = 'https://tile.openstreetmap.de/{z}/{x}/{y}.png';

// Capa de teselas con CADENA DE RESPALDOS por tesela:
//   1) backend /api/tiles/... (copia local; si falta, la descarga online Y LA GUARDA)
//   2) copia empaquetada tiles/... (funciona aunque el servidor no responda)
//   3) proveedor online (último recurso; se desactiva tras 8 fallos seguidos)
// usa fetch para conocer el código HTTP; Vite-dev devuelve index.html (200)
// para teselas inexistentes: exigir tipo imagen evita teselas rotas falsas.
let fallosOnline = 0;
const CapaOfflinePrimero = L.TileLayer.extend({
    initialize(urlServidor, urlLocalVite, urlOnline, opciones) {
        L.TileLayer.prototype.initialize.call(this, urlServidor, opciones);
        this._urlLocalVite = urlLocalVite;
        this._urlOnline = urlOnline;
    },
    createTile(coords, done) {
        const tile = document.createElement('img');
        tile.alt = '';
        // Con el respaldo desactivado (offline confirmado) se omite el
        // proveedor online para no esperar timeouts en vano
        const incluirOnline = CapaOfflinePrimero._respaldoActivo !== false
            && navigator.onLine !== false;
        const plantillas = [
            this._url,                               // 1) backend (sirve y guarda)
            this._urlLocalVite,                      // 2) copia empaquetada
            incluirOnline ? this._urlOnline : null,  // 3) proveedor online
        ].filter(Boolean).map((t) => L.Util.template(t, coords));
        const idxOnline = incluirOnline ? plantillas.length - 1 : -1;
        const cargar = (i) => fetch(plantillas[i], { credentials: 'include' })
            .then((r) => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.blob();
            })
            .then((blob) => {
                if (!blob.type.startsWith('image')) throw new Error('No es imagen');
                tile.src = URL.createObjectURL(blob);
                done();
            })
            .catch(() => {
                if (i + 1 < plantillas.length) { cargar(i + 1); return; }
                if (i === idxOnline) {
                    fallosOnline += 1;
                    if (fallosOnline > 8) CapaOfflinePrimero._respaldoActivo = false;
                }
                tile.style.visibility = 'hidden';
                done();
            });
        cargar(0);
        return tile;
    },
});

/**
 * Props:
 *  - latitud / longitud : coordenadas del destinatario (string o number)
 *  - nombre             : etiqueta del marcador (popup)
 *  - altura             : alto del mapa en px (default 380)
 *  - zoom               : zoom inicial (default 16)
 */
const MapaDestinatario = ({ latitud, longitud, nombre, altura = 380, zoom = 16 }) => {
    const containerRef = useRef(null);
    const mapRef = useRef(null);
    const markerRef = useRef(null);
    const [zoomActual, setZoomActual] = useState(zoom);

    useEffect(() => {
        if (!containerRef.current || mapRef.current) return;

        const lat = parseFloat(latitud);
        const lng = parseFloat(longitud);
        const tieneCoords = !isNaN(lat) && !isNaN(lng);
        const centro = tieneCoords ? [lat, lng] : CENTRO_DEFAULT;

        const map = L.map(containerRef.current).setView(centro, zoom);
        // Cadena por tesela: backend (sirve/guarda) -> copia empaquetada ->
        // proveedor online. Se permite acercar hasta zoom 20 (las teselas z18 se
        // escalan por encima del zoom nativo para no romper el uso offline).
        new CapaOfflinePrimero(TILES_SERVIDOR, TILES_LOCALES, TILES_ONLINE, {
            maxZoom: 20,
            maxNativeZoom: 18,
            attribution: 'Teselas Miami305 &copy; OpenStreetMap',
        }).addTo(map);

        // Mostrar el zoom actual
        setZoomActual(map.getZoom());
        map.on('zoomend', () => setZoomActual(map.getZoom()));

        if (tieneCoords) {
            markerRef.current = L.marker(centro).addTo(map)
                .bindPopup(`<b>${nombre || 'Destinatario'}</b>`);
            setTimeout(() => markerRef.current?.openPopup(), 250);
        }

        mapRef.current = map;
        // Ajuste tras montar dentro de un Modal (el contenedor ya tiene tamaño)
        setTimeout(() => map.invalidateSize(), 150);

        return () => {
            map.remove();
            mapRef.current = null;
            markerRef.current = null;
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // Si cambian las coordenadas (otro destinatario en el mismo modal),
    // se mueve el marcador y se recentra — sin esto el punto quedaba en la
    // posición anterior y parecía "no mostrarse"
    useEffect(() => {
        const map = mapRef.current;
        if (!map) return;
        const lat = parseFloat(latitud);
        const lng = parseFloat(longitud);
        if (!isNaN(lat) && !isNaN(lng)) {
            if (!markerRef.current) {
                markerRef.current = L.marker([lat, lng]).addTo(map)
                    .bindPopup(`<b>${nombre || 'Destinatario'}</b>`);
            } else {
                markerRef.current.setLatLng([lat, lng]);
                markerRef.current.setPopupContent(`<b>${nombre || 'Destinatario'}</b>`);
            }
            map.setView([lat, lng], Math.max(map.getZoom(), zoom));
            setTimeout(() => markerRef.current?.openPopup(), 200);
        }
    }, [latitud, longitud, nombre, zoom]);

    return (
        <div>
            <div
                ref={containerRef}
                style={{ height: altura, width: '100%', borderRadius: 8, border: '1px solid #d9d9d9', zIndex: 0 }}
            />
            <div style={{ marginTop: 6, textAlign: 'center' }}>
                <Text type="secondary" style={{ fontSize: 12 }}>
                    <EnvironmentOutlined /> Coordenadas: {latitud ?? '—'}, {longitud ?? '—'} · 🔍 Zoom actual: <strong>{zoomActual}</strong> · Teselas locales (funciona sin internet)
                </Text>
            </div>
        </div>
    );
};

export default MapaDestinatario;
