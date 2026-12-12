# 0014 · Datos sensibles: modelo local o nube con retención cero declarada

**Estado:** aceptada (2026-12-12). Enmienda la ADR 0012 en un punto: dónde puede ir un rol sensible.

## Contexto
La ADR 0012 mandó los roles sensibles (`descubrimiento`, `derechos`, `inferencia`) solo al modelo
local. Una PYME que no tiene equipo para correr un modelo se queda entonces sin la capa de IA y
solo con reglas. La presentación habla de «Modelo ZDR»: un proveedor que contractualmente no retiene
lo que procesa (Zero Data Retention). Anthropic ofrece ZDR por acuerdo con la organización; no es
algo que la API anuncie por llamada, así que Argus no puede comprobarlo, solo exigir que se declare.

## Decisión
El orden de un rol sensible es:
1. `ARGUS_LLM_SOLO_LOCAL=true` → solo el modelo local, siempre.
2. Si hay modelo local configurado → local.
3. Si no, y la organización declaró `ARGUS_ANTHROPIC_ZDR=true` y hay `ANTHROPIC_API_KEY` → Anthropic.
4. Si no → ninguno: el agente usa sus reglas.

Un rol sensible nunca va a OpenAI ni a otro proveedor, aunque sea el `LLM_PROVIDER` general. La
defensa en `ask_json` lo vuelve a comprobar. `policy()` informa `zdr: true` en los roles que salen
por esa vía, y queda en la bitácora al arrancar.

## Consecuencias
- La declaración es de la organización: si dice ZDR sin tener el acuerdo, el error es suyo, pero
  queda escrito en la configuración y en la bitácora. Se documenta en `.env.example`.
- En la demo de Hackaconce no cambia nada: los datos son ficticios y ZDR está apagado por defecto.
- Pruebas: `test_sensitive_roles_go_to_anthropic_only_with_declared_zdr`,
  `test_local_model_wins_over_zdr_and_solo_local_wins_over_everything`.
