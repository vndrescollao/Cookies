# Rúbrica de Hackaconce y dónde la cubre Argus

Equipo 09 · Track 01, Privacidad y datos personales · Camino Construir · 12 de diciembre de 2026.

La pauta es la de las bases oficiales de Hackaconce 2026 (v3.6, sección 14 y Anexo A). El PDF de las bases es de la organización y no se copia aquí. Cada jurado pone una nota de 1 a 5 por criterio, y el puntaje es la suma de (nota ÷ 5 × peso), con máximo 100.

Archivos de la entrega en esta carpeta:

- [09-equipo.pdf](09-equipo.pdf): presentación de 5 láminas, con «Dónde falla nuestra solución».
- [09-hoja-de-riesgos.pdf](09-hoja-de-riesgos.pdf): hoja de riesgos de una página.

Demo pública, solo con datos ficticios: https://vndrescollao.github.io/Cookies/

## Criterios

| Criterio | Peso | Nivel 5 según el Anexo A |
|---|---|---|
| Impacto en las personas | 25 % | Problema real y relevante en Chile, usuario concreto y una explicación convincente de cuánto mejora su situación. |
| Seguridad y ética por diseño | 25 % | Hoja de riesgos completa, la lámina «Dónde falla» nombra fallas reales, el equipo respondió al menos un comentario de mentores y declaró cómo usó la IA. |
| Solución (Construir) | 20 % | El prototipo muestra en vivo el caso principal, aunque partes estén simuladas y eso se declare. |
| Creatividad | 15 % | Enfoque original que se diferencia claramente de lo existente. |
| Presentación | 15 % | Clara, centrada en la demostración o el caso, con respuestas sólidas que muestran comprensión de la propuesta. |

Desempate: mayor puntaje en Seguridad y ética; luego en Impacto.

## Dónde lo cubre Argus

### Impacto en las personas (25 %)

- **Usuario concreto:** el empleado de una PYME (la recepcionista de una clínica dental) justo antes de pegar datos de un paciente en un chatbot. Se protege al paciente. Lámina 1 de [09-equipo.pdf](09-equipo.pdf).
- **Dato que respalda el problema:** 90 % de las pequeñas empresas no está preparada para la ley de datos (encuesta LemonTech y ACEC a 127 organizaciones, publicada por Emol el 23 de septiembre de 2026), citado en la lámina 1.
- **Marco legal:** Ley 19.628 hoy y Ley 21.719 desde el 15 de octubre de 2027 (Ley 21.855). Citas legales validadas ([ADR 0018](../../argus/docs/adr/0018-fundamentos-legales-citables.md)), con artículo, extracto, enlace y vigencia en [`argus/argus/core/leyes/corpus.json`](../../argus/argus/core/leyes/corpus.json).
- **Cuánto mejora:** el aviso dice a cuántas personas en Chile calza lo que se va a enviar y propone una versión que calza con cientos ([ADR 0013](../../argus/docs/adr/0013-antes-de-enviar.md)).

### Seguridad y ética por diseño (25 %)

- **Hoja de riesgos:** [09-hoja-de-riesgos.pdf](09-hoja-de-riesgos.pdf), con quién sale dañado, qué datos usa, cómo se abusa y dónde falla. Cada control nombra su prueba o su ADR.
- **«Dónde falla»:** lámina 5 de [09-equipo.pdf](09-equipo.pdf), y la tabla «Qué está probado y qué no» de [ARCHITECTURE.md](../../argus/ARCHITECTURE.md#12-qué-está-probado-y-qué-no).
- **Datos sensibles solo en local o con retención cero declarada:** [ADR 0012](../../argus/docs/adr/0012-modelo-local-y-ruteo-por-rol.md) y [ADR 0014](../../argus/docs/adr/0014-datos-sensibles-solo-local-o-zdr.md).
- **Tokenización en el navegador** antes de usar una IA: sección «Tokeniza un archivo antes de usar una IA» del prototipo ([`argus/web/prototipo.js`](../../argus/web/prototipo.js)).
- **Presupuesto por búsqueda** (tiempo y topes de llamadas): [ADR 0017](../../argus/docs/adr/0017-presupuesto-por-tarea.md) y `ARGUS_PRESUPUESTO_*` en [`argus/argus/core/config.py`](../../argus/argus/core/config.py).
- **Reglas en código, no en prompts:** [ADR 0001](../../argus/docs/adr/0001-reglas-duras-en-codigo-no-en-prompts.md). Archivo corregido sobre copia: [ADR 0016](../../argus/docs/adr/0016-archivo-corregido-sobre-copia.md). Ficha clínica se anula, no se suprime: [ADR 0008](../../argus/docs/adr/0008-registros-clinicos-se-anulan-no-se-suprimen.md).
- **Solo datos ficticios:** fuentes simuladas sin red ([ADR 0011](../../argus/docs/adr/0011-fuentes-simuladas-como-adaptador.md)) y el chequeo de datos reales de [`calidad/verificar.py`](../../calidad/verificar.py).
- **Uso de IA declarado** en el formulario de entrega: Claude y Claude Code para código, diseño y textos; Claude Opus 5.5 y Sonnet 5.5 dentro del producto, solo en tareas no sensibles.
- **Comentarios de mentores:** pendiente de registrar aquí cuál se recibió y cómo se respondió.

### Solución, camino Construir (20 %)

- **Caso principal en vivo:** la demo pública recorre «Antes de enviar» (atributos detectados, cuántas personas calzan, aviso y reescritura) y la revisión de una base o documento con archivo corregido y detalle de cambios.
- **Lo simulado está declarado:** fuentes externas simuladas, envío por WhatsApp simulado sin número de WhatsApp Business ([ADR 0015](../../argus/docs/adr/0015-bot-con-motor-unico-y-adaptadores.md)), modelo local no medido en la nube. Lista completa en [ARCHITECTURE.md §12](../../argus/ARCHITECTURE.md#12-qué-está-probado-y-qué-no).
- **Pruebas:** `pytest` en [`argus/tests/`](../../argus/tests/); cada afirmación de seguridad tiene su prueba en la tabla de ARCHITECTURE.md.

### Creatividad (15 %)

- No cuenta palabras sensibles: mide el riesgo de la **combinación** (comuna + edad + oficio + enfermedad) con un anonimato estimado, y busca la **reescritura de menor costo** que vuelve a esconder a la persona ([ADR 0013](../../argus/docs/adr/0013-antes-de-enviar.md)).
- La IA propone y el código decide qué puede tocar: ensayo con rollback, aprobación con nombre y deshacer por fila ([ADR 0003](../../argus/docs/adr/0003-algebra-cerrada-de-operaciones.md), [0004](../../argus/docs/adr/0004-ensayo-con-rollback-y-base-sombra.md), [0005](../../argus/docs/adr/0005-deshacer-granular-cifrado-y-condicional.md)).
- Canal pensado para una PYME: WhatsApp por $9.990 mensuales, con la documentación incluida.

### Presentación (15 %)

- Pitch de 3 minutos con la fórmula SCP: situación y complicación (0:00–0:45), propuesta y demo (0:45–2:15), dónde falla (2:15–3:00).
- La demo se abre desde la última lámina; video de respaldo en [`demo/`](../../demo/).
- Respuesta a la pregunta del jurado: Argus combina detalles y estima cuántas personas en Chile calzan; si son muy pocas, avisa antes de enviar y propone una versión que calce con cientos.
