# Arquitectura de Argus

Versión 3 · 12 de diciembre de 2026 · Hackaconce, track 01 (Privacidad y datos personales)

Este documento describe cómo está construido Argus, por qué, y qué está probado y qué no. Usa el
vocabulario de [GLOSSARY.md](GLOSSARY.md). Las decisiones difíciles de revertir están en
[docs/adr/](docs/adr/), y aquí solo se resumen.

## Contenido

1. [Qué es Argus](#1-qué-es-argus)
2. [Atributos de calidad](#2-atributos-de-calidad)
3. [Contexto y contenedores](#3-contexto-y-contenedores)
4. [Módulos y sus interfaces](#4-módulos-y-sus-interfaces)
5. [Agentes: cuántos, qué hacen y qué no pueden hacer](#5-agentes)
6. [Dónde corren los agentes](#6-dónde-corren-los-agentes)
7. [Flujos](#7-flujos)
8. [Remediación en detalle](#8-remediación-en-detalle)
9. [Modelo de datos](#9-modelo-de-datos)
10. [Modelo de amenazas](#10-modelo-de-amenazas)
11. [Operación](#11-operación)
12. [Qué está probado y qué no](#12-qué-está-probado-y-qué-no)
13. [Riesgos y preguntas abiertas](#13-riesgos-y-preguntas-abiertas)
14. [Hoja de ruta](#14-hoja-de-ruta)
15. [Índice de decisiones](#15-índice-de-decisiones)

## 1. Qué es Argus

Argus tiene dos módulos que resuelven las dos mitades del mismo problema:

- **Argus Personas.** Un Titular verifica que ciertas Semillas (correo, teléfono, usuario, RUT) son
  suyas. Los agentes buscan en la web, redes, filtraciones y fuentes chilenas qué se sabe de él, lo
  ordenan en un Grafo de exposición con riesgo medido y redactan las Solicitudes de derechos para
  borrarlo. Además, **Antes de enviar** revisa un mensaje que el Titular está por mandarle a un
  chatbot: qué se puede deducir de él aunque no diga su nombre ni su RUT, a cuántas personas
  acota, y la reescritura mínima que lo vuelve a esconder en un grupo grande.
- **Argus Empresas.** Una PYME conecta su base en solo lectura. Argus construye su Mapa de datos,
  marca los Datos sensibles de la Ley 21.719, propone Acciones que se ensayan, aplican con aprobación
  y se pueden deshacer, y atiende las Solicitudes de derechos que le llegan.

La pieza que los une: **una Solicitud enviada desde Personas llega a la PYME con una Atestación
firmada de que el Titular es quien dice ser**, y el agente de la PYME la resuelve en plazo. Personas
genera la demanda (gratis para el Titular) y Empresas la atiende (de pago para la PYME).

### Datos de la demostración

Hoy Argus corre solo con datos ficticios, como exigen las bases de Hackaconce (11.1): no se
ingresan datos reales en IA de terceros ni se consultan servicios ajenos. Eso no cambia la
arquitectura de producción: las Herramientas tienen un segundo adaptador, las **fuentes
simuladas**, que responde desde **Perfiles ficticios** sin tocar la red (ADR 0011), y los roles
de modelo que tocan datos sensibles solo pueden usar un **modelo local** (ADR 0012).

Lo que Argus **no** es: un buscador de personas. Nadie puede investigar a otro, porque solo se
investigan Semillas verificadas y esa regla está en código (ADR 0001).

## 2. Atributos de calidad

Ordenados por prioridad. Cuando dos chocan, gana el de arriba.

| # | Atributo | Escenario medible | Cómo se cumple |
|---|---|---|---|
| 1 | **No dañar a terceros** | Con una Semilla no verificada, ninguna Herramienta hace una consulta de red. | Alcance firmado y `scope.require()` antes de cada consulta (ADR 0001). Prueba: `test_no_scope_without_verified_seed`, `test_scope_blocks_unverified_value`. |
| 2 | **No romper la base de la PYME** | Ninguna Acción cambia una fila sin Ensayo exitoso, aprobación con nombre y deshacer guardado. | Álgebra cerrada, Ensayo con ROLLBACK, Huella, bóveda antes del commit (ADR 0003 a 0005). |
| 3 | **Reversibilidad** | Revertir una Acción deja cada fila exactamente como estaba (tipos incluidos) sin pisar cambios posteriores. | Imágenes por fila y reversión condicional. Prueba: `test_apply_and_revert_restore_exact_values`, `test_revert_does_not_overwrite_later_changes`. |
| 4 | **Minimización** | La bitácora y el modelo nunca reciben un RUT, correo o diagnóstico completo de la PYME, y un mensaje revisado antes de enviar no se guarda. | Bitácora con identificadores y conteos; muestras enmascaradas; imágenes cifradas con vencimiento; roles sensibles solo con modelo local (ADR 0012). Prueba: `test_text_is_never_written_to_the_audit_log`, `test_sensitive_roles_never_use_the_cloud`. |
| 5 | **Trazabilidad** | Alterar o borrar una entrada de la bitácora se detecta y se sabe dónde. | Cadena SHA-256 + firma HMAC; `GET /audit` verifica. |
| 6 | **Demostrar sin datos reales ni red** | Con fuentes simuladas, ninguna Herramienta abre una conexión ni lanza un programa, y la misma Semilla da siempre los mismos Hallazgos. | Adaptador de fuentes simuladas con Perfiles ficticios (ADR 0011). Prueba: `test_simulated_sources_never_touch_network_or_processes`. |
| 7 | **Portabilidad de motor** | La misma Operación se comporta igual en SQLite, Postgres y MySQL. | SQLAlchemy Core; pruebas parametrizadas en SQLite y Postgres reales. MySQL: no medido. |

## 3. Contexto y contenedores

### Contexto

```mermaid
flowchart LR
    T(["Titular"]) -- "verifica semillas,<br/>ve su exposición,<br/>pide eliminación" --> A["Argus"]
    O(["Encargado de la PYME"]) -- "conecta su base,<br/>aprueba acciones,<br/>responde solicitudes" --> A
    A -- "consulta pública<br/>(solo semillas verificadas)" --> W[("Web, redes, HIBP,<br/>Mercado Público")]
    A -- "OIDC / OAuth / OTP" --> I[("ClaveÚnica, Google,<br/>GitHub, Resend, Twilio")]
    A -- "JSON con esquema" --> L[("Claude (Anthropic)")]
    A -- "lectura; escritura solo<br/>con credencial aparte" --> B[("Base de la PYME")]
    A -- "Solicitud de derechos" --> S(["Sitios sin Argus<br/>(correo legal)"])
```

### Contenedores (hoy, en un proceso)

```mermaid
flowchart TB
    subgraph proc["Proceso uvicorn · argus.api.main:app"]
        API["API FastAPI<br/>REST + SSE"]
        PER["argus.personas"]
        EMP["argus.empresas"]
        CORE["argus.core"]
        WEB["Panel web<br/>HTML + JS sin frameworks"]
    end
    DB[("SQLite de Argus<br/>data/argus.db")]
    KEYS[("data/keys/<br/>Ed25519 privada")]
    API --> PER & EMP
    PER & EMP --> CORE
    CORE --> DB
    CORE --> KEYS
    WEB -. fetch / EventSource .-> API
```

En producción los contenedores se separan como dice la [sección 6](#6-dónde-corren-los-agentes). El
código ya está cortado por esas costuras (ADR 0010).

## 4. Módulos y sus interfaces

Un módulo es **profundo** cuando su interfaz es pequeña comparada con lo que esconde. Esa es la
vara con que se diseñó cada uno. Una **costura** es el punto donde se puede cambiar el
comportamiento sin editar al llamador; solo existe de verdad cuando hay al menos dos adaptadores.

### 4.1 Núcleo (`argus/core`)

| Módulo | Interfaz | Qué esconde |
|---|---|---|
| `leyes` | `fundamentos(temas)`, `con_citas(schema)`, `revisar(salida, entregados)`, `cita(id)` | Corpus legal versionado y validación de citas: ningún artículo inventado llega a la persona (ADR 0018). |
| `llm` | `ask_json(system, user, schema, role=…) -> dict \| None`, `available(role)`, `describe(role)`, `policy()` | Ruteo por rol con dos niveles de modelo (fuerte: Opus 5.5 para resolución, análisis, derechos e inferencia; rápido: Sonnet 5.5 para cartas, clasificar columnas y prueba; ambos con esfuerzo medio, cambiables con `ARGUS_MODELO_<ROL>` y `ARGUS_ESFUERZO_<ROL>`). Los sensibles van al modelo local o, sin él, a Anthropic con ZDR declarada; ADR 0014), proveedor (Anthropic, OpenAI o local compatible con OpenAI), esfuerzo, respaldo del servidor, validación de la salida contra el esquema, reintento, rechazos (ADR 0012). **Costura real**: tres adaptadores. |
| `audit` | `log(actor, action, **detalle)`, `entries()`, `verify()` | Cadena de hashes, firma, orden, detección del punto de quiebre. |
| `attest` | `sign(payload) -> str`, `verify(payload, firma) -> bool`, `public_pem()` | Ed25519, forma canónica, versión, ubicación de claves (ADR 0006). |
| `chile` | `valid_rut`, `rut_dv`, `normalize_rut`, `luhn_ok` | Módulo 11 y Luhn. |
| `db` | `execute`, `one`, `all_rows`, `put_json` | SQLite con bloqueo y migraciones aditivas. |

### 4.2 Personas (`argus/personas`)

| Módulo | Interfaz | Qué esconde |
|---|---|---|
| `identity` | `add_seed(kind, value, method)`, `verify(seed_id, …)`, `verify_oauth(…)` | Métodos por tipo de Semilla, OTP con hash HMAC, desafío en bio, carnet (QR del reverso, RUN y serie), comparación facial local con prueba de vida, sin guardar el rostro. |
| `identity.scope` | `issue(seeds) -> token`, `parse(token) -> Scope`, `Scope.require(kind, value, tool)` | Firma, vencimiento, pertenencia. |
| `tools` | `REGISTRY`, `by_kind(kind)`, `Tool.run(scope, seed) -> ToolResult` | Llamadas HTTP o CLI sin shell, variables secretas fuera del entorno del proceso hijo, tiempos máximos, normalización a `Finding`. **Costura real**: 13 Herramientas, cada una con dos adaptadores de fuente (reales o simuladas, ADR 0011). |
| `tools.simulated` | `findings_for(tool, kind, value, seed_id)`, `profiles()`, `validate(perfil)` | Carga y validación de Perfiles ficticios (incorporados y de `ARGUS_PERFILES_DIR`), búsqueda por Semilla normalizada, rechazo de perfiles no ficticios o con contraseñas. |
| `preenvio` | `analyze(texto, k_objetivo, hallazgos) -> {atributos, k, nivel, reescritura}` | Detectores de atributos, tablas de población y prevalencias, inferencia con modelo local, cálculo de k, búsqueda de la reescritura de menor costo, cruce con la exposición pública (ADR 0013). |
| `agents.orchestrator` | `create_scan(scope, token)`, `run_scan(scan_id, scope)` | Paralelismo de recolectores, resolución, grafo, análisis, eventos al bus. |
| `graph` | `build(findings)`, `risk(findings) -> {score, level, cadenas}` | Pesos por dato y Cadenas de combinación. |
| `legal` | `draft(finding, to)`, `deadlines(fecha)` | Plantillas Ley 19.628 y desindexación, plazos hábiles, vigencia de la 21.719. |
| `agents.takedown` | `create(finding, to, send, empresa)` | Redacción (modelo o plantilla), envío por correo o entrega firmada a Empresas. |

### 4.3 Empresas (`argus/empresas`)

| Módulo | Interfaz | Qué esconde |
|---|---|---|
| `connectors` | `open_connector(conn) -> Connector` con `tables()`, `sample()`, `find()` | Solo lectura en tres capas, dialecto, identificadores seguros. **Costura real**: SQL y archivo. |
| `discovery` | `discover(connector) -> Mapa` | Las tres capas de ADR 0007 y el enmascarado de muestras. |
| `score` | `evaluate(mapa) -> {puntaje, recomendaciones[op]}` | Reglas de riesgo y qué Operación corresponde a cada hallazgo. |
| `remediation` | `propose`, `rehearse`, `apply`, `revert`, `get`, `list_actions` | Ver [sección 8](#8-remediación-en-detalle). Es el módulo más profundo del sistema: cuatro verbos esconden estados, motores, bloqueo, huellas, cifrado y conflictos. |
| `rights` | `receive(payload, firma, origen)`, `resolve(id, conexión)`, `close(id)` | Verificación de Atestación, búsqueda del Titular por RUT y correo, elección entre anular y suprimir (ADR 0008), carta de respuesta, plazos. |
| `service` | `add(name, type, target, write_env)`, `discover(id)`, `public(c)` | Registro de Conexiones y regeneración del plan de Acciones tras cada descubrimiento. |
| `archivos` | `store_upload`, `summary`, `steps`, `correct`, `documentation` | Archivo corregido sobre una copia en cinco formatos (CSV, Excel, SQLite, Word, PDF), Detalle de cambios sin datos completos, borrador del registro de tratamientos (ADR 0016). |
| `ejemplos` | `catalog()`, `build(id)` | Cinco archivos sintéticos para la demo. |

### 4.3b Canales (`argus/canales`)

| Módulo | Interfaz | Qué esconde |
|---|---|---|
| `chat` | `handle(sesión, texto, botón)`, `handle_file(sesión, nombre, bytes)` → `{sesion, mensajes}` | Flujo fijo por botones, palabras clave, Sesiones en memoria sin texto guardado (ADR 0015). |
| `whatsapp` | `verify_subscription`, `check_signature`, `process(payload)` | Firma de Meta, reintentos, límites de botones y listas, HMAC del número, envío real o simulado. |

### 4.4 La costura entre módulos

Personas y Empresas no se importan entre sí salvo en un punto:

```
personas.agents.takedown.to_empresa(item)
    └─▶ empresas.rights.receive(payload, attest.sign(payload), origen="argus-personas")
```

El argumento ya es un mensaje firmado y autocontenido. Cuando Empresas se despliegue como conector
en la red de la PYME, esta llamada se reemplaza por un `POST /empresas/rights` sin cambiar el
mensaje. La interfaz es la prueba: `tests/test_empresas.py::test_personas_request_reaches_empresa`.

## 5. Agentes

Argus tiene **10 roles**. Seis usan un modelo de lenguaje; cuatro son deterministas a propósito.
La regla es la de ADR 0001: **el modelo opina, el código decide los permisos.** Y la de ADR 0012:
**un rol sensible solo habla con el modelo local**.

| Rol | Módulo | Modelo | Qué decide | Qué NO puede hacer |
|---|---|---|---|---|
| Orquestador | Personas | — | Orden y paralelismo de la Tarea | Ampliar el Alcance |
| Recolectores (web, social, filtraciones, Chile) | Personas | — | Qué Herramienta corre para cada Semilla | Consultar fuera del Alcance; pedir contraseñas |
| Resolución | Personas | nube o local | Si un Hallazgo es del Titular o de un homónimo | Crear Hallazgos nuevos |
| Analista | Personas | nube o local | Explicación del riesgo y prioridades | Cambiar el puntaje (lo calcula `graph`) |
| Eliminación | Personas | nube o local | Redacción de la Solicitud | Enviar sin confirmación; cambiar plazos legales |
| Inferencia (antes de enviar) | Personas | **solo local** | Qué atributos implícitos hay en un mensaje | Cambiar k o la reescritura; aportar evidencia que no esté en el texto |
| Descubrimiento | Empresas | **solo local** | Categoría de columnas de texto libre | Ver datos sin enmascarar |
| Puntaje | Empresas | — | Puntaje y Operación recomendada | — |
| Derechos | Empresas | **solo local** | Texto de la respuesta | Elegir la Operación (la elige `rights` según ADR 0008); aprobarla |
| Remediación | Empresas | — | Nada: ejecuta lo aprobado | Ejecutar SQL libre; aplicar sin Ensayo ni aprobación |

Cada llamada al modelo pasa por `core.llm.ask_json` con un esquema JSON fijo; el código valida la
salida y, si el modelo falla o se niega, usa una heurística o una plantilla y lo deja dicho en el
resultado (`modo`). Ninguna funcionalidad depende de que el modelo responda.

## 6. Dónde corren los agentes

Detalle y alternativas en ADR 0009. Resumen:

```mermaid
flowchart LR
    subgraph gcp["Nube de Argus · southamerica-west1"]
        API2["API + panel<br/>(Cloud Run)"]
        Q["Cola de Tareas<br/>(espera saldo)"]
        subgraph job["Entorno aislado por Tarea<br/>Cloud Run Job + gVisor"]
            R["Recolectores + Herramientas<br/>Alcance firmado como única entrada"]
        end
        PG[("Postgres de Argus")]
        SM[("Secret Manager")]
    end
    subgraph pyme["Red de la PYME"]
        C["Conector Argus Empresas<br/>(Docker)"]
        DBP[("Base de la PYME")]
    end
    INET(("Internet público"))
    API2 --> Q --> job
    R -- "salida solo a internet público;<br/>rangos privados y metadatos bloqueados" --> INET
    R -- "Hallazgos" --> API2
    C -- "conexión saliente:<br/>Mapa enmascarado, estados" --> API2
    C -- "lectura · escritura con<br/>credencial local" --> DBP
    API2 --> PG
    API2 --> SM
```

- **Personas:** un Entorno aislado por Tarea, como en Zodiac, pero con la salida a red **invertida**:
  Zodiac permite solo una lista de destinos; Personas permite internet público y bloquea lo interno,
  porque su trabajo es consultar la web abierta y su riesgo es pivotar hacia adentro.
- **Empresas:** el conector vive en la red de la PYME y abre la conexión hacia Argus. La base, la
  Credencial de escritura y las Imágenes previas nunca salen de esa red. Para PYMES sin servidor
  (CSV/Excel), una VM efímera en Santiago que se destruye al terminar.
- **Coordinación, igual que Zodiac:** cada Tarea tiene **Presupuesto** (tiempo, gasto en modelo,
  número de Relevos), un **Punto de control** después de cada Herramienta (el `ToolResult` ya es la
  unidad), clave de idempotencia por llamada y frenos globales. Si no hay saldo, la Tarea espera en
  la cola.
- **Modelo local:** en el MacBook, LM Studio sirve el modelo para los roles sensibles. En
  producción, ese papel lo cumple un modelo abierto dentro del conector de la PYME (Empresas) o en
  el propio dispositivo del Titular (Antes de enviar, desde la extensión).
- **Hoy (demo):** todo corre en un proceso en el MacBook. Los recolectores ya corren en paralelo con
  `asyncio`, cada Herramienta con su tiempo máximo, y los eventos salen por SSE.

## 7. Flujos

### 7.1 Investigación de Personas

```mermaid
sequenceDiagram
    actor T as Titular
    participant API
    participant ID as identity
    participant O as Orquestador
    participant H as Herramientas
    participant LLM as Claude
    T->>API: POST /identity/seeds (correo)
    API->>ID: add_seed → código OTP (hash HMAC)
    T->>API: POST /identity/verify (código)
    API->>ID: verify → Semilla verificada
    T->>API: POST /scans
    API->>ID: scope.issue(semillas verificadas) → token firmado 2 h
    API->>O: run_scan (en segundo plano)
    T->>API: GET /scans/{id}/stream (SSE)
    par 4 recolectores
        O->>H: Tool.run → scope.require() → consulta
        H-->>O: Hallazgos normalizados
    end
    O->>LLM: resolución (¿eres tú?)
    O->>O: grafo + puntaje (determinista)
    O->>LLM: analista (explicación)
    O-->>T: eventos: herramienta, hallazgo, riesgo, fin
```

### 7.2 De Personas a Empresas

```mermaid
sequenceDiagram
    actor T as Titular
    participant P as Personas
    participant E as Empresas
    participant R as Agente de derechos
    actor O as Encargado PYME
    T->>P: POST /findings/{id}/takedown {empresa: true}
    P->>P: payload = titular + semillas verificadas + método
    P->>E: rights.receive(payload, Ed25519(payload))
    E->>E: attest.verify → identidad_verificada = true
    O->>E: POST /empresas/rights/{id}/resolve
    E->>R: buscar por RUT y correo en el Mapa de datos
    R-->>E: filas encontradas
    E->>E: tabla con salud → anular contacto (Ley 20.584)<br/>sin datos sensibles → suprimir
    E->>R: carta de respuesta (modelo o plantilla)
    O->>E: ensayar → aplicar (con nombre)
    E-->>O: solicitud cerrada en plazo
```

## 8. Remediación en detalle

### 8.1 Estados de una Acción

```mermaid
stateDiagram-v2
    [*] --> sugerencia: sin Operación
    [*] --> propuesta: con Operación
    propuesta --> ensayada: Ensayo ok
    propuesta --> ensayo_fallido: Ensayo falla
    ensayo_fallido --> ensayada: re-ensayo ok
    ensayada --> ensayada: re-ensayo
    ensayada --> propuesta: Huella no coincide al aplicar
    ensayada --> aplicada: aprobación con nombre
    aplicada --> revertida: sin Conflictos
    aplicada --> revertida_con_conflictos: alguna fila cambió
    sugerencia --> [*]
```

Las transiciones las impone `remediation/__init__.py`; ningún endpoint puede saltarse un estado.

### 8.2 Ensayo, aplicación y reversión

```mermaid
sequenceDiagram
    participant F as remediation
    participant C as credentials
    participant EN as Engine
    participant DB as Base PYME
    participant V as Bóveda
    participant A as Bitácora
    F->>C: write_url(conexión) — lee ARGUS_WRITE_X del entorno
    Note over F,DB: ENSAYO
    F->>EN: rehearse(op)
    EN->>DB: BEGIN · validar · SELECT filas · mutar · chequeos FK
    EN->>DB: ROLLBACK (siempre)
    EN-->>F: filas, Huella, SQL legible
    F->>A: accion.ensayada (filas, método)
    Note over F,DB: APLICACIÓN
    F->>EN: apply(op, huella, on_images)
    EN->>DB: BEGIN · SELECT … FOR UPDATE
    EN->>EN: ¿Huella igual? si no → StaleRehearsal
    EN->>DB: mutar · ¿filas == esperadas?
    EN->>V: put(imágenes previa y posterior) cifradas AES-GCM
    EN->>DB: COMMIT
    F->>A: accion.aplicada (aprobada_por, filas, huella del cifrado)
    Note over F,DB: REVERSIÓN
    F->>V: get → descifra
    F->>EN: revert(op, previa, posterior)
    EN->>DB: UPDATE … WHERE pk AND col IS NOT DISTINCT FROM posterior
    EN-->>F: restauradas, Conflictos
    F->>A: accion.revertida (filas, conflictos)
```

### 8.3 Las cuatro Operaciones

| Operación | Ejemplo | Validación previa | Inversa |
|---|---|---|---|
| enmascarar | tarjetas a `**** 1111` | columna de texto; idempotente (no re-enmascara) | valor previo |
| anular | correo y teléfono de un Titular a NULL | columnas admiten nulos | valor previo |
| suprimir | borrar las filas de un Titular en `agenda` | sin `ON DELETE CASCADE/SET NULL` hacia la tabla | reinsertar fila completa |
| mover | `atenciones.observaciones` a `atenciones_observaciones_restringido` | la tabla destino no existe | restaurar y eliminar tabla destino |

Toda Operación exige clave primaria en la tabla (sin ella no hay deshacer fila por fila: queda como
Sugerencia).

### 8.4 Por motor

| Motor | Ensayo | Aplicación | Estado de las pruebas |
|---|---|---|---|
| SQLite | transacción con `BEGIN` explícito + `ROLLBACK`, `foreign_key_check` | transacción | **medido** |
| Postgres | transacción + `ROLLBACK` (DDL transaccional, FK inmediatas) | `FOR UPDATE` + transacción | **medido** contra Postgres 16 real |
| MySQL | DML: transacción InnoDB + `ROLLBACK`. DDL (mover): base sombra efímera | DDL de la tabla destino primero (MySQL lo confirma solo), luego DML en transacción | **no medido** |

## 9. Modelo de datos

Base de Argus (SQLite en la demo; Postgres en producción). Los objetos de dominio se guardan como
JSON en una columna `data`, con las columnas de búsqueda aparte.

```mermaid
erDiagram
    seeds ||--o{ findings : "origina"
    scans ||--o{ findings : "produce"
    findings ||--o{ takedowns : "motiva"
    emp_connections ||--o{ emp_actions : "tiene"
    emp_rights }o--o{ emp_actions : "genera"
    emp_actions ||--o| emp_undo : "puede revertirse con"
    seeds { text id PK  text kind  text value  bool verified  text method }
    scans { text id PK  text status  text scope }
    findings { text id PK  text scan_id  json data }
    takedowns { text id PK  json data }
    emp_connections { text id PK  json data  text write_env }
    emp_actions { text id PK  text connection_id  json data }
    emp_rights { text id PK  json data }
    emp_undo { text action_id PK  blob nonce  blob blob  text digest  int rows  text expires_at }
    audit { int seq PK  text ts  text actor  text action  json detail  text prev_hash  text hash  text signature }
```

Qué **no** se guarda: contraseñas filtradas, rostros ni fotos del carnet, códigos OTP en claro,
Credenciales de escritura, Imágenes previas sin cifrar.

### 7.3 Antes de enviar

```mermaid
sequenceDiagram
    actor T as Titular
    participant API
    participant D as detectores (reglas)
    participant L as modelo local (rol inferencia)
    participant K as cálculo de k
    T->>API: POST /preenvio/analizar {texto, scan_id?}
    API->>D: comuna, ocupación, sexo, edad, salud, origen, familia, lugar de trabajo
    API->>L: atributos implícitos (solo si hay modelo local)
    L-->>API: evidencia literal + generalización (lo inventado se descarta)
    API->>API: cruce con los Hallazgos del Titular (¿ya es público?)
    API->>K: k = población × Π p
    K-->>API: nivel y reescritura de menor costo con k ≥ objetivo
    API-->>T: atributos, k, advertencias, versión más segura
    Note over API: el texto no se guarda; la bitácora solo registra conteos
```

Ejemplo (perfil ficticio): «Soy enfermera en Talcahuano, tengo 34 años y hace poco me
diagnosticaron VIH» calza con **menos de una persona** (k ≈ 0,01). La reescritura de menor costo
es «Soy trabajadora del área de salud, tengo treinta y tantos años y hace poco me diagnosticaron
VIH» (k ≈ 150): conserva la pregunta y deja la salud intacta.

## 10. Modelo de amenazas

| Amenaza | Vector | Control | Residual |
|---|---|---|---|
| Usar Argus para acosar a otra persona | Agregar el correo de la víctima como Semilla | Solo Semillas verificadas; Alcance firmado; prueba que lo intenta | Un Titular puede verificar un correo que controla pero no es «suyo» (cuenta compartida) |
| Suplantar a un Titular ante una PYME | Mandar una Solicitud falsa | Atestación Ed25519; sin firma válida el agente no busca filas | Robo de la clave privada de Personas → rotación (hoja de ruta) |
| Inyección de instrucciones | Texto en una bio, página o celda | El modelo no tiene permisos; salida con esquema; reglas en código | Un análisis puede salir sesgado; nunca una acción |
| Dependencia OSINT comprometida | Holehe, Maigret, etc. | Sin shell, sin secretos en el entorno del hijo, tiempos máximos; en producción, Entorno aislado efímero con salida a red solo pública | Puede ver las Semillas de esa Tarea |
| Pivotar a la red interna (SSRF) | URL de bio apuntando a 169.254.169.254 | En producción: bloqueo de rangos privados y metadatos en el Entorno aislado | **En la demo local no hay bloqueo de rangos privados** |
| Romper la base de la PYME | Bug o Acción errónea | Álgebra cerrada, Ensayo, Huella, aprobación, deshacer | Operaciones mal elegidas por una persona |
| Fuga de datos de la PYME vía Argus | Robo de la base de Argus | Credencial de escritura no se guarda; Imágenes cifradas con vencimiento; bitácora sin PII; en producción el conector deja todo en la red de la PYME | En la demo, Imágenes y clave en el mismo disco |
| Alterar la bitácora | Borrar la entrada de una aplicación | Cadena + firma; `verify()` dice dónde se rompe | Quien tenga `ARGUS_SECRET` puede reescribir la cadena entera; anclaje externo en la hoja de ruta |
| Fuerza bruta de OTP | Probar códigos | Hash HMAC, vencimiento 10 min | Falta límite de intentos por Semilla (hoja de ruta) |
| Un dato sensible sale a un modelo en la nube | Mensaje con diagnóstico, muestra de una ficha | Roles sensibles solo con modelo local; sin él, reglas (ADR 0012) | Un rol mal clasificado como no sensible; la tabla de roles se revisa en cada ADR |
| Datos reales en la demo | Perfiles cargados por error | `ficticio: true` obligatorio; sin contraseñas; fuentes simuladas sin red (ADR 0011) | Un perfil marcado ficticio que en verdad no lo es |
| Falsa tranquilidad en Antes de enviar | Atributo que las reglas no conocen | Modelo local para lo implícito; supuestos visibles; k como orden de magnitud | Sin modelo local, lo implícito no se detecta |

## 11. Operación

| Variable | Para qué | Obligatoria |
|---|---|---|
| `ANTHROPIC_API_KEY` | Roles no sensibles en la nube | No (sin ella, heurísticas y plantillas) |
| `LLM_PROVIDER` | Proveedor de los roles no sensibles: `anthropic`, `openai` o `local` | No (`anthropic`) |
| `LOCAL_LLM_URL`, `LOCAL_LLM_MODEL` | Modelo local compatible con OpenAI (LM Studio: `http://localhost:1234/v1`) | Para los roles sensibles; sin él usan reglas |
| `ARGUS_LLM_SOLO_LOCAL` | Todos los roles al modelo local | No (`false`) |
| `ANTHROPIC_MODEL`, `ANTHROPIC_MODEL_RAPIDO` | Modelo fuerte y rápido (`claude-opus-5-5`, `claude-sonnet-5-5`) | No |
| `ARGUS_MODELO_<ROL>`, `ARGUS_ESFUERZO_<ROL>` | Modelo o esfuerzo de un rol puntual | No |
| `ARGUS_PRESUPUESTO_S`, `ARGUS_PRESUPUESTO_HERRAMIENTAS`, `ARGUS_PRESUPUESTO_LLM` | Presupuesto de cada Tarea: 180 s, 40 herramientas, 4 llamadas al modelo (ADR 0017) | No |
| `ARGUS_ANTHROPIC_ZDR` | La organización declara retención cero con Anthropic (ADR 0014) | No (`false`) |
| `WHATSAPP_*` | Verificación, firma y envío del Bot por WhatsApp (ADR 0015) | No (sin ellas, envío simulado) |
| `ARGUS_FUENTES` | `simuladas` (perfiles ficticios, sin red) o `reales` | No (sigue a `DEMO_MODE`) |
| `ARGUS_PERFILES_DIR` | Carpeta con los perfiles ficticios de la organización | No |
| `ARGUS_PREENVIO_K` | Tamaño mínimo de grupo aceptable en Antes de enviar | No (50) |
| `ARGUS_SECRET` | Firma de Alcance, bitácora y OTP | En producción sí; en la demo se genera por arranque |
| `ARGUS_UNDO_KEY` | Clave de la Bóveda de deshacer (64 hex) | En producción sí; en la demo se deriva de `ARGUS_SECRET` con aviso |
| `ARGUS_UNDO_RETENTION_DAYS` | Vencimiento de las Imágenes (30 por defecto) | No |
| `ARGUS_PERSONAS_PUBLIC_KEY` | Ruta al PEM público de Personas, en la PYME | Solo si Personas corre en otro servidor |
| `ARGUS_WRITE_<NOMBRE>` | Credencial de escritura de una Conexión | Solo para aplicar en Postgres o MySQL |

- **Arranque:** borra Imágenes vencidas y lo registra en la bitácora.
- **Verificación de la bitácora:** `GET /audit` devuelve `{ok, entries, broken_at}`.
- **Clave de atestación:** se crea en `data/keys/` con permisos 0600 la primera vez. Respaldarla:
  perderla obliga a que cada PYME fije una clave nueva.
- **Credencial de escritura recomendada (Postgres):**

  ```sql
  CREATE ROLE argus_escritura LOGIN PASSWORD '…';
  GRANT SELECT, UPDATE, DELETE, INSERT ON pacientes, agenda, pagos TO argus_escritura;
  GRANT CREATE ON SCHEMA public TO argus_escritura;  -- solo si se usará «mover»
  ```

## 12. Qué está probado y qué no

`pytest` corre 96 pruebas. Con `ARGUS_TEST_PG_URL` apuntando a un Postgres, las de remediación corren
también contra él.

| Afirmación | Prueba | Estado |
|---|---|---|
| Una Semilla no verificada no se investiga | `test_no_scope_without_verified_seed`, `test_scope_blocks_unverified_value` | medido |
| Una filtración nunca muestra contraseñas | `test_breach_never_shows_passwords` | medido |
| Alterar la bitácora se detecta | `test_audit_chain_detects_tampering` | medido |
| El Ensayo no cambia la base | `test_rehearsal_never_changes_data` | medido (SQLite, Postgres) |
| Aplicar y revertir restaura valores y tipos exactos | `test_apply_and_revert_restore_exact_values` | medido (SQLite, Postgres) |
| La bóveda cifra y la bitácora no tiene PII | idem | medido |
| Si las filas cambian tras el Ensayo, no se aplica | `test_stale_rehearsal_is_rejected` | medido |
| La reversión no pisa cambios posteriores | `test_revert_does_not_overwrite_later_changes` | medido |
| «mover» se ensaya sin dejar la tabla y se revierte | `test_move_creates_restricted_table_and_revert_drops_it` | medido |
| Suprimir con cascada se rechaza | `test_delete_refused_when_children_cascade` | medido |
| Violación de FK se detecta en el Ensayo | `test_rehearsal_catches_foreign_key_violation` | medido (solo Postgres) |
| Una Atestación alterada se rechaza | `test_rights_requires_valid_signature` | medido |
| Personas → Empresas de punta a punta | `test_personas_request_reaches_empresa` | medido |
| Tabla sin clave primaria se rechaza | `test_tables_without_primary_key_are_refused` | medido |
| Sin Credencial de escritura no se ensaya en Postgres | `test_write_credential_is_required` | medido |
| Las Imágenes vencidas se borran | `test_vault_purges_expired` | medido |
| Fuentes simuladas no abren red ni procesos | `test_simulated_sources_never_touch_network_or_processes` | medido |
| Fuentes simuladas son deterministas y no inventan | `test_simulated_sources_are_deterministic`, `test_unknown_seed_gets_nothing_not_invented_data` | medido |
| Modo real sin clave omite, no inventa | `test_real_mode_without_keys_omits_instead_of_inventing` | medido |
| Perfiles no ficticios o con contraseñas se rechazan | `test_profile_loader_rejects_non_fictitious_and_passwords` | medido |
| Roles sensibles nunca usan la nube | `test_sensitive_roles_never_use_the_cloud`, `test_implicit_attributes_come_only_from_local_model` | medido |
| Salida local que no cumple el esquema se rechaza | `test_local_output_must_match_schema` | medido (servidor simulado) |
| Antes de enviar detecta comuna, ocupación, sexo, edad y salud | `test_detects_context_attributes_without_name_or_rut` | medido |
| La reescritura alcanza k y es la de menor costo | `test_minimal_rewrite_reaches_target_and_keeps_the_question`, `test_rewrite_is_minimal_cost` | medido |
| El mensaje no queda en la bitácora | `test_text_is_never_written_to_the_audit_log` | medido |
| Sin modelo local, un rol sensible va a Anthropic solo con ZDR declarada, nunca a otro proveedor | `test_sensitive_roles_go_to_anthropic_only_with_declared_zdr`, `test_local_model_wins_over_zdr_and_solo_local_wins_over_everything` | medido |
| Una búsqueda se corta por tiempo o por tope de herramientas y entrega lo parcial | `test_time_budget_cuts_a_slow_search`, `test_tool_cap_cuts_cleanly_and_keeps_partial_results` | medido |
| El modelo recibe el tiempo que le queda y el catálogo de herramientas | `test_model_gets_remaining_time_and_tool_catalog` | medido (modelo simulado) |
| Un nombre que no está en los perfiles no devuelve nada inventado | `test_unknown_name_finds_nothing_and_invents_nothing` | medido |
| Ninguna cita legal inventada o no entregada en el prompt llega a la persona | `test_invented_or_not_given_citations_are_dropped`, `test_takedown_prompt_carries_law_and_output_is_validated` | medido (modelo simulado) |
| Todo artículo citado por el código existe en el corpus | `test_every_id_used_in_code_exists` | medido |
| Extractos legales contra el texto oficial de BCN | — | **no medido** (BCN no respondió desde la nube; fuentes: Diario Oficial, Justia, iura.cl) |
| Cada rol usa su modelo (Opus o Sonnet) y esfuerzo, cambiables por rol | `test_each_role_gets_its_model_and_effort` | medido (cliente simulado) |
| Cada formato se corrige sobre una copia y el original no cambia | `test_each_example_is_analyzed_and_corrected_on_a_copy` | medido (5 formatos) |
| El Detalle de cambios no muestra RUT ni tarjetas completas | idem | medido |
| Las descargas no salen de su carpeta | `test_download_refuses_traversal_and_unknown` | medido |
| El Bot recorre ejemplo → pasos → archivo corregido → documentación | `test_menu_example_steps_correct_and_documents` | medido |
| «Revisar un mensaje» no guarda el texto ni lo escribe en la bitácora | `test_review_mode_analyzes_and_never_stores_the_text` | medido |
| El webhook rechaza firmas inválidas y sin secreto solo acepta en demo | `test_whatsapp_signature_is_required_when_secret_is_set`, `test_whatsapp_without_secret_only_in_demo` | medido |
| Envío real por la Graph API de WhatsApp | — | **no medido** (no hay número de WhatsApp Business en la demo) |
| LM Studio real con un modelo de 9B | — | **no medido** aquí (no hay LM Studio en la nube); se prueba con `scripts/check_llm.py` en el Mac |
| Calidad de las fracciones de población | — | **aproximadas** (Censo 2017, ENS 2016-2017, ENE); falta validar con series oficiales |
| Base sombra de MySQL | — | **no medido** |
| Entorno aislado y bloqueo de red interna | — | **no medido** (no existe aún, es diseño) |
| Comparación facial del carnet | — | **no medido** (depende de `face_recognition` instalado) |

## 13. Riesgos y preguntas abiertas

Preguntas que el diseño todavía no responde y que hay que decidir con la PYME o con un abogado:

1. ¿Quién es responsable si una Acción aprobada borra algo que la PYME debía conservar? Hoy la
   aprobación con nombre traslada la decisión, pero no hay contrato que lo diga.
2. ¿La Atestación de Personas basta para que la PYME cumpla su deber de verificar identidad bajo la
   21.719, o es solo un indicio? Si es lo primero, es el argumento comercial principal.
3. Las Imágenes previas son un tratamiento de datos en sí mismo. ¿30 días es el plazo correcto, y
   quién es el responsable de ese tratamiento: la PYME o Argus?
4. ¿Cuál es la base de licitud de Personas para consultar fuentes públicas sobre el Titular? Hoy es
   su solicitud expresa; hay que redactarla como tal en los términos de uso.
5. Un correo compartido (familia, empresa) verificado por uno de sus usuarios: ¿se investiga?
6. Para mover datos clínicos a una tabla restringida, ¿la PYME tiene cómo restringir el acceso a esa
   tabla, o solo se cambia el lugar del problema?

## 14. Hoja de ruta

En forma de cortes verticales: cada uno atraviesa todas las capas y se puede demostrar solo.
«Bloquea» indica qué debe estar antes.

| # | Corte | Criterio que puede fallar | Bloquea |
|---|---|---|---|
| 1 | Medir la base sombra de MySQL | La suite de remediación pasa contra MySQL 8 en la CI | — |
| 2 | Límite de intentos OTP y de Semillas por Titular | El 6.º intento falla con 429 y queda en la bitácora | — |
| 3 | Guardia de red en Herramientas (también local) | Una bio que apunta a `169.254.169.254` o a `10.0.0.0/8` no se consulta | — |
| 4 | Entorno aislado de Personas en Cloud Run Jobs | Una Tarea corre en su contenedor y la sonda de aislamiento (de Zodiac) falla al alcanzar la red interna | 3 |
| 5 | Presupuesto y Puntos de control por Tarea | Una Tarea cortada a mitad se retoma sin repetir Herramientas ya hechas | 4 |
| 6 | Conector de Empresas en Docker con conexión saliente | La base de demo se descubre y remedia sin abrir puertos en la red de la PYME | 1 |
| 7 | Clave de deshacer en gestor de secretos y rotación | Rotar `ARGUS_UNDO_KEY` deja revertibles las Acciones aplicadas antes | 6 |
| 8 | Rotación de la clave de Atestación | Una PYME acepta firmas de la clave nueva y de la anterior durante la transición | — |
| 9 | Anclaje externo de la bitácora | El hash de cabeza se publica cada hora; reescribir la cadena se detecta aunque se tenga `ARGUS_SECRET` | — |
| 11 | Extensión de navegador «Antes de enviar» | Al escribir en un chatbot, la extensión llama a la API local y muestra k antes de que la persona presione Enviar | — |
| 12 | Fracciones oficiales y Censo 2024 | Las tablas de población y prevalencia citan su serie oficial y año; una prueba falla si falta la fuente | — |
| 13 | Medir el modelo local | Con 30 mensajes ficticios etiquetados, la inferencia local encuentra al menos 80 % de los atributos implícitos | — |
| 14 | Sesiones del Bot en la base | Reiniciar el servidor no pierde la conversación de WhatsApp; dos procesos atienden la misma Sesión | — |
| 15 | Número de WhatsApp Business de prueba | Un mensaje real desde un teléfono recorre el flujo y recibe el Archivo corregido | 14 |
| 10 | ClaveÚnica real | Un Titular verifica su RUT con ClaveÚnica productiva | convenio con el Estado |

## 15. Índice de decisiones

| ADR | Decisión |
|---|---|
| [0001](docs/adr/0001-reglas-duras-en-codigo-no-en-prompts.md) | Las reglas duras viven en código, no en el prompt |
| [0002](docs/adr/0002-conexion-de-lectura-y-credencial-de-escritura-aparte.md) | Conexión de solo lectura; credencial de escritura aparte que no se guarda |
| [0003](docs/adr/0003-algebra-cerrada-de-operaciones.md) | Cuatro Operaciones con inversa, no SQL libre |
| [0004](docs/adr/0004-ensayo-con-rollback-y-base-sombra.md) | Ensayo con ROLLBACK; base sombra para estructura en MySQL |
| [0005](docs/adr/0005-deshacer-granular-cifrado-y-condicional.md) | Deshacer por fila, cifrado, condicional y con vencimiento |
| [0006](docs/adr/0006-atestacion-ed25519-entre-modulos.md) | Atestación Ed25519 entre módulos |
| [0007](docs/adr/0007-descubrimiento-en-capas.md) | Descubrimiento en capas, el modelo al final y enmascarado |
| [0008](docs/adr/0008-registros-clinicos-se-anulan-no-se-suprimen.md) | Los registros clínicos se anulan, no se suprimen |
| [0009](docs/adr/0009-donde-corren-los-agentes.md) | Personas en Entorno aislado por Tarea; Empresas dentro de la red de la PYME |
| [0010](docs/adr/0010-monolito-modular.md) | Monolito modular con dos contextos y un núcleo |
| [0011](docs/adr/0011-fuentes-simuladas-como-adaptador.md) | Fuentes simuladas como adaptador de primera clase, con Perfiles ficticios |
| [0012](docs/adr/0012-modelo-local-y-ruteo-por-rol.md) | Modelo local y ruteo por rol: lo sensible no sale del equipo |
| [0013](docs/adr/0013-antes-de-enviar.md) | Antes de enviar: anonimato estimado y reescritura mínima |
| [0014](docs/adr/0014-datos-sensibles-solo-local-o-zdr.md) | Datos sensibles: modelo local o nube con retención cero declarada |
| [0015](docs/adr/0015-bot-con-motor-unico-y-adaptadores.md) | Bot: un motor de chat determinista y un adaptador por canal |
| [0016](docs/adr/0016-archivo-corregido-sobre-copia.md) | Archivo corregido: siempre sobre una copia, con el detalle de cada cambio |
| [0017](docs/adr/0017-presupuesto-por-tarea.md) | Presupuesto por Tarea: tiempo total, topes de llamadas y corte limpio |
| [0018](docs/adr/0018-fundamentos-legales-citables.md) | Fundamentos legales: corpus versionado y citas validadas por código |
