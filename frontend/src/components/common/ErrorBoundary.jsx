/**
 * frontend/src/components/common/ErrorBoundary.jsx
 * Ubicación: Miami305/frontend/src/components/common/ErrorBoundary.jsx
 *
 * DESCRIPCIÓN:
 * Error boundary de React. Captura los errores de render de sus hijos y
 * muestra un mensaje con botón de reintentar en vez de una pantalla en
 * blanco. Solo puede ser una clase (React no expone hook para esto).
 *
 *  - resetKey (opcional): si cambia —p. ej. la ruta actual—, el error se
 *    limpia solo, así navegar recupera la interfaz sin recargar.
 *  - «Reintentar» vuelve a montar el árbol interior y reintenta el render;
 *    «Recargar página» hace un reload completo por si el fallo es de arranque.
 *  - El detalle del error y su pila se imprimen en consola (componentDidCatch).
 *
 * Uso en la app:
 *  - capa global en main.jsx (cubre login, tracking, layout…);
 *  - capa por página en Layout.jsx sobre <Outlet />, para que un fallo en
 *    una página deje el resto de la interfaz navegable.
 */
import { Component, Fragment } from 'react';
import { Result, Button, Typography } from 'antd';
import { ReloadOutlined, RedoOutlined } from '@ant-design/icons';

const { Text } = Typography;

class ErrorBoundary extends Component {
    constructor(props) {
        super(props);
        this.state = { error: null, intento: 0 };
    }

    static getDerivedStateFromError(error) {
        return { error };
    }

    componentDidCatch(error, info) {
        // El detalle completo queda en la consola para depurar
        console.error(
            '[ErrorBoundary] Fallo al renderizar:',
            error,
            info?.componentStack,
        );
    }

    componentDidUpdate(prevProps) {
        // Al cambiar de clave (p. ej. de ruta) se limpia el error: la
        // navegación bastó para recuperar la interfaz
        if (this.state.error && prevProps.resetKey !== this.props.resetKey) {
            this.setState({ error: null });
        }
    }

    // Cada reintento cambia la clave del árbol interior para remontarlo
    // completo (no basta con re-renderizar si el fallo fue al montar)
    reintentar = () => {
        this.setState((s) => ({ error: null, intento: s.intento + 1 }));
    };

    render() {
        const { error, intento } = this.state;
        if (error) {
            const detalle = String(
                error?.message || error || 'Error desconocido',
            ).slice(0, 300);
            return (
                <Result
                    status="error"
                    title="No se pudo mostrar esta sección"
                    subTitle={
                        <div>
                            Se produjo un error inesperado al cargar el
                            contenido. Pulsa «Reintentar» o recarga la página
                            si el problema continúa.
                            <div style={{ marginTop: 8 }}>
                                <Text code style={{ fontSize: 12 }}>
                                    {detalle}
                                </Text>
                            </div>
                        </div>
                    }
                    extra={[
                        <Button
                            key="reintentar"
                            type="primary"
                            icon={<ReloadOutlined />}
                            onClick={this.reintentar}
                        >
                            Reintentar
                        </Button>,
                        <Button
                            key="recargar"
                            icon={<RedoOutlined />}
                            onClick={() => window.location.reload()}
                        >
                            Recargar página
                        </Button>,
                    ]}
                />
            );
        }
        return <Fragment key={intento}>{this.props.children}</Fragment>;
    }
}

export default ErrorBoundary;
