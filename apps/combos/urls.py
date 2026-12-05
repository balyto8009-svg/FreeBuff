"""
apps/combos/urls.py
Ubicación: Miami305/apps/combos/urls.py
"""
from django.urls import path

from . import views

app_name = 'combos'

urlpatterns = [
    # Catálogo
    path('', views.combos, name='combos'),
    # Productos para confeccionar combos (autocompletado; ANTES de <id>/)
    path('productos/', views.productos_combos, name='productos'),
    path('productos/<int:producto_id>/', views.producto_combo_detail, name='producto_detalle'),
    path('<int:combo_id>/', views.combo_detail, name='combo_detalle'),

    # Órdenes (las específicas ANTES de <orden_id>/ para no ser capturadas)
    path('ordenes/', views.ordenes, name='ordenes'),
    path('ordenes/pendientes/', views.ordenes_pendientes, name='pendientes'),
    path('ordenes/mapa/', views.combos_mapa, name='mapa'),
    path('ordenes/<int:orden_id>/', views.orden_detalle, name='orden_detalle'),
    path('ordenes/<int:orden_id>/factura/', views.factura_orden, name='factura'),
    path('ordenes/<int:orden_id>/editar-combo/', views.editar_combo_orden,
         name='editar_combo_orden'),
    path('ordenes/<int:orden_id>/confirmar-pago/', views.confirmar_pago, name='confirmar_pago'),
    path('ordenes/<int:orden_id>/completar/', views.completar_entrega_parcial, name='completar'),
    path('ordenes/<int:orden_id>/registrar-compra/', views.registrar_compra, name='registrar_compra'),
    path('ordenes/<int:orden_id>/checklist/', views.checklist_producto, name='checklist'),
    path('ordenes/<int:orden_id>/pasar-a-entrega/', views.pasar_a_entrega, name='pasar_a_entrega'),
    path('ordenes/<int:orden_id>/entregar/', views.entregar_orden, name='entregar'),
    path('ordenes/<int:orden_id>/cancelar/', views.cancelar_orden, name='cancelar'),
]
