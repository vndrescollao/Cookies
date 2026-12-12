# Cómo contribuir a Argus

## Una vez por máquina

```sh
cd argus && python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt ruff
cd .. && git config core.hooksPath calidad/hooks           # activa el hook de pre-commit
```

## Flujo

1. Rama propia desde la rama base: `git switch -c tu-nombre/tema`.
2. Commits chicos. El hook corre solo en cada commit (unos segundos).
3. Antes de abrir el PR: `python calidad/verificar.py`.
4. PR hacia la rama base. Nadie empuja directo a la base ni hace `push --force` sobre ramas ajenas.
5. Un PR que toca el mismo archivo que otro: avisa en el grupo antes de mezclar.

## Qué bloquea y qué no

| Bloquea | No bloquea |
|---|---|
| Secretos (llaves, tokens, `.env`) | Estilo y formato |
| Datos reales: RUT válidos fuera de 45–49 millones y de la lista, correos personales, `.db`, y `.csv`/`.xlsx` fuera de `argus/web/ejemplos/` | Avisos de teléfonos |
| Errores de Python (sintaxis, nombres indefinidos) | |
| Sintaxis de los `.js` del panel | |
| Pruebas rotas (`pytest`) | |

## Datos

Las bases de Hackaconce (11.1) prohíben datos reales propios o ajenos: **solo datos sintéticos**
(`@ejemplo.cl` o `@correo.example`, móviles `+56900000…`, RUT entre 45 y 49 millones o de `calidad/datos-sinteticos.txt`). Si un RUT inventado
salta en la verificación, agrégalo a esa lista. Un falso positivo de secreto se marca con
`# noqa: secreto` en la misma línea.

## Emergencia

`git commit --no-verify` salta el hook. Úsalo solo si el reloj aprieta, y avisa: la revisión del PR
corre las mismas verificaciones.
