# 0007 · Descubrimiento en capas: reglas exactas, luego entidades, luego el modelo

**Estado:** aceptada (2026-12-12); la capa 3 se modificó con la ADR 0012: el modelo es el **local**.

## Contexto
Mandar todas las columnas de una base de clientes a un modelo externo para «ver qué hay» sería una
transferencia internacional de datos personales, cara y no determinista.

## Decisión
1. **Reglas exactas** (sin red): RUT con dígito verificador módulo 11, tarjetas con Luhn, correos,
   teléfonos chilenos, nombres de columna conocidos. Lo que se resuelve aquí no sale de la máquina.
2. **Reconocimiento de entidades** (Presidio, opcional y local) para texto con nombres y lugares.
3. **El modelo** solo para columnas de texto libre que siguen ambiguas, con muestras **enmascaradas**
   (sin RUT, correos ni números completos) y salida JSON con esquema.

## Consecuencias
- La demo funciona sin clave de API y es reproducible.
- Una nota clínica (texto libre) puede revelar salud sin palabras clave: esa es justo la capa 3.
- Cada categoría encontrada guarda su método (`regla exacta`, `nombre de columna`, `presidio`, `llm (…)`) y el
  Mapa registra si el modelo participó (`reglas` o `reglas + llm (…)`), o por qué falló.
