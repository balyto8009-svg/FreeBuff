"""
apps/notificaciones/urls.py
Ubicación: Miami305/apps/notificaciones/urls.py
"""
from django.urls import path

from . import views

app_name = 'notificaciones'

urlpatterns = [
    path('', views.listar_notificaciones, name='listar'),
    path('leer-todas/', views.marcar_todas_leidas, name='leer_todas'),
    path('<int:notificacion_id>/leida/', views.marcar_leida, name='marcar_leida'),
]
