# Perfiles ficticios

Los Perfiles alimentan las **fuentes simuladas** (`ARGUS_FUENTES=simuladas`, ADR 0011). Todo lo
que hay aquí es inventado: correos en `ejemplo.cl`, URLs en dominios `.example`, RUT de prueba
(11.111.111-1, 22.222.222-2) y teléfonos `+569000…` sin asignar.

Los perfiles que entregue la organización de Hackaconce se dejan en otra carpeta y se cargan con
`ARGUS_PERFILES_DIR=/ruta/a/perfiles` en `.env`. No hace falta tocar el código.

## Formato

```json
{
  "id": "identificador_unico",
  "ficticio": true,
  "origen": "hackaconce",
  "nombre": "Nombre Apellido",
  "descripcion": "Una línea para el panel",
  "semillas": {
    "email": ["persona@ejemplo.cl"],
    "username": ["usuario"],
    "phone": ["+56900000000"],
    "rut": ["11111111-1"],
    "name": ["Nombre Apellido"]
  },
  "hallazgos": [
    {
      "herramienta": "gravatar",
      "semilla": "email",
      "categoria": "perfil",
      "titulo": "Qué se encontró",
      "url": "https://sitio.example/ruta",
      "fuente": "gravatar.com",
      "datos": {"location": "Concepción"},
      "expuestos": ["foto", "location"]
    }
  ],
  "mensajes": ["Texto de ejemplo para probar «Antes de enviar»"]
}
```

- `ficticio: true` es obligatorio. Sin eso el perfil no se carga.
- `herramienta` es el nombre de una Herramienta (`GET /tools`): `web_search`, `theharvester`,
  `gravatar`, `github`, `holehe`, `ignorant`, `maigret`, `sherlock`, `ghunt`, `hibp`,
  `mercado_publico`, `pjud`, `rutificador`.
- `semilla` dice de qué Semilla del perfil cuelga el Hallazgo: la Herramienta solo lo devuelve
  cuando se investiga esa Semilla, y solo si está verificada.
- `categoria`: `cuenta`, `mencion`, `filtracion`, `registro_publico` o `perfil`.
- `datos` nunca lleva contraseñas ni hashes: el cargador rechaza esas claves.
- `mensajes` es opcional: textos para probar la revisión antes de enviar.
