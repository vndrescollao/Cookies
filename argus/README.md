# Argus

Privacidad de datos personales para Chile, en dos módulos que se hablan entre sí:

- **Argus Personas:** un agente que encuentra lo que internet sabe de ti y pide que lo borren.
  **Solo busca lo que pruebas que es tuyo**: cada dato de partida (correo, teléfono, usuario,
  RUT, nombre) se verifica antes de usarse, y todo queda en una bitácora firmada.
- **Argus Empresas:** se conecta en solo lectura a la base de una PYME, descubre qué datos
  personales guarda y cuáles son sensibles (Ley 21.719), le da un puntaje, prepara la corrección
  y atiende las solicitudes de derechos. **Una solicitud enviada desde Personas llega firmada a la
  PYME y su agente la resuelve.**
- **Antes de enviar:** antes de que mandes un mensaje a un chatbot, Argus te dice qué se puede
  deducir de ti aunque no pongas tu nombre ni tu RUT (comuna, trabajo, edad, enfermedad), a
  cuántas personas te acota, y te propone la reescritura mínima que te vuelve a esconder.

**La demo usa solo datos ficticios**, como exigen las bases de Hackaconce: las herramientas
responden desde perfiles inventados sin salir a internet, y lo sensible solo lo procesa un
modelo local en tu Mac.

La arquitectura oficial, con diagramas, está en [ARCHITECTURE.md](ARCHITECTURE.md).

Hackaconce 2026 · Track 01 · Privacidad y datos personales.

---

## Paso a paso (MacBook, macOS)

Necesitas Python 3.11 o superior (`python3 --version`). Si no lo tienes: `brew install python@3.12`.

**1. Clona el repo y entra a la carpeta**

```bash
git clone https://github.com/vndrescollao/Cookies.git
cd Cookies/argus
```

**2. Crea el entorno e instala dependencias** (una sola vez, ~1 minuto)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**3. Crea tu `.env` y pega la clave de Anthropic**

```bash
cp .env.example .env
open -e .env
```

En la línea `ANTHROPIC_API_KEY=` pega tu clave, sin comillas ni espacios, y guarda:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Es lo único obligatorio. `.env` está en `.gitignore`, así que no se sube a GitHub.
No pegues la clave en el chat ni en el código.

**4. Comprueba que la clave funciona**

```bash
python scripts/check_llm.py
```

Debe decir `✔ Responde`. Si dice `inválida o revocada`, revisa que la copiaste completa. El script
también prueba el modelo local y muestra qué agente usa cuál (paso siguiente).

**4b. (Recomendado) El modelo local con LM Studio**

Los agentes que tocan datos sensibles (el revisor de *Antes de enviar*, el descubrimiento en la
base de una PYME y la atención de derechos) **solo** usan un modelo local; sin él usan reglas.

1. En LM Studio, descarga y carga un modelo con buena salida JSON (por ejemplo uno de 7 a 9B
   instruct o `gpt-oss-20b`).
2. Pestaña *Developer* → *Start Server* (queda en `http://localhost:1234`).
3. En `.env`, pon el id del modelo tal como aparece en LM Studio:

   ```
   LOCAL_LLM_MODEL=el-id-del-modelo
   ```
4. Vuelve a correr `python scripts/check_llm.py`: debe decir que el modelo está cargado y responde.

Si quieres que **nada** salga del equipo, pon también `ARGUS_LLM_SOLO_LOCAL=true`.

**5. Levanta la app**

```bash
uvicorn argus.api.main:app --reload
```

Abre **http://localhost:8000** (Personas) y **http://localhost:8000/empresas** (Empresas). (Atajo para los pasos 2 a 5: `./scripts/run.sh`.)
La documentación interactiva de la API está en http://localhost:8000/docs.

**6. La demo en el panel**

1. **Prueba que eres tú:** bajo el formulario están los perfiles ficticios. Haz clic en una
   semilla (por ejemplo `valentina.rojas@ejemplo.cl`) y pulsa *Agregar*. El código aparece en
   pantalla (y en la terminal); escríbelo y pulsa *Verificar*.
2. **Herramientas:** la tabla muestra las 13 herramientas en modo *simulada*: responden desde los
   perfiles, sin salir a internet.
3. **Buscar mi rastro:** el grafo crece en vivo mientras los agentes trabajan, y al final
   aparece el puntaje de exposición explicado por Claude.
4. **Pedir eliminación:** en un hallazgo, *Pedir eliminación* muestra la solicitud legal
   redactada (Ley 19.628). Puedes enviarla (sin `RESEND_API_KEY` el envío se simula).
5. **Antes de enviar:** elige un mensaje de ejemplo o escribe uno. Aparecen los atributos que se
   deducen, cuántas personas calzan, si alguno ya está público en tu rastro, y la versión más
   segura con un botón para usarla.
6. **Bitácora:** *Ver y verificar bitácora* recorre la cadena de hashes y dice si alguien la alteró.

**Perfiles de la organización:** cuando entreguen los tres perfiles ficticios, déjalos como JSON
en una carpeta y pon `ARGUS_PERFILES_DIR=/ruta/a/la/carpeta` en `.env`. El formato está en
[argus/personas/perfiles/README.md](argus/personas/perfiles/README.md).

**7. La demo de Empresas** (http://localhost:8000/empresas)

1. *Usar la clínica dental de demo* crea una base **sintética** (pacientes, atenciones, pagos)
   y la conecta en solo lectura. Si antes verificaste tu correo en Personas, te agrega como paciente.
2. *Descubrir datos* arma el mapa: RUT, correos y tarjetas por reglas exactas, y los datos de
   salud escondidos en la columna `observaciones` (con la clave puesta, Claude los confirma).
3. Revisa el puntaje y las acciones. *Ensayar* ejecuta la operación dentro de una transacción
   que siempre se deshace y te dice cuántas filas cambiaría y con qué SQL. *Aplicar* pide quién
   aprueba, comprueba que las filas no cambiaron desde el ensayo y guarda cifradas las filas
   anteriores. *Deshacer* las devuelve una por una, sin pisar lo que la PYME cambió después.
4. La conexión entre módulos: en Personas, en un hallazgo, *Pedir eliminación* → *Enviar a Argus
   Empresas*. En Empresas aparece la solicitud con la firma válida; *Que el agente la resuelva*
   encuentra tus filas, prepara el SQL (anonimiza tu contacto porque la ficha clínica se debe
   conservar) y redacta la respuesta.

**8. Pruebas**

```bash
pytest -q
```

Las pruebas de remediación corren contra SQLite siempre. Para correrlas también contra un
Postgres real (por ejemplo, uno en Docker):

```bash
docker run -d --name argus-pg -e POSTGRES_HOST_AUTH_METHOD=trust -p 55432:5432 postgres:16
pip install "psycopg[binary]"
ARGUS_TEST_PG_URL=postgresql+psycopg://postgres@localhost:55432/postgres pytest -q
```

**9. Conectar una base real de Postgres o MySQL**

La conexión que registras es de solo lectura. Para aplicar acciones crea además un usuario de
escritura con permisos acotados, pon su URL en `.env` como `ARGUS_WRITE_<NOMBRE>` y escribe
ese nombre en el campo *Credencial de escritura* al conectar. Argus nunca guarda esa URL.
El SQL para crear ese usuario está en [ARCHITECTURE.md](ARCHITECTURE.md#11-operación).

---

## Qué es real y qué es demo

Con `ARGUS_FUENTES=simuladas` (por defecto) **ninguna herramienta sale a internet**: todas
responden desde los perfiles ficticios, marcadas **[SIMULADO]**. Con `ARGUS_FUENTES=reales`,
cada herramienta consulta su fuente si tiene la clave o el programa; si no, queda «omitida» (nunca
inventa). La columna «Sin configurar» describe el modo real.

| Pieza | Sin configurar | Para hacerlo real |
|---|---|---|
| Claude (resolución, análisis, redacción) | Reglas locales | `ANTHROPIC_API_KEY` |
| Modelo local (antes de enviar, descubrimiento, derechos) | Reglas locales | LM Studio + `LOCAL_LLM_MODEL` |
| Código por correo | Código en pantalla | `RESEND_API_KEY` |
| Código por SMS | Código en pantalla | `TWILIO_*` |
| OAuth GitHub / Google | Usa el código en la bio / el código por correo | `GITHUB_CLIENT_*` / `GOOGLE_CLIENT_*` |
| Carnet + selfie | QR real; comparación facial simulada | `pip install face_recognition` |
| ClaveÚnica | Simulada | Keycloak local (abajo) |
| Buscador web | Omitida | `BRAVE_API_KEY` o `TAVILY_API_KEY` |
| Gravatar, GitHub | **Real** (sin clave) | `GITHUB_TOKEN` sube el límite |
| Holehe, Maigret, Sherlock, Ignorant, GHunt | Omitida | `pip install holehe maigret sherlock-project ignorant ghunt` |
| theHarvester | Omitida | Instalar desde GitHub (solo sirve para dominios propios) |
| Have I Been Pwned | Omitida | `HIBP_API_KEY` (de pago, ~4 USD/mes) |
| Mercado Público | Omitida | `MERCADOPUBLICO_TICKET` (gratis) |
| Poder Judicial, rutificadores | Omitida | Conector Playwright (fase siguiente) |
| Empresas: SQLite, CSV, Excel | **Real** | — |
| Empresas: Postgres / MySQL | Requiere driver | `pip install "psycopg[binary]"` / `pip install pymysql` |
| Empresas: Presidio | Desactivado | `pip install presidio-analyzer` + modelo spaCy |

Para la demo de hoy: fuentes simuladas, la clave de Anthropic y LM Studio con un modelo cargado.
No uses tu correo ni datos reales: las bases de Hackaconce lo prohíben.

---

## Cómo funciona

Argus Personas:

```
Panel web ⇄ API FastAPI ⇄ Orquestador
                           ├─ Agente web       → Brave/Tavily, theHarvester
                           ├─ Agente social    → Gravatar, GitHub, Holehe, Ignorant, Maigret, Sherlock, GHunt
                           ├─ Agente filtrac.  → Have I Been Pwned
                           ├─ Agente Chile     → Mercado Público, PJUD, rutificadores
                           ├─ Agente resolución→ Claude: ¿eres tú o un homónimo?
                           ├─ Agente analista  → grafo NetworkX + puntaje + explicación
                           └─ Agente eliminación→ plantillas legales + correo + plazos
Datos: SQLite (semillas, escaneos, hallazgos, solicitudes, bitácora)
```

Argus Empresas:

```
Base de la PYME (solo lectura) → Descubrimiento (reglas exactas → Presidio → Claude)
  → Mapa de datos (sensibles Ley 21.719) → Puntaje y recomendaciones
  → Remediación: proponer → ensayar (ROLLBACK) → aplicar con aprobación → deshacer por fila
Solicitud firmada desde Personas → Agente de derechos → acciones de remediación + respuesta
```

**Las dos reglas que blindan el sistema, en el código y no en el prompt:**

1. **Alcance firmado.** Al verificar semillas se emite un token firmado (HMAC) con la lista
   de semillas permitidas. Cada herramienta llama a `scope.require()` antes de consultar:
   si el valor no está verificado, la consulta no se hace y queda registrada como bloqueada.
   Así nadie puede usar Argus para investigar a otra persona.
2. **Bitácora encadenada.** Cada acción (semilla agregada, verificada, consulta, solicitud)
   guarda el hash de la anterior y una firma. Si alguien borra o edita una línea, `/audit`
   muestra dónde se rompió la cadena. Los códigos OTP y las caras nunca se guardan.

**Verificación de identidad (opciones para hoy):**

- Correo: código de 6 dígitos (Resend) o inicio de sesión con Google.
- Teléfono: código por SMS (Twilio).
- Usuario: inicio de sesión con GitHub, o el método de Keybase: pones un código en tu bio
  o en un post y el sistema comprueba que apareció.
- RUT: carnet + selfie. Se lee el QR del reverso del carnet (trae el RUN y el número de serie),
  se valida el dígito verificador y se compara la selfie con la foto del carnet en memoria,
  con una prueba de vida simple (varios cuadros mientras giras la cabeza). No se guarda la cara.
- Nombre y RUT: ClaveÚnica. Usarla de verdad exige ser institución acreditada ante Gobierno
  Digital, así que hoy se simula; con un Keycloak que la imita el flujo OIDC es el mismo.

**Los agentes no se entrenan, se configuran:** cada uno tiene un prompt de sistema
(`argus/personas/agents/*.py`, `argus/empresas/discovery.py`, `argus/empresas/rights.py`), herramientas permitidas y una salida JSON con esquema fijo
(salidas estructuradas de la API de Claude). Todo el uso del modelo pasa por `argus/core/llm.py`.

### Estructura

```
argus/
  ARCHITECTURE.md   arquitectura oficial con diagramas
  GLOSSARY.md       vocabulario del dominio
  docs/adr/         decisiones de arquitectura (0001 a 0013)
  argus/            paquete Python
    core/           LLM, bitácora, atestación, base de datos, validadores chilenos
    personas/       identidad, set OSINT (real y simulado), perfiles ficticios, agentes, grafo,
                    plantillas legales, preenvio (antes de enviar)
    empresas/       conectores, descubrimiento, puntaje, remediación, derechos, demo
    api/            FastAPI: rutas de Personas, OAuth/OIDC y /empresas
  web/              panel de Personas (/) y de Empresas (/empresas)
  scripts/          check_llm.py (prueba la clave), run.sh
  tests/
```

El detalle de cada módulo, los agentes, dónde corren y qué está probado está en
[ARCHITECTURE.md](ARCHITECTURE.md). El vocabulario está en [GLOSSARY.md](GLOSSARY.md) y las decisiones en
[docs/adr/](docs/adr/).

### Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| POST | `/identity/seeds` | Agrega una semilla y devuelve su desafío |
| POST | `/identity/verify` | Valida código, bio o ClaveÚnica simulada; devuelve el alcance firmado |
| POST | `/identity/verify/carnet` | Carnet (QR) + selfie con prueba de vida |
| GET | `/identity/oauth/{github,google,claveunica}/start` | Inicio de sesión |
| POST | `/scans` | Lanza un escaneo con el alcance |
| GET | `/scans/{id}/stream` | Eventos en vivo (SSE) |
| GET | `/scans/{id}/graph`, `/scans/{id}/risk` | Grafo y puntaje explicado |
| GET / POST | `/findings/{id}/takedown` | Ve o envía la solicitud de eliminación |
| GET | `/takedowns` | Estado y plazos |
| GET | `/audit` | Bitácora y verificación de la cadena |
| GET | `/tools` | Estado del set de herramientas |
| POST | `/preenvio/analizar` | Antes de enviar: `{"texto": "…", "scan_id": "opcional"}` → atributos, k y reescritura |
| GET | `/perfiles` | Perfiles ficticios cargados (fuentes simuladas) |
| POST | `/empresas/connections` | Conecta una base (sqlite, postgres, mysql, csv, excel) en solo lectura |
| POST | `/empresas/connections/demo` | Crea y conecta la clínica dental sintética |
| POST | `/empresas/connections/{id}/discover` | Descubre el mapa de datos y el puntaje |
| GET | `/empresas/connections/{id}/actions` | Acciones de remediación |
| POST | `/empresas/actions/{id}/rehearse` | Ensaya la acción (la base no cambia) |
| POST | `/empresas/actions/{id}/apply` | Aplica con `{"aprobado_por": "…"}` y guarda el deshacer cifrado |
| POST | `/empresas/actions/{id}/revert` | Deshace fila por fila e informa conflictos |
| GET / POST | `/empresas/ejemplos`, `/empresas/ejemplos/{id}` | Ejemplos sintéticos (clinica, tienda, kine, ficha, contrato): lista y carga |
| POST | `/empresas/subir` | Sube un archivo (`archivo`: csv, xlsx, db, docx o pdf) y devuelve puntaje, hallazgos y resumen |
| GET | `/empresas/connections/{id}/resumen`, `/correcciones` | Resumen para no técnicos y pasos para el equipo |
| POST | `/empresas/connections/{id}/corregir` | Archivo corregido (sobre una copia) y detalle de cambios |
| GET | `/empresas/connections/{id}/documentacion` | Borrador del registro de tratamientos (.md y .docx) |
| GET | `/empresas/descargas/{token}/{nombre}` | Descarga de lo generado |
| POST | `/chat`, `/chat/adjunto` | Bot: `{sesion?, texto?, boton?}` o multipart `archivo` → `{sesion, mensajes}` |
| GET / POST | `/whatsapp/webhook` | WhatsApp Business: verificación y mensajes (firma `X-Hub-Signature-256`) |
| GET | `/.well-known/argus-attestation-key` | Clave pública con que Personas firma las solicitudes |
| GET / POST | `/empresas/rights` | Bandeja de solicitudes de derechos |
| POST | `/empresas/rights/{id}/resolve`, `/close` | El agente la resuelve; marcar respondida |

`POST /findings/{id}/takedown` acepta `{"empresa": true}` para entregar la solicitud a Argus Empresas.

---

## Configuración opcional

**OAuth de GitHub:** en https://github.com/settings/developers crea una *OAuth App* con
callback `http://localhost:8000/identity/oauth/github/callback` y copia el ID y el secreto
a `GITHUB_CLIENT_ID` y `GITHUB_CLIENT_SECRET`.

**OAuth de Google:** en Google Cloud Console, *APIs y servicios → Credenciales → ID de cliente
OAuth (aplicación web)*, con URI de redirección `http://localhost:8000/identity/oauth/google/callback`.

**ClaveÚnica simulada con Keycloak:**

```bash
docker run -p 8080:8080 -e KC_BOOTSTRAP_ADMIN_USERNAME=admin -e KC_BOOTSTRAP_ADMIN_PASSWORD=admin \
  quay.io/keycloak/keycloak start-dev
```

En http://localhost:8080 crea un realm `claveunica`, un cliente `argus` (con autenticación de
cliente y redirección `http://localhost:8000/identity/oauth/claveunica/callback`) y un usuario
con los atributos que entrega ClaveÚnica (`RolUnico` con `numero` y `DV`, y `name`), mapeados
al *userinfo*. Luego:

```
CLAVEUNICA_ISSUER=http://localhost:8080/realms/claveunica
CLAVEUNICA_CLIENT_ID=argus
CLAVEUNICA_CLIENT_SECRET=...
```

---

## Límites y ética

- En la hackatón, solo datos ficticios y fuentes simuladas (bases de Hackaconce, 11.1).
- Fuera de ella, busca solo tus propios datos y respeta los términos de uso y límites de cada fuente.
- *Antes de enviar* no guarda el texto: la bitácora solo registra cuántos atributos encontró y el nivel.
  Las cifras de población son aproximadas (Censo 2017) y k es un orden de magnitud.
- Nunca se obtienen ni se muestran contraseñas filtradas: de HIBP solo se usan el nombre
  de la filtración, su fecha y los tipos de datos expuestos.
- Las plantillas legales son borradores para la demo y no reemplazan asesoría legal.
  La Ley 21.719 (derecho de supresión, Agencia de Protección de Datos) rige desde el
  15 de octubre de 2027; hoy aplica la Ley 19.628.
- Las fuentes chilenas sin API (PJUD, rutificadores) todavía no tienen conector real.

## Siguientes pasos

- Extensión de navegador que llame a *Antes de enviar* dentro del chatbot, antes de presionar Enviar.
- Conectores Playwright para PJUD, Diario Oficial y rutificadores.
- Consultar la vigencia del carnet en el Registro Civil y una prueba de vida real.
- Seguimiento automático de plazos y nueva búsqueda para verificar la eliminación.
- ClaveÚnica real y reclamo ante la Agencia (desde oct-2027). Plan B2B para proteger ejecutivos.
