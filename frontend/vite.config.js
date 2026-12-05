// frontend/vite.config.js
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';


export default defineConfig({
    plugins: [react()],
    server: {
		host: true, // Keep this from the previous step
		allowedHosts: [
		'kind-canyon-fbfdad92.tunnl.gg'
    ],
	},
    optimizeDeps: {
        include: [
        'react',
        'react-dom',
        'react-router-dom',
        '@reduxjs/toolkit',
        'react-redux',
        '@ant-design/icons'
        ],
    },
    build: {
        // El bundle monolítico de ~1.9 MB activaba el aviso de chunk grande.
        // Se divide por librería: caché del navegador estable aunque el código
        // propio cambie a diario (el hash de vendor solo cambia al subir
        // dependencias).
        rollupOptions: {
            output: {
                manualChunks(id) {
                    if (!id.includes('node_modules')) return undefined;
                    // Mapa offline: librería grande y estable
                    if (id.includes('leaflet')) return 'leaflet';
                    // Iconos antd: paquete grande y de cambio poco frecuente
                    if (id.includes('@ant-design')) return 'antd-icons';
                    // antd: componentes
                    if (id.includes('antd')) return 'antd';
                    // Motor de antd: componentes rc-*, estilos @emotion y fechas dayjs
                    if (id.includes('rc-') || id.includes('@rc-component')
                        || id.includes('@emotion') || id.includes('dayjs')) {
                        return 'antd-motor';
                    }
                    // Núcleo React + sus ayudantes (evita ciclos vendor↔react:
                    // @babel/runtime lo usan router/redux, @emotion solo antd)
                    if (id.includes('react') || id.includes('scheduler')
                        || id.includes('@babel') || id.includes('redux')) {
                        return 'react';
                    }
                    return 'vendor';
                },
            },
        },
        // El mayor trozo restante es código propio (páginas antd-heavy); el
        // aviso de Rollup es informativo, se sube el umbral para dejar el
        // build limpio.
        chunkSizeWarningLimit: 800,
    },
});
