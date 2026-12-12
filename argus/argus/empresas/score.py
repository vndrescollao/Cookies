"""Puntaje de cumplimiento y recomendaciones a partir del mapa de datos."""
from __future__ import annotations


def evaluate(datamap: dict) -> dict:
    findings, recs = [], []
    sens_cols, pii_cols, free_sens = [], [], []
    for t in datamap["tablas"]:
        for c in t["columnas"]:
            ref = f"{t['tabla']}.{c['columna']}"
            cats = c["categorias"]
            if not cats:
                continue
            pii_cols.append(ref)
            if any(i["sensible"] for i in cats.values()):
                sens_cols.append(ref)
                if c["texto_libre"]:
                    free_sens.append(ref)
            if "tarjeta" in cats:
                findings.append({"gravedad": "alta", "columna": ref,
                                 "texto": "Números de tarjeta completos guardados en la base."})
                recs.append({"columna": ref, "accion": "enmascarar_tarjeta",
                             "texto": "Guardar solo los últimos 4 dígitos (o usar el token del procesador de pago).",
                             "op": {"kind": "enmascarar", "table": t["tabla"], "columns": [c["columna"]],
                                    "where": {"column": c["columna"], "value": None}}})
    for ref in free_sens:
        findings.append({"gravedad": "alta", "columna": ref,
                         "texto": "Datos sensibles (p. ej. salud) escondidos en texto libre: difícil de controlar y de borrar."})
        table, col = ref.split(".", 1)
        recs.append({"columna": ref, "accion": "separar_sensibles",
                     "texto": "Mover lo clínico a una tabla con acceso restringido y cifrado, y limpiar el texto libre.",
                     "op": {"kind": "mover", "table": table, "columns": [col], "target_table": f"{table}_{col}_restringido",
                            "where": {"column": col, "value": None}}})
    for ref in sens_cols:
        if ref not in free_sens:
            recs.append({"columna": ref, "accion": "restringir_acceso",
                         "texto": "Dato sensible: limitar quién lo ve y registrar cada acceso."})
    if pii_cols:
        recs.append({"columna": "*", "accion": "politica_retencion",
                     "texto": "Definir cuánto tiempo se guarda cada dato y borrar lo que ya no se necesita."})
        recs.append({"columna": "*", "accion": "registro_tratamientos",
                     "texto": "Documentar finalidad y base de licitud de cada dato (registro de actividades)."})
    score = 100
    score -= 25 * min(2, sum(1 for f in findings if "tarjeta" in f["texto"].lower()))
    score -= 15 * min(3, len(free_sens))
    score -= 3 * min(10, len(sens_cols))
    score -= 1 * min(15, len(pii_cols))
    score = max(0, score)
    level = "bueno" if score >= 75 else "mejorable" if score >= 45 else "crítico"
    return {"puntaje": score, "nivel": level, "hallazgos": findings, "recomendaciones": recs,
            "columnas_personales": len(pii_cols), "columnas_sensibles": len(sens_cols)}
