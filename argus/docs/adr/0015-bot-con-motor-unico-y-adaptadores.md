# 0015 · Bot: un motor de chat determinista y un adaptador por canal

**Estado:** aceptada (2026-12-12)

## Contexto
La oferta es «protege los datos de tu negocio desde WhatsApp». El usuario es un dueño de PYME poco
técnico. El prototipo web también necesita un chat que se comporte igual que WhatsApp, y no queremos
dos lógicas que diverjan.

## Decisión
- `argus/canales/chat.py` es el **motor**: recibe `(sesión, texto | botón | archivo)` y devuelve
  `{sesion, mensajes:[{texto, botones?, archivo?}]}`. Recorre un flujo fijo: menú → ejemplo o archivo
  → resumen → «cómo arreglarlo», «archivo corregido», «documentación», «ver detalle»; además «revisar
  un mensaje» (Antes de enviar, ADR 0013). El texto libre se entiende con palabras clave.
- Es **determinista a propósito**: no conversa con un LLM. Las decisiones de fondo son las del módulo
  Empresas, así que el canal no agrega reglas ni puede ser convencido por un mensaje.
- **Adaptadores:** `/chat` y `/chat/adjunto` para el panel web; `/whatsapp/webhook` para WhatsApp
  Business Platform (`canales/whatsapp.py`): verificación del `hub.challenge`, firma
  `X-Hub-Signature-256` con el App Secret, reintentos de Meta ignorados por id, botones de hasta 3
  (más se envían como lista), títulos cortados a 20 y 24 caracteres, documentos por enlace público.
- **Privacidad:** la Sesión guarda solo la conexión analizada, el modo y la hora. El número de
  WhatsApp se reemplaza por un HMAC. El texto de «revisar un mensaje» no se guarda ni va a la
  bitácora.
- **Envío:** con `WHATSAPP_TOKEN` y `WHATSAPP_PHONE_ID` se envía por la Graph API; si no, el envío
  es «simulado» y las respuestas vuelven en el cuerpo HTTP. En la demo no se toca Meta (bases 11.1).

## Consecuencias
- Las Sesiones viven en memoria (2 h sin uso). Reiniciar el servidor devuelve al menú. Persistirlas
  en la base es trabajo futuro, necesario antes de correr más de un proceso.
- Sin App Secret, el webhook solo acepta llamadas en modo demo.
- No medido: el envío real por la Graph API (no hay número de WhatsApp Business en la demo), la
  versión de la Graph API (`WHATSAPP_GRAPH_VERSION`) y el costo por conversación en Chile.
