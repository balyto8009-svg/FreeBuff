"""
services/factura_service.py
Ubicación: Miami305/services/factura_service.py

DESCRIPCIÓN:
Servicio para generar facturas con el diseño Miami305 Travel.
"""
import io
import os
import json
from datetime import datetime
from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch, cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image, HRFlowable
)
from reportlab.pdfgen import canvas
import logging
import re

logger = logging.getLogger(__name__)

# Conversión de unidades: el sistema guarda pesos en KILOGRAMOS, pero las
# facturas se presentan en LIBRAS (unidad del negocio).
KG_POR_LIBRA = 0.45359237


def _a_libras(peso_kg):
    """Convierte kilogramos a libras (0 si el valor no es numérico)."""
    try:
        return float(peso_kg) / KG_POR_LIBRA
    except (TypeError, ValueError):
        return 0.0


class FacturaService:
    """
    Servicio para generar facturas con formato de guía Miami305 Travel.
    """

    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._crear_estilos_personalizados()

    def _crear_estilos_personalizados(self):
        """Crea estilos personalizados para el PDF."""
        
        self.styles.add(ParagraphStyle(
            name='EmpresaNombre',
            parent=self.styles['Normal'],
            fontSize=18,
            alignment=TA_LEFT,
            textColor=colors.HexColor('#003366'),
            fontName='Helvetica-Bold',
            spaceAfter=2
        ))
        
        self.styles.add(ParagraphStyle(
            name='DatosEmpresa',
            parent=self.styles['Normal'],
            fontSize=9,
            alignment=TA_LEFT,
            textColor=colors.HexColor('#555555'),
            leading=12,
            spaceAfter=1
        ))
        
        self.styles.add(ParagraphStyle(
            name='MetadatosPaquete',
            parent=self.styles['Normal'],
            fontSize=9,
            alignment=TA_RIGHT,
            textColor=colors.HexColor('#333333'),
            leading=14
        ))
        
        self.styles.add(ParagraphStyle(
            name='TituloSeccion',
            parent=self.styles['Normal'],
            fontSize=11,
            alignment=TA_LEFT,
            textColor=colors.HexColor('#003366'),
            spaceAfter=4,
            fontName='Helvetica-Bold'
        ))
        
        self.styles.add(ParagraphStyle(
            name='DatosPersona',
            parent=self.styles['Normal'],
            fontSize=10,
            leading=14,
            textColor=colors.HexColor('#222222'),
            wordWrap='CJK'
        ))
        
        self.styles.add(ParagraphStyle(
            name='DescTitulo',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=colors.white,
            fontName='Helvetica-Bold',
            alignment=TA_LEFT,
            backColor=colors.HexColor('#003366'),
            leftIndent=10,
            rightIndent=10,
            spaceAfter=0,
            leading=18
        ))
        
        self.styles.add(ParagraphStyle(
            name='DescContenido',
            parent=self.styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#333333'),
            leftIndent=10,
            rightIndent=10,
            borderColor=colors.HexColor('#cccccc'),
            borderWidth=1,
            borderPadding=12,
            leading=16,
            backColor=colors.HexColor('#fafafa'),
            wordWrap='CJK'
        ))
        
        self.styles.add(ParagraphStyle(
            name='CodigoSeguimiento',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=colors.HexColor('#003366'),
            fontName='Helvetica-Bold',
            alignment=TA_RIGHT
        ))
        
        self.styles.add(ParagraphStyle(
            name='EnlaceMapa',
            parent=self.styles['Normal'],
            fontSize=9,
            textColor=colors.HexColor('#003366'),
            alignment=TA_LEFT
        ))

    def _sanitizar_texto(self, texto):
        if not texto:
            return ''
        texto = str(texto)
        texto = texto.replace('&', '&amp;')
        texto = texto.replace('<', '&lt;')
        texto = texto.replace('>', '&gt;')
        texto = texto.replace('"', '&quot;')
        texto = texto.replace("'", '&#39;')
        texto = texto.replace('ñ', '&ntilde;')
        texto = texto.replace('Ñ', '&Ntilde;')
        texto = texto.replace('á', '&aacute;')
        texto = texto.replace('é', '&eacute;')
        texto = texto.replace('í', '&iacute;')
        texto = texto.replace('ó', '&oacute;')
        texto = texto.replace('ú', '&uacute;')
        texto = texto.replace('Á', '&Aacute;')
        texto = texto.replace('É', '&Eacute;')
        texto = texto.replace('Í', '&Iacute;')
        texto = texto.replace('Ó', '&Oacute;')
        texto = texto.replace('Ú', '&Uacute;')
        return texto.strip()

    def _formatear_telefono(self, telefono):
        if not telefono:
            return ''
        return re.sub(r'[^0-9+]', '', str(telefono))

    def _cargar_logo(self):
        logo_path = os.path.join(settings.BASE_DIR, 'static', 'img', 'logo.png')
        if os.path.exists(logo_path):
            try:
                return Image(logo_path, width=1.2*inch, height=1.2*inch)
            except Exception as e:
                logger.warning(f"No se pudo cargar el logo: {e}")
                return None
        return None

    def _obtener_detalle_pesos(self, paquete):
        """
        Obtiene el detalle de pesos por categoría desde el JSON, en LIBRAS
        (unidad en que se presentan las facturas).
        """
        detalles = {}
        try:
            if paquete.pesos_categoria:
                from apps.core.models import Categoria
                for cat_id, peso in paquete.pesos_categoria.items():
                    try:
                        categoria = Categoria.objects.get(id=int(cat_id), activo=True)
                        detalles[categoria.nombre] = _a_libras(peso)
                    except:
                        detalles[f"Categoría {cat_id}"] = _a_libras(peso)
        except Exception as e:
            logger.warning(f"Error al obtener detalle de pesos: {e}")
        
        return detalles

    def generar_factura(self, paquete) -> bytes:
        buffer = io.BytesIO()
        
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.7*inch,
            leftMargin=0.7*inch,
            topMargin=0.5*inch,
            bottomMargin=0.5*inch
        )
        
        story = []
        
        try:
            story.extend(self._crear_encabezado(paquete))
            story.extend(self._crear_seccion_direcciones(paquete))
            story.extend(self._crear_seccion_descripcion(paquete))
            story.extend(self._crear_pie_pagina(paquete))
            
            doc.build(story)
            
        except Exception as e:
            logger.error(f"Error al generar factura: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return self._generar_factura_respaldo(paquete)
        
        buffer.seek(0)
        return buffer.getvalue()

    def _generar_factura_respaldo(self, paquete) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        story = []
        styles = getSampleStyleSheet()
        
        story.append(Paragraph("MIAMI 305 TRAVEL - FACTURA", styles['Title']))
        story.append(Paragraph(f"Código: {paquete.codigo_seguimiento or 'N/A'}", styles['Normal']))
        story.append(Paragraph(f"Cliente: {paquete.cliente.nombre_completo if paquete.cliente else 'N/A'}", styles['Normal']))
        story.append(Paragraph(f"Destinatario: {paquete.destinatario.nombre_completo if paquete.destinatario else 'N/A'}", styles['Normal']))
        story.append(Paragraph(f"Peso total: {_a_libras(paquete.peso_total_kg or 0):.2f} Lb", styles['Normal']))
        
        # Mostrar detalle de pesos
        detalle = self._obtener_detalle_pesos(paquete)
        if detalle:
            for nombre, peso in detalle.items():
                story.append(Paragraph(f"  {nombre}: {peso} Lb", styles['Normal']))
        
        story.append(Paragraph(f"Descripción: {paquete.descripcion or 'Sin descripción'}", styles['Normal']))
        
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()

    def _crear_encabezado(self, paquete):
        story = []
        
        empresa = getattr(settings, 'EMPRESA_INFO', {})
        nombre_empresa = empresa.get('nombre', 'MIAMI 305 TRAVEL')
        direccion = empresa.get('direccion', '9160 NW 122ND ST SUITE 22, HIALEAH GARDENS FL 33018')
        telefono = empresa.get('telefono', '305-440-5171')
        email = empresa.get('email', 'miami305travel@gmail.com')
        
        logo = self._cargar_logo()
        
        datos_empresa = f"""
        <font size="18" color="#003366"><b>{self._sanitizar_texto(nombre_empresa)}</b></font><br/>
        <font size="9" color="#555555">{self._sanitizar_texto(direccion)}<br/>
        Ph.: {self._sanitizar_texto(telefono)}<br/>
        Email: {self._sanitizar_texto(email)}</font>
        """
        
        # ✅ METADATOS DEL PAQUETE CON PESO DESGLOSADO
        fecha_str = paquete.fecha_recepcion.strftime("%d/%m/%Y %H:%M") if paquete.fecha_recepcion else "N/A"
        
        # Fechas de envío y entrega estimada (del envío/bulto si existe)
        fecha_envio_str = 'Próxima frecuencia aérea'
        bulto = None
        try:
            bulto = paquete.envios.order_by('-fecha_creacion').first()
        except Exception:
            bulto = None
        
        if bulto and bulto.fecha_salida:
            fecha_envio_str = bulto.fecha_salida.strftime("%d/%m/%Y")
        
        fecha_entrega_str = 'A coordinar'
        if paquete.fecha_entrega_estimada:
            fecha_entrega_str = paquete.fecha_entrega_estimada.strftime("%d/%m/%Y")
        
        # Peso total (presentado en LIBRAS)
        peso_total = _a_libras(paquete.peso_total_kg or 0)
        
        # ✅ Detalle de pesos por categoría (corrección #14: agrupados y
        # separados por coma; el TOTAL va DEBAJO del desglose)
        detalle_pesos = self._obtener_detalle_pesos(paquete)

        desglose = ", ".join(
            f"{self._sanitizar_texto(nombre)} {peso:.2f} Lb"
            for nombre, peso in detalle_pesos.items() if peso > 0
        )
        if len(detalle_pesos) > 3:
            nombres = list(detalle_pesos.keys())
            desglose = (
                ", ".join(
                    f"{self._sanitizar_texto(n)} {float(detalle_pesos[n]):.2f} Lb" for n in nombres[:2] if detalle_pesos[n] > 0
                )
                + "<br/>"
                + ", ".join(
                    f"{self._sanitizar_texto(n)} {float(detalle_pesos[n]):.2f} Lb" for n in nombres[2:] if detalle_pesos[n] > 0
                )
            )
        peso_texto = ""
        if desglose:
            peso_texto += f"<font size=\"8\" color=\"#555555\">{desglose}</font><br/>"
        peso_texto += f"<b>Peso total:</b> {peso_total:.2f} Lb"
        
        metadatos = f"""
        <b>Paquete No:</b> {paquete.id or 'N/A'}<br/>
        <b>Código:</b> {self._sanitizar_texto(paquete.codigo_seguimiento) or 'N/A'}<br/>
        <b>Recepción:</b> {fecha_str}<br/>
        <b>Envío aéreo:</b> {fecha_envio_str}<br/>
        <b>Entrega aprox.:</b> {fecha_entrega_str}<br/>
        {peso_texto}
        """
        
        if logo:
            data = [
                [
                    logo,
                    Paragraph(datos_empresa, self.styles['Normal']),
                    Paragraph(metadatos, self.styles['MetadatosPaquete'])
                ]
            ]
            tabla = Table(data, colWidths=[1.2*inch, 3*inch, 2.3*inch])
            tabla.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                ('ALIGN', (1, 0), (1, 0), 'LEFT'),
                ('ALIGN', (2, 0), (2, 0), 'RIGHT'),
                ('PADDING', (0, 0), (-1, -1), 4),
            ]))
        else:
            data = [
                [
                    Paragraph(datos_empresa, self.styles['Normal']),
                    Paragraph(metadatos, self.styles['MetadatosPaquete'])
                ]
            ]
            tabla = Table(data, colWidths=[4*inch, 2.5*inch])
            tabla.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('ALIGN', (0, 0), (0, 0), 'LEFT'),
                ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
                ('PADDING', (0, 0), (-1, -1), 4),
            ]))
        
        story.append(tabla)
        story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor('#003366'), spaceAfter=8))
        story.append(Spacer(1, 0.1*inch))
        
        return story

    def _crear_seccion_direcciones(self, paquete):
        story = []
        dest = paquete.destinatario
        cliente = paquete.cliente
        
        if dest:
            dest_lineas = []
            nombre = self._sanitizar_texto(dest.nombre_completo)
            dest_lineas.append(f"<b>{nombre.upper() if nombre else 'N/A'}</b>")
            
            if dest.ci:
                dest_lineas.append(f"<b>CI:</b> {self._sanitizar_texto(dest.ci)}")
            
            # Domicilio + reparto + municipio + provincia en UNA línea,
            # separados por comas. El párrafo corta a la línea siguiente
            # únicamente cuando el texto no cabe en el ancho de la columna.
            partes_direccion = []
            if dest.domicilio_exacto:
                partes_direccion.append(self._sanitizar_texto(dest.domicilio_exacto))
            if dest.reparto:
                partes_direccion.append(self._sanitizar_texto(dest.get_reparto_display()))
            if dest.municipio:
                partes_direccion.append(self._sanitizar_texto(dest.get_municipio_display()))
            if dest.provincia:
                partes_direccion.append(self._sanitizar_texto(dest.get_provincia_display()))
            if partes_direccion:
                dest_lineas.append(", ".join(partes_direccion))
            
            dest_texto = "<br/>".join(dest_lineas)
            
            if dest.telefono:
                tel = self._formatear_telefono(dest.telefono)
                dest_texto += f'<br/><font color="#d4a000" size="12"><b><a href="tel:{tel}">{self._sanitizar_texto(dest.telefono)}</a></b></font>'
            
            if dest.telefono2:
                tel2 = self._formatear_telefono(dest.telefono2)
                dest_texto += f'<br/><font color="#d4a000" size="10"><b><a href="tel:{tel2}">{self._sanitizar_texto(dest.telefono2)}</a></b> (2)</font>'
        else:
            dest_texto = "No especificado"
        
        if cliente:
            cli_lineas = []
            nombre = self._sanitizar_texto(cliente.nombre_completo)
            cli_lineas.append(f"<b>{nombre.upper() if nombre else 'N/A'}</b>")
            
            if cliente.domicilio:
                cli_lineas.append(self._sanitizar_texto(cliente.domicilio))
            
            cli_texto = "<br/>".join(cli_lineas)
            
            if cliente.telefono:
                tel = self._formatear_telefono(cliente.telefono)
                cli_texto += f'<br/><font color="#d4a000" size="12"><b><a href="tel:{tel}">{self._sanitizar_texto(cliente.telefono)}</a></b></font>'
            
            if cliente.email:
                cli_texto += f'<br/><font size="9" color="#555555">{self._sanitizar_texto(cliente.email)}</font>'
        else:
            cli_texto = "No especificado"
        
        data = [
            [
                Paragraph('<b>DESTINATARIO</b>', self.styles['TituloSeccion']),
                Paragraph('<b>CLIENTE / REMITENTE</b>', self.styles['TituloSeccion'])
            ],
            [
                Paragraph(dest_texto, self.styles['DatosPersona']),
                Paragraph(cli_texto, self.styles['DatosPersona'])
            ]
        ]
        
        tabla = Table(data, colWidths=[3.2*inch, 3.3*inch])
        tabla.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (1, 0), colors.HexColor('#f9f9f9')),
            ('BORDER', (0, 0), (1, 0), 0.5, colors.HexColor('#003366')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('PADDING', (0, 0), (-1, -1), 6),
            ('FONTNAME', (0, 0), (1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (1, 0), 10),
            ('BORDER', (0, 1), (0, 1), 4, colors.HexColor('#003366')),
            ('BORDER', (1, 1), (1, 1), 4, colors.HexColor('#003366')),
            ('VALIGN', (0, 1), (-1, -1), 'TOP'),
            ('PADDING', (0, 1), (-1, -1), 8),
        ]))
        
        story.append(tabla)
        story.append(Spacer(1, 0.2*inch))
        
        return story

    def _crear_seccion_descripcion(self, paquete):
        """
        RELACIÓN DE ARTÍCULOS: título general de la sección y, debajo,
        los artículos agrupados en su categoría (contenedor azul por
        categoría, artículos en dos columnas para ahorrar espacio).

        Las descripciones planas (típicas de las facturas importadas, donde
        los artículos van «; N producto» sin encabezados) se CLASIFICAN por
        palabras clave (importador.clasificador) para que los productos
        aparezcan agrupados por categoría igual que los creados en la web.
        """
        story = []

        descripcion = paquete.descripcion or 'Sin descripción'
        lineas = [l.strip() for l in descripcion.split('\n') if l.strip()]

        # Agrupar líneas por categoría: "[Nombre - X kg]: artículos".
        # Los artículos pueden ir separados por COMA o por ENTER: toda línea
        # posterior a una categoría que no sea otra categoría se considera
        # un artículo adicional de esa categoría.
        import re as _re
        grupos = {}   # nombre -> (kg, [artículos])
        orden = []
        sueltas = []
        ultima_cat = None
        # Encabezados «[Categoría - X kg]», «[Categoría - X Lb]» o
        # «[Categoría - X lb]» (kg: paquetes importados; Lb: los creados en
        # la web, que guardan el peso por categoría en libras).
        patron = _re.compile(
            r'^\[(.+?)\s*-\s*([\d.,]+)\s*(kg|Kg|KG|lb|Lb|LB|libras?)\]\s*:?\s*(.*)$')

        def _partir_articulos(texto):
            # Los artículos pueden ir separados por COMA o por PUNTO Y COMA
            # (típico de las facturas importadas: «1 QUESO; 2 JAMON; ...»).
            partes = _re.split(r'[,;]', texto or '')
            return [p.strip().lstrip('•·-–— ').strip() for p in partes if p.strip()]

        for linea in lineas:
            m = patron.match(linea)
            if m:
                nombre_cat = m.group(1).strip()
                kg = m.group(2).strip()
                unidad = (m.group(3) or '').lower()
                if unidad.startswith('k'):
                    kg = f"{kg} kg"
                else:
                    kg = f"{kg} Lb"
                resto = m.group(4) or ''
                articulos = _partir_articulos(resto)
                if nombre_cat not in grupos:
                    grupos[nombre_cat] = (kg, [])
                    orden.append(nombre_cat)
                elif kg and not grupos[nombre_cat][0]:
                    grupos[nombre_cat] = (kg, grupos[nombre_cat][1])
                grupos[nombre_cat][1].extend(articulos)
                ultima_cat = nombre_cat
            else:
                # Línea suelta: si sigue a una categoría es un artículo
                # adicional de esa categoría (escrito con Enter); si aparece
                # antes de cualquier categoría va al bloque de sueltas.
                destino = grupos[ultima_cat][1] if ultima_cat else sueltas
                destino.extend(_partir_articulos(linea))

        def _art_par(texto, sufijo):
            return Paragraph(
                f"• {self._sanitizar_texto(texto)}" if texto else '',
                ParagraphStyle(f'Art{sufijo}', parent=self.styles['Normal'],
                               fontSize=9, leading=13,
                               textColor=colors.HexColor('#333333'))
            )

        # ---- Facturas importadas: descripción plana sin categorías ----
        # Si ningún renglón es un encabezado de categoría, cada artículo se
        # clasifica por palabras clave y se agrupa bajo su categoría.
        if not grupos and sueltas:
            try:
                from importador.clasificador import (
                    clasificar_producto, palabras_efectivas, CATEGORIA_GENERICA,
                )
                mapa_palabras = palabras_efectivas()

                def _texto_articulo(linea):
                    # «2 QUESO GOUDA» -> «2 Queso Gouda» (cantidad aparte)
                    m = _re.match(r'^(\d{1,3})\s+(.+)$', linea)
                    return (int(m.group(1)), m.group(2).strip()) if m else (1, linea)

                for articulo in sueltas or lineas:
                    cantidad, nombre = _texto_articulo(articulo)
                    categoria = clasificar_producto(nombre, mapa_palabras)
                    if categoria not in grupos:
                        grupos[categoria] = ('', [])
                        orden.append(categoria)
                    grupos[categoria][1].append(
                        f"{cantidad} {nombre}" if cantidad > 1 else nombre)
                sueltas = []
            except Exception as e:
                logger.warning(
                    "No se pudo clasificar la descripción de %s: %s",
                    getattr(paquete, 'codigo_seguimiento', '?'), e)

        # Fila 0: título general de la sección (siempre visible)
        data = [[Paragraph(
            'RELACIÓN DE ARTÍCULOS',
            ParagraphStyle('TituloSeccionArt', parent=self.styles['Normal'],
                           fontSize=11, textColor=colors.white,
                           fontName='Helvetica-Bold', leftIndent=10, leading=18)
        ), '']]

        encabezados_cat = []   # filas de encabezado de cada categoría
        fila_body = None       # fila del cuerpo cuando no hay categorías

        if grupos:
            fila = 1
            for nombre_cat in orden:
                kg, articulos = grupos[nombre_cat]
                encabezado = f"{nombre_cat}" + (f" — {kg}" if kg else "")
                data.append([
                    Paragraph(self._sanitizar_texto(encabezado),
                              ParagraphStyle(f'TitCat{fila}', parent=self.styles['Normal'],
                                             fontSize=10, textColor=colors.white,
                                             fontName='Helvetica-Bold', leftIndent=8,
                                             leading=15)),
                    ''
                ])
                encabezados_cat.append(fila)
                fila += 1

                mitad = (len(articulos) + 1) // 2
                col1, col2 = articulos[:mitad], articulos[mitad:]
                if not col1 and not col2:
                    col1 = ['']
                for i in range(max(len(col1), len(col2))):
                    data.append([
                        _art_par(col1[i] if i < len(col1) else '', f'A{fila}i{i}'),
                        _art_par(col2[i] if i < len(col2) else '', f'B{fila}i{i}'),
                    ])
                    fila += 1
        else:
            texto = "<br/>".join(
                f"• {self._sanitizar_texto(l)}" for l in (sueltas or lineas)
            )
            data.append([Paragraph(texto, ParagraphStyle(
                'DescContenidoTabla', parent=self.styles['Normal'],
                fontSize=10, textColor=colors.HexColor('#333333'),
                leading=16, wordWrap='CJK')), ''])
            fila_body = 1

        tabla = Table(data, colWidths=[3.25 * inch, 3.25 * inch])
        estilo_base = [
            ('SPAN', (0, 0), (1, 0)),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#002244')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('TOPPADDING', (0, 0), (-1, 0), 5),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 5),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#fafafa')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cccccc')),
            ('INNERGRID', (0, 1), (-1, -1), 0.25, colors.HexColor('#eeeeee')),
            ('VALIGN', (0, 1), (-1, -1), 'TOP'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('LEFTPADDING', (0, 1), (-1, -1), 10),
            ('TOPPADDING', (0, 1), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 3),
        ]
        estilo_cats = [c
                       for fila in encabezados_cat
                       for c in (
                           ('SPAN', (0, fila), (1, fila)),
                           ('BACKGROUND', (0, fila), (-1, fila), colors.HexColor('#003366')),
                       )]
        estilo_body = [('SPAN', (0, fila_body), (1, fila_body))] if fila_body else []

        tabla.setStyle(TableStyle(estilo_base + estilo_cats + estilo_body))

        story.append(tabla)
        story.append(Spacer(1, 0.2 * inch))
        return story

    def _crear_pie_pagina(self, paquete):
        story = []
        dest = paquete.destinatario
        
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#cccccc'), spaceAfter=6))
        
        if dest and dest.latitud and dest.longitud:
            url_geo = f"geo:{dest.latitud},{dest.longitud}"
            url_osm = f"https://www.openstreetmap.org/?mlat={dest.latitud}&mlon={dest.longitud}&zoom=17"
            
            mapa_texto = f"""
            <link href="{url_osm}"><font color="#003366" size="9"><u>📍 Ver ubicación en mapa</u></font></link>
            <br/>
            <link href="{url_geo}"><font color="#003366" size="8"><u>📱 Abrir en app de mapas</u></font></link>
            """
            mapa_texto += f'<br/><font size="7" color="#888888">Coordenadas: {dest.latitud:.6f}, {dest.longitud:.6f}</font>'
        else:
            mapa_texto = '<font color="#888888" size="9">📍 Ubicación no disponible</font>'
        
        # Hipervínculo al RASTREO PÚBLICO del paquete (estado en vivo)
        codigo = self._sanitizar_texto(paquete.codigo_seguimiento) or "N/A"
        try:
            from django.conf import settings as _settings
            base_url = (getattr(_settings, 'FRONTEND_URL', '') or '').rstrip('/')
        except Exception:
            base_url = ''
        if base_url and paquete.codigo_seguimiento:
            url_rastreo = f"{base_url}/tracking?codigo={paquete.codigo_seguimiento}"
            codigo_texto = (
                f'<b>Código de seguimiento:</b> '
                f'<link href="{url_rastreo}">'
                f'<font color="#003366"><u>{codigo}</u></font></link>'
                f'<br/><font size="7" color="#888888">'
                f'Clic para ver el estado del paquete</font>'
            )
        else:
            codigo_texto = f'<b>Código de seguimiento:</b> {codigo}'
        try:
            bulto_pie = paquete.envios.order_by('-fecha_creacion').first()
        except Exception:
            bulto_pie = None
        if bulto_pie:
            codigo_texto += f'<br/><font size="9" color="#555555">Bulto: {self._sanitizar_texto(bulto_pie.codigo_bulto)}</font>'
        
        pie_data = [
            [
                Paragraph(mapa_texto, self.styles['EnlaceMapa']),
                Paragraph(codigo_texto, self.styles['CodigoSeguimiento'])
            ]
        ]
        
        tabla_pie = Table(pie_data, colWidths=[4*inch, 2.5*inch])
        tabla_pie.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, 0), 'LEFT'),
            ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        
        story.append(tabla_pie)
        
        # ✅ Mensaje de agradecimiento al pie (corrección #14: frase corta)
        story.append(Spacer(1, 0.15*inch))
        story.append(Paragraph(
            '¡Gracias por elegirnos! ',
            ParagraphStyle(
                'Agradecimiento',
                parent=self.styles['Normal'],
                fontSize=10,
                textColor=colors.HexColor('#003366'),
                fontName='Helvetica-BoldOblique',
                alignment=TA_CENTER,
                leading=14
            )
        ))
        
        return story

    # ==========================================
    # FACTURAS DE REMESAS Y COMBOS (mismo diseño Miami305)
    # ==========================================

    def _empresa_tabla(self, metadatos):
        """Tabla de encabezado (logo + empresa + metadatos) de la factura."""
        from reportlab.platypus import Table as _Table, TableStyle as _TableStyle
        logo = self._cargar_logo()
        empresa = getattr(settings, 'EMPRESA_INFO', {})
        datos_empresa = (
            f'<font size="18" color="#003366"><b>'
            f'{self._sanitizar_texto(empresa.get("nombre", "MIAMI 305 TRAVEL"))}'
            f'</b></font><br/>'
            f'<font size="9" color="#555555">'
            f'{self._sanitizar_texto(empresa.get("direccion", "9160 NW 122ND ST SUITE 22, HIALEAH GARDENS FL 33018"))}<br/>'
            f'Ph.: {self._sanitizar_texto(empresa.get("telefono", "305-440-5171"))}<br/>'
            f'Email: {self._sanitizar_texto(empresa.get("email", "miami305travel@gmail.com"))}</font>'
        )
        if logo:
            data = [[logo,
                     Paragraph(datos_empresa, self.styles['Normal']),
                     Paragraph(metadatos, self.styles['MetadatosPaquete'])]]
            tabla = _Table(data, colWidths=[1.2*inch, 3*inch, 2.3*inch])
        else:
            data = [[Paragraph(datos_empresa, self.styles['Normal']),
                     Paragraph(metadatos, self.styles['MetadatosPaquete'])]]
            tabla = _Table(data, colWidths=[4*inch, 2.5*inch])
        tabla.setStyle(_TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, 0), 'CENTER' if logo else 'LEFT'),
            ('ALIGN', (-1, 0), (-1, 0), 'RIGHT'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        return tabla

    def _direcciones_tabla(self, cliente, destinatario):
        """Sección DESTINATARIO / CLIENTE (reutiliza el estilo de paquetes)."""
        from reportlab.platypus import Table as _Table, TableStyle as _TableStyle
        from django.utils.text import Truncator

        if destinatario:
            lineas = []
            nombre = self._sanitizar_texto(destinatario.nombre_completo)
            lineas.append(f"<b>{nombre.upper() if nombre else 'N/A'}</b>")
            if getattr(destinatario, 'ci', None):
                lineas.append(f"<b>CI:</b> {self._sanitizar_texto(destinatario.ci)}")
            partes = []
            if destinatario.domicilio_exacto:
                partes.append(self._sanitizar_texto(destinatario.domicilio_exacto))
            try:
                partes.append(self._sanitizar_texto(destinatario.get_reparto_display()))
                partes.append(self._sanitizar_texto(destinatario.get_municipio_display()))
                partes.append(self._sanitizar_texto(destinatario.get_provincia_display()))
            except Exception:
                pass
            if partes:
                lineas.append(", ".join(partes))
            dest_texto = "<br/>".join(lineas)
            if destinatario.telefono:
                tel = self._formatear_telefono(destinatario.telefono)
                dest_texto += (f'<br/><font color="#d4a000" size="12"><b>'
                               f'<a href="tel:{tel}">{self._sanitizar_texto(destinatario.telefono)}</a>'
                               f'</b></font>')
            if getattr(destinatario, 'telefono2', None):
                tel2 = self._formatear_telefono(destinatario.telefono2)
                dest_texto += (f'<br/><font color="#d4a000" size="10"><b>'
                               f'<a href="tel:{tel2}">{self._sanitizar_texto(destinatario.telefono2)}</a>'
                               f'</b> (2)</font>')
        else:
            dest_texto = "No especificado"

        if cliente:
            cli_lineas = [f"<b>{(self._sanitizar_texto(cliente.nombre_completo) or 'N/A').upper()}</b>"]
            if getattr(cliente, 'domicilio', None):
                cli_lineas.append(self._sanitizar_texto(cliente.domicilio))
            cli_texto = "<br/>".join(cli_lineas)
            if cliente.telefono:
                tel = self._formatear_telefono(cliente.telefono)
                cli_texto += (f'<br/><font color="#d4a000" size="12"><b>'
                              f'<a href="tel:{tel}">{self._sanitizar_texto(cliente.telefono)}</a>'
                              f'</b></font>')
        else:
            cli_texto = "No especificado"

        data = [
            [Paragraph('<b>DESTINATARIO</b>', self.styles['TituloSeccion']),
             Paragraph('<b>CLIENTE / REMITENTE</b>', self.styles['TituloSeccion'])],
            [Paragraph(Truncator(dest_texto).chars(900), self.styles['DatosPersona']),
             Paragraph(Truncator(cli_texto).chars(900), self.styles['DatosPersona'])],
        ]
        tabla = _Table(data, colWidths=[3.2*inch, 3.3*inch])
        tabla.setStyle(_TableStyle([
            ('BACKGROUND', (0, 0), (1, 0), colors.HexColor('#f9f9f9')),
            ('BORDER', (0, 0), (1, 0), 0.5, colors.HexColor('#003366')),
            ('FONTNAME', (0, 0), (1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (1, 0), 10),
            ('BORDER', (0, 1), (0, 1), 4, colors.HexColor('#003366')),
            ('BORDER', (1, 1), (1, 1), 4, colors.HexColor('#003366')),
            ('VALIGN', (0, 1), (-1, -1), 'TOP'),
            ('PADDING', (0, 0), (-1, -1), 8),
        ]))
        return tabla

    def _pie_simple(self, titulo_codigo, codigo):
        """Pie con el hipervínculo de rastreo (si hay FRONTEND_URL) y gracias."""
        try:
            base_url = (getattr(settings, 'FRONTEND_URL', '') or '').rstrip('/')
        except Exception:
            base_url = ''
        if base_url and codigo:
            url_rastreo = f"{base_url}/tracking?codigo={codigo}"
            codigo_texto = (
                f'<b>{titulo_codigo}:</b> '
                f'<link href="{url_rastreo}">'
                f'<font color="#003366"><u>{self._sanitizar_texto(codigo)}</u></font></link>')
        else:
            codigo_texto = f'<b>{titulo_codigo}:</b> {self._sanitizar_texto(codigo) or "N/A"}'
        from reportlab.platypus import Table as _Table, TableStyle as _TableStyle
        tabla = _Table([[Paragraph(codigo_texto, self.styles['CodigoSeguimiento'])]],
                       colWidths=[6.5*inch])
        tabla.setStyle(_TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        return [tabla, Spacer(1, 0.15*inch), Paragraph(
            '¡Gracias por elegirnos! ',
            ParagraphStyle(
                'Agradecimiento2',
                parent=self.styles['Normal'],
                fontSize=10,
                textColor=colors.HexColor('#003366'),
                fontName='Helvetica-BoldOblique',
                alignment=TA_CENTER,
                leading=14
            ))]

    def generar_factura_remesa(self, remesa) -> bytes:
        """
        Factura PDF de la REMESA: remitente, destinatario y fechas, con
        la cantidad a entregar según la moneda (CUP o USD) DEBAJO del
        concepto «ENVÍO DE DINERO»; sin comisiones ni tasa elToque.
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter,
                                rightMargin=0.7*inch, leftMargin=0.7*inch,
                                topMargin=0.5*inch, bottomMargin=0.5*inch)
        story = []

        entrega_str = 'Pendiente'
        if remesa.fecha_entrega:
            entrega_str = remesa.fecha_entrega.strftime("%d/%m/%Y %H:%M")
        metadatos = f"""
        <b>Remesa No:</b> {remesa.id}<br/>
        <b>Código:</b> {self._sanitizar_texto(remesa.codigo)}<br/>
        <b>Solicitud:</b> {remesa.fecha_creacion.strftime('%d/%m/%Y %H:%M')}<br/>
        <b>Entrega:</b> {entrega_str}
        """
        story.append(self._empresa_tabla(metadatos))
        story.append(HRFlowable(width="100%", thickness=2,
                                color=colors.HexColor('#003366'), spaceAfter=8))
        story.append(Spacer(1, 0.1*inch))
        story.append(self._direcciones_tabla(remesa.cliente, remesa.destinatario))
        story.append(Spacer(1, 0.2*inch))

        concepto = Paragraph(
            f"ENVÍO DE DINERO — El destinatario recibe "
            f"{'Moneda Nacional (MN)' if remesa.moneda_entrega == 'mn' else 'Dólares (USD)'}",
            ParagraphStyle('TituloRemesa', parent=self.styles['Normal'],
                           fontSize=11, textColor=colors.white,
                           fontName='Helvetica-Bold', leftIndent=10, leading=18))
        # Cantidad a entregar según la moneda DEBAJO del concepto:
        # MN → los pesos calculados al confirmar; USD → el monto en
        # dólares. La tasa elToque ya no se muestra.
        if remesa.moneda_entrega == 'mn' and remesa.monto_entregado_mn:
            cantidad = f'{remesa.monto_entregado_mn} CUP'
        else:
            cantidad = f'${remesa.monto_usd}'
        detalle = Paragraph(
            f"Cantidad a entregar: <b>{cantidad}</b>",
            ParagraphStyle('ContenidoRemesa', parent=self.styles['Normal'],
                           fontSize=10, textColor=colors.HexColor('#333333'),
                           leading=16, wordWrap='CJK'))
        tabla = Table([[concepto, ''], [detalle, '']],
                      colWidths=[3.25*inch, 3.25*inch])
        tabla.setStyle(TableStyle([
            ('SPAN', (0, 0), (1, 0)),
            ('SPAN', (0, 1), (1, 1)),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#002244')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#fafafa')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cccccc')),
            ('LEFTPADDING', (0, 1), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(tabla)
        story.append(Spacer(1, 0.2*inch))
        story.extend(self._pie_simple('Código de la remesa', remesa.codigo))

        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()

    def generar_factura_combo(self, orden) -> bytes:
        """
        Factura PDF de una ORDEN DE COMBO: composición del combo
        («Familiar Personalizado» si aplica) y datos de
        cliente/destinatario (sin precios ni costos).
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter,
                                rightMargin=0.7*inch, leftMargin=0.7*inch,
                                topMargin=0.5*inch, bottomMargin=0.5*inch)
        story = []

        nombre_combo = orden.combo.nombre
        if orden.combo_personalizado:
            nombre_combo = f'{nombre_combo} (Personalizado)'
        entrega_str = 'Pendiente'
        if orden.fecha_entrega:
            entrega_str = orden.fecha_entrega.strftime("%d/%m/%Y %H:%M")
        metadatos = f"""
        <b>Orden No:</b> {orden.id}<br/>
        <b>Código:</b> {self._sanitizar_texto(orden.codigo)}<br/>
        <b>Combo:</b> {self._sanitizar_texto(nombre_combo)}<br/>
        <b>Solicitud:</b> {orden.fecha_creacion.strftime('%d/%m/%Y %H:%M')}<br/>
        <b>Entrega:</b> {entrega_str}
        """
        story.append(self._empresa_tabla(metadatos))
        story.append(HRFlowable(width="100%", thickness=2,
                                color=colors.HexColor('#003366'), spaceAfter=8))
        story.append(Spacer(1, 0.1*inch))
        story.append(self._direcciones_tabla(orden.cliente, orden.destinatario))
        story.append(Spacer(1, 0.2*inch))

        titulo = Paragraph(
            f"COMBO — {self._sanitizar_texto(nombre_combo).upper()}",
            ParagraphStyle('TituloCombo', parent=self.styles['Normal'],
                           fontSize=11, textColor=colors.white,
                           fontName='Helvetica-Bold', leftIndent=10, leading=18))
        data = [[titulo, '']]
        items = list(orden.combo.items.all())
        mitad = (len(items) + 1) // 2
        col1, col2 = items[:mitad], items[mitad:]
        if not col1 and not col2:
            col1 = [None]
        for i in range(max(len(col1), len(col2))):
            def _txt(it):
                if not it:
                    return ''
                if it.unidad == 'u':
                    return f"{it.cantidad} x {it.nombre}"
                return (f"{it.cantidad} "
                        f"{it.get_unidad_display().split(' (')[0]} de {it.nombre}")
            data.append([
                Paragraph(f"• {self._sanitizar_texto(_txt(col1[i] if i < len(col1) else None))}",
                          ParagraphStyle(f'IC1{i}', parent=self.styles['Normal'],
                                         fontSize=9, leading=13)),
                Paragraph(f"• {self._sanitizar_texto(_txt(col2[i] if i < len(col2) else None))}",
                          ParagraphStyle(f'IC2{i}', parent=self.styles['Normal'],
                                         fontSize=9, leading=13)),
            ])
        tabla = Table(data, colWidths=[3.25*inch, 3.25*inch])
        estilo = [
            ('SPAN', (0, 0), (1, 0)),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#002244')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#fafafa')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cccccc')),
            ('INNERGRID', (0, 1), (-1, -1), 0.25, colors.HexColor('#eeeeee')),
            ('VALIGN', (0, 1), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 1), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ]
        tabla.setStyle(TableStyle(estilo))
        story.append(tabla)
        story.append(Spacer(1, 0.2*inch))
        story.extend(self._pie_simple('Código de la orden', orden.codigo))

        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()