# 0010 · Un monolito modular con dos contextos y un núcleo común

**Estado:** aceptada (2026-12-12)

## Contexto
Personas y Empresas tienen usuarios, riesgos y ritmos distintos, pero comparten bitácora, modelo de
lenguaje, reglas chilenas (RUT, Luhn) y atestación. Separarlos en servicios hoy duplicaría esas piezas
y agregaría red donde no hace falta.

## Decisión
Un solo paquete `argus` con tres módulos: `core` (lo común), `personas` y `empresas`. Personas y
Empresas no se importan entre sí salvo por una costura explícita: `personas.agents.takedown.to_empresa`
→ `empresas.rights.receive(payload, firma)`. Esa costura ya es un mensaje firmado, así que mañana
puede viajar por HTTP sin cambiar su forma.

## Consecuencias
- Un despliegue, una base, una suite de pruebas.
- Separar Empresas como servicio (y como conector en la red de la PYME, ADR 0009) es cambiar el
  adaptador de la costura, no el dominio.
