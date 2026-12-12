# Glosario de Argus

Lenguaje del dominio. Código, documentos, interfaz y conversaciones usan **solo** estos términos.
Aquí no hay detalles de implementación: si un término necesita una tabla o una clase para
explicarse, la definición está mal.

## Común

**Titular**
La persona natural a quien se refieren los datos. En Personas es quien usa Argus; en Empresas es
un cliente, paciente o trabajador de la PYME.
_Evitar:_ usuario (ambiguo: también lo es quien opera el panel de la PYME).

**Bitácora**
Registro encadenado de todo lo que Argus decide o hace. Cada entrada sella a la anterior, así que
borrar o alterar una rompe la cadena y se nota. No contiene datos personales: guarda identificadores,
tipos y conteos.
_Evitar:_ log, historial.

**Atestación**
Firma con la que Argus Personas certifica que una Solicitud de derechos viene de un Titular cuya
identidad se verificó. La PYME la comprueba con la clave pública de Personas, sin tener que
confiar en el canal por el que llegó.

**Solicitud de derechos**
Pedido de un Titular a quien trata sus datos: acceso, rectificación, supresión, oposición o
bloqueo (Ley 19.628 hoy; Ley 21.719 desde el 15-oct-2027). Tiene plazo legal.
_Evitar:_ takedown (solo en conversación interna), reclamo.

**Dato sensible**
Categoría que la Ley 21.719 protege con más exigencia: salud, datos biométricos, origen étnico,
vida sexual, opiniones políticas o religiosas, entre otras. Los datos financieros (tarjetas,
cuentas) no son sensibles en la ley, pero Argus los trata con el mismo cuidado operativo.

**Fundamento legal**
Un artículo de ley chilena del corpus de Argus, con id estable (`L19628-A12`), extracto literal,
resumen y fuente. Los agentes solo pueden citar Fundamentos que se les entregaron; el código
descarta el resto (ADR 0018).
_Evitar:_ «cita» para un artículo que el modelo menciona sin id validado.

## Argus Personas

**Semilla**
Un dato propio del Titular que sirve de punto de partida para buscar: correo, teléfono, nombre
de usuario, nombre o RUT.

**Semilla verificada**
Semilla cuya pertenencia al Titular quedó probada con un método aceptado para su tipo (código al
correo, OAuth, código en la bio, carnet con selfie, ClaveÚnica). Solo las Semillas verificadas se
investigan.

**Alcance**
El conjunto firmado y con vencimiento de Semillas verificadas que una Tarea puede investigar. Ninguna
Herramienta consulta nada que esté fuera del Alcance.

**Herramienta**
Una capacidad concreta de búsqueda (un buscador web, Gravatar, Holehe, Maigret, HIBP…). Recibe una
Semilla dentro del Alcance y devuelve Hallazgos normalizados.

**Hallazgo**
Un dato del Titular encontrado en una fuente pública, con su origen, su evidencia y su nivel de
riesgo. Nunca incluye contraseñas filtradas: de una filtración solo se informa que existió y qué
tipos de datos expuso.

**Grafo de exposición**
Cómo se conectan los Hallazgos entre sí. El riesgo sale de las **Cadenas**: combinaciones que,
juntas, permiten algo que por separado no (por ejemplo, RUT + domicilio + correo).

**Fuentes simuladas**
El modo en que las Herramientas responden desde Perfiles ficticios, sin red ni programas
externos. Es el modo de la demostración. Lo opuesto son las **fuentes reales**.

**Perfil ficticio**
Una persona inventada con sus Semillas, los Hallazgos que cada Herramienta encontraría y mensajes
de ejemplo. Debe declararse ficticio y no lleva contraseñas.

## Antes de enviar

**Atributo deducible**
Algo que un mensaje revela sobre su autor sin nombrarlo: comuna, ocupación, edad, salud, origen,
familia, lugar de trabajo, o el sexo que delata un femenino gramatical.
_Evitar:_ cuasi-identificador (correcto, pero nadie fuera del área lo entiende).

**Anonimato estimado (k)**
Cuántas personas en Chile calzarían con todos los Atributos deducibles de un mensaje. Menos de 5
es crítico. Es un orden de magnitud, no una probabilidad exacta.

**Generalización**
Reemplazar un Atributo por uno más amplio: Talcahuano → Región del Biobío; enfermera →
trabajadora del área de salud.

**Reescritura mínima**
La combinación de Generalizaciones que menos cambia el mensaje y deja k sobre el umbral.

**Ya público**
Un Atributo deducible que además aparece en los Hallazgos del Titular: se puede cruzar.

## Modelos

**Rol de modelo**
Para qué se usa un modelo de lenguaje (resolución, analista, eliminación, inferencia,
descubrimiento, derechos). Cada rol es **sensible** o no.

**Modelo local**
Un modelo que corre en el equipo (LM Studio, Ollama). Es el primero que atiende roles sensibles.

**Modelo ZDR**
Un modelo en la nube con retención cero (Zero Data Retention) **declarada** por la organización en
su acuerdo con el proveedor. Hoy solo Anthropic. Atiende roles sensibles cuando no hay Modelo local
(ADR 0014).
_Evitar:_ llamar «local» a un Modelo ZDR: los datos sí salen del equipo, aunque no se retengan.

## Argus Empresas

**Conexión**
El acceso de Argus a una base o archivo de la PYME. Siempre es de solo lectura.

**Credencial de escritura**
Un permiso aparte, acotado y opcional, que la PYME entrega solo para aplicar Acciones aprobadas.
Argus guarda el nombre de dónde encontrarla, nunca la credencial misma.

**Mapa de datos**
Qué datos personales guarda la PYME, en qué tablas y columnas, de qué categoría y con qué
sensibilidad. Se obtiene por Descubrimiento.

**Descubrimiento**
El proceso que construye el Mapa de datos: primero reglas exactas, luego reconocimiento de
entidades y al final el modelo de lenguaje para lo ambiguo, siempre sobre muestras enmascaradas.

**Operación**
Un cambio concreto y acotado sobre los datos, de un tipo cerrado: **enmascarar**, **anular**,
**suprimir** o **mover**. No existe una Operación de «SQL libre».

**Acción**
Una Operación propuesta, con su motivo, su origen y su ciclo de vida: propuesta, ensayada,
aplicada, revertida. Una Acción sin Operación es una **Sugerencia**: un consejo que alguien debe
ejecutar fuera de Argus (por ejemplo, restringir accesos).

**Ensayo**
Ejecutar una Operación sin que la base cambie, para saber cuántas filas toca y si viola alguna
restricción. Una Acción no se aplica sin un Ensayo exitoso.

**Huella**
Resumen de las filas que el Ensayo tocó (solo en remediación; no confundir con el Anonimato estimado). Al aplicar se recalcula: si las filas cambiaron desde el
Ensayo, la Huella no coincide y hay que ensayar de nuevo.

**Aplicación**
Ejecutar una Operación ensayada, con nombre de quien la aprobó, de forma que pueda deshacerse.

**Imagen previa / Imagen posterior**
Copia de las filas tocadas, tal como estaban antes y tal como quedaron después de la Aplicación.

**Bóveda de deshacer**
Donde se guardan cifradas las Imágenes de cada Acción aplicada, con un plazo de retención. Al
vencer, la Acción deja de poder revertirse.

**Reversión**
Volver cada fila tocada a su Imagen previa, **solo si sigue igual a su Imagen posterior**.

**Conflicto**
Una fila que alguien cambió después de la Aplicación. La Reversión no la pisa: la informa.

**Archivo corregido**
Una copia del archivo subido (planilla, base SQLite o documento) con los datos sensibles
enmascarados, entregada junto al **Detalle de cambios**. El original nunca cambia (ADR 0016).

**Detalle de cambios**
La lista de cada cambio hecho en un Archivo corregido: dónde, columna, antes, después y motivo.
El «antes» nunca muestra el dato completo.

## Canales

**Bot**
El asistente por mensajes de Argus Empresas. Recorre un flujo fijo con botones; no conversa con un
modelo de lenguaje (ADR 0015).

**Canal**
Por dónde llega la persona al Bot: el panel web (`/chat`) o WhatsApp (`/whatsapp/webhook`). Todos
usan el mismo motor.

**Sesión**
Una conversación con el Bot. Guarda la Conexión analizada, el modo y la hora; nunca el texto que la
persona escribe. En WhatsApp se identifica con un HMAC del número, no con el número.

## Ejecución de agentes

**Agente**
Un rol con una tarea acotada que puede usar el modelo de lenguaje. Opina y redacta; no decide
permisos.

**Tarea**
Una unidad de trabajo con principio y fin: una investigación de Personas para un Alcance, o un
Descubrimiento de Empresas para una Conexión.
_Evitar:_ job, escaneo (en documentos nuevos; la API todavía dice `scan`).

**Entorno aislado**
Donde corre una Tarea, creado para ella y destruido al terminar, con salida a red controlada.

**Presupuesto**
Lo máximo que una Tarea puede gastar: tiempo total, llamadas a Herramientas y llamadas al modelo
(y, cuando existan, Relevos). Al agotarse hay **corte**: la Tarea termina con resultados parciales
y lo informa (ADR 0017).

**Punto de control**
Estado guardado de una Tarea desde el que otro Relevo puede continuar sin repetir trabajo.

**Relevo**
Un tramo de ejecución de una Tarea entre dos Puntos de control.

## Relaciones

- Un **Titular** tiene muchas **Semillas**; un **Alcance** firma un subconjunto de sus **Semillas verificadas**.
- Una **Tarea** de Personas usa **Herramientas** dentro de un **Alcance** y produce **Hallazgos**.
- Un **Hallazgo** puede originar una **Solicitud de derechos**; si el destinatario usa Argus Empresas,
  la **Solicitud** viaja con su **Atestación**.
- Una **Conexión** tiene un **Mapa de datos**, y de él salen **Acciones**.
- Una **Acción** aplicada tiene exactamente un par de **Imágenes** en la **Bóveda de deshacer** mientras dure la retención.
- Todo lo anterior deja entradas en la **Bitácora**.

## Ambigüedades resueltas

- «Respaldo»: antes significaba copiar el archivo completo. Ahora se habla de **Imagen previa**
  (por fila) y **Bóveda de deshacer**. «Respaldo» queda para el respaldo propio de la PYME, que
  Argus no reemplaza.
- «Probar en copia»: reemplazado por **Ensayo**. El Ensayo no copia la base.
- «Borrar» un registro clínico: no se borra, se **anula** (Ley 20.584 obliga a conservarlo).
