"""Archivos de la PYME: subir, resumir para personas no técnicas, corregir y documentar.

Interfaz:

    store_upload(nombre, contenido) -> conexión      (guarda y registra; formato por extensión)
    summary(conexión_id) -> dict                     (hallazgos con ejemplo enmascarado y riesgo)
    steps(conexión_id) -> dict                       (correcciones para que el equipo las aplique)
    correct(conexión_id, acciones=None) -> dict      (archivo corregido + detalle de cada cambio)
    documentation(conexión_id) -> dict               (registro de tratamientos e informe)
    download_path(token, nombre) -> Path

El original nunca se modifica: la corrección se hace sobre una COPIA y se entrega
para descargar. En bases SQLite la copia se corrige con el mismo motor de
remediación (Operaciones, ADR 0003); en planillas y documentos, con la política
fija de abajo, que es la misma intención aplicada a texto:

  * tarjetas de pago → solo los últimos 4 dígitos;
  * texto libre con datos sensibles → los términos de salud se reemplazan por
    «[dato de salud]» y los identificadores dentro del texto se enmascaran;
  * el resto (nombres, RUT, contacto en su columna) NO se toca: la PYME los necesita
    para operar; se recomienda restringir el acceso.
"""
from __future__ import annotations

import csv
import json
import re
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from argus.core import audit, config
from argus.core.chile import RUT_RE, luhn_ok, valid_rut

from . import detectors, remediation, service
from .connectors import DOCUMENT_TYPES, ConnectorError, open_connector, read_paragraphs

FORMATS = {".csv": "csv", ".xlsx": "excel", ".xlsm": "excel", ".db": "sqlite", ".sqlite": "sqlite",
           ".sqlite3": "sqlite", ".pdf": "pdf", ".docx": "docx", ".txt": "txt"}
MAX_BYTES = 15 * 1024 * 1024
HEALTH_TAG = "[dato de salud]"
CONTACT = {"rut", "tarjeta", "email", "telefono", "direccion", "financiero"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _root(name: str) -> Path:
    d = config.DB_PATH.parent / name
    d.mkdir(parents=True, exist_ok=True)
    return d


# ── Enmascarado para mostrar y para corregir ───────────────────────
def _card_repl(m: re.Match) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    return f"**** {digits[-4:]}" if luhn_ok(m.group(0)) else m.group(0)


def CARD_SUB(s: str) -> str:  # noqa: N802 - se usa como función de sustitución
    return detectors.CARD_RE.sub(_card_repl, s)


def _mask_rut(m: re.Match) -> str:
    if not valid_rut(f"{m.group(1)}-{m.group(2)}"):
        return m.group(0)
    return "**.***." + re.sub(r"\D", "", m.group(1))[-3:] + "-" + m.group(2)


def _mask_email(m: re.Match) -> str:
    user, _, dom = m.group(0).partition("@")
    return f"{user[:1]}***@{dom}"


def _mask_phone(m: re.Match) -> str:
    d = re.sub(r"\D", "", m.group(0))
    return f"+56 9 **** {d[-4:]}"


def mask_ids(s: str) -> str:
    s = detectors.EMAIL_RE.sub(_mask_email, s)
    s = RUT_RE.sub(_mask_rut, s)
    s = CARD_SUB(s)
    return detectors.PHONE_RE.sub(_mask_phone, s)


def mask_example(value, category: str) -> str:
    """Ejemplo para mostrar en pantalla: nunca el valor completo."""
    s = " ".join(str(value).split())
    if category in {"nombre", "direccion", "fecha_nacimiento"} and not detectors.is_free_text("", [s]):
        return s[:1] + "***" if s else ""
    s = detectors.HEALTH_WORDS.sub(lambda m: m.group(0)[:3] + "…", mask_ids(s))
    return s[:80] + ("…" if len(s) > 80 else "")


def mask_before(value) -> str:
    """Cómo se muestra el «antes» de un cambio: dice qué había sin mostrarlo."""
    s = " ".join(str(value).split())
    s = detectors.EMAIL_RE.sub("[correo completo]", s)
    s = RUT_RE.sub(lambda m: "[RUT completo]" if valid_rut(f"{m.group(1)}-{m.group(2)}") else m.group(0), s)
    s = detectors.CARD_RE.sub(lambda m: "[tarjeta completa]" if luhn_ok(m.group(0)) else m.group(0), s)
    s = detectors.PHONE_RE.sub("[teléfono completo]", s)
    s = detectors.HEALTH_WORDS.sub(lambda m: m.group(0)[:3] + "…", s)
    return s[:120] + ("…" if len(s) > 120 else "")


def redact_text(s: str) -> tuple[str, list[str]]:
    """Texto libre con datos sensibles: salud fuera, identificadores enmascarados."""
    out, motivos = mask_ids(s), []
    if out != s:
        motivos.append("identificadores enmascarados")
    red = detectors.HEALTH_WORDS.sub(HEALTH_TAG, out)
    if red != out:
        motivos.append("dato de salud retirado del texto libre")
    return red, motivos


# ── Subir ──────────────────────────────────────────────────────────
def store_upload(filename: str, content: bytes) -> dict:
    name = Path(filename or "archivo").name
    suffix = Path(name).suffix.lower()
    if suffix not in FORMATS:
        raise ConnectorError("Formato no soportado: sube .csv, .xlsx, .db/.sqlite, .pdf, .docx o .txt")
    if len(content) > MAX_BYTES:
        raise ConnectorError("El archivo supera 15 MB")
    folder = _root("subidas") / secrets.token_hex(8)
    folder.mkdir(parents=True)
    safe = re.sub(r"[^\w.\-]+", "_", Path(name).stem)[:60] or "archivo"
    path = folder / f"{safe}{suffix}"
    path.write_bytes(content)
    try:
        return service.add(Path(name).stem[:80], FORMATS[suffix], str(path))
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


# ── Resumen para no técnicos ───────────────────────────────────────
def _risk(cat: str, sensitive: bool) -> str:
    if sensitive:
        return "alto"
    return "medio" if cat in CONTACT else "bajo"


def _nivel(puntaje: int) -> str:
    return "bajo" if puntaje >= 75 else "medio" if puntaje >= 45 else "alto" if puntaje >= 20 else "critico"


def _where(c: dict, table: str) -> str:
    return "documento" if c["type"] in DOCUMENT_TYPES else table


def summary(cid: str) -> dict:
    c = service.get(cid)
    if not c["datamap"]:
        service.discover(cid)
        c = service.get(cid)
    from .score import evaluate

    dm, ev = c["datamap"], evaluate(c["datamap"])
    conn = open_connector(c["type"], c["target"])
    hallazgos = []
    if c["type"] in DOCUMENT_TYPES:
        hallazgos, puntaje = _document_findings(conn.paragraphs)
        ev = {**ev, "puntaje": puntaje}
    for t in ([] if c["type"] in DOCUMENT_TYPES else dm["tablas"]):
        for col in t["columnas"]:
            if not col["categorias"]:
                continue
            values = conn.sample(t["tabla"], col["columna"], 50)
            for cat, info in col["categorias"].items():
                example = next((v for v in values if _matches(v, cat)), values[0] if values else "")
                hallazgos.append({
                    "donde": _where(c, t["tabla"]), "columna": col["columna"], "categoria": cat,
                    "etiqueta": info["etiqueta"], "sensible": info["sensible"],
                    "riesgo": _risk(cat, info["sensible"]),
                    "cantidad": info.get("coincidencias") or len(values), "metodo": info.get("metodo"),
                    "ejemplo": mask_example(example, cat)})
    order = {"alto": 0, "medio": 1, "bajo": 2}
    hallazgos.sort(key=lambda h: (order[h["riesgo"]], h["donde"], h["columna"]))
    sens = sum(1 for h in hallazgos if h["sensible"])
    resumen = (f"Revisé «{c['name']}». Encontré {len(hallazgos)} tipos de datos personales"
               + (f", {sens} de ellos sensibles (como salud)" if sens else "")
               + f". Tu puntaje es {ev['puntaje']} de 100.")
    acciones = [{"id": a["id"], "descripcion": a["descripcion"], "tipo": (a.get("operacion") or {}).get("kind", "sugerencia"),
                 "estado": a["estado"]} for a in remediation.list_actions(cid)]
    return {"conexion": {"id": c["id"], "nombre": c["name"], "formato": c["type"]}, "puntaje": ev["puntaje"],
            "nivel": _nivel(ev["puntaje"]), "resumen": resumen, "hallazgos": hallazgos, "acciones": acciones,
            "modo": dm.get("modo")}


DOC_CATS = ["salud", "rut", "tarjeta", "email", "telefono"]


def _document_findings(paragraphs: list[str]) -> tuple[list[dict], int]:
    """En un documento cada aparición cuenta, aunque sea en un solo párrafo."""
    found: dict[str, dict] = {}
    for i, text in enumerate(paragraphs, start=1):
        for cat in DOC_CATS:
            if _matches(text, cat):
                f = found.setdefault(cat, {"donde": f"párrafo {i}", "cantidad": 0, "ejemplo": mask_example(text, cat)})
                f["cantidad"] += 1
    out = []
    for cat, f in found.items():
        label, sensitive = detectors.CATEGORIES[cat]
        out.append({"donde": f["donde"], "columna": "texto", "categoria": cat, "etiqueta": label,
                    "sensible": sensitive, "riesgo": _risk(cat, sensitive), "cantidad": f["cantidad"],
                    "metodo": "regla exacta", "ejemplo": f["ejemplo"]})
    sens = any(h["sensible"] for h in out)
    puntaje = max(0, 100 - (35 if sens else 0) - 8 * min(4, sum(1 for h in out if not h["sensible"])))
    return out, puntaje


def _matches(v, cat: str) -> bool:
    s = str(v)
    return {"tarjeta": lambda: any(luhn_ok(m.group(0)) for m in detectors.CARD_RE.finditer(s)),
            "rut": lambda: any(valid_rut(f"{m.group(1)}-{m.group(2)}") for m in RUT_RE.finditer(s)), "email": lambda: bool(detectors.EMAIL_RE.search(s)),
            "telefono": lambda: bool(detectors.PHONE_RE.search(s)),
            "salud": lambda: bool(detectors.HEALTH_WORDS.search(s))}.get(cat, lambda: True)()


# ── Plan por columna (archivos) ────────────────────────────────────
def _file_plan(dm: dict) -> dict[tuple[str, str], str]:
    """(tabla, columna) → «tarjeta» o «texto_sensible»."""
    plan = {}
    for t in dm["tablas"]:
        for col in t["columnas"]:
            cats = col["categorias"]
            if "tarjeta" in cats:
                plan[(t["tabla"], col["columna"])] = "tarjeta"
            elif col["texto_libre"] and any(i["sensible"] for i in cats.values()):
                plan[(t["tabla"], col["columna"])] = "texto_sensible"
    return plan


def _fix(value, how: str) -> tuple[str, list[str]]:
    s = "" if value is None else str(value)
    if how == "tarjeta":
        new = CARD_SUB(s)
        return new, (["tarjeta: solo los últimos 4 dígitos"] if new != s else [])
    return redact_text(s)


def steps(cid: str) -> dict:
    c = service.get(cid)
    if not c["datamap"]:
        service.discover(cid)
        c = service.get(cid)
    pasos = []
    if c["type"] in {"sqlite", "postgres", "mysql"}:
        for a in remediation.list_actions(cid):
            sql = None
            if a.get("operacion"):
                try:
                    sql = ";\n".join(remediation.Engine(_read_url(c)).preview(
                        remediation.Operation.from_dict(a["operacion"]))) + ";"
                except Exception:
                    sql = None
            pasos.append({"titulo": a["descripcion"], "detalle": a["texto"], "sql": sql})
        return {"pasos": pasos}
    for (table, col), how in _file_plan(c["datamap"]).items():
        where = "el documento" if c["type"] in DOCUMENT_TYPES else f"la hoja «{table}», columna «{col}»"
        if how == "tarjeta":
            pasos.append({"titulo": f"Enmascarar tarjetas en {where}",
                          "detalle": "Deja solo los últimos 4 dígitos. Si cobras con un procesador de pago, guarda su "
                                     "token en vez del número.", "sql": None})
        else:
            pasos.append({"titulo": f"Sacar los datos de salud de {where}",
                          "detalle": "Reemplaza diagnósticos y medicamentos escritos en notas por «[dato de salud]» y "
                                     "guárdalos aparte, con acceso solo para quien los necesita.", "sql": None})
    pasos.append({"titulo": "Restringir quién ve el archivo",
                  "detalle": "Compártelo solo con quien lo necesita y quita los enlaces públicos.", "sql": None})
    pasos.append({"titulo": "Definir cuánto tiempo guardas estos datos",
                  "detalle": "Borra lo que ya no necesitas. Argus te ayuda a documentarlo.", "sql": None})
    return {"pasos": pasos}


def _read_url(c: dict) -> str:
    return f"sqlite:///{c['target']}" if c["type"] == "sqlite" and not c["target"].startswith("sqlite") else c["target"]


# ── Corregir (siempre sobre una copia) ─────────────────────────────
def _out_dir() -> tuple[str, Path]:
    token = secrets.token_hex(12)
    d = _root("descargas") / token
    d.mkdir(parents=True)
    return token, d


def _url(token: str, name: str) -> str:
    return f"/empresas/descargas/{token}/{name}"


def correct(cid: str, acciones: list[str] | None = None) -> dict:
    c = service.get(cid)
    if not c["datamap"]:
        service.discover(cid)
        c = service.get(cid)
    token, out = _out_dir()
    src = Path(c["target"].split("///", 1)[-1])
    stem = f"{src.stem}_corregido"
    if c["type"] == "sqlite":
        name, cambios = _correct_sqlite(c, src, out / f"{stem}{src.suffix}", acciones)
    elif c["type"] == "csv":
        name, cambios = _correct_csv(c, src, out / f"{stem}.csv")
    elif c["type"] == "excel":
        name, cambios = _correct_xlsx(c, src, out / f"{stem}.xlsx")
    elif c["type"] in DOCUMENT_TYPES:
        name, cambios = _correct_document(c, src, out / f"{stem}.{c['type']}")
    else:
        raise ConnectorError("Para bases en servidor (Postgres o MySQL) usa ensayar y aplicar, con su credencial "
                             "de escritura; aquí se corrigen archivos.")
    report = out / "detalle_de_cambios.csv"
    with report.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["donde", "columna", "antes", "despues", "motivo"])
        w.writeheader()
        w.writerows(cambios)
    (_root("informes") / f"{cid}.json").write_text(json.dumps({"fecha": _now(), "archivo": name, "cambios": len(cambios),
                                                               "detalle": cambios[:500]}, ensure_ascii=False),
                                                   encoding="utf-8")
    audit.log("empresas.archivos", "archivo.corregido", conexion=cid, cambios=len(cambios), formato=c["type"])
    n_rows = len({c_["donde"] for c_ in cambios})
    resumen = (f"Listo: hice {len(cambios)} cambios en {n_rows} {'lugares' if n_rows != 1 else 'lugar'}. "
               "Tu archivo original no se tocó." if cambios else "No hubo nada que corregir automáticamente.")
    return {"archivos": [{"nombre": name, "url": _url(token, name)},
                         {"nombre": report.name, "url": _url(token, report.name)}],
            "cambios": cambios[:200], "total_cambios": len(cambios), "resumen": resumen}


def _correct_rows(rows: list[dict], table: str, plan: dict, label) -> list[dict]:
    cambios = []
    for i, row in enumerate(rows, start=2):  # fila 1 = encabezado
        for col in list(row):
            how = plan.get((table, col))
            if not how or row[col] in (None, ""):
                continue
            new, motivos = _fix(row[col], how)
            if motivos:
                cambios.append({"donde": label(i), "columna": col, "antes": mask_before(row[col]),
                                "despues": new[:120], "motivo": "; ".join(motivos)})
                row[col] = new
    return cambios


def _correct_csv(c: dict, src: Path, dst: Path) -> tuple[str, list[dict]]:
    text = src.read_text(encoding="utf-8-sig")
    dialect = csv.Sniffer().sniff(text.splitlines()[0]) if text else csv.excel
    rows = list(csv.DictReader(text.splitlines(), dialect=dialect))
    table = open_connector("csv", str(src)).tables()[0].name
    cambios = _correct_rows(rows, table, _file_plan(c["datamap"]), lambda i: f"fila {i}")
    with dst.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else [], dialect=dialect)
        w.writeheader()
        w.writerows(rows)
    return dst.name, cambios


def _correct_xlsx(c: dict, src: Path, dst: Path) -> tuple[str, list[dict]]:
    import openpyxl

    from .connectors import _table_name

    wb = openpyxl.load_workbook(src)  # conserva formato; solo cambian celdas puntuales
    plan, cambios = _file_plan(c["datamap"]), []
    for ws in wb.worksheets:
        table = _table_name(ws.title)
        head = [str(h.value or f"col{i}") for i, h in enumerate(ws[1])] if ws.max_row else []
        for r in range(2, ws.max_row + 1):
            for j, col in enumerate(head, start=1):
                how = plan.get((table, col))
                cell = ws.cell(row=r, column=j)
                if not how or cell.value in (None, ""):
                    continue
                new, motivos = _fix(cell.value, how)
                if motivos:
                    cambios.append({"donde": f"hoja {ws.title}, fila {r}", "columna": col,
                                    "antes": mask_before(cell.value), "despues": new[:120],
                                    "motivo": "; ".join(motivos)})
                    cell.value = new
    wb.save(dst)
    return dst.name, cambios


def _correct_document(c: dict, src: Path, dst: Path) -> tuple[str, list[dict]]:
    sensitive = True  # en un documento, la salud se retira donde aparezca
    cambios = []

    def fix(text: str, where: str) -> str:
        new, motivos = redact_text(text) if sensitive else (CARD_SUB(mask_ids(text)), [])
        if new != text:
            cambios.append({"donde": where, "columna": "texto", "antes": mask_before(text),
                            "despues": new[:120], "motivo": "; ".join(motivos) or "identificadores enmascarados"})
        return new

    if c["type"] == "docx":
        import docx

        d = docx.Document(str(src))
        n = 0
        for par in d.paragraphs:
            if not par.text.strip():
                continue
            n += 1
            new = fix(par.text, f"párrafo {n}")
            if new != par.text and par.runs:
                par.runs[0].text = new
                for run in par.runs[1:]:
                    run.text = ""
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    for par in cell.paragraphs:
                        if par.text.strip():
                            new = fix(par.text, "tabla del documento")
                            if new != par.text and par.runs:
                                par.runs[0].text = new
                                for run in par.runs[1:]:
                                    run.text = ""
        d.save(str(dst))
        return dst.name, cambios
    lines = [fix(t, f"línea {i}") for i, t in enumerate(read_paragraphs(src), start=1)]
    if c["type"] == "txt":
        dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return dst.name, cambios
    write_pdf(dst, f"{src.stem} (versión corregida por Argus)", lines)
    return dst.name, cambios


def _latin1(s: str) -> str:
    s = s.replace("…", "...").replace("–", "-").replace("—", "-").replace("“", '"').replace("”", '"').replace("’", "'")
    return s.encode("latin-1", "replace").decode("latin-1")


def write_pdf(dst: Path, title: str, lines: list[str]) -> None:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.multi_cell(0, 7, _latin1(title))
    pdf.ln(2)
    pdf.set_font("Helvetica", size=10)
    for line in lines:
        pdf.multi_cell(0, 5.5, _latin1(line))
        pdf.ln(1)
    pdf.output(str(dst))


def _correct_sqlite(c: dict, src: Path, dst: Path, acciones: list[str] | None) -> tuple[str, list[dict]]:
    """Copia la base y le aplica, con el motor de remediación, las Operaciones propuestas."""
    from .remediation.engine import Engine

    shutil.copy2(src, dst)
    eng = Engine(f"sqlite:///{dst}")
    cambios = []
    for a in remediation.list_actions(c["id"]):
        if not a.get("operacion") or (acciones and a["id"] not in acciones):
            continue
        op = remediation.Operation.from_dict(a["operacion"])
        try:
            r = eng.rehearse(op)
            res = eng.apply(op, r.fingerprint)
        except Exception as exc:
            cambios.append({"donde": op.table, "columna": ", ".join(op.columns), "antes": "", "despues": "",
                            "motivo": f"no se aplicó: {str(exc)[:120]}"})
            continue
        after = {tuple(v for k, v in row.items() if k not in op.columns): row for row in res.after}
        for row in res.before:
            key = tuple(v for k, v in row.items() if k not in op.columns)
            for col in op.columns:
                new = (after.get(key) or {}).get(col)
                cambios.append({"donde": f"{op.table} (id {key[0] if key else '?'})", "columna": col,
                                "antes": mask_before(row.get(col)),
                                "despues": "(se movió a una tabla restringida)" if op.kind == "mover"
                                else ("" if new is None else str(new))[:120],
                                "motivo": a["descripcion"]})
    eng.engine.dispose()
    return dst.name, cambios


# ── Documentación ──────────────────────────────────────────────────
def documentation(cid: str) -> dict:
    s = summary(cid)
    token, out = _out_dir()
    today = datetime.now().strftime("%d-%m-%Y")
    rows = [h for h in s["hallazgos"]]
    md = [f"# Registro de actividades de tratamiento: {s['conexion']['nombre']}", "",
          f"Generado por Argus el {today}. Base legal vigente: Ley 19.628; desde el 15-oct-2027, Ley 21.719.",
          "Los campos «por completar» los define la empresa: Argus no los deduce de los datos.", "",
          "| Dónde | Dato | Categoría | Sensible | Finalidad | Base de licitud | Plazo de conservación |",
          "|---|---|---|---|---|---|---|"]
    for h in rows:
        md.append(f"| {h['donde']} · {h['columna']} | {h['etiqueta']} | {h['categoria']} | "
                  f"{'sí' if h['sensible'] else 'no'} | por completar | por completar | por completar |")
    md += ["", "## Medidas recomendadas", ""]
    md += [f"- **{p['titulo']}.** {p['detalle']}" for p in steps(cid)["pasos"]]
    informe = _root("informes") / f"{cid}.json"
    if informe.exists():
        inf = json.loads(informe.read_text(encoding="utf-8"))
        md += ["", "## Correcciones aplicadas", "",
               f"El {inf['fecha'][:10]} se generó «{inf['archivo']}» con {inf['cambios']} cambios. "
               "El detalle está en el archivo detalle_de_cambios.csv entregado con la corrección."]
    md += ["", "---", "Borrador generado automáticamente; no reemplaza la revisión de un abogado."]
    text = "\n".join(md)
    md_path = out / "registro_de_tratamientos.md"
    md_path.write_text(text, encoding="utf-8")
    docx_name = _write_docx(out / "registro_de_tratamientos.docx", md)
    audit.log("empresas.archivos", "documentacion.generada", conexion=cid, filas=len(rows))
    files = [{"nombre": md_path.name, "url": _url(token, md_path.name)}]
    if docx_name:
        files.append({"nombre": docx_name, "url": _url(token, docx_name)})
    return {"archivos": files}


def _write_docx(dst: Path, md: list[str]) -> str | None:
    try:
        import docx
    except ImportError:
        return None
    d = docx.Document()
    table = None
    for line in md:
        if line.startswith("# "):
            d.add_heading(line[2:], 0)
        elif line.startswith("## "):
            d.add_heading(line[3:], 1)
        elif line.startswith("|---"):
            continue
        elif line.startswith("|"):
            cells = [x.strip() for x in line.strip("|").split("|")]
            if table is None:
                table = d.add_table(rows=0, cols=len(cells))
                table.style = "Table Grid"
            for cell, val in zip(table.add_row().cells, cells):
                cell.text = val
        elif line.startswith("- "):
            d.add_paragraph(line[2:].replace("**", ""), style="List Bullet")
        elif line.strip() and line != "---":
            table = None
            d.add_paragraph(line)
    d.save(str(dst))
    return dst.name


def download_path(token: str, name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{24}", token) or not re.fullmatch(r"[\w.\-]{1,120}", name):
        raise ConnectorError("Descarga no encontrada")
    p = _root("descargas") / token / name
    if not p.is_file():
        raise ConnectorError("Descarga no encontrada")
    return p
