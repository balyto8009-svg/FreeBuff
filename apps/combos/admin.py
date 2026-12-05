from django.contrib import admin

from .models import Combo, ComboItem, OrdenCombo, ProductCombo


class ComboItemInline(admin.TabularInline):
    model = ComboItem
    extra = 1


@admin.register(Combo)
class ComboAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'precio_usd', 'activo', 'items_texto', 'fecha_creacion')
    list_filter = ('activo',)
    search_fields = ('nombre', 'descripcion', 'items__nombre')
    inlines = [ComboItemInline]


@admin.register(ProductCombo)
class ProductComboAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'fecha_creacion')
    search_fields = ('nombre',)


@admin.register(OrdenCombo)
class OrdenComboAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'combo', 'cliente', 'destinatario', 'precio_usd',
                    'costo_compra_usd', 'estado', 'fecha_creacion', 'fecha_entrega')
    list_filter = ('estado', 'metodo_pago')
    search_fields = ('codigo', 'cliente__nombre_completo',
                     'destinatario__nombre_completo', 'combo__nombre')
    readonly_fields = ('codigo',)
    autocomplete_fields = ('cliente', 'destinatario', 'combo')
