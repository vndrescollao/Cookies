# 0011 · Las fuentes simuladas son un adaptador de primera clase, no un parche

**Estado:** aceptada (2026-12-12)

## Contexto
Las bases de Hackaconce (sección 11.1) prohíben ingresar datos reales, propios o ajenos, en IA
de terceros, y prohíben consultar o escanear servicios ajenos. La primera versión tenía un método
`demo()` en cada Herramienta que se activaba solo cuando faltaba una clave: mezclaba datos
inventados con consultas reales en el mismo escaneo, no era determinista y no se podía apagar la
red por completo.

## Decisión
La costura `Tool.run` tiene dos adaptadores, elegidos por configuración (`ARGUS_FUENTES`):
- **simuladas** (por defecto con `DEMO_MODE=true`): ninguna Herramienta llama a `query()`, ni a la
  red ni a un subproceso. Los Hallazgos salen de **Perfiles ficticios** en JSON, por Herramienta y
  por Semilla, con la marca `[SIMULADO]`. Es determinista.
- **reales**: cada Herramienta consulta su fuente; si le falta clave o programa queda «omitida».
  Nunca se rellena con datos inventados.

El Alcance firmado se exige igual en los dos modos: en la demo tampoco se puede investigar una
Semilla no verificada. Los Perfiles deben declarar `"ficticio": true` y no pueden llevar
contraseñas; los que entregue la organización se cargan desde `ARGUS_PERFILES_DIR` sin tocar el
código. Se borraron los métodos `demo()` de las Herramientas.

## Consecuencias
- La demo cumple las bases por construcción, y hay una prueba que lo demuestra: con fuentes
  simuladas, cualquier intento de abrir una conexión o lanzar un programa hace fallar la suite.
- Un dato que no está en un Perfil no aparece: la demo no inventa.
- Cambiar a producción es una variable, no una rama de código.
