# 0001 · Las reglas duras viven en código, no en instrucciones al modelo

**Estado:** aceptada (2026-12-12)

## Contexto
Argus usa agentes con un modelo de lenguaje. Un agente puede ser engañado por el contenido que lee
(una página web, una bio, una celda de una base) o simplemente equivocarse. Las reglas que protegen
a terceros no pueden depender de que el modelo las respete.

## Decisión
Toda regla cuyo incumplimiento dañe a alguien se impone en código determinista, antes o después del
modelo, nunca dentro del prompt:
- Solo se investigan Semillas verificadas. El **Alcance** es un token firmado (HMAC, 2 h) y cada
  Herramienta llama a `scope.require()` antes de consultar.
- Las contraseñas filtradas no se piden ni se guardan: la Herramienta de filtraciones solo consulta
  qué filtraciones incluyen la Semilla y qué tipos de datos expusieron; ninguna Herramienta busca en
  volcados de contraseñas.
- El modelo nunca recibe credenciales ni ejecuta nada. Devuelve JSON con esquema fijo; el código
  decide qué hacer con él.
- En Empresas, el modelo no escribe SQL (ADR 0003) y no aprueba Acciones (lo hace una persona con nombre).

Resumen: **Claude opina, el código decide los permisos.**

## Consecuencias
- Una inyección de instrucciones puede degradar la calidad de un análisis, pero no ampliar el Alcance
  ni tocar datos.
- Cada regla dura tiene una prueba que la intenta romper.
- Cuesta más código que «decirle al modelo que no lo haga», y es la única forma que resiste una auditoría.
