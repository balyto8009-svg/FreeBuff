/**
 * frontend/src/components/common/CampanaNotificaciones.jsx
 *
 * Campana de notificaciones para la Navbar (web y APK/Capacitor).
 * Sondea el backend cada 30 s; muestra las últimas notificaciones en un
 * Popover y permite marcar todas como leídas. Los fallos de red se ignoran
 * en silencio (la campana simplemente muestra cero).
 */

import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Badge, Popover, List, Button, Empty, Typography } from 'antd';
import {
    BellOutlined, CheckOutlined, DollarOutlined, GiftOutlined,
    InboxOutlined, InfoCircleOutlined,
} from '@ant-design/icons';
import { getNotificaciones, marcarTodasNotificacionesLeidas } from '../../api/apiService';
import { MARCA } from '../../brand/Brand';
import { fmtFechaHora } from '../../utils/fechas';

const { Text } = Typography;

const ICONO_POR_TIPO = {
    remesa: <DollarOutlined style={{ color: MARCA.coral }} />,
    combo: <GiftOutlined style={{ color: '#722ed1' }} />,
    paquete: <InboxOutlined style={{ color: MARCA.azulStereo }} />,
    info: <InfoCircleOutlined style={{ color: MARCA.azulNoche }} />,
};

const CampanaNotificaciones = () => {
    const navigate = useNavigate();
    const [notificaciones, setNotificaciones] = useState([]);
    const [sinLeer, setSinLeer] = useState(0);
    const [cargando, setCargando] = useState(false);
    const [abierta, setAbierta] = useState(false);

    const cargar = useCallback(async () => {
        try {
            const res = await getNotificaciones();
            setNotificaciones(res?.resultados || []);
            setSinLeer(Number(res?.no_leidas || 0));
        } catch (err) {
            // Silencio: sin sesión o sin red, la campana queda vacía
        }
    }, []);

    useEffect(() => {
        cargar();
        const t = setInterval(cargar, 30000);
        return () => clearInterval(t);
    }, [cargar]);

    const marcarLeidas = async () => {
        setCargando(true);
        try {
            await marcarTodasNotificacionesLeidas();
            setSinLeer(0);
            setNotificaciones((prev) => prev.map((n) => ({ ...n, leida: true })));
        } catch (err) { /* noop */ }
        setCargando(false);
    };

    const contenido = (
        <div style={{ width: 340 }}>
            <div style={{
                display: 'flex', justifyContent: 'space-between',
                alignItems: 'center', marginBottom: 8,
            }}>
                <Text strong>Notificaciones</Text>
                {sinLeer > 0 && (
                    <Button
                        size="small" type="link" icon={<CheckOutlined />}
                        loading={cargando} onClick={marcarLeidas}
                    >
                        Marcar leídas
                    </Button>
                )}
            </div>
            {notificaciones.length === 0 ? (
                <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description="Sin notificaciones"
                    style={{ margin: '12px 0' }}
                />
            ) : (
                <List
                    size="small"
                    dataSource={notificaciones}
                    style={{ maxHeight: 360, overflow: 'auto' }}
                    renderItem={(n) => (
                        <List.Item
                            style={{ opacity: n.leida ? 0.55 : 1, cursor: n.url ? 'pointer' : 'default' }}
                            onClick={() => { if (n.url) { setAbierta(false); navigate(n.url); } }}
                        >
                            <List.Item.Meta
                                avatar={ICONO_POR_TIPO[n.tipo] || ICONO_POR_TIPO.info}
                                title={<Text strong={ !n.leida } style={{ fontSize: 13 }}>{n.titulo}</Text>}
                                description={(
                                    <>
                                        <div style={{ fontSize: 12 }}>{n.mensaje}</div>
                                        <div style={{ fontSize: 11, color: '#999', marginTop: 2 }}>
                                            {fmtFechaHora(n.fecha) || '—'}
                                        </div>
                                    </>
                                )}
                            />
                        </List.Item>
                    )}
                />
            )}
        </div>
    );

    return (
        <Popover
            content={contenido}
            trigger="click"
            open={abierta}
            onOpenChange={(v) => { setAbierta(v); if (v) cargar(); }}
            placement="bottomRight"
        >
            <Badge count={sinLeer} size="small" offset={[-2, 2]}>
                <Button type="text" icon={<BellOutlined style={{ fontSize: 20, color: MARCA.azulNoche }} />} />
            </Badge>
        </Popover>
    );
};

export default CampanaNotificaciones;
