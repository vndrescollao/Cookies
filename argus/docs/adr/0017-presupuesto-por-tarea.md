# 0017 · Presupuesto por Tarea: tiempo total, topes de llamadas y corte limpio

**Estado:** aceptada (2026-12-12)

## Contexto
Hasta ahora una búsqueda de Personas solo tenía plazos por llamada: 15 a 30 s por API, 120 s por
herramienta de línea de comandos, 120 s por llamada al modelo en la nube y 180 s en el local. Con
varias Semillas y trece Herramientas, nada impedía que una Tarea tardara muchos minutos, y el
modelo no sabía cuánto tiempo le quedaba ni qué había hecho cada Herramienta.

## Decisión
1. **Presupuesto** (`core/presupuesto.py`), creado al iniciar cada Tarea:
   `ARGUS_PRESUPUESTO_S` (180 s), `ARGUS_PRESUPUESTO_HERRAMIENTAS` (40 llamadas) y
   `ARGUS_PRESUPUESTO_LLM` (4 llamadas al modelo).
2. **Antes de gastar se pide permiso.** Cada Herramienta llama a `take_tool()` y cada llamada al
   modelo a `take_llm()`. Si ya no queda, el paso no corre y queda como «omitida» con su motivo.
3. **Plazos por fase.** Recolectar puede usar el 65 % del tiempo que queda; el resto se reserva
   para resolver y analizar. Si una fase se vence, la Tarea sigue con lo ya reunido: la resolución
   cae a la heurística y el análisis a las reglas. No hay espera indefinida.
4. **El modelo sabe su límite.** El prompt de resolución y el de análisis llevan
   `presupuesto` (segundos y llamadas que quedan) y, la resolución, el **catálogo de Herramientas**
   de `tools/registry.py`: qué Semillas acepta cada una, cuándo se usa y qué tan fuerte es su
   evidencia. El modelo no elige Herramientas: lo decide el código según la Semilla y el Alcance
   (ADR 0001). El catálogo le sirve para pesar los Hallazgos.
5. **Se informa.** El uso real (tiempo, Herramientas y sus nombres, llamadas al modelo, corte y
   motivo, pasos omitidos) se guarda con el escaneo, va en el evento `fin`, en `GET /scans/{id}`,
   en la bitácora y en el panel.

## Consecuencias
- Un corte por tiempo deja un hilo del modelo vivo hasta que su propia llamada termine (no se
  puede cancelar una llamada HTTP en curso desde otro hilo). Trabaja sobre copias, así que no
  altera lo que se guardó; su costo sí se paga.
- Buscar un nombre que no está en los Perfiles ficticios termina en segundos, sin Hallazgos y sin
  inventar nada; el panel lo dice.
- Pruebas: `tests/test_presupuesto.py` (corte por tope de herramientas, corte por tiempo con una
  herramienta lenta, nombre desconocido, prompt con tiempo y catálogo, tope de llamadas al modelo).
