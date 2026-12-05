"""
apps/remesas/urls.py
Ubicación: Miami305/apps/remesas/urls.py
"""
from django.urls import path

from . import views

app_name = 'remesas'

urlpatterns = [
    path('', views.remesas, name='remesas'),
    path('pendientes/', views.remesas_pendientes, name='pendientes'),
    path('config/', views.remesas_config, name='config'),
    path('config/tasa-toque/', views.tasa_toque_config, name='tasa_toque'),
    path('config/tasa-toque/historial/', views.tasa_toque_historial, name='tasa_toque_historial'),
    path('config/tasa-toque/sincronizar/', views.tasa_toque_sincronizar, name='tasa_toque_sincronizar'),
    path('clientes/', views.clientes_remesas, name='clientes'),
    path('mapa/', views.remesas_mapa, name='mapa'),
    path('<int:remesa_id>/', views.remesa_detalle, name='detalle'),
    path('<int:remesa_id>/factura/', views.factura_remesa, name='factura'),
    path('<int:remesa_id>/confirmar-pago/', views.confirmar_pago, name='confirmar_pago'),
    path('<int:remesa_id>/entregar/', views.entregar_remesa, name='entregar'),
    path('<int:remesa_id>/cancelar/', views.cancelar_remesa, name='cancelar'),
]
