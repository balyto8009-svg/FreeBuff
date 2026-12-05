"""
apps/notificaciones/views.py
Ubicación: Miami305/apps/notificaciones/views.py

DESCRIPCIÓN:
API de la campana de notificaciones:
  GET  /api/notificaciones/                -> listado propio + conteo de no leídas
  POST /api/notificaciones/<id>/leida/     -> marca una como leída
  POST /api/notificaciones/leer-todas/     -> marca todas como leídas
"""
import logging

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone

from .models import Notificacion
from .services import mis_notificaciones

logger = logging.getLogger(__name__)


def _a_json(n):
    return {
        'id': n.id,
        'titulo': n.titulo,
        'mensaje': n.mensaje,
        'tipo': n.tipo,
        'url': n.url,
        'leida': n.leida,
        'fecha': n.fecha_creacion.isoformat(),
        'datos': n.datos,
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def listar_notificaciones(request):
    solo_no_leidas = request.GET.get('no_leidas') in ('1', 'true', 'True')
    notificaciones = mis_notificaciones(request.user, solo_no_leidas=solo_no_leidas)
    return Response({
        'resultados': [_a_json(n) for n in notificaciones],
        'no_leidas': Notificacion.objects.filter(usuario=request.user, leida=False).count(),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def marcar_leida(request, notificacion_id):
    try:
        n = Notificacion.objects.get(id=notificacion_id, usuario=request.user)
    except Notificacion.DoesNotExist:
        return Response({'error': 'Notificación no encontrada'}, status=404)
    n.leida = True
    n.leida_en = timezone.now()
    n.save(update_fields=['leida', 'leida_en'])
    return Response({'ok': True, 'no_leidas': Notificacion.objects.filter(
        usuario=request.user, leida=False).count()})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def marcar_todas_leidas(request):
    actualizados = Notificacion.objects.filter(
        usuario=request.user, leida=False
    ).update(leida=True, leida_en=timezone.now())
    return Response({'ok': True, 'marcadas': actualizados})
