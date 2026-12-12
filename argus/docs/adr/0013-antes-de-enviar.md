# 0013 · Antes de enviar: anonimato estimado y reescritura mínima

**Estado:** aceptada (2026-12-12)

## Contexto
La pregunta del jurado del track 01: aunque un mensaje no tenga nombre ni RUT, una IA puede
deducir quién soy por contexto (comuna, trabajo, enfermedad). ¿Cómo lo detecta tu solución y cómo
me avisa ANTES de enviar? Contar palabras sensibles no basta: el riesgo está en la combinación.

## Decisión
Un módulo de Personas, `personas.preenvio`, con una interfaz: `analyze(texto, k_objetivo,
hallazgos) -> resultado`.
1. **Detección:** reglas deterministas para comuna (con su población), ocupación (y el sexo que
   revela el femenino gramatical), edad, salud, origen, familia y lugar de trabajo. Lo implícito
   («turnos de noche en la UCI») lo detecta el modelo **local** con rol `inferencia` (ADR 0012), y
   solo se acepta si su evidencia aparece literalmente en el texto.
2. **Medida:** el **anonimato estimado** k = población × Π p(atributo), el tamaño esperado del
   grupo que calza con todo lo dicho. Se informa el supuesto de independencia.
3. **Cruce con la exposición pública:** si el Titular ya hizo un escaneo, los atributos que
   aparecen en sus Hallazgos se marcan «ya público», porque se pueden vincular.
4. **Reescritura mínima:** cada atributo tiene una escalera de generalización con costo. Se busca
   la combinación de menor costo que deja k ≥ `ARGUS_PREENVIO_K` (50 por defecto). La salud tiene
   el costo más alto, porque suele ser el motivo de la pregunta: se generaliza al final.
5. **Minimización:** el texto no se guarda ni se escribe en la bitácora; se registran conteos y nivel.

## Alternativas descartadas
- **Pedirle a un modelo que «reescriba anonimizando»:** no es medible, puede cambiar la pregunta y,
  si es un modelo en la nube, envía el texto original justo a quien no debía verlo.
- **Bloquear palabras sensibles:** da falsos positivos y no ve la combinación.

## Consecuencias
- El aviso es explicable: cada atributo muestra cuánto acota y de dónde sale.
- Las fracciones son aproximadas (Censo 2017, ENS 2016-2017, ENE). Antes de producción hay que
  reemplazarlas por series oficiales y por el Censo 2024.
- Hoy el aviso vive en el panel; para avisar dentro del chatbot hace falta una extensión de
  navegador que llame a esta misma API local (hoja de ruta).
