# 0004 · Ensayo con ROLLBACK en SQLite y Postgres, base sombra para estructura en MySQL

**Estado:** aceptada (2026-12-12)

## Contexto
La primera versión «probaba en una copia» del archivo. No escala (una base de 20 GB), no existe para
servidores y no detecta lo que importa: cuántas filas cambia y si rompe una restricción.

## Decisión
- **SQLite y Postgres:** la Operación se ejecuta dentro de una transacción que siempre termina en
  `ROLLBACK`. Ambos motores tienen DDL transaccional, así que hasta el `CREATE TABLE` de «mover» se
  deshace. En SQLite se fuerza `BEGIN` explícito (pysqlite no lo emite antes del DDL) y se corre
  `PRAGMA foreign_key_check`. En Postgres las violaciones de claves foráneas saltan dentro del ensayo.
- **MySQL:** el DDL confirma solo, así que las Operaciones que cambian estructura se ensayan en una
  **base sombra** efímera (`CREATE TABLE … LIKE` + copia de la tabla afectada) que se elimina al
  terminar. Las que no cambian estructura usan transacción con ROLLBACK (InnoDB).
- El ensayo produce una **Huella**: SHA-256 de las claves primarias de las filas afectadas. Al aplicar
  se toman las mismas filas con `SELECT … FOR UPDATE` y, si la Huella difiere, no se aplica.

## Consecuencias
- El ensayo toma bloqueos breves; se documenta correrlo fuera del horario de mayor uso en bases grandes.
- La ruta de MySQL **no está medida** en las pruebas (no hay servidor MySQL en la CI). Está marcada así
  en el código y en ARCHITECTURE.md hasta que una prueba la ejercite.
- La base sombra exige que la Credencial de escritura en MySQL pueda `CREATE DATABASE`.
