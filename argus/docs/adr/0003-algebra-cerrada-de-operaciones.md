# 0003 · Un conjunto cerrado de Operaciones, no SQL libre

**Estado:** aceptada (2026-12-12)

## Contexto
Lo natural con un modelo de lenguaje sería pedirle el SQL de remediación. Pero un SQL arbitrario no
se puede validar, ensayar con garantías ni deshacer fila por fila.

## Decisión
La remediación solo admite cuatro **Operaciones**, cada una con un predicado de igualdad sobre una
columna y una lista de columnas:

| Operación | Efecto | Deshacer |
|---|---|---|
| enmascarar | deja los últimos N caracteres (`**** 1111`) | restaura el valor previo |
| anular | pone NULL en columnas de contacto | restaura el valor previo |
| suprimir | borra las filas | reinserta la fila completa |
| mover | copia la columna a `<tabla>_<col>_restringido` y la anula en el origen | restaura y elimina la tabla nueva |

El SQL se genera con SQLAlchemy Core (portátil entre SQLite, Postgres y MySQL) y se muestra con los
valores a la vista a quien aprueba. Antes de ejecutar se comprueba: la tabla tiene clave primaria,
las columnas existen, enmascarar solo sobre texto, anular solo sobre columnas que admiten nulos, y
suprimir no dispara borrados en cascada.

## Consecuencias
- Cada Operación tiene una inversa conocida: es lo que hace posible el deshacer granular (ADR 0005).
- Algunos arreglos (cambiar tipos, particionar, cifrar en la aplicación) quedan fuera: se proponen
  como Sugerencias que ejecuta la PYME.
- Agregar una Operación nueva exige su inversa y sus pruebas en los dos motores.
