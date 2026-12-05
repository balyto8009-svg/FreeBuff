"""
apps/reports/views.py
Ubicación: Miami305/apps/reports/views.py

DESCRIPCIÓN:
Vistas para generar y descargar reportes del sistema.
"""
import json
import io
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape

from django.db.models import Count, Sum, Q
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.models import Cliente, Paquete, Envio
from apps.reports.models import ReporteGenerado
from apps.remesas.models import Remesa
import logging

logger = logging.getLogger(__name__)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_envios_mensual(request):
    """
    Reporte de envíos agrupados por mes (últimos 12 meses).
    """
    try:
        hoy = timezone.now().date()
        inicio = hoy - timedelta(days=365)

        datos = (
            Paquete.objects
            .filter(fecha_recepcion__date__gte=inicio)
            .extra(select={'mes': "DATE_TRUNC('month', fecha_recepcion)"})
            .values('mes')
            .annotate(
                total=Count('id'),
                ingresos=Sum('tarifa')
            )
            .order_by('mes')
        )

        # Remesas por mes de confirmación de pago (lo que se facturó)
        remesas = (
            Remesa.objects
            .filter(estado__in=['pagada', 'entregada'],
                    fecha_confirmacion__date__gte=inicio)
            .extra(select={'mes': "DATE_TRUNC('month', fecha_confirmacion)"})
            .values('mes')
            .annotate(
                total=Count('id'),
                ingresos=Sum('total_cobrado_usd'),
            )
            .order_by('mes')
        )

        # Combos por mes de confirmación de pago
        from apps.combos.models import OrdenCombo
        combos = (
            OrdenCombo.objects
            .filter(estado__in=['pagada', 'consolidada', 'entregada_parcial',
                                'entregada'],
                    fecha_confirmacion__date__gte=inicio)
            .extra(select={'mes': "DATE_TRUNC('month', fecha_confirmacion)"})
            .values('mes')
            .annotate(
                total=Count('id'),
                ingresos=Sum('precio_usd'),
            )
            .order_by('mes')
        )

        por_mes = {}
        for item in datos:
            mes = item['mes'].strftime('%Y-%m') if item['mes'] else None
            if not mes:
                continue
            por_mes.setdefault(mes, {'mes': mes, 'paquetes': 0, 'remesas': 0,
                                     'combos': 0, 'total_envios': 0, 'ingresos': 0.0})
            por_mes[mes]['paquetes'] += item['total']
            por_mes[mes]['total_envios'] += item['total']
            por_mes[mes]['ingresos'] += float(item['ingresos'] or 0)
        for item in remesas:
            mes = item['mes'].strftime('%Y-%m') if item['mes'] else None
            if not mes:
                continue
            por_mes.setdefault(mes, {'mes': mes, 'paquetes': 0, 'remesas': 0,
                                     'combos': 0, 'total_envios': 0, 'ingresos': 0.0})
            por_mes[mes]['remesas'] += item['total']
            por_mes[mes]['total_envios'] += item['total']
            por_mes[mes]['ingresos'] += float(item['ingresos'] or 0)
        for item in combos:
            mes = item['mes'].strftime('%Y-%m') if item['mes'] else None
            if not mes:
                continue
            por_mes.setdefault(mes, {'mes': mes, 'paquetes': 0, 'remesas': 0,
                                     'combos': 0, 'total_envios': 0, 'ingresos': 0.0})
            por_mes[mes]['combos'] += item['total']
            por_mes[mes]['total_envios'] += item['total']
            por_mes[mes]['ingresos'] += float(item['ingresos'] or 0)

        resultado = sorted(por_mes.values(), key=lambda x: x['mes'])

        return Response(resultado)
    except Exception as e:
        logger.error(f"Error en reporte_envios_mensual: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_ingresos_detalle(request):
    """
    Reporte detallado de ingresos con filtros por fecha.
    """
    try:
        fecha_inicio = request.GET.get('fecha_inicio')
        fecha_fin = request.GET.get('fecha_fin')

        queryset = Paquete.objects.all()

        if fecha_inicio:
            queryset = queryset.filter(fecha_recepcion__date__gte=fecha_inicio)
        if fecha_fin:
            queryset = queryset.filter(fecha_recepcion__date__lte=fecha_fin)

        # Agrupar por día
        ingresos = (
            queryset
            .extra(select={'dia': "DATE(fecha_recepcion)"})
            .values('dia')
            .annotate(
                total=Sum('tarifa'),
                cantidad=Count('id')
            )
            .order_by('dia')
        )

        resultado = []
        for item in ingresos:
            resultado.append({
                'fecha': item['dia'].isoformat() if item['dia'] else None,
                'total': float(item['total'] or 0),
                'cantidad': item['cantidad']
            })

        return Response(resultado)
    except Exception as e:
        logger.error(f"Error en reporte_ingresos_detalle: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_clientes_top(request):
    """
    Top clientes por cantidad de envíos e ingresos generados.
    """
    try:
        limit = int(request.GET.get('limit', 10))

        clientes = (
            Cliente.objects
            .annotate(
                total_envios=Count('paquetes'),
                total_ingresos=Sum('paquetes__tarifa')
            )
            .filter(total_envios__gt=0)
            .order_by('-total_envios')[:limit]
        )

        resultado = []
        for cliente in clientes:
            resultado.append({
                'id': cliente.id,
                'nombre': cliente.nombre_completo,
                'total_envios': cliente.total_envios,
                'total_ingresos': float(cliente.total_ingresos or 0)
            })

        return Response(resultado)
    except Exception as e:
        logger.error(f"Error en reporte_clientes_top: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_estados(request):
    """
    Distribución de paquetes por estado.
    """
    try:
        estados = (
            Paquete.objects
            .values('estado')
            .annotate(cantidad=Count('id'))
            .order_by('estado')
        )

        mapa_estados = dict(Paquete.ESTADOS)
        resultado = []
        for item in estados:
            resultado.append({
                'estado': item['estado'],
                'nombre': mapa_estados.get(item['estado'], item['estado']),
                'cantidad': item['cantidad']
            })

        # Remesas como línea aparte del mismo reporte
        from django.utils import timezone as tz
        for estado, nombre in Remesa.ESTADOS:
            cantidad = Remesa.objects.filter(estado=estado).count()
            if cantidad:
                resultado.append({'estado': f'remesa_{estado}', 'nombre': f'Remesas: {nombre}', 'cantidad': cantidad})

        # Combos: órdenes por estado (otra línea aparte)
        from apps.combos.models import OrdenCombo
        for estado, nombre in OrdenCombo.ESTADOS:
            cantidad = OrdenCombo.objects.filter(estado=estado).count()
            if cantidad:
                resultado.append({'estado': f'combo_{estado}', 'nombre': f'Combos: {nombre}', 'cantidad': cantidad})

        return Response(resultado)
    except Exception as e:
        logger.error(f"Error en reporte_estados: {e}")
        return Response({'error': str(e)}, status=500)


# ==========================================
# RESUMEN GENERAL (con filtro de período)
# ==========================================
PERIODOS_VALIDOS = ('dia', 'semana', 'mes', 'anio', 'total')

# Métricas que se formatean como dinero en PDF/Excel
MONETARIAS_RESUMEN = {
    'Ingresos por paquetes', 'Tarifa promedio', 'Ingresos por remesas',
    'Ingresos por combos', 'Costos de compra de combos',
    'Ingresos totales (paquetes + remesas + combos)',
}


def _rango_periodo(periodo):
    """
    Traduce el período (dia|semana|mes|anio|total) a un datetime de inicio y
    una etiqueta legible. Para 'total' devuelve (None, 'Total histórico').
    """
    ahora = timezone.now()
    inicio_dia = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    if periodo == 'dia':
        return inicio_dia, 'Hoy'
    if periodo == 'semana':
        return inicio_dia - timedelta(days=6), 'Últimos 7 días'
    if periodo == 'mes':
        return inicio_dia.replace(day=1), 'Este mes'
    if periodo == 'anio':
        return inicio_dia.replace(month=1, day=1), 'Este año'
    return None, 'Total histórico'


def _datos_resumen(periodo='total'):
    """
    Calcula el resumen general (paquetes + remesas + combos) limitado al
    período dado. Con 'total' reproduce el comportamiento histórico.
    """
    desde, etiqueta = _rango_periodo(periodo)

    from apps.combos.models import OrdenCombo
    from apps.core.models import Destinatario
    paquetes = Paquete.objects.all()
    clientes = Cliente.objects.all()
    remesas = Remesa.objects.exclude(estado='cancelada')
    combos = OrdenCombo.objects.exclude(estado='cancelada')
    if desde:
        paquetes = paquetes.filter(fecha_recepcion__gte=desde)
        clientes = clientes.filter(fecha_registro__gte=desde)
        remesas = remesas.filter(fecha_creacion__gte=desde)
        combos = combos.filter(fecha_creacion__gte=desde)
        # Destinatarios dados de alta en el período (siempre hay fecha de creación)
        destinatarios = Destinatario.objects.filter(fecha_creacion__gte=desde)
    else:
        destinatarios = Destinatario.objects.all()

    total_envios = paquetes.count()
    total_clientes = clientes.count()
    total_destinatarios = destinatarios.count()
    ingresos_totales = paquetes.aggregate(total=Sum('tarifa'))['total'] or 0

    # Remesas del período
    remesas_ingresos = remesas.aggregate(total=Sum('total_cobrado_usd'))['total'] or 0
    remesas_totales = remesas.count()
    remesas_por_entregar = remesas.filter(estado='pagada').count()

    # Combos del período
    combos_ingresos = combos.aggregate(total=Sum('precio_usd'))['total'] or 0
    combos_totales = combos.count()
    combos_por_entregar = combos.filter(
        estado__in=['pagada', 'consolidada', 'entregada_parcial']).count()
    combos_costos = combos.aggregate(total=Sum('costo_compra_usd'))['total'] or 0

    # Distribución de estados de los paquetes del período
    estados = paquetes.values('estado').annotate(count=Count('id'))
    estado_dict = {item['estado']: item['count'] for item in estados}

    # Promedios: envíos por día del período y tarifa promedio
    if desde:
        dias = max(1, (timezone.now() - desde).days + 1)
    else:
        primero = paquetes.order_by('fecha_recepcion') \
            .values_list('fecha_recepcion', flat=True).first()
        dias = max(1, (timezone.now() - primero).days + 1) if primero else 1
    promedio_por_dia = round(total_envios / dias, 2) if total_envios else 0
    tarifa_promedio = round(float(ingresos_totales) / total_envios, 2) if total_envios else 0

    # Promedio de ENTREGAS diarias: paquetes entregados + remesas entregadas
    # + combos entregados (completos o parciales) del período, dividido por
    # los días que abarca.
    entregas_periodo = (
        paquetes.filter(estado='entregado').count()
        + remesas.filter(estado='entregada').count()
        + combos.filter(estado__in=['entregada', 'entregada_parcial']).count()
    )
    promedio_entregas_por_dia = round(entregas_periodo / dias, 2) if entregas_periodo else 0

    return {
        'periodo': periodo,
        'periodo_etiqueta': etiqueta,
        'promedio_por_dia': promedio_por_dia,
        'promedio_entregas_por_dia': promedio_entregas_por_dia,
        'tarifa_promedio': tarifa_promedio,
        'total_envios': total_envios,
        'total_clientes': total_clientes,
        'total_destinatarios': total_destinatarios,
        'ingresos_totales': float(ingresos_totales),
        'distribucion_estados': estado_dict,
        # Remesas
        'total_remesas': remesas_totales,
        'remesas_por_entregar': remesas_por_entregar,
        'ingresos_remesas': float(remesas_ingresos),
        # Combos
        'total_combos': combos_totales,
        'combos_por_entregar': combos_por_entregar,
        'ingresos_combos': float(combos_ingresos),
        'costos_combos': float(combos_costos),
        'ingresos_totales_con_remesas': float(ingresos_totales) + float(remesas_ingresos),
        'ingresos_totales_con_remesas_y_combos': (
            float(ingresos_totales) + float(remesas_ingresos) + float(combos_ingresos)),
    }


# ==========================================
# SERIES PARA GRÁFICAS (ingresos por período y comparativa por módulo)
# ==========================================

def _sumar_por_clave(por_clave, clave, campo, valor):
    """Suma `valor` a `campo` dentro del bucket `clave` (creándolo si falta)."""
    por_clave.setdefault(clave, {
        'paquetes': 0, 'remesas': 0, 'combos': 0,
        'total': 0, 'ingresos': 0.0,
        'ingresos_paquetes': 0.0, 'ingresos_remesas': 0.0, 'ingresos_combos': 0.0,
    })
    por_clave[clave][campo] += valor
    if campo in ('paquetes', 'remesas', 'combos'):
        por_clave[clave]['total'] += valor


def _serie_ingresos(periodo='mes'):
    """
    Series por módulo agrupadas por período: 'dia' (últimos 30 días), 'mes'
    (últimos 12 meses) o 'anio' (por año calendario). Devuelve:
      { periodo, series: [{clave, paquetes, remesas, combos, total,
        ingresos, ingresos_paquetes, ingresos_remesas, ingresos_combos}],
        ingresos_totales }
    """
    from apps.combos.models import OrdenCombo
    hoy = timezone.localdate()

    def _desde(dias):
        return hoy - timedelta(days=dias)

    if periodo == 'dia':
        limite = _desde(29)          # últimos 30 días
        fmt = lambda d: d.isoformat()  # noqa: E731
    elif periodo == 'anio':
        limite = None                # todos los años (histórico)
        fmt = lambda d: str(d.year)  # noqa: E731
    else:
        limite = _desde(364)         # últimos 12 meses
        fmt = lambda d: d.strftime('%Y-%m')  # noqa: E731

    def _agg(qs, campo_fecha, monto):
        """Agrega (clave, cantidad, monto) del queryset por el período."""
        qs = qs if limite is None else qs.filter(**{f'{campo_fecha}__date__gte': limite})
        return qs.extra(
            select={'k': f"DATE({campo_fecha})" if periodo == 'dia'
                    else (f"EXTRACT(YEAR FROM {campo_fecha})" if periodo == 'anio'
                          else f"DATE_TRUNC('month', {campo_fecha})")}
        ).values('k').annotate(
            c=Count('id'),
            m=Sum(monto),
        ).order_by('k')

    datos = {}

    # PAQUETES: recepción / tarifa
    for item in _agg(Paquete.objects.all(), 'fecha_recepcion', 'tarifa'):
        k = item['k']
        clave = fmt(k if hasattr(k, 'year') else timezone.datetime.fromisoformat(str(k)))
        _sumar_por_clave(datos, clave, 'paquetes', item['c'])
        datos[clave]['ingresos'] += float(item['m'] or 0)
        datos[clave]['ingresos_paquetes'] += float(item['m'] or 0)

    # REMESAS: pago confirmado / total cobrado (las entregadas sin fecha de
    # confirmación caen por su fecha de entrega: datos viejos/importados)
    remesas_qs = Remesa.objects.filter(estado__in=['pagada', 'entregada'])
    if limite is not None:
        remesas_qs = remesas_qs.filter(
            Q(fecha_confirmacion__date__gte=limite)
            | Q(fecha_confirmacion__isnull=True,
                fecha_entrega__date__gte=limite))
    remesas_qs = remesas_qs.extra(select={'k':
        "COALESCE(DATE(fecha_confirmacion), DATE(fecha_entrega))" if periodo == 'dia'
        else ("COALESCE(EXTRACT(YEAR FROM fecha_confirmacion), EXTRACT(YEAR FROM fecha_entrega))"
              if periodo == 'anio'
              else "COALESCE(DATE_TRUNC('month', fecha_confirmacion), DATE_TRUNC('month', fecha_entrega))")}
    ).values('k').annotate(c=Count('id'), m=Sum('total_cobrado_usd')).order_by('k')
    for item in remesas_qs:
        k = item['k']
        clave = fmt(k if hasattr(k, 'year') else timezone.datetime.fromisoformat(str(k)))
        _sumar_por_clave(datos, clave, 'remesas', item['c'])
        datos[clave]['ingresos'] += float(item['m'] or 0)
        datos[clave]['ingresos_remesas'] += float(item['m'] or 0)

    # COMBOS: pago confirmado / precio del combo
    for item in _agg(
            OrdenCombo.objects.filter(
                estado__in=['pagada', 'consolidada', 'entregada_parcial', 'entregada']),
            'fecha_confirmacion', 'precio_usd'):
        k = item['k']
        clave = fmt(k if hasattr(k, 'year') else timezone.datetime.fromisoformat(str(k)))
        _sumar_por_clave(datos, clave, 'combos', item['c'])
        datos[clave]['ingresos'] += float(item['m'] or 0)
        datos[clave]['ingresos_combos'] += float(item['m'] or 0)

    series = [{'clave': k, **v} for k, v in sorted(datos.items())]
    return {
        'periodo': periodo,
        'series': series,
        'ingresos_totales': round(
            sum(s['ingresos'] for s in series), 2),
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_series(request):
    """
    Series para las GRÁFICAS de Reportes (ingresos diarios/mensuales/anuales
    y comparativas por módulo): ?periodo=dia|mes|anio.
    """
    try:
        periodo = request.GET.get('periodo', 'mes')
        if periodo not in ('dia', 'mes', 'anio'):
            periodo = 'mes'
        return Response(_serie_ingresos(periodo))
    except Exception as e:
        logger.error(f"Error en reporte_series: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_general_resumen(request):
    """
    Resumen general de métricas clave, filtrable por período:
    ?periodo=dia|semana|mes|anio|total (por defecto: total histórico).
    """
    try:
        periodo = request.GET.get('periodo', 'total')
        if periodo not in PERIODOS_VALIDOS:
            periodo = 'total'
        return Response(_datos_resumen(periodo))
    except Exception as e:
        logger.error(f"Error en reporte_general_resumen: {e}")
        return Response({'error': str(e)}, status=500)


def _filas_resumen(datos):
    """
    Filas (sección, [(etiqueta, valor)]) del resumen, tal como se imprimen
    en el PDF y en el Excel.
    """
    dist = datos.get('distribucion_estados') or {}
    nombres = dict(Paquete.ESTADOS)
    return [
        ('General', [
            ('Período', datos.get('periodo_etiqueta', 'Total histórico')),
            ('Total clientes', datos.get('total_clientes', 0)),
            ('Total destinatarios', datos.get('total_destinatarios', 0)),
            ('Promedio de recepciones o pedidos diarios', datos.get('promedio_por_dia', 0)),
            ('Promedio de entregas diarias', datos.get('promedio_entregas_por_dia', 0)),
        ]),
        ('Paquetes', [
            ('Total paquetes', datos.get('total_envios', 0)),
            ('Ingresos por paquetes', datos.get('ingresos_totales', 0)),
            ('Tarifa promedio', datos.get('tarifa_promedio', 0)),
        ] + [(f'Estado: {nombres.get(e, e)}', c) for e, c in sorted(dist.items())]),
        ('Remesas', [
            ('Total remesas', datos.get('total_remesas', 0)),
            ('Remesas por entregar', datos.get('remesas_por_entregar', 0)),
            ('Ingresos por remesas', datos.get('ingresos_remesas', 0)),
        ]),
        ('Combos', [
            ('Total combos', datos.get('total_combos', 0)),
            ('Combos por entregar', datos.get('combos_por_entregar', 0)),
            ('Ingresos por combos', datos.get('ingresos_combos', 0)),
            ('Costos de compra de combos', datos.get('costos_combos', 0)),
        ]),
        ('Totales', [
            ('Ingresos totales (paquetes + remesas + combos)',
             datos.get('ingresos_totales_con_remesas_y_combos', 0)),
        ]),
    ]


def _pdf_resumen(datos):
    """Construye el PDF del resumen con la identidad visual del sistema."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        rightMargin=0.8 * inch, leftMargin=0.8 * inch,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
    )
    estilo_titulo = ParagraphStyle(
        'TituloResumen', fontSize=16, fontName='Helvetica-Bold',
        textColor=colors.HexColor('#003366'), alignment=TA_CENTER, spaceAfter=2)
    estilo_sub = ParagraphStyle(
        'SubResumen', fontSize=10, textColor=colors.HexColor('#555555'),
        alignment=TA_CENTER, spaceAfter=12)

    story = [
        Paragraph('MIAMI 305 ENVÍOS — RESUMEN DE REPORTES', estilo_titulo),
        Paragraph(
            f"Período: {datos.get('periodo_etiqueta', 'Total histórico')} · "
            f"Generado: {timezone.now().strftime('%d/%m/%Y %H:%M')}",
            estilo_sub),
        Spacer(1, 6),
    ]

    data, filas_seccion = [], []
    fila = 0
    for seccion, items in _filas_resumen(datos):
        data.append([
            Paragraph(
                f'<b>{seccion}</b>',
                ParagraphStyle(f'Sec{fila}', fontSize=10, textColor=colors.white,
                               fontName='Helvetica-Bold')),
            '',
        ])
        filas_seccion.append(fila)
        fila += 1
        for etiqueta, valor in items:
            if etiqueta in MONETARIAS_RESUMEN:
                texto = f'${float(valor):,.2f}'
            elif isinstance(valor, str):
                texto = valor
            else:
                texto = str(valor)
            data.append([etiqueta, texto])
            fila += 1

    tabla = Table(data, colWidths=[4.4 * inch, 2.4 * inch])
    estilos = [
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOX', (0, 0), (-1, -1), 0.75, colors.HexColor('#cccccc')),
        ('INNERGRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#dddddd')),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('FONTSIZE', (0, 0), (-1, -1), 9.5),
    ]
    for f in filas_seccion:
        estilos += [
            ('SPAN', (0, f), (1, f)),
            ('BACKGROUND', (0, f), (-1, f), colors.HexColor('#003366')),
        ]
    tabla.setStyle(TableStyle(estilos))
    story.append(tabla)

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def _entregas_por_reparto(periodo='total'):
    """
    Entregas PENDIENTES agrupadas por reparto, unificando los tres módulos
    con el mismo criterio que la pantalla de entregas por reparto de
    Holguín: paquetes 'en_cuba', remesas 'pagada' y combos ya COMPRADOS,
    listos para entregar ('consolidada'/'entregada_parcial'; los
    «Pendiente de Compra» ('pagada') no cuentan). Limitado al período dado
    (fecha de recepción/creación de cada pedido).

    Devuelve una lista plana de filas ordenada por reparto (con más
    entregas primero) para la hoja de Excel de planificación de rutas;
    cada fila lleva las coordenadas del destinatario para importarla en
    un planificador de rutas (Google MyMaps, etc.).
    """
    desde, _ = _rango_periodo(periodo)

    from apps.combos.models import OrdenCombo
    from apps.combos.views import ESTADOS_PENDIENTES_ENTREGA

    qs_p = (Paquete.objects.filter(estado='en_cuba')
            .select_related('cliente', 'destinatario'))
    qs_r = (Remesa.objects.filter(estado='pagada')
            .select_related('cliente', 'destinatario'))
    qs_c = (OrdenCombo.objects
            .filter(estado__in=ESTADOS_PENDIENTES_ENTREGA)
            .select_related('cliente', 'destinatario', 'combo'))
    if desde:
        qs_p = qs_p.filter(fecha_recepcion__gte=desde)
        qs_r = qs_r.filter(fecha_creacion__gte=desde)
        qs_c = qs_c.filter(fecha_creacion__gte=desde)

    grupos = {}

    def _clave(dest):
        if dest and dest.reparto:
            return dest.reparto, dest.get_reparto_display()
        return 'SIN_REPARTO', 'Sin reparto asignado'

    def _comun(dest):
        return {
            'destinatario': dest.nombre_completo if dest else '—',
            'domicilio': dest.domicilio_exacto if dest else '',
            'telefono': dest.telefono if dest else '',
            'latitud': (float(dest.latitud)
                        if dest and dest.latitud is not None else None),
            'longitud': (float(dest.longitud)
                         if dest and dest.longitud is not None else None),
        }

    for p in qs_p:
        codigo, nombre = _clave(p.destinatario)
        fila = {'modulo': 'Paquete', 'codigo': p.codigo_seguimiento,
                'detalle': (p.descripcion or '')[:60],
                'peso_kg': float(p.peso_total_kg or 0),
                'monto_usd': float(p.tarifa or 0)}
        fila.update(_comun(p.destinatario))
        grupos.setdefault(codigo, {'nombre': nombre, 'filas': []})['filas'].append(fila)

    for r in qs_r:
        codigo, nombre = _clave(r.destinatario)
        fila = {'modulo': 'Remesa', 'codigo': r.codigo,
                'detalle': f'Envío de {r.monto_usd} USD',
                'peso_kg': None,
                'monto_usd': float(r.total_cobrado_usd or 0)}
        fila.update(_comun(r.destinatario))
        grupos.setdefault(codigo, {'nombre': nombre, 'filas': []})['filas'].append(fila)

    for o in qs_c:
        codigo, nombre = _clave(o.destinatario)
        fila = {'modulo': 'Combo', 'codigo': o.codigo,
                'detalle': o.combo.nombre if o.combo else '',
                'peso_kg': None,
                'monto_usd': float(o.precio_usd or 0)}
        fila.update(_comun(o.destinatario))
        grupos.setdefault(codigo, {'nombre': nombre, 'filas': []})['filas'].append(fila)

    filas = []
    for grupo in sorted(grupos.values(), key=lambda g: -len(g['filas'])):
        for f in grupo['filas']:
            f['reparto'] = grupo['nombre']
            filas.append(f)
    return filas


def _haversine_metros(a, b):
    """Distancia entre paradas [lat, lon]: haversine, IGUAL que
    distanciaMetros() del optimizador del mapa (MapaDestinatariosPage)."""
    import math

    r = 6371000
    d_lat = math.radians(b['latitud'] - a['latitud'])
    d_lon = math.radians(b['longitud'] - a['longitud'])
    la1 = math.radians(a['latitud'])
    la2 = math.radians(b['latitud'])
    h = (math.sin(d_lat / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin(d_lon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(h))


def _longitud_ruta(orden):
    """Longitud en METROS de una ruta abierta (sin regresar al inicio)."""
    return sum(_haversine_metros(orden[i], orden[i + 1])
               for i in range(len(orden) - 1))


def _mejorar_2opt(orden):
    """
    Refina una ruta con 2-opt (inversión de tramos) sobre una ruta
    ABIERTA: se conservan fijas la PRIMERA parada (el mensajero
    arranca donde planeó) y la última; solo se reordenan las
    intermedias. Cada inversión solo se aplica si ACORTA el recorrido
    total, así que la ruta NUNCA queda peor que con la heurística
    sola; se itera hasta dejar de mejorar (o 8 pasadas, tope barato
    para repartos grandes).
    """
    n = len(orden)
    if n < 4:
        return orden  # con 3 paradas o menos no hay nada que invertir
    for _pasada in range(8):
        mejorado = False
        for i in range(n - 2):
            for j in range(i + 2, n - 1):
                # Invertir orden[i+1..j] solo si las dos aristas nuevas
                # (i→j y i+1→j+1) suman MENOS que las que se reemplazan
                # (i→i+1 y j→j+1). El umbral de 1 mm evita reordenos
                # por ruido de coma flotante.
                actual = (_haversine_metros(orden[i], orden[i + 1])
                          + _haversine_metros(orden[j], orden[j + 1]))
                nuevo = (_haversine_metros(orden[i], orden[j])
                         + _haversine_metros(orden[i + 1], orden[j + 1]))
                if nuevo < actual - 0.001:
                    orden[i + 1:j + 1] = reversed(orden[i + 1:j + 1])
                    mejorado = True
        if not mejorado:
            break
    return orden


def _rutas_gpx(filas, mejorar=True):
    """
    Agrupa las filas por reparto (SOLO las con coordenadas, que son las
    que viajan al GPS) y optimiza cada ruta como en el mapa (rutaOptima:
    desde la primera parada del reparto, en cada paso saltar a la más
    próxima sin visitar; vecino más cercano con haversine).

    `mejorar` (opcional, activo por defecto) aplica después de la
    heurística una mejora 2-opt (_mejorar_2opt) que solo invierte
    tramos si eso ACORTA el recorrido: útil en repartos con muchas
    paradas y garantizado que nunca empeora la ruta. Los endpoints
    la desactivan con ?mejorar=0.

    Devuelve [(reparto, [fila en orden optimizado], km de la ruta), ...]
    en el orden de repartos en que aparecen las filas (más entregas
    primero). Es la fuente ÚNICA del orden de paradas: el GPX exportado
    y el mapa de Reportes usan exactamente el mismo cálculo.
    """
    grupos = {}
    orden_repartos = []
    for f in filas:
        if f.get('latitud') is None or f.get('longitud') is None:
            continue  # destinatario sin GPS marcado: no viaja al GPS
        if f['reparto'] not in grupos:
            grupos[f['reparto']] = []
            orden_repartos.append(f['reparto'])
        grupos[f['reparto']].append(f)

    rutas = []
    for reparto in orden_repartos:
        pendientes = list(grupos[reparto])
        orden = [pendientes.pop(0)]
        while pendientes:
            actual = orden[-1]
            siguiente = min(pendientes,
                            key=lambda p: _haversine_metros(actual, p))
            pendientes.remove(siguiente)
            orden.append(siguiente)
        if mejorar:
            _mejorar_2opt(orden)
        km = _longitud_ruta(orden) / 1000
        rutas.append((reparto, orden, km))
    return rutas


def _gpx_entregas_reparto(filas, periodo_etiqueta='Total histórico',
                           mejorar=True):
    """
    Construye el GPX 1.1 de las entregas pendientes por reparto (mismo
    contenido que la hoja de Excel):
      - Un <wpt> por entrega CON coordenadas del destinatario. El <name>
        lleva código, destinatario y teléfono porque Locus/OsmAnd lo
        muestran bajo el pin sin abrir el waypoint; el resto va en <desc>.
      - Una <rte> por reparto con las paradas en el orden que calcula el
        optimizador de rutas del mapa (vecino más cercano con distancia
        haversine, el mismo algoritmo de MapaDestinatariosPage, partiendo
        de la primera entrega del reparto), para que el mensajero navegue
        la ruta y no solo vea pines sueltos.
    """
    def _nombres_parada(f):
        """Textos (name, cmt, desc) que comparten el wpt y el rtept."""
        telefono = f.get('telefono') or ''
        nombre = f"{f['codigo']} - {f['destinatario']}"
        if telefono:
            nombre += f" ☎ {telefono}"
        cmt = (
            f"{f['modulo']} {f['codigo']} | {f['destinatario']} | "
            f"{f['domicilio']} | Reparto: {f['reparto']}"
        )
        if telefono:
            cmt += f" | Tel: {telefono}"
        desc = (
            f"Módulo: {f['modulo']} ({f['codigo']})\n"
            f"📍 {f['domicilio']}\n"
            f"🏘️ Reparto: {f['reparto']}\n"
            f"📞 Tel: {telefono or 'sin teléfono'}"
        )
        if f.get('detalle'):
            desc += f"\n📝 {f['detalle']}"
        if f.get('peso_kg'):
            desc += f"\n⚖️ Peso: {f['peso_kg']:.2f} kg"
        if f.get('monto_usd'):
            desc += f"\n💰 Monto: ${f['monto_usd']:.2f}"
        return nombre, cmt, desc

    # ---- Rutas por reparto en el MISMO orden que usa el mapa y el
    #      endpoint entregas-repartos (fuente única: _rutas_gpx) ----
    rutas = _rutas_gpx(filas, mejorar=mejorar)

    # ---- XML: primero todos los wpt y después una <rte> por reparto
    #      (orden de elementos exigido por el esquema GPX 1.1) ----
    waypoints = []
    bloques_rte = []
    for numero, (reparto, orden, km) in enumerate(rutas, start=1):
        for f in orden:
            nombre, cmt, desc = _nombres_parada(f)
            waypoints.append(
                f'  <wpt lat="{f["latitud"]}" lon="{f["longitud"]}">\n'
                f'    <name>{escape(nombre)}</name>\n'
                f'    <cmt>{escape(cmt)}</cmt>\n'
                f'    <desc>{escape(desc)}</desc>\n'
                f'  </wpt>'
            )

        rtepts = []
        for posicion, f in enumerate(orden, start=1):
            nombre, cmt, desc = _nombres_parada(f)
            nombre_parada = f"{posicion}. {nombre}"
            rtepts.append(
                f'    <rtept lat="{f["latitud"]}" lon="{f["longitud"]}">\n'
                f'      <name>{escape(nombre_parada)}</name>\n'
                f'      <cmt>{escape(cmt)}</cmt>\n'
                f'      <desc>{escape(desc)}</desc>\n'
                f'    </rtept>'
            )
        plural = 'parada' if len(orden) == 1 else 'paradas'
        titulo_ruta = (f"Ruta {numero}: {reparto} "
                       f"({len(orden)} {plural}, {km:.2f} km)")
        criterio = ("vecino más cercano + 2-opt" if mejorar
                    else "vecino más cercano")
        descripcion_ruta = (f"Entregas pendientes de {reparto}. Paradas en "
                            f"orden optimizado ({criterio}).")
        bloques_rte.append(
            '  <rte>\n'
            f'    <name>{escape(titulo_ruta)}</name>\n'
            f'    <desc>{escape(descripcion_ruta)}</desc>\n'
            + '\n'.join(rtepts) + '\n'
            '  </rte>'
        )

    ahora = timezone.now().strftime('%Y-%m-%dT%H:%M:%SZ')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="Miami305 Travel" '
        'xmlns="http://www.topografix.com/GPX/1/1">\n'
        f'  <metadata><name>Entregas por reparto Miami305 ({periodo_etiqueta})</name>'
        f'<time>{ahora}</time></metadata>\n'
        + '\n'.join(waypoints) +
        '\n' + '\n'.join(bloques_rte) +
        '\n</gpx>'
    )


def _ordenar_por_cercania(filas):
    """
    Ordena las filas de cada reparto por cercanía (vecino más cercano):
    se parte del primer destino del reparto y en cada paso se salta al más
    próximo sin visitar. Es una heurística greedy (no es la ruta óptima,
    pero es O(n²) y suficiente para rutas de reparto de ~10-50 paradas).

    Solo se ordenan los que tienen coordenadas; los sin GPS van al final
    del reparto, tras los ubicables. Devuelve la lista completa conservando
    el orden de repartos (más entregas primero).
    """
    import math

    def _dist(a, b):
        # Distancia euclídea sobre grados: el error de proyección es
        # despreciable para comparar vecinos dentro de un mismo reparto
        # (escala ~km). Multiplicamos lat por ~0.91 para compensar la
        # convergencia de los meridianos a esta latitud (~20.9°N).
        dy = (b['latitud'] - a['latitud'])
        dx = (b['longitud'] - a['longitud']) * 0.91
        return math.hypot(dx, dy)

    salida = []
    por_reparto = {}
    orden_repartos = []
    for f in filas:
        clave = f['reparto']
        if clave not in por_reparto:
            por_reparto[clave] = {'con_gps': [], 'sin_gps': []}
            orden_repartos.append(clave)
        (por_reparto[clave]['con_gps'] if f.get('latitud') is not None
         else por_reparto[clave]['sin_gps']).append(f)

    for clave in orden_repartos:
        grupo = por_reparto[clave]
        pendientes = grupo['con_gps']
        ordenados = []
        if pendientes:
            actual = pendientes.pop(0)
            ordenados.append(actual)
            while pendientes:
                vecino = min(pendientes, key=lambda f: _dist(actual, f))
                pendientes.remove(vecino)
                ordenados.append(vecino)
                actual = vecino
        salida.extend(ordenados)
        salida.extend(grupo['sin_gps'])
    return salida


def _hoja_entregas_reparto(wb, filas, periodo_etiqueta):
    """
    Añade la hoja 'Entregas por reparto': una fila por entrega pendiente
    (paquetes + remesas + combos) con los datos de contacto y las
    coordenadas del destinatario, para planificar las rutas de reparto.
    """
    from openpyxl.styles import Alignment, Font, PatternFill

    ws = wb.create_sheet('Entregas por reparto')
    azul = PatternFill('solid', fgColor='003366')
    negrita_blanca = Font(bold=True, color='FFFFFF')

    ws.merge_cells('A1:K1')
    ws['A1'] = 'MIAMI 305 — ENTREGAS POR REPARTO (PLANIFICACIÓN DE RUTAS)'
    ws['A1'].font = Font(bold=True, size=14, color='003366')
    ws.merge_cells('A2:K2')
    ws['A2'] = (f"Período: {periodo_etiqueta} · Pendientes: paquetes en Cuba, "
                f"remesas pagadas y combos por entregar · "
                f"Generado: {timezone.now().strftime('%d/%m/%Y %H:%M')}")
    ws['A2'].font = Font(color='555555', size=10)

    encabezados = ['Reparto', 'Módulo', 'Código', 'Destinatario',
                   'Domicilio exacto', 'Teléfono', 'Detalle', 'Peso (kg)',
                   'Monto (USD)', 'Latitud', 'Longitud']
    for col, titulo in enumerate(encabezados, start=1):
        c = ws.cell(row=4, column=col, value=titulo)
        c.fill = azul
        c.font = negrita_blanca
        c.alignment = Alignment(horizontal='center')
    ws.freeze_panes = 'A5'  # encabezado fijo al desplazarse

    fila = 5
    for f in filas:
        ws.cell(row=fila, column=1, value=f['reparto'])
        ws.cell(row=fila, column=2, value=f['modulo'])
        ws.cell(row=fila, column=3, value=f['codigo'])
        ws.cell(row=fila, column=4, value=f['destinatario'])
        ws.cell(row=fila, column=5, value=f['domicilio'])
        ws.cell(row=fila, column=6, value=f['telefono'])
        ws.cell(row=fila, column=7, value=f['detalle'])
        c = ws.cell(row=fila, column=8, value=f['peso_kg'])
        if f['peso_kg'] is not None:
            c.number_format = '0.00'
        c = ws.cell(row=fila, column=9, value=f['monto_usd'])
        c.number_format = '"$"#,##0.00'
        c = ws.cell(row=fila, column=10, value=f['latitud'])
        if f['latitud'] is not None:
            c.number_format = '0.000000'
        c = ws.cell(row=fila, column=11, value=f['longitud'])
        if f['longitud'] is not None:
            c.number_format = '0.000000'
        fila += 1

    # Fila de totales al final
    peso_total = round(sum(f['peso_kg'] or 0 for f in filas), 2)
    monto_total = round(sum(f['monto_usd'] or 0 for f in filas), 2)
    n_repartos = len({f['reparto'] for f in filas})
    ws.cell(row=fila, column=1, value='TOTALES').font = Font(bold=True)
    ws.cell(row=fila, column=7,
            value=f'{len(filas)} entrega(s) en {n_repartos} reparto(s)'
            ).font = Font(bold=True)
    c = ws.cell(row=fila, column=8, value=peso_total)
    c.number_format = '0.00'
    c.font = Font(bold=True)
    c = ws.cell(row=fila, column=9, value=monto_total)
    c.number_format = '"$"#,##0.00'
    c.font = Font(bold=True)

    for col, ancho in {'A': 16, 'B': 10, 'C': 16, 'D': 26, 'E': 32, 'F': 13,
                       'G': 34, 'H': 10, 'I': 12, 'J': 12, 'K': 12}.items():
        ws.column_dimensions[col].width = ancho
    return ws


def _excel_resumen(datos):
    """Construye el libro Excel del resumen con secciones y formatos."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = 'Resumen'
    azul = PatternFill('solid', fgColor='003366')
    negrita_blanca = Font(bold=True, color='FFFFFF')

    ws.merge_cells('A1:B1')
    ws['A1'] = 'MIAMI 305 ENVÍOS — RESUMEN DE REPORTES'
    ws['A1'].font = Font(bold=True, size=14, color='003366')
    ws.merge_cells('A2:B2')
    ws['A2'] = (f"Período: {datos.get('periodo_etiqueta', 'Total histórico')} · "
                f"Generado: {timezone.now().strftime('%d/%m/%Y %H:%M')}")
    ws['A2'].font = Font(color='555555', size=10)

    fila = 4
    for seccion, items in _filas_resumen(datos):
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=2)
        celda = ws.cell(row=fila, column=1, value=seccion)
        celda.fill = azul
        celda.font = negrita_blanca
        fila += 1
        for etiqueta, valor in items:
            ws.cell(row=fila, column=1, value=etiqueta)
            c = ws.cell(row=fila, column=2)
            if etiqueta in MONETARIAS_RESUMEN:
                c.value = float(valor)
                c.number_format = '"$"#,##0.00'
            else:
                c.value = valor
            fila += 1
        fila += 1  # línea en blanco entre secciones

    ws.column_dimensions['A'].width = 44
    ws.column_dimensions['B'].width = 16

    # Hoja de planificación de rutas: entregas pendientes por reparto
    # (paquetes en Cuba + remesas pagadas + combos por entregar) del mismo
    # período que el resumen.
    filas_entregas = _entregas_por_reparto(datos.get('periodo', 'total'))
    # Dentro de cada reparto se ordenan por cercanía (vecino más cercano)
    # para que la hoja sirva directamente como orden de recorrido.
    filas_entregas = _ordenar_por_cercania(filas_entregas)
    _hoja_entregas_reparto(wb, filas_entregas,
                           datos.get('periodo_etiqueta', 'Total histórico'))
    return wb


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_resumen_export(request):
    """
    Descarga el resumen de reportes en PDF o Excel respetando el período
    seleccionado: /reports/resumen/export/?formato=pdf|excel&periodo=mes
    """
    try:
        periodo = request.GET.get('periodo', 'total')
        if periodo not in PERIODOS_VALIDOS:
            periodo = 'total'
        formato = (request.GET.get('formato', 'pdf') or 'pdf').lower()
        datos = _datos_resumen(periodo)
        stamp = timezone.now().strftime('%Y%m%d_%H%M')

        if formato == 'excel':
            wb = _excel_resumen(datos)
            resp = HttpResponse(
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            resp['Content-Disposition'] = (
                f'attachment; filename="resumen_reportes_{periodo}_{stamp}.xlsx"')
            wb.save(resp)
        else:
            resp = HttpResponse(_pdf_resumen(datos), content_type='application/pdf')
            resp['Content-Disposition'] = (
                f'attachment; filename="resumen_reportes_{periodo}_{stamp}.pdf"')

        # Bitácora de exportaciones (ReporteGenerado): quién exportó, qué
        # período y en qué formato. Un fallo del registro NUNCA rompe la
        # descarga ya generada.
        try:
            ReporteGenerado.objects.create(
                usuario=request.user,
                tipo='resumen',
                formato=formato,
                parametros={'periodo': periodo},
                descripcion=(
                    "Exportación del resumen "
                    f"({datos.get('periodo_etiqueta', 'Total histórico')})"),
            )
        except Exception as e:
            logger.warning('No se pudo registrar la exportación en la '
                           'bitácora de reportes: %s', e)

        return resp
    except Exception as e:
        logger.error(f"Error en reporte_resumen_export: {e}")
        return Response({'error': str(e)}, status=500)


def _slug_reparto(nombre):
    """Nombre de archivo seguro para el GPX/ZIP de un reparto."""
    return slugify(nombre or '')[:60] or 'reparto'


def _leeme_zip_repartos(etiqueta):
    """LEEME.txt que viaja dentro del ZIP de rutas por reparto."""
    return (
        "MIAMI 305 — RUTAS DE ENTREGA POR REPARTO\r\n"
        f"Período: {etiqueta}\r\n"
        f"Generado: {timezone.now().strftime('%d/%m/%Y %H:%M')}\r\n"
        "\r\n"
        "Cada archivo .gpx trae la ruta de UN reparto con las entregas\r\n"
        "pendientes y las paradas YA ORDENADAS (vecino más cercano),\r\n"
        "lista para asignar a un mensajero.\r\n"
        "\r\n"
        "Cópialo al teléfono y ábrelo en Locus Map u OsmAnd: verás los\r\n"
        "puntos de entrega y la ruta numerada para navegar.\r\n"
    )


def _registrar_export_gpx(request, parametros, descripcion):
    """Bitácora de exportaciones (mismo registro que PDF/Excel; un fallo
    del registro NUNCA rompe la descarga ya generada)."""
    try:
        ReporteGenerado.objects.create(
            usuario=request.user,
            tipo='resumen',
            formato='gpx',
            parametros=parametros,
            descripcion=descripcion,
        )
    except Exception as e:
        logger.warning('No se pudo registrar la exportación GPX en la '
                       'bitácora de reportes: %s', e)


def _normalizar_modulo(valor):
    """
    'paquetes' → 'Paquete' (acepta también 'paquete'; ídem remesas/combos).
    Devuelve None si el valor no corresponde a un módulo (sin filtro).
    Lo usa el botón 🛰️ GPX de la pantalla de entregas por reparto de
    Holguín para bajar la ruta de un solo módulo.
    """
    v = (valor or '').strip().lower()
    if v.startswith('paquet'):
        return 'Paquete'
    if v.startswith('remes'):
        return 'Remesa'
    if v.startswith('combo'):
        return 'Combo'
    return None


_PLURAL_MODULO = {'Paquete': 'paquetes', 'Remesa': 'remesas', 'Combo': 'combos'}


def _mejorar_activado(request):
    """
    ¿La mejora 2-opt está activa? Activada POR DEFECTO; se desactiva
    con ?mejorar=0 (o false/no/off) para obtener la ruta de la
    heurística pura de vecino más cercano.
    """
    valor = (request.GET.get('mejorar') or '1').strip().lower()
    return valor not in ('0', 'false', 'no', 'off')


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporte_entregas_gpx(request):
    """
    Descarga las entregas pendientes por reparto como GPX 1.1 para cargar
    en el GPS del mensajero (Locus Map / OsmAnd / Garmin):
      - ?periodo=mes                  → un GPX con TODOS los repartos
      - ?periodo=mes&reparto=<nombre> → solo la ruta de ESE reparto
      - ?periodo=mes&zip=1            → ZIP con un GPX por reparto
      - ?periodo=mes&modulo=remesas   → solo entregas de ESE módulo
      - ?periodo=mes&mejorar=0        → ruta SIN la mejora 2-opt
        (por defecto la mejora 2-opt está ACTIVA: nunca empeora la
        ruta y acorta las giras de los repartos con muchas paradas)
    Mismo criterio de pendientes que la hoja «Entregas por reparto» del
    Excel; solo se incluyen los destinatarios con coordenadas marcadas.
    """
    try:
        periodo = request.GET.get('periodo', 'total')
        if periodo not in PERIODOS_VALIDOS:
            periodo = 'total'
        _, etiqueta = _rango_periodo(periodo)
        stamp = timezone.now().strftime('%Y%m%d_%H%M')
        # Mejora 2-opt de las rutas (activa por defecto; ?mejorar=0
        # devuelve la ruta de vecino más cercano puro)
        mejorar = _mejorar_activado(request)

        filas = _entregas_por_reparto(periodo)

        # ---- Filtro por módulo (botón 🛰️ GPX de entregas por reparto) ----
        modulo = _normalizar_modulo(request.GET.get('modulo'))
        if modulo:
            filas = [f for f in filas if f['modulo'] == modulo]

        # ---- ZIP: un GPX por reparto (uno para cada mensajero) ----
        if request.GET.get('zip') in ('1', 'true', 'si', 'sí'):
            if not filas:
                detalle = (f' para el módulo "{_PLURAL_MODULO[modulo]}"'
                           if modulo else '')
                return Response(
                    {'error': f'No hay entregas pendientes con coordenadas '
                              f'{detalle} para el período seleccionado.'},
                    status=404)
            por_reparto = {}
            for f in filas:
                por_reparto.setdefault(f['reparto'], []).append(f)

            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
                for nombre_reparto, grupo in por_reparto.items():
                    zf.writestr(
                        f"ruta_{_slug_reparto(nombre_reparto)}.gpx",
                        _gpx_entregas_reparto(grupo, etiqueta,
                                         mejorar=mejorar))
                zf.writestr('LEEME.txt', _leeme_zip_repartos(etiqueta))

            resp = HttpResponse(buffer.getvalue(),
                                content_type='application/zip')
            resp['Content-Disposition'] = (
                f'attachment; filename="rutas_reparto_{periodo}_{stamp}.zip"')
            _registrar_export_gpx(
                request, {'periodo': periodo, 'zip': True, 'modulo': modulo,
                          'mejorar': mejorar},
                f"Exportación ZIP de rutas por reparto ({etiqueta})")
            return resp

        # ---- GPX de UN reparto (la ruta de un mensajero concreto) ----
        reparto = (request.GET.get('reparto') or '').strip()
        if reparto:
            filas = [f for f in filas if f['reparto'] == reparto]
            if not filas:
                extra = (f' del módulo "{_PLURAL_MODULO[modulo]}"'
                         if modulo else '')
                return Response(
                    {'error': f'Sin entregas pendientes con coordenadas '
                              f'para el reparto "{reparto}"{extra}.'},
                    status=404)

        # Filtro por módulo explícito sin resultados: 404 claro en vez de
        # entregar un GPX vacío sin explicación.
        if modulo and not filas:
            return Response(
                {'error': f'Sin entregas pendientes con coordenadas para '
                          f'el módulo "{_PLURAL_MODULO[modulo]}".'},
                status=404)

        resp = HttpResponse(
            _gpx_entregas_reparto(filas, etiqueta, mejorar=mejorar),
            content_type='application/gpx+xml')
        sufijo_modulo = (f"_{_PLURAL_MODULO[modulo].lower()}"
                         if modulo else '')
        if reparto:
            nombre_archivo = (f"ruta_{_slug_reparto(reparto)}{sufijo_modulo}"
                              f"_{periodo}_{stamp}.gpx")
        else:
            nombre_archivo = (f"entregas_reparto{sufijo_modulo}"
                              f"_{periodo}_{stamp}.gpx")
        resp['Content-Disposition'] = (
            f'attachment; filename="{nombre_archivo}"')
        _registrar_export_gpx(
            request, {'periodo': periodo, 'reparto': reparto or None,
                      'modulo': modulo, 'mejorar': mejorar},
            f"Exportación GPX de entregas por reparto ({etiqueta})"
            + (f" — solo {reparto}" if reparto else "")
            + (f" — módulo {_PLURAL_MODULO[modulo]}" if modulo else ""))
        return resp
    except Exception as e:
        logger.error(f"Error en reporte_entregas_gpx: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def entregas_repartos_json(request):
    """
    Repartos con entregas pendientes CON coordenadas (para poblar el
    selector «ruta de un reparto» de Reportes y el mapa de rutas):
    {'periodo': ..., 'repartos': [{'reparto': <nombre>, 'total': n,
      'km': <distancia de la ruta>, 'paradas': [{lat, lon, codigo,
      modulo, destinatario, domicilio, telefono, detalle}, ...]}]}

    Las paradas vienen en EXACTAMENTE el mismo orden que trae el GPX
    exportado (mismo optimizador: vecino más cercano + mejora 2-opt,
    _rutas_gpx; con ?mejorar=0 se pide la heurística pura).
    """
    periodo = request.GET.get('periodo', 'total')
    if periodo not in PERIODOS_VALIDOS:
        periodo = 'total'
    filas = _entregas_por_reparto(periodo)
    mejorar = _mejorar_activado(request)
    repartos = []
    for reparto, orden, km in _rutas_gpx(filas, mejorar=mejorar):
        repartos.append({
            'reparto': reparto,
            'total': len(orden),
            'km': round(km, 2),
            'paradas': [
                {'lat': f['latitud'], 'lon': f['longitud'],
                 'codigo': f.get('codigo', ''),
                 'modulo': f.get('modulo', ''),
                 'destinatario': f.get('destinatario', ''),
                 'domicilio': f.get('domicilio', ''),
                 'telefono': f.get('telefono', ''),
                 'detalle': f.get('detalle', '')}
                for f in orden
            ],
        })
    return Response({'periodo': periodo, 'repartos': repartos})
