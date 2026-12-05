from django.contrib import admin

from .models import ConfigRemesas, Remesa


@admin.register(Remesa)
class RemesaAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'cliente', 'destinatario', 'monto_usd',
                    'costo_envio_usd', 'total_cobrado_usd', 'estado',
                    'fecha_creacion', 'fecha_entrega')
    list_filter = ('estado', 'metodo_pago')
    search_fields = ('codigo', 'cliente__nombre_completo',
                     'destinatario__nombre_completo')
    readonly_fields = ('codigo', 'porcentaje_envio', 'costo_envio_usd',
                       'total_cobrado_usd')


@admin.register(ConfigRemesas)
class ConfigRemesasAdmin(admin.ModelAdmin):
    list_display = ('porcentaje_envio', 'actualizado')
