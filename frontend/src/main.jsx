// frontend/src/main.jsx
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import ErrorBoundary from './components/common/ErrorBoundary';
import './index.css'; // ✅ Asegurar que se importa

ReactDOM.createRoot(document.getElementById('root')).render(
    <React.StrictMode>
        {/* Última red: si algo falla al renderizar, se muestra el aviso
            con botón de reintentar en vez de una página en blanco */}
        <ErrorBoundary>
            <App />
        </ErrorBoundary>
    </React.StrictMode>
);