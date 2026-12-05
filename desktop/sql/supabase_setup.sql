-- ============================================================
-- Miami305 · Preparación de Supabase para PowerSync
--
-- Ejecutar UNA vez en el SQL Editor de Supabase, DESPUÉS de restaurar el
-- volcado de Django (ver DESPLIEGUE_SUPABASE.md).
--
-- Cambia la contraseña antes de ejecutarlo.
-- ============================================================

-- 1) Usuario de replicación de solo lectura
CREATE ROLE powersync_role WITH REPLICATION BYPASSRLS LOGIN PASSWORD 'CAMBIA-ESTA-CLAVE';

GRANT USAGE ON SCHEMA public TO powersync_role;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO powersync_role;

-- Tablas que se creen en el futuro también serán legibles
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO powersync_role;

-- 2) Publicación que PowerSync lee desde el WAL.
--    Se listan las tablas operativas en vez de FOR ALL TABLES para no
--    replicar tablas internas de Django ni de Supabase.
CREATE PUBLICATION powersync FOR TABLE
    public.core_categoria,
    public.core_cliente,
    public.core_destinatario,
    public.core_envio,
    public.core_paquete,
    public.core_paqueteenvio,
    public.core_historialestado,
    public.remesas_remesa,
    public.remesas_configremesas,
    public.combos_combo,
    public.combos_ordencombo,
    public.combos_comboitem,
    public.notificaciones_notificacion;

-- 3) Comprobación rápida
SELECT rolname, rolreplication, rolbypassrls FROM pg_roles WHERE rolname = 'powersync_role';
SELECT pubname, puballtables FROM pg_publication WHERE pubname = 'powersync';
