# 0002 · Conexión de solo lectura y credencial de escritura aparte, que nunca se guarda

**Estado:** aceptada (2026-12-12)

## Contexto
Para descubrir datos basta leer. Para remediar hay que escribir. Si la misma credencial sirve para
las dos cosas, cualquier fallo del descubrimiento (o un atacante que tome Argus) puede modificar la
base de la PYME.

## Decisión
- La **Conexión** es de solo lectura y se fuerza en tres capas: el usuario de base que entrega la
  PYME, la sesión (`default_transaction_read_only` en Postgres, `SET SESSION TRANSACTION READ ONLY` en
  MySQL, `mode=ro` en SQLite) y el código, que solo emite `SELECT`.
- La **Credencial de escritura** es otra, acotada a las tablas que se remedian. Argus guarda solo el
  **nombre** de la variable de entorno donde vive (`ARGUS_WRITE_<NOMBRE>`, validado por expresión
  regular), nunca la URL. Se lee en el momento de ensayar o aplicar y no pasa por la bitácora ni por
  el modelo.
- Archivos CSV/Excel no tienen Credencial de escritura: sus Acciones quedan como Sugerencias.

## Alternativas descartadas
- Guardar la credencial cifrada en la base de Argus: un robo de la base de Argus más su clave daría
  escritura en todas las PYMES.
- Una sola credencial con permisos amplios: simple, pero convierte cada bug en un incidente.

## Consecuencias
- La PYME debe crear dos usuarios de base. El README trae el SQL para hacerlo.
- Rotar la credencial no requiere tocar Argus: basta cambiar la variable.
