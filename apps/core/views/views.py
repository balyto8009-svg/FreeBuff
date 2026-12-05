"""
apps/core/views/views.py
Ubicación: Miami305/apps/core/views/views.py

DESCRIPCIÓN:
Vistas principales de la aplicación core.
Incluye endpoints para autenticación, dashboard, tracking, clientes y reportes.
"""
import json
import logging
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import authenticate, login
from django.contrib.auth import get_user_model
from django.db.models import Count, Sum, Q, Avg
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie

# Importación corregida: dos puntos para subir un nivel
from ..models import Cliente, Paquete
from ..permissions.roles import requiere_rol, ROLES_ADMIN, ROLES_MIAMI, ROLES_TODOS

logger = logging.getLogger(__name__)
User = get_user_model()


# ==========================================
# AUTENTICACIÓN
# ==========================================

# POST con CSRF obligatorio: el frontend emite la cookie vía GET /api/csrf/
# antes de autenticarse; anónimos de otros sitios no pueden loguear a nadie.
@ensure_csrf_cookie  # Garantiza que la cookie csrftoken se emita al iniciar sesión
def login_view(request):
    """Endpoint para iniciar sesión"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        username = data.get('username')
        password = data.get('password')
        
        if not username or not password:
            return JsonResponse({
                'error': 'Usuario y contraseña son requeridos'
            }, status=400)
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            
            nombre_completo = f"{user.first_name} {user.last_name}".strip()
            if not nombre_completo:
                nombre_completo = user.username
            
            return JsonResponse({
                'success': True,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'nombre_completo': nombre_completo,
                    'rol': getattr(user, 'rol', 'usuario'),
                    # El superusuario (admin) desbloquea la importación de facturas
                    'is_superuser': bool(user.is_superuser),
                    # Un usuario puede desempeñar VARIOS roles (p. ej. personal
                    # de Holguín que también actúa como mensajero)
                    'roles_extra': list(getattr(user, 'roles_extra', None) or []),
                    'roles': sorted(user.roles_efectivos()) if hasattr(user, 'roles_efectivos') else [getattr(user, 'rol', 'usuario')],
                },
                'token': 'dummy-token-' + str(user.id)  # ✅ Siempre devolver token
            })
        else:
            return JsonResponse({
                'error': 'Credenciales inválidas'
            }, status=401)
            
    except json.JSONDecodeError:
        return JsonResponse({
            'error': 'Datos inválidos'
        }, status=400)
    except Exception as e:
        logger.error(f"Error en login: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


# ==========================================
# CSRF
# ==========================================

@ensure_csrf_cookie
def csrf_view(request):
    """
    Entrega la cookie csrftoken al frontend.
    Permite auto-sanar sesiones iniciadas antes de activar la protección CSRF
    (evita el 403 'CSRF Failed: CSRF token missing.') sin necesidad de reloguear.
    """
    return JsonResponse({'detalle': 'Cookie CSRF emitida'})


# ==========================================
# DASHBOARD / ESTADÍSTICAS (todo el personal)
# ==========================================

@requiere_rol(*ROLES_TODOS)
def stats_view(request):
    """Endpoint para obtener estadísticas del dashboard"""
    try:
        # Obtener totales
        total_clientes = Cliente.objects.count()
        total_envios = Paquete.objects.count()

        # Cantidad de DESTINATARIOS (sustituye a los ingresos en el Panel
        # Principal; los ingresos quedan como métrica solo para admins)
        from apps.core.models import Destinatario
        total_destinatarios = Destinatario.objects.count()

        # Los ingresos solo son visibles para administradores: en el Panel
        # Principal no se muestran y en Reportes el frontend usa is_admin
        from apps.core.permissions.roles import es_admin
        es_administrador = es_admin(request.user) or getattr(request.user, 'is_superuser', False)
        
        # Envíos por estado
        pendientes = Paquete.objects.filter(estado='recibido').count()
        consolidados = Paquete.objects.filter(estado='consolidado').count()
        en_transito = Paquete.objects.filter(estado='en_transito').count()
        en_cuba = Paquete.objects.filter(estado='en_cuba').count()
        entregados = Paquete.objects.filter(estado='entregado').count()
        
        # Ingresos del mes actual
        hoy = timezone.now().date()
        inicio_mes = hoy.replace(day=1)
        
        ingresos_mes = Paquete.objects.filter(
            fecha_recepcion__date__gte=inicio_mes,
            fecha_recepcion__date__lte=hoy
        ).aggregate(total=Sum('tarifa'))['total'] or 0
        
        # Corrección #16: ingresos reales de TODOS los paquetes registrados
        # y bultos activos (consolidados/en vuelo) para el Panel Principal
        from apps.core.models import Envio
        ingresos_totales = Paquete.objects.aggregate(
            total=Sum('tarifa')
        )['total'] or 0
        bultos_activos = Envio.objects.filter(
            estado__in=['consolidado', 'en_curso']
        ).count()

        # Módulos Remesas y Combos: métricas para las pestañas del Panel
        # Principal y de Operaciones Destino
        from apps.remesas.models import Remesa
        remesas_solicitadas = Remesa.objects.filter(estado='solicitada').count()
        remesas_por_entregar = Remesa.objects.filter(estado='pagada').count()
        remesas_entregadas = Remesa.objects.filter(estado='entregada').count()
        remesas_monto_pendiente = Remesa.objects.filter(
            estado='pagada').aggregate(t=Sum('monto_usd'))['t'] or 0
        # Módulo Combos: órdenes por entregar (consolidadas/compradas) y entregadas
        from apps.combos.models import OrdenCombo
        combos_por_entregar = OrdenCombo.objects.filter(
            estado__in=['pagada', 'consolidada', 'entregada_parcial']).count()
        combos_entregados = OrdenCombo.objects.filter(estado='entregada').count()
        combos_solicitadas = OrdenCombo.objects.filter(estado='solicitada').count()
        combos_consolidadas = OrdenCombo.objects.filter(estado='consolidada').count()

        # ENTREGAS: mes en curso vs mismo periodo del mes anterior (mismo
        # criterio que la comparativa de Estadísticas de Mensajeros: días de
        # calendario, día 1 → hoy frente a día 1 → mismo día del mes anterior
        # recortado al último día de ese mes). Paquetes por su fecha de
        # entrega real; remesas y combos por su fecha_entrega; los
        # entregados sin fecha no se asignan a ningún periodo.
        if inicio_mes.month == 1:
            inicio_anterior = inicio_mes.replace(
                year=inicio_mes.year - 1, month=12)
        else:
            inicio_anterior = inicio_mes.replace(month=inicio_mes.month - 1)
        if inicio_anterior.month == 12:
            mes_siguiente = inicio_anterior.replace(
                year=inicio_anterior.year + 1, month=1)
        else:
            mes_siguiente = inicio_anterior.replace(
                month=inicio_anterior.month + 1)
        ultimo_dia_anterior = mes_siguiente - timedelta(days=1)
        fin_anterior = inicio_anterior.replace(
            day=min(hoy.day, ultimo_dia_anterior.day))

        def _comparativa_entregas(qs_entregados, campo):
            """Entregados en el mes en curso y en el mismo periodo del mes
            anterior, con su diferencia y porcentaje (nulo cuando el mes
            anterior no tuvo entregas en ese periodo). `serie_diaria` es la
            evolución del mes en curso: un conteo por día de calendario, de
            la posición 0 (día 1) a la del día de hoy, para el sparkline de
            las tarjetas del Panel Principal."""
            def _en_periodo(ini, fin):
                return qs_entregados.filter(
                    **{f'{campo}__date__gte': ini,
                       f'{campo}__date__lte': fin}).count()

            # Un solo GROUP BY por módulo (no un conteo por cada día)
            por_dia = {
                fila[f'{campo}__date']: fila['total']
                for fila in qs_entregados.filter(
                    **{f'{campo}__date__gte': inicio_mes,
                       f'{campo}__date__lte': hoy})
                .values(f'{campo}__date').annotate(total=Count('pk'))
            }
            serie_diaria = [
                por_dia.get(inicio_mes + timedelta(days=i), 0)
                for i in range(hoy.day)
            ]

            curso = _en_periodo(inicio_mes, hoy)
            anterior = _en_periodo(inicio_anterior, fin_anterior)
            diferencia = curso - anterior
            return {
                'mes_curso': curso,
                'mes_anterior': anterior,
                'diferencia': diferencia,
                'porcentaje': (round(diferencia * 100 / anterior, 1)
                               if anterior else None),
                'serie_diaria': serie_diaria,
            }

        comp_paquetes = _comparativa_entregas(
            Paquete.objects.filter(estado='entregado',
                                   fecha_entrega_real__isnull=False),
            'fecha_entrega_real')
        comp_remesas = _comparativa_entregas(
            Remesa.objects.filter(estado='entregada',
                                  fecha_entrega__isnull=False),
            'fecha_entrega')
        comp_combos = _comparativa_entregas(
            OrdenCombo.objects.filter(estado='entregada',
                                      fecha_entrega__isnull=False),
            'fecha_entrega')
        total_curso = (comp_paquetes['mes_curso'] + comp_remesas['mes_curso']
                       + comp_combos['mes_curso'])
        total_anterior = (comp_paquetes['mes_anterior']
                          + comp_remesas['mes_anterior']
                          + comp_combos['mes_anterior'])
        diferencia_total = total_curso - total_anterior
        comp_total = {
            'mes_curso': total_curso,
            'mes_anterior': total_anterior,
            'diferencia': diferencia_total,
            'porcentaje': (round(diferencia_total * 100 / total_anterior, 1)
                           if total_anterior else None),
            'serie_diaria': [
                comp_paquetes['serie_diaria'][i]
                + comp_remesas['serie_diaria'][i]
                + comp_combos['serie_diaria'][i]
                for i in range(hoy.day)
            ],
        }

        return JsonResponse({
            'total_clientes': total_clientes,
            'total_envios': total_envios,
            # Claves usadas por el Dashboard del frontend
            'paquetes_recibidos': pendientes,
            'recibidos': pendientes,
            'recibido': pendientes,
            'pendientes': pendientes,
            'paquetes_consolidados': consolidados,
            'consolidados': consolidados,
            'consolidado': consolidados,
            'paquetes_en_transito': en_transito,
            'en_transito': en_transito,
            'paquetes_en_cuba': en_cuba,
            'en_cuba': en_cuba,
            'paquetes_entregados': entregados,
            'entregados': entregados,
            'entregado': entregados,
            'bultos_activos': bultos_activos,
            # Módulos Remesas y Combos (pestañas del Panel)
            'remesas_solicitadas': remesas_solicitadas,
            'remesas_por_entregar': remesas_por_entregar,
            'remesas_entregadas': remesas_entregadas,
            'remesas_monto_pendiente': float(remesas_monto_pendiente),
            'combos_por_entregar': combos_por_entregar,
            'combos_entregados': combos_entregados,
            'combos_solicitadas': combos_solicitadas,
            'combos_consolidadas': combos_consolidadas,
            # Entregas del mes en curso vs mismo periodo del mes anterior
            'comparativa_entregas': {
                'mes_curso': inicio_mes.isoformat()[:7],
                'mes_anterior': inicio_anterior.isoformat()[:7],
                'fin_periodo_anterior': fin_anterior.isoformat(),
                'paquetes': comp_paquetes,
                'remesas': comp_remesas,
                'combos': comp_combos,
                'total': comp_total,
            },
            # Panel Principal: destinatarios en lugar de ingresos
            'total_destinatarios': total_destinatarios,
            'destinatarios': total_destinatarios,
            # Ingresos: solo consumo administrativo (reportes)
            'ingresos_visibles': es_administrador,
            'is_admin': es_administrador,
            'ingresos_totales': float(ingresos_totales),
            'ingresos_mes': float(ingresos_mes),
        })
        
    except Exception as e:
        logger.error(f"Error en stats: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_TODOS)
def envios_list_view(request):
    """Endpoint para listar envíos con filtros"""
    try:
        # Obtener parámetros de filtro
        search = request.GET.get('search', '')
        estado = request.GET.get('estado', '')
        page = int(request.GET.get('page', 1))
        page_size = int(request.GET.get('page_size', 10))
        
        # Construir queryset
        queryset = Paquete.objects.select_related('cliente', 'destinatario')
        
        if search:
            queryset = queryset.filter(
                Q(codigo_seguimiento__icontains=search) |
                Q(cliente__nombre_completo__icontains=search)
            )
        
        if estado:
            queryset = queryset.filter(estado=estado)
        
        # Ordenar por fecha más reciente
        queryset = queryset.order_by('-fecha_recepcion')
        
        # Paginación
        total = queryset.count()
        start = (page - 1) * page_size
        end = start + page_size
        results = queryset[start:end]
        
        # Serializar datos
        data = []
        for paquete in results:
            data.append({
                'id': paquete.id,
                'codigo_seguimiento': paquete.codigo_seguimiento,
                'cliente': {
                    'id': paquete.cliente.id,
                    'nombre_completo': paquete.cliente.nombre_completo,
                } if paquete.cliente else None,
                'destinatario': {
                    'id': paquete.destinatario.id,
                    'nombre_completo': paquete.destinatario.nombre_completo,
                    'provincia': paquete.destinatario.get_provincia_display(),
                } if paquete.destinatario else None,
                'peso_kg': float(paquete.peso_total_kg or 0),
                'peso_total_kg': float(paquete.peso_total_kg or 0),
                'tarifa': float(paquete.tarifa),
                'estado': paquete.estado,
                'estado_display': paquete.get_estado_display(),
                'fecha_recepcion': paquete.fecha_recepcion.isoformat(),
                'fecha_entrega_real': paquete.fecha_entrega_real.isoformat() if paquete.fecha_entrega_real else None,
            })
        
        return JsonResponse({
            'count': total,
            'next': None,
            'previous': None,
            'results': data
        })
        
    except Exception as e:
        logger.error(f"Error en envios_list: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


# ==========================================
# TRACKING (legacy interno; el público vive en /api/tracking/publico/)
# ==========================================

@requiere_rol(*ROLES_TODOS)
def tracking_view(request, codigo):
    """Endpoint público para tracking de envíos"""
    try:
        paquete = Paquete.objects.select_related('cliente', 'destinatario').get(
            codigo_seguimiento=codigo
        )
        
        return JsonResponse({
            'codigo_seguimiento': paquete.codigo_seguimiento,
            'cliente': {
                'nombre_completo': paquete.cliente.nombre_completo,
            } if paquete.cliente else None,
            'destinatario': {
                'nombre_completo': paquete.destinatario.nombre_completo,
                'provincia': paquete.destinatario.get_provincia_display(),
                'municipio': paquete.destinatario.get_municipio_display(),
            } if paquete.destinatario else None,
            'peso_kg': float(paquete.peso_total_kg or 0),
            'tarifa': float(paquete.tarifa),
            'estado': paquete.estado,
            'fecha_recepcion': paquete.fecha_recepcion.isoformat(),
            'fecha_entrega_real': paquete.fecha_entrega_real.isoformat() if paquete.fecha_entrega_real else None,
            'historial': [
                {
                    'fecha': paquete.fecha_recepcion.isoformat(),
                    'estado': 'Recibido en Miami',
                    'descripcion': 'Paquete registrado en el sistema'
                }
            ]
        })
        
    except Paquete.DoesNotExist:
        return JsonResponse({
            'error': 'No se encontró el envío'
        }, status=404)
    except Exception as e:
        logger.error(f"Error en tracking: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


# ==========================================
# CLIENTES
# ==========================================

@requiere_rol(*ROLES_TODOS)
def clientes_list_view(request):
    """Endpoint para listar clientes (GET: todo el personal)"""
    try:
        search = request.GET.get('search', '')
        
        queryset = Cliente.objects.all()
        
        if search:
            queryset = queryset.filter(
                Q(nombre_completo__icontains=search) |
                Q(email__icontains=search) |
                Q(telefono__icontains=search)
            )
        
        # Orden alfabético por nombre (también filtra el listado inicial)
        queryset = queryset.order_by('nombre_completo')
        
        data = []
        for cliente in queryset:
            data.append({
                'id': cliente.id,
                'nombre_completo': cliente.nombre_completo,
                'email': cliente.email,
                'telefono': cliente.telefono,
                'domicilio': cliente.domicilio,
                'fecha_registro': cliente.fecha_registro.isoformat(),
                'activo': cliente.activo,
            })
        
        return JsonResponse({
            'count': len(data),
            'results': data
        })
        
    except Exception as e:
        logger.error(f"Error en clientes_list: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_MIAMI)  # Miami (admin/supervisor/empleado) crea clientes; Holguín no
def cliente_create_view(request):
    """Endpoint para crear un cliente"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        
        cliente = Cliente.objects.create(
            nombre_completo=data.get('nombre_completo'),
            email=data.get('email', ''),
            telefono=data.get('telefono', ''),
            domicilio=data.get('domicilio', ''),
        )
        
        return JsonResponse({
            'id': cliente.id,
            'nombre_completo': cliente.nombre_completo,
            'email': cliente.email,
            'telefono': cliente.telefono,
            'domicilio': cliente.domicilio,
            'fecha_registro': cliente.fecha_registro.isoformat(),
        }, status=201)
        
    except Exception as e:
        logger.error(f"Error en cliente_create: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_ADMIN)  # Solo admin/supervisor elimina clientes
def cliente_delete_view(request, id):
    """Endpoint para eliminar un cliente"""
    if request.method != 'DELETE':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    try:
        cliente = Cliente.objects.get(id=id)
        cliente.delete()
        return JsonResponse({'success': True})
        
    except Cliente.DoesNotExist:
        return JsonResponse({
            'error': 'Cliente no encontrado'
        }, status=404)
    except Exception as e:
        logger.error(f"Error en cliente_delete: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_MIAMI)  # Miami (admin/supervisor/empleado) edita clientes
def cliente_update_view(request, id):
    """Endpoint para editar un cliente (PUT/PATCH)"""
    if request.method not in ('PUT', 'PATCH'):
        return JsonResponse({'error': 'Método no permitido'}, status=405)

    try:
        cliente = Cliente.objects.get(id=id)
    except Cliente.DoesNotExist:
        return JsonResponse({'error': 'Cliente no encontrado'}, status=404)

    try:
        data = json.loads(request.body or b'{}')
        for campo in ('nombre_completo', 'email', 'telefono', 'domicilio'):
            if campo in data:
                setattr(cliente, campo, data[campo])
        if 'activo' in data:
            cliente.activo = bool(data['activo'])
        cliente.full_clean()
        cliente.save()

        return JsonResponse({
            'id': cliente.id,
            'nombre_completo': cliente.nombre_completo,
            'email': cliente.email,
            'telefono': cliente.telefono,
            'domicilio': cliente.domicilio,
            'activo': cliente.activo,
            'fecha_registro': cliente.fecha_registro.isoformat(),
        })
    except Exception as e:
        logger.error(f"Error en cliente_update: {e}")
        return JsonResponse({'error': str(e)}, status=400)


# ==========================================
# REPORTES (lectura: todo el personal; los financieros viven en /api/reports/)
# ==========================================

@requiere_rol(*ROLES_TODOS)
def reportes_generales_view(request):
    """Endpoint para obtener estadísticas generales"""
    try:
        total_envios = Paquete.objects.count()
        total_clientes = Cliente.objects.count()
        
        # Calcular promedio de envíos por día (Últimos 30 días)
        fecha_inicio = timezone.now() - timedelta(days=30)
        envios_30_dias = Paquete.objects.filter(
            fecha_recepcion__gte=fecha_inicio
        ).count()
        promedio_por_dia = round(envios_30_dias / 30, 1) if envios_30_dias > 0 else 0
        
        # Tarifa promedio
        tarifa_promedio = Paquete.objects.aggregate(
            avg=Avg('tarifa')
        )['avg'] or 0
        
        # Ingresos totales
        ingresos_totales = Paquete.objects.aggregate(
            total=Sum('tarifa')
        )['total'] or 0
        
        return JsonResponse({
            'total_envios': total_envios,
            'total_clientes': total_clientes,
            'promedio_por_dia': promedio_por_dia,
            'tarifa_promedio': float(tarifa_promedio),
            'ingresos_totales': float(ingresos_totales),
        })
        
    except Exception as e:
        logger.error(f"Error en reportes_generales: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_TODOS)
def reportes_envios_por_estado_view(request):
    """Endpoint para obtener envíos agrupados por estado"""
    try:
        estados = Paquete.objects.values('estado').annotate(
            cantidad=Count('id')
        ).order_by('estado')
        
        # Mapeo de estados a nombres legibles
        estado_nombres = {
            'recibido': 'Recibido',
            'consolidado': 'Consolidado',
            'en_transito': 'En Tránsito',
            'en_cuba': 'En Cuba',
            'entregado': 'Entregado',
        }
        
        data = []
        for item in estados:
            data.append({
                'estado': item['estado'],
                'nombre': estado_nombres.get(item['estado'], item['estado']),
                'cantidad': item['cantidad'],
            })
        
        return JsonResponse(data, safe=False)
        
    except Exception as e:
        logger.error(f"Error en reportes_envios_por_estado: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_TODOS)
def reportes_envios_por_mes_view(request):
    """Endpoint para obtener envíos agrupados por mes"""
    try:
        year = request.GET.get('year', timezone.now().year)
        
        # Obtener envíos agrupados por mes
        envios_por_mes = Paquete.objects.filter(
            fecha_recepcion__year=year
        ).extra(
            select={'mes': "EXTRACT(MONTH FROM fecha_recepcion)"}
        ).values('mes').annotate(
            cantidad=Count('id')
        ).order_by('mes')
        
        # Nombres de meses en español
        meses_nombres = {
            1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr',
            5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago',
            9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'
        }
        
        # Crear lista con todos los meses (incluso los que no tienen datos)
        datos_meses = []
        for mes in range(1, 13):
            cantidad = 0
            for item in envios_por_mes:
                if item['mes'] == mes:
                    cantidad = item['cantidad']
                    break
            datos_meses.append({
                'mes': meses_nombres.get(mes, str(mes)),
                'mes_numero': mes,
                'cantidad': cantidad,
            })
        
        return JsonResponse(datos_meses, safe=False)
        
    except Exception as e:
        logger.error(f"Error en reportes_envios_por_mes: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_TODOS)
def reportes_clientes_top_view(request):
    """Endpoint para obtener los clientes con más envíos"""
    try:
        limit = int(request.GET.get('limit', 10))
        
        clientes_top = Cliente.objects.annotate(
            total_envios=Count('paquetes')
        ).filter(
            total_envios__gt=0
        ).order_by('-total_envios')[:limit]
        
        data = []
        for cliente in clientes_top:
            data.append({
                'id': cliente.id,
                'nombre_completo': cliente.nombre_completo,
                'total_envios': cliente.total_envios,
            })
        
        return JsonResponse(data, safe=False)
        
    except Exception as e:
        logger.error(f"Error en reportes_clientes_top: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)


@requiere_rol(*ROLES_TODOS)
def reportes_ingresos_view(request):
    """Endpoint para obtener ingresos por período"""
    try:
        # Obtener parámetros
        fecha_inicio = request.GET.get('fecha_inicio')
        fecha_fin = request.GET.get('fecha_fin')
        
        queryset = Paquete.objects.all()
        
        if fecha_inicio:
            queryset = queryset.filter(fecha_recepcion__date__gte=fecha_inicio)
        if fecha_fin:
            queryset = queryset.filter(fecha_recepcion__date__lte=fecha_fin)
        
        # Agrupar por día
        ingresos_por_dia = queryset.extra(
            select={'dia': "DATE(fecha_recepcion)"}
        ).values('dia').annotate(
            total=Sum('tarifa')
        ).order_by('dia')[:30]  # Últimos 30 días
        
        data = []
        for item in ingresos_por_dia:
            data.append({
                'fecha': item['dia'].isoformat() if item['dia'] else None,
                'total': float(item['total']) if item['total'] else 0,
            })
        
        return JsonResponse(data, safe=False)
        
    except Exception as e:
        logger.error(f"Error en reportes_ingresos: {e}")
        return JsonResponse({
            'error': str(e)
        }, status=500)