# 0009 · Dónde corren los agentes: Personas en un Entorno aislado por Tarea, Empresas dentro de la red de la PYME

**Estado:** aceptada para producción (2026-12-12). La demo corre en un solo proceso local.

## Contexto
Los dos módulos tienen riesgos opuestos. Personas sale a internet a consultar fuentes que no
controlamos (páginas, CLIs de OSINT con dependencias de terceros): el riesgo es que una Tarea se use
para pivotar hacia redes internas o que una dependencia comprometida lea datos de otro Titular.
Empresas toca la base de una PYME: el riesgo es sacar esos datos de su red.

Zodiac ya resolvió algo parecido (ADR 0002 y 0004 de Zodiac): un Entorno aislado efímero por Tarea,
con Presupuesto, Puntos de control y Relevos, y una cola que espera saldo.

## Decisión
- **Personas:** cada Tarea corre en un **Entorno aislado** propio: un contenedor efímero
  (Cloud Run Job con gVisor, región `southamerica-west1`) con el Alcance firmado como única entrada.
  La salida a red es **inversa** a la de Zodiac: se permite internet público y se bloquean rangos
  privados, metadatos de la nube y la red interna. No hay disco persistente; los Hallazgos se envían
  al API y el contenedor muere.
- **Empresas:** el agente corre **dentro de la red de la PYME**, como un conector en Docker que inicia
  la conexión hacia Argus (nunca al revés). Lee la base local, manda solo el Mapa de datos y las
  muestras enmascaradas, y ejecuta las Acciones aprobadas con la Credencial de escritura, que nunca
  sale de esa red. Para PYMES sin servidor (CSV/Excel) se usa una VM efímera en Santiago que se
  destruye al terminar.
- **Coordinación (reutilizada de Zodiac):** Tarea con Presupuesto (tiempo, gasto en modelo, número de
  Relevos), Punto de control después de cada Herramienta, clave de idempotencia por llamada y frenos
  globales. Las Tareas esperan en cola si no hay saldo.

## Alternativas descartadas
- **VM por Tarea en Personas (igual que Zodiac):** aísla más, pero tarda en arrancar y Personas no
  ejecuta código no confiable del cliente; un contenedor con gVisor basta.
- **Empresas en la nube de Argus con túnel a la base:** más simple de operar, pero saca datos de
  salud de la red de la PYME y convierte a Argus en un objetivo de alto valor.

## Consecuencias
- Se reutilizan `infra/gcp` de Zodiac (scripts de red, imagen y sonda de aislamiento) con la regla de
  salida invertida.
- El conector de Empresas es una pieza que la PYME instala: su actualización y su firma son parte del producto.
