# 0006 · Atestación con firma Ed25519 entre Personas y Empresas

**Estado:** aceptada (2026-12-12)

## Contexto
Una PYME que recibe «borra mis datos» no sabe si quien escribe es el Titular. Argus Personas sí lo
sabe (verificó su identidad). Con un secreto compartido (HMAC), cualquier PYME que lo tenga podría
fabricar solicitudes falsas a nombre de Personas.

## Decisión
Personas firma la Solicitud con una clave Ed25519 privada que solo él tiene. La clave pública se
publica en `/.well-known/argus-attestation-key`; cada PYME la fija en `ARGUS_PERSONAS_PUBLIC_KEY`.
Se firma un JSON canónico (claves ordenadas, sin espacios) con versión `argus-attest-v1`.

## Consecuencias
- Una PYME puede verificar sin poder firmar.
- Rotar la clave exige publicar la nueva y mantener la anterior un tiempo; está en la hoja de ruta.
- Una Solicitud sin firma válida se recibe igual (la ley no exige usar Argus), pero marcada
  «identidad no verificada»: el agente no busca al Titular hasta que la PYME lo verifique por su cuenta.
