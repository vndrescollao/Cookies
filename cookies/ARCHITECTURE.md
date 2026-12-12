# Arquitectura de Cookies

Versión 1 · 12 de diciembre de 2026 · Hackaconce, track 01 (Privacidad y datos personales)

Cookies tiene dos módulos que se hablan entre sí:

- **Cookies Personas** encuentra lo que internet sabe de una persona y pide que lo borren.
- **Cookies Empresas** ayuda a una PYME a saber qué datos personales guarda, cuáles son
  sensibles, cómo corregirlo y cómo responder a tiempo cuando alguien pide sus derechos.

La conexión entre ambos es el corazón del producto: **una solicitud de eliminación enviada
desde Cookies Personas llega firmada a la bandeja de la PYME, y el agente de la PYME la
resuelve**. Personas genera la demanda y Empresas la atiende, lo que da un modelo de negocio:
gratis para personas y de pago para empresas.

## 1. Vista general

```mermaid
flowchart LR
    subgraph P["Cookies Personas"]
        P1["Identidad<br/>OTP, OAuth, bio, carnet + selfie,<br/>ClaveÚnica (OIDC)"]
        P2["Alcance firmado<br/>solo semillas verificadas"]
        P3["Orquestador + 4 recolectores<br/>web · social · filtraciones · Chile"]
        P4["Set OSINT<br/>Holehe, Maigret, Sherlock, Ignorant,<br/>GHunt, Brave/Tavily, Gravatar, GitHub,<br/>HIBP, Mercado Público, PJUD"]
        P5["Resolución<br/>¿eres tú o un homónimo?"]
        P6["Grafo + riesgo"]
        P7["Eliminación<br/>plantillas Ley 19.628 + plazos"]
        P1 --> P2 --> P3 --> P4
        P3 --> P5 --> P6 --> P7
    end

    subgraph E["Cookies Empresas"]
        E1["Conectores SOLO LECTURA<br/>SQLite · Postgres · MySQL · CSV/Excel"]
        E2["Descubrimiento<br/>reglas exactas → Presidio → Claude"]
        E3["Mapa de datos<br/>sensibles según Ley 21.719"]
        E4["Puntaje y recomendaciones"]
        E5["Remediación<br/>sugerir · preparar y probar en copia ·<br/>ejecutar con aprobación (respaldo y deshacer)"]
        E6["Atención de derechos<br/>busca al titular, prepara SQL, responde"]
        E1 --> E2 --> E3 --> E4 --> E5
        E3 --> E6 --> E5
    end

    subgraph N["Núcleo común"]
        N1["LLM (Claude)"]
        N2["Bitácora con hash encadenado"]
        N3["Atestación firmada"]
        N4["Persistencia + panel web"]
    end

    P7 -- "solicitud firmada<br/>(semillas verificadas)" --> E6
    P5 & P6 & P7 -.-> N1
    E2 & E6 -.-> N1
    P1 & P3 & P7 & E1 & E5 & E6 -.-> N2
    P7 -.-> N3
    E6 -.-> N3
```

## 2. Principios

1. **Las reglas duras viven en el código, no en el prompt.** El alcance firmado se valida antes
   de cada herramienta; la remediación no ejecuta nada sin prueba en copia y aprobación; la
   conexión a la base de la PYME es de solo lectura por configuración del motor.
2. **Solo lo verificado.** Personas busca únicamente semillas que el titular probó que son suyas,
   y Empresas solo actúa sobre una solicitud cuya firma es válida.
3. **Exacto primero, IA después.** Lo que se puede validar con una regla (RUT módulo 11, Luhn,
   correos) no se le pregunta a un modelo. Claude se usa para lo ambiguo: homónimos, texto libre,
   redacción. Antes de enviarle muestras de una base, los identificadores se enmascaran.
4. **Todo deja rastro verificable.** Cada acción entra a una bitácora con hash encadenado y firma;
   si alguien edita o borra una línea, la verificación indica dónde se rompió.
5. **La demo nunca se cae.** Toda fuente externa tiene un modo demo marcado `[DEMO]`, y todo agente
   tiene una regla local de respaldo si el LLM no está disponible.

## 3. Cookies Personas

| Capa | Módulo | Qué hace |
|---|---|---|
| Identidad | `personas/identity/` | Registra semillas y las verifica: código por correo (Resend) o SMS (Twilio), OAuth de Google y GitHub, código en la bio (método Keybase), carnet + selfie (QR del reverso con RUN y serie, dígito verificador, comparación facial en memoria con prueba de vida) y ClaveÚnica por OIDC (simulada o Keycloak). El nombre exige ClaveÚnica; el RUT, carnet + selfie o ClaveÚnica. |
| Alcance | `personas/identity/scope.py` | Token HMAC con las semillas verificadas y vencimiento de 2 horas. `scope.require()` bloquea y registra cualquier consulta fuera del alcance. |
| Herramientas | `personas/tools/` | Interfaz común `Tool.run(scope, seed)`, al estilo de Zodiac con Strix y artex: valida el alcance, corre con tiempo máximo, trata la salida como dato no confiable y la normaliza a `Finding`. Las herramientas de línea de órdenes corren sin shell y sin las claves del entorno. |
| Orquestador | `personas/agents/orchestrator.py` | Corre los recolectores en paralelo, publica cada evento en un bus que el panel recibe por SSE y guarda los hallazgos. |
| Resolución | `personas/agents/resolver.py` | Claude decide si cada hallazgo es de la persona o de un homónimo, con confianza y razón. Sin LLM, usa una heurística por fuente. |
| Grafo y riesgo | `personas/graph/`, `agents/analyst.py` | Grafo NetworkX (tú → semillas → hallazgos → datos expuestos). El puntaje premia las **cadenas** peligrosas (dirección + foto, rutina + ubicaciones, RUT + dirección) y Claude lo explica. |
| Eliminación | `personas/agents/takedown.py`, `personas/legal/` | Clasifica el hallazgo (borrable, desindexable, público legítimo, cuenta propia o filtración), redacta la solicitud con plantilla legal, la envía por correo o **a Cookies Empresas**, y calcula los plazos. |

## 4. Cookies Empresas

| Capa | Módulo | Qué hace |
|---|---|---|
| Conectores | `empresas/connectors.py` | Solo lectura impuesta en el motor: SQLite con `mode=ro`, Postgres con `default_transaction_read_only=on`, MySQL con `SET SESSION TRANSACTION READ ONLY`, y CSV o Excel como archivos. Los nombres de tablas y columnas se validan antes de usarse en SQL. |
| Descubrimiento | `empresas/detectors.py`, `discovery.py` | Tres capas: reglas exactas (RUT, Luhn, correo, teléfono chileno, palabras de salud y pistas por nombre de columna), Presidio si está instalado, y Claude solo para columnas de texto libre, con las muestras enmascaradas. |
| Mapa de datos | `discovery.py` | Por tabla y columna: categorías, si son **sensibles según la Ley 21.719** (salud, vida sexual, religión, origen étnico, ideología, biométricos, menores) y cómo se detectó cada una. |
| Puntaje | `empresas/score.py` | De 0 a 100, con hallazgos (tarjetas completas, salud escondida en texto libre) y recomendaciones (enmascarar, separar sensibles, restringir acceso, retención, registro de tratamientos). |
| Remediación | `empresas/remediation.py` | Tres niveles: **sugerir** (texto), **preparar** (SQL exacto probado en una copia de la base, con filas afectadas e `integrity_check`) y **ejecutar** (solo con nombre de quien aprueba, respaldo previo y deshacer). Hoy la prueba y la ejecución funcionan con SQLite; para Postgres y MySQL se entrega el SQL para la base de staging del cliente. |
| Derechos | `empresas/rights.py` | Bandeja de solicitudes. Valida la firma, busca al titular en las columnas que el mapa marcó como correo o RUT, decide por tabla (suprimir filas, o **anonimizar el contacto** cuando hay datos de salud que la ficha clínica obliga a conservar por la Ley 20.584), prepara el SQL como acciones de remediación y redacta la respuesta con Claude. |

## 5. La conexión: de Personas a Empresas

```mermaid
sequenceDiagram
    actor T as Titular
    participant P as Cookies Personas
    participant E as Cookies Empresas (PYME)
    actor R as Encargado de datos de la PYME

    T->>P: Verifica correo / RUT (OTP, carnet + selfie, ClaveÚnica)
    P->>P: Escanea con alcance firmado y encuentra a la PYME
    T->>P: "Pedir eliminación" → "Enviar a Cookies Empresas"
    P->>E: Solicitud + titular + método de verificación + firma
    E->>E: Valida la firma (identidad verificada)
    E->>E: Agente busca al titular en el mapa de datos
    E->>E: Prepara SQL (suprimir o anonimizar) y respuesta
    R->>E: Prueba en copia, aprueba y ejecuta (con respaldo)
    E-->>T: Respuesta dentro del plazo legal
```

**Atestación.** Personas firma la solicitud con las semillas verificadas del titular y el método
de verificación (`core/attest.py`). En la demo ambos lados comparten `COOKIES_SECRET`; en
producción, Personas firma con una clave privada y cada PYME valida con la clave pública, sin
compartir secretos. Una solicitud sin firma válida queda en la bandeja como «sin verificar» y el
agente se niega a resolverla.

## 6. Núcleo común (`cookies/core/`)

| Pieza | Archivo | Uso |
|---|---|---|
| LLM | `llm.py` | Un solo cliente para todos los agentes. Claude (`claude-opus-5-5`) con salidas JSON de esquema fijo y respaldo ante rechazos; OpenAI opcional con `LLM_PROVIDER`. Si no hay clave, devuelve `None` y el agente usa su regla local. |
| Bitácora | `audit.py` | Hash encadenado SHA-256 y firma HMAC por entrada; `verify()` recorre la cadena. Nunca guarda códigos OTP, caras ni destinos de conexión. |
| Atestación | `attest.py` | Firma y verifica las solicitudes entre módulos. |
| Persistencia | `db.py` | SQLite local para la demo (semillas, escaneos, hallazgos, solicitudes, conexiones, acciones, bitácora). En producción, Postgres. |
| Validadores | `chile.py` | RUT módulo 11 y Luhn, compartidos por el carnet y el descubrimiento. |
| Panel | `web/` | HTML y JS sin frameworks: `/` (Personas, grafo en vivo con vis-network) y `/empresas`. |

## 7. Estructura del repositorio

```
cookies/
  ARCHITECTURE.md        este documento
  README.md              paso a paso
  .env.example           variables (solo ANTHROPIC_API_KEY es obligatoria)
  requirements.txt
  cookies/               paquete Python
    core/                config, db, llm, audit, attest, chile
    personas/
      identity/          semillas, verificadores, carnet, alcance firmado
      tools/             set OSINT (apis.py, clis.py, chile.py, registry.py)
      agents/            orchestrator, collectors, resolver, analyst, takedown, bus
      graph/             grafo y puntaje
      legal/             plantillas y plazos
    empresas/
      connectors.py      conectores de solo lectura
      detectors.py       reglas exactas, Presidio, enmascarado
      discovery.py       mapa de datos (con Claude para lo ambiguo)
      score.py           puntaje y recomendaciones
      remediation.py     sugerir · preparar · ejecutar
      rights.py          bandeja y agente de derechos
      service.py         conexiones registradas
      demo.py            clínica dental sintética
    api/
      main.py            app FastAPI y rutas de Personas
      oauth.py           OAuth GitHub/Google y ClaveÚnica OIDC
      empresas.py        rutas /empresas
  web/                   index.html (Personas), empresas.html, app.js, empresas.js, styles.css
  scripts/               check_llm.py, run.sh
  tests/                 test_cookies.py (Personas), test_empresas.py (Empresas y conexión)
  data/                  base local, demo y respaldos (ignorado por git)
```

## 8. Seguridad y cumplimiento

- **Contra el mal uso de Personas:** sin semillas verificadas no hay alcance, y sin alcance no hay
  consultas; cada consulta bloqueada queda en la bitácora. Nunca se obtienen ni se muestran
  contraseñas filtradas.
- **Contra el mal uso de Empresas:** la conexión es de solo lectura; los cambios pasan por prueba
  en copia, aprobación con nombre, respaldo y deshacer. El destino de la conexión no se registra
  en la bitácora.
- **Datos sensibles hacia el LLM:** las muestras de texto libre se enmascaran (RUT, correo,
  teléfono, tarjeta) antes de enviarse. Para clientes que no acepten enviar nada fuera, la
  siguiente fase es un modelo local.
- **Marco legal:** hoy rige la Ley 19.628 (art. 12, eliminación; art. 16, 2 días hábiles y habeas
  data). Desde el 15 de octubre de 2027 rige la Ley 21.719 (supresión, datos sensibles, Agencia de
  Protección de Datos). Las fichas clínicas se conservan por la Ley 20.584. Las plantillas son
  borradores y no reemplazan asesoría legal.

## 9. Límites conocidos y siguientes pasos

| Hoy | Siguiente paso |
|---|---|
| ClaveÚnica simulada (o Keycloak) | ClaveÚnica real como institución acreditada |
| Comparación facial opcional y prueba de vida de 3 cuadros | Prueba de vida real y vigencia del carnet en el Registro Civil |
| PJUD y rutificadores en modo demo | Conectores Playwright que respeten términos y límites |
| Prueba en copia y ejecución solo para SQLite | Staging automático para Postgres y MySQL |
| «Deshacer» restaura el respaldo completo de la base | Deshacer por acción con tablas de respaldo |
| Atestación con secreto compartido | Firma asimétrica y directorio de PYMES con Cookies Empresas |
| SQLite local | Postgres, multiusuario y cifrado en reposo |
