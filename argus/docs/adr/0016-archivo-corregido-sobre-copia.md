# 0016 · Archivo corregido: siempre sobre una copia, con el detalle de cada cambio

**Estado:** aceptada (2026-12-12)

## Contexto
La PYME sube una planilla, una base SQLite o un documento y quiere, o los pasos para su equipo, o el
archivo ya corregido. La remediación de bases en servidor (ADR 0002 a 0005) exige credencial de
escritura y Ensayo; para un archivo subido eso sobra, pero el original nunca debe cambiar.

## Decisión
- `empresas/archivos.py`: `store_upload`, `summary`, `steps`, `correct`, `documentation`.
- **Formatos:** CSV, Excel (conserva el formato con openpyxl), SQLite (las mismas Operaciones de
  `remediation`, ensayadas y aplicadas sobre la copia), Word (párrafos y tablas) y PDF (se reescribe
  el texto; el diseño se simplifica).
- **Qué se corrige en archivos:** tarjetas a sus últimos 4 dígitos; texto libre con datos de salud
  queda «[dato de salud]» y se enmascaran identificadores dentro de él. Nombre, RUT y contacto en su
  propia columna no se tocan: son necesarios para atender al cliente; se recomienda restringir el
  acceso.
- **Entrega:** el archivo corregido y `detalle_de_cambios.csv` (dónde, columna, antes, después,
  motivo). En «antes» nunca va el dato completo: se muestra «[RUT completo]», «[tarjeta completa]» o un
  extracto. Descargas con token aleatorio de 96 bits y nombre validado.
- **Documentación:** borrador del registro de tratamientos en .md y .docx. Finalidad, base de licitud y
  plazo quedan «por completar»: Argus no los deduce de los datos.

## Consecuencias
- Los nombres de personas dentro de texto libre no se seudonimizan todavía.
- Los ejemplos de la demo (`empresas/ejemplos.py`) son sintéticos: correos @ejemplo.cl, tarjetas de
  prueba, teléfonos +56900….
- Pruebas: `tests/test_archivos.py` (cada formato, original intacto, nada completo en el detalle,
  descargas que intentan salir de su carpeta).
