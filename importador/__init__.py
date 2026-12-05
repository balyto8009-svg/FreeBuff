"""
importador/
Aplicación Python para cargar a la base de datos las facturas del formato
viejo (escaneadas como JPG) del sistema anterior de la agencia.

Flujo:
  1. ocr_worker (corre en ocr_venv con PaddleOCR + PP-DocLayoutV2 del clon
     local) -> JSON con las líneas de texto y las zonas del documento.
  2. parser_factura -> datos estructurados (destinatario, remitente,
     productos, peso, precio, fecha, reparto, municipio).
  3. geocoder -> coordenadas aproximadas (Nominatim + tabla por reparto).
  4. importador -> alta en Django: Cliente, Destinatario y Paquete con
     código PKG-AAAA-NNNN y estado 'en_cuba' + tracking + factura.
"""
