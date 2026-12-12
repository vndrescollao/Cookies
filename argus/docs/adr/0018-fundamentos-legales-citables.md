# 0018 · Fundamentos legales: corpus versionado y citas validadas por código

**Estado:** aceptada (2026-12-12)

## Contexto
Los agentes de análisis, eliminación y derechos, y el módulo Antes de enviar, hablan de la ley
chilena. Si el modelo cita de memoria, puede inventar un artículo o mezclar el texto vigente
(Ley 19.628) con el que rige desde el 15-oct-2027 (Ley 21.719, postergada por la Ley 21.855). Una
cita inventada en una carta de eliminación o en la respuesta de una PYME es peor que no citar.

## Decisión
1. **Corpus en el repo** (`core/leyes/corpus.json`, versión con fecha): 31 artículos con id estable
   (`L19628-A12`, `L19628-2027-A7`, `L20584-A13`), norma, artículo, título, **extracto literal
   corto**, **resumen escrito por Argus** (no literal, y así se le dice al modelo), temas, fuente y
   vigencia. Normas: Ley 19.628 vigente; Ley 19.628 con el texto de la Ley 21.719 (desde 2027);
   Ley 20.584 (ficha clínica).
2. **Recuperación por tema** (`fundamentos(temas)`): cada rol pide sus temas y recibe como máximo
   8 artículos en el prompt. Analista: eliminación, derechos, datos sensibles. Eliminación:
   eliminación, plazos, derechos. Derechos (Empresas): derechos, plazos, ficha clínica, datos
   sensibles.
3. **Citas validadas.** El esquema de salida lleva `citas` (ids). `revisar()` descarta toda cita que
   no exista en el corpus o que no se haya entregado en ese prompt, y lo registra. Si no queda
   ninguna válida, se usan las citas fijas del código.
4. **Citas sin modelo.** Las plantillas, los plazos y Antes de enviar citan desde el código: ser
   identificable de forma indirecta ya es dato personal (art. 2° f), y la salud es dato sensible
   (art. 2° g, art. 10; desde 2027, art. 16 y 16 bis).
5. **Se muestran** en el panel (análisis de riesgo y solicitud de eliminación) y en Antes de enviar,
   con enlace a la fuente y la vigencia marcada; `GET /leyes?tema=` lista el corpus.

## Fuentes y límites (medido el 2026-12-12)
- BCN LeyChile no respondió desde el entorno en la nube (bloqueado o «el proceso demora demasiado»).
  Los extractos de la Ley 21.719 salen del PDF del Diario Oficial (13-12-2024); los de la 19.628 y la
  20.584, de chile.justia.com e iura.cl, que reproducen el texto. La URL oficial de BCN va en cada
  norma. **Antes de producción, revisar cada extracto contra BCN.**
- Falta: Ley 21.459 (delitos informáticos), art. 34 quáter (infracciones gravísimas) y los montos de
  las multas en UTM de la Ley 21.719: no se pudieron leer y no se reconstruyeron de memoria.
- Los extractos son cortos (el comienzo del artículo); el resumen no reemplaza el texto ni asesoría
  legal.

## Consecuencias
- Agregar un artículo es editar el JSON; una prueba exige fuente, resumen y temas, y que todo id
  usado en el código exista.
- Pruebas: `tests/test_leyes.py`.
