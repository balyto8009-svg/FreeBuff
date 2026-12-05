import React from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App.jsx';
import { ProveedorApp } from './state/store.jsx';
import './styles.css';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ProveedorApp>
      <App />
    </ProveedorApp>
  </React.StrictMode>
);
