# 0012 · Modelo local y ruteo por rol: lo sensible no sale del equipo

**Estado:** aceptada (2026-12-12). Reemplaza en parte a la 0007 (el descubrimiento con modelo
ya no va a la nube). Enmendada por la 0014: sin modelo local, un rol sensible puede ir a
Anthropic si la organización declaró retención cero.

## Contexto
Algunos agentes procesan datos que no deberían salir de la máquina: muestras de la base de una
PYME (datos de terceros, a veces de salud), solicitudes de derechos y, sobre todo, el mensaje que
una persona está por enviar a un chatbot, que puede contener su diagnóstico. Las bases de
Hackaconce, además, prohíben ingresar datos reales en IA de terceros. Andrés tiene LM Studio en
su MacBook, que expone una API compatible con OpenAI.

## Decisión
- `core.llm` tiene tres adaptadores detrás de la misma interfaz: Anthropic (SDK oficial), OpenAI y
  **local** (cualquier servidor compatible con OpenAI: LM Studio, Ollama, llama.cpp), los dos
  últimos por HTTP con salida JSON con esquema.
- Cada llamada declara su **rol**. Los roles **sensibles** (`descubrimiento`, `derechos`,
  `inferencia`) solo pueden ir al modelo local. Si no hay modelo local, devuelven `None` y el
  agente usa sus reglas: **un dato sensible nunca cae a la nube por descuido**. Hay una segunda
  barrera en `ask_json` por si el ruteo cambiara.
- Los roles sobre datos del propio Titular, a su pedido (`resolucion`, `analista`, `eliminacion`),
  van a `LLM_PROVIDER`. `ARGUS_LLM_SOLO_LOCAL=true` los manda también al modelo local.
- La salida de un modelo local se valida contra el esquema y se reintenta una vez; si no cumple,
  falla de forma explícita y el agente usa sus reglas.

## Consecuencias
- Un modelo de 9B en un MacBook es más lento y menos preciso que Claude; por eso las funciones
  críticas (k, generalización, reglas exactas) no dependen del modelo.
- `scripts/check_llm.py` prueba los dos proveedores y muestra la tabla rol → proveedor.
- Agregar un rol exige declararlo sensible o no; un rol no declarado es un error.
