# PowerSync en la consola de escritorio

Estado: **preparado, pendiente de credenciales**. Sin una instancia de
PowerSync Cloud no se puede ejercitar la sincronización real, así que la app
arranca con su motor propio (espejo local + cola de escrituras), que ya
funciona de extremo a extremo.

## Cómo encaja PowerSync

```
Supabase (Postgres, fuente de datos)
        │  replicación lógica (publicación `powersync`)
        ▼
PowerSync Service  ──►  SQLite local de la app  ──►  UI (React)
        ▲
        │  escrituras validadas
   Django (fuente de verdad)  ◄── cola offline de la app (outbox)
```

Django sigue siendo la única vía de escritura: ninguna tabla se modifica
desde el cliente. PowerSync replica **lecturas** para que la consola funcione
sin red y se actualice sola al volver la conexión.

## Pasos para activarlo

1. Crear el proyecto en PowerSync Cloud (plan Free: 2 GB/mes, 50 clientes;
   se desactiva tras 1 semana sin actividad) y conectarlo a Supabase.
2. Ejecutar `desktop/sql/supabase_setup.sql` en el SQL Editor de Supabase:
   crea el rol `powersync_role`, los permisos de lectura y la publicación.
3. Cargar `desktop/powersync/sync-rules.yaml` como sync rules de la instancia.
4. Poner en el entorno de la app:

   ```bash
   export POWERSYNC_URL="https://<instancia>.powersync.journeyapps.com"
   export POWERSYNC_TOKEN="<token de desarrollo o de tu proveedor de auth>"
   npm start
   ```

## Lo que falta (no está hecho todavía)

El esquema local de la consola es un **read-model** (tablas `paquetes`,
`clientes`, … con nombres ya resueltos) y PowerSync replica tablas de
Postgres tal cual (`core_paquete`, `core_cliente`, …). Para terminar la
integración hay dos caminos:

- **Recomendado**: crear vistas materializadas o tablas espejo en Supabase
  con la forma del read-model (`desktop_paquetes`, `desktop_clientes`, …) y
  apuntar las sync rules a ellas.
- Alternativa: que la app consulte las tablas crudas y haga los joins en SQL
  local.

Mientras eso no esté, el motor local cumple la misma promesa funcional:
arranca sin red, guarda cambios en cola y los envía a Django cada minuto.
