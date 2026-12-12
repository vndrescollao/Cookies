# 0005 · Deshacer por fila con imágenes cifradas y reversión condicional

**Estado:** aceptada (2026-12-12)

## Contexto
Deshacer copiando el archivo entero borra también todo lo que la PYME hizo después (citas nuevas,
pagos). Y guardar copias de filas con datos de salud crea un segundo depósito de datos sensibles.

## Decisión
- Al aplicar, dentro de la misma transacción, se capturan la **Imagen previa** y la **Imagen posterior**
  de cada fila tocada (solo clave primaria y columnas afectadas; la fila completa si se suprime).
- Se cifran con AES-256-GCM (identificador de la Acción como dato asociado) y se guardan en la
  **Bóveda de deshacer** **antes** del commit: si la bóveda falla, la base no cambia.
- La bitácora registra solo la huella SHA-256 del cifrado, el número de filas y el vencimiento.
- La **Reversión** actualiza cada fila solo si sigue igual a su Imagen posterior
  (`IS NOT DISTINCT FROM`). Las que cambiaron son **Conflictos**: se informan, no se pisan.
- Las Imágenes vencen (por defecto 30 días, `ARGUS_UNDO_RETENTION_DAYS`) y se borran al arrancar.
  Borrar la entrada equivale a borrado criptográfico.

## Consecuencias
- Deshacer una Acción no destruye trabajo posterior de la PYME.
- La clave `ARGUS_UNDO_KEY` es crítica: sin ella no hay deshacer. Si falta, se deriva de
  `ARGUS_SECRET` (solo demo, con aviso). En producción va en un gestor de secretos.
- Pasado el plazo, una Acción ya no se puede revertir, y eso es deliberado: retener datos de salud
  para siempre contradice el principio de minimización.
