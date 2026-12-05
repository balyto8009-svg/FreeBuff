# apps/core/tasks.py
import logging

from celery import shared_task
from django.core.mail import send_mail
from django.template.loader import render_to_string
from services.pdf_service import PDFService

logger = logging.getLogger(__name__)

@shared_task
def generar_factura_pdf_task(paquete_id):
    """Genera factura en PDF asíncronamente"""
    from apps.core.models import Paquete
    try:
        paquete = Paquete.objects.get(id=paquete_id)
        pdf_service = PDFService()
        return pdf_service.generar_factura(paquete)
    except Paquete.DoesNotExist:
        return {'error': 'Paquete no encontrado'}

@shared_task
def enviar_notificacion_email_task(destinatario_email, asunto, mensaje):
    """Envía email de notificación"""
    send_mail(
        asunto,
        mensaje,
        'no-reply@tuempresa.com',
        [destinatario_email],
        fail_silently=False,
    )

@shared_task
def notificar_consolidacion_task(paquete_ids, codigo_bulto):
    """Notifica a todos los clientes de paquetes consolidados"""
    from apps.core.models import Paquete
    paquetes = Paquete.objects.filter(id__in=paquete_ids).select_related('cliente')
    
    for paquete in paquetes:
        cliente = paquete.cliente
        if cliente.email:
            asunto = f"Tu paquete {paquete.codigo_seguimiento} ha sido consolidado"
            mensaje = f"""
            Hola {cliente.nombre_completo},
            
            Tu paquete {paquete.codigo_seguimiento} ha sido consolidado en el bulto {codigo_bulto}.
            Puedes hacer seguimiento en: https://tuempresa.com/seguimiento/{paquete.codigo_seguimiento}
            
            Gracias por confiar en nosotros.
            """
            enviar_notificacion_email_task.delay(cliente.email, asunto, mensaje)

@shared_task
def notificar_combos_pendientes_task():
    """Notificación DIARIA de combos con productos pendientes de compra.

    Programada en CELERY_BEAT_SCHEDULE (config/settings/base.py) una vez al
    día. Usa la misma lógica que el command notificar_combos_pendientes
    (apps/combos/services.py) y avisa a Holguín (compra) y mensajeros
    (entrega), incluidas las órdenes HEREDADAS de una entrega parcial.

    No lanza excepciones: un fallo solo se registra en el log y el
    siguiente disparo del beat reintenta.
    """
    from apps.combos.services import notificar_productos_pendientes

    try:
        creadas = notificar_productos_pendientes()
        return {'notificaciones': creadas}
    except Exception:
        logger.exception('notificar_combos_pendientes_task')
        return {'error': 'No se pudieron crear las notificaciones de combos'}


@shared_task
def sincronizar_tasa_toque_task():
    """Sincroniza la tasa elToque (USD→MN); la lanza Celery Beat.

    Programada en CELERY_BEAT_SCHEDULE (config/settings/base.py) varias
    veces al día. Usa exactamente la misma lógica que la vista de remesas
    y el command sincronizar_tasa (services/tasa_toque_service.py).

    No lanza excepciones: si elToque no responde o cambió su HTML, solo
    registra el fallo y la tasa vigente queda como está. El siguiente
    disparo del beat reintenta; el admin también puede cargar la tasa a
    mano desde la configuración de remesas.
    """
    from services.tasa_toque_service import sincronizar_tasa

    resultado = sincronizar_tasa(usuario=None)
    if not resultado.get('ok'):
        logger.warning('sincronizar_tasa_toque_task: %s',
                       resultado.get('error'))
    return resultado