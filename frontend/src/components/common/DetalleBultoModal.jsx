/**
 * frontend/src/components/common/DetalleBultoModal.jsx
 * Ubicación: Miami305/frontend/src/components/common/DetalleBultoModal.jsx
 *
 * DESCRIPCIÓN:
 * Modal compartido de detalle de un bulto (Envio). Antes vivía inline en
 * HolguinPage (verBulto); ahora lo reutilizan Holguín — con las acciones
 * de «Confirmar salida del vuelo» y «Ya llegó a la sede» — y PaquetesPage,
 * donde la columna Bulto abre este modal vía CodigoClicable.
 *
 * Props:
 *  - bultoId: id del Envio (null/undefined cierra y limpia).
 *  - onClose: callback de cierre.
 *  - acciones: muestra los botones de cambio de estado (solo Holguín).
 *  - onSuccess: se llama tras cambiar el estado (refrescar listados).
 *  - onVerPaquete(paquete): clic en el código de un paquete del bulto.
 */
import { useEffect, useState } from 'react';
import { Button, Col, Image, Modal, Row, Spin, Table, Tag, message } from 'antd';
import { DownloadOutlined, SendOutlined } from '@ant-design/icons';
import { getBulto, cambiarEstadoBulto } from '../../api/apiService';
import { CodigoClicable } from './DetallePaqueteModal';
import { formatearLb } from '../../utils/peso';
import { fmtFechaHora } from '../../utils/fechas';
import { MEDIA_BASE } from '../../config/media';

const DetalleBultoModal = ({ bultoId, onClose, acciones = false, onSuccess, onVerPaquete }) => {
  const [detalle, setDetalle] = useState(null);
  const [cargando, setCargando] = useState(false);

  const cargar = async (id) => {
    if (!id) return;
    setCargando(true);
    try {
      setDetalle(await getBulto(id));
    } catch (err) {
      console.error(err);
      message.error('No se pudo cargar el detalle del bulto');
      onClose?.();
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    if (bultoId) cargar(bultoId);
    else setDetalle(null);
  }, [bultoId]); // eslint-disable-line react-hooks/exhaustive-deps

  const cambiarEstado = async (bulto, estado) => {
    try {
      const res = await cambiarEstadoBulto(bulto.id, estado);
      message.success(res.message || 'Estado actualizado');
      onSuccess?.();          // la página refresca su listado
      await cargar(bulto.id); // el detalle refleja el nuevo estado
    } catch (err) {
      message.error(err?.response?.data?.error || 'No se pudo cambiar el estado');
    }
  };

  return (
    <Modal
      title={`📦 Bulto ${detalle?.codigo_bulto || ''}`}
      open={!!bultoId}
      onCancel={onClose}
      width={760}
      footer={[
        <Button key="cerrar" onClick={onClose}>Cerrar</Button>,
        acciones && detalle?.estado === 'consolidado' && (
          <Button key="salida" type="primary" icon={<SendOutlined />}
            onClick={() => cambiarEstado(detalle, 'en_curso')}>
            Confirmar salida del vuelo
          </Button>
        ),
        acciones && detalle?.estado === 'en_curso' && (
          <Button key="recibir" type="primary" icon={<DownloadOutlined />}
            style={{ backgroundColor: '#52c41a', borderColor: '#52c41a' }}
            onClick={() => cambiarEstado(detalle, 'completado')}>
            Ya llegó a la sede (recibir)
          </Button>
        ),
      ]}
    >
      {cargando && (
        <div style={{ textAlign: 'center', padding: 24 }}><Spin /></div>
      )}
      {!cargando && detalle && (
        <>
          <Row gutter={16} style={{ marginBottom: 12 }}>
            <Col span={12}><strong>Estado:</strong> {detalle.estado_display}</Col>
            <Col span={12}><strong>Vuelo:</strong> {detalle.aerolinea} {detalle.numero_vuelo}</Col>
            <Col span={12}><strong>Salida programada:</strong> {fmtFechaHora(detalle.fecha_hora_salida) || '—'}</Col>
            <Col span={12}><strong>Peso:</strong> {formatearLb(detalle.peso_total)} · {detalle.cantidad_paquetes} paquetes</Col>
          </Row>
          {detalle.foto_bulto && (
            <Image
              src={detalle.foto_bulto.startsWith('http') ? detalle.foto_bulto : `${MEDIA_BASE}${detalle.foto_bulto}`}
              alt="Foto del bulto"
              style={{ maxWidth: '100%', maxHeight: 220, borderRadius: 8, marginBottom: 12 }}
            />
          )}
          <Table
            rowKey="id"
            size="small"
            pagination={false}
            dataSource={detalle.paquetes || []}
            columns={[
              {
                title: 'Código', dataIndex: 'codigo_seguimiento', key: 'cod',
                render: (t, p) => (
                  onVerPaquete ? (
                    <CodigoClicable
                      codigo={t}
                      cliente={p.cliente?.nombre_completo}
                      destinatario={p.destinatario?.nombre_completo}
                      estado={p.estado_display || p.estado}
                      onClick={(e) => { e?.stopPropagation?.(); onVerPaquete(p); }}
                    />
                  ) : (
                    <Tag>{t}</Tag>
                  )
                ),
              },
              { title: 'Destinatario', key: 'dest', render: (_, p) => p.destinatario?.nombre_completo },
              { title: 'Reparto', key: 'rep', render: (_, p) => p.destinatario?.reparto_display || '—' },
              { title: 'Estado', dataIndex: 'estado_display', key: 'est', render: (t) => <Tag>{t}</Tag> },
            ]}
          />
        </>
      )}
    </Modal>
  );
};

export default DetalleBultoModal;
