"""Detectores deterministas de atributos deducibles (cuasi-identificadores).

Cada atributo trae su escalera de generalización: el paso 0 es el texto
original y los siguientes lo reemplazan por algo más general, con la fracción
de la población (p) que lo comparte y un costo (cuánto cambia el sentido).
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Costo de generalizar un paso, por tipo. La salud cuesta más porque suele ser el
# motivo de la consulta: se toca al final.
COST = {"comuna": 1, "ocupacion": 1, "edad": 1, "lugar_trabajo": 1, "familia": 1, "origen": 2,
        "salud": 3, "implicito": 1}
SENSITIVE = {"salud", "origen"}

# Prevalencia aproximada de cada grupo de salud (para el paso generalizado).
HEALTH_GROUP_P = {"una infección crónica": 0.05, "una enfermedad crónica": 0.4, "un cáncer": 0.02,
                  "una enfermedad grave": 0.05, "un tema de salud mental": 0.2, "un tema de salud": 0.6,
                  "una condición del neurodesarrollo": 0.02}
DECADE = {2: "veinti tantos", 3: "treinta y tantos", 4: "cuarenta y tantos", 5: "cincuenta y tantos",
          6: "sesenta y tantos", 7: "setenta y tantos", 8: "ochenta y tantos", 9: "noventa y tantos"}
DECADE_P = {1: 0.14, 2: 0.15, 3: 0.15, 4: 0.14, 5: 0.13, 6: 0.1, 7: 0.06, 8: 0.03, 9: 0.006}
REGION_NAME = {"Metropolitana": "la Región Metropolitana", "Biobío": "la Región del Biobío",
               "Maule": "la Región del Maule", "Ñuble": "la Región de Ñuble"}
AMBIGUOUS_PLACES = {"Santiago", "Concepción", "Independencia", "Colina", "Recoleta", "San Carlos",
                    "Los Ángeles", "Arauco", "Coquimbo", "Castro", "Lota", "Penco", "Victoria"}
SELF_CUE = re.compile(r"(?:\bsoy|\btrabajo (?:como|de)|\bme desempeño como|\bejerzo como|\bestudio para)"
                      r"\s+(?:un |una )?$")
PLACE_CUE = re.compile(r"\b(en|de|desde|por)\s+$")
FEM_WORDS = re.compile(r"\b(jubilada|casada|soltera|separada|viuda|divorciada|embarazada|cesante)\b")


@dataclass
class Step:
    text: str | None  # None = dejar el original
    p: float
    cost: int


@dataclass
class Attribute:
    kind: str
    value: str
    start: int
    end: int
    evidence: str
    ladder: list[Step]
    sensitive: bool = False
    source: str = "regla"
    note: str = ""
    public: list[dict] = field(default_factory=list)

    @property
    def p(self) -> float:
        return self.ladder[0].p

    def to_dict(self, level: int = 0) -> dict:
        return {"tipo": self.kind, "valor": self.value, "evidencia": self.evidence, "sensible": self.sensitive,
                "p": self.p, "fuente": self.source, "nota": self.note, "publico": self.public,
                "generalizacion": self.ladder[level].text if level else None}


@lru_cache(maxsize=1)
def data() -> dict:
    pop = json.loads((HERE / "poblacion.json").read_text(encoding="utf-8"))
    att = json.loads((HERE / "atributos.json").read_text(encoding="utf-8"))
    return {"pop": pop, "att": att}


def fold(text: str) -> str:
    """Minúsculas sin tildes, con el MISMO largo que el original (índices alineados)."""
    return "".join(unicodedata.normalize("NFD", ch)[0].lower() if ch.strip() else ch for ch in text)


def _overlaps(a: tuple[int, int], taken: list[tuple[int, int]]) -> bool:
    return any(a[0] < e and s < a[1] for s, e in taken)


def _word(term: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(fold(term)) + r"(?!\w)")


def chile() -> int:
    return data()["pop"]["chile"]


def _region_phrase(region: str) -> str:
    return REGION_NAME.get(region, f"la Región de {region}")


def places(text: str, folded: str, taken: list) -> list[Attribute]:
    pop = data()["pop"]
    out = []
    for name in sorted(pop["comunas"], key=len, reverse=True):
        region, n = pop["comunas"][name]
        for m in _word(name).finditer(folded):
            s, e = m.span()
            if _overlaps((s, e), taken):
                continue
            cue = PLACE_CUE.search(folded[max(0, s - 8):s])
            capitalized = text[s].isupper()
            if not cue and (name in AMBIGUOUS_PLACES or not capitalized):
                continue
            start = s - len(cue.group(0)) if cue else s
            prep = text[start:s] if cue else ""
            ladder = [Step(None, n / chile(), 0),
                      Step(f"{prep}{_region_phrase(region)}", pop["regiones"][region] / chile(), COST["comuna"]),
                      Step("", 1.0, 2 * COST["comuna"])]
            out.append(Attribute("comuna", name, start, e, text[start:e], ladder,
                                 note=f"{n:,} habitantes (Censo 2017)".replace(",", ".")))
            taken.append((start, e))
    return out


def occupations(text: str, folded: str, taken: list) -> tuple[list[Attribute], list[Attribute]]:
    att = data()["att"]
    out, sex = [], []
    forms = []
    for o in att["ocupaciones"]:
        for g in ("f", "m"):
            forms.append((o[g], g, o))
    for form, g, o in sorted(forms, key=lambda x: len(x[0]), reverse=True):
        for m in _word(form).finditer(folded):
            s, e = m.span()
            if _overlaps((s, e), taken) or not SELF_CUE.search(folded[max(0, s - 30):s]):
                continue
            fem = g == "f" and o["f"] != o["m"]
            worker = "trabajadora" if fem else "trabajador"
            ladder = [Step(None, o["p"], 0)]
            if o["sector"]:
                ladder.append(Step(f"{worker} del área de {o['sector']}", att["sectores"][o["sector"]],
                                   COST["ocupacion"]))
                ladder.append(Step(worker, att["trabajadores"], 3 * COST["ocupacion"]))
            out.append(Attribute("ocupacion", o[g], s, e, text[s:e], ladder))
            taken.append((s, e))
            if fem:
                sex.append(Attribute("sexo", "mujer", s, e, text[s:e], [Step(None, 0.5, 0)], source="deducido",
                                     note=f"«{text[s:e]}» está en femenino"))
    return out, sex


def ages(text: str, folded: str, taken: list) -> list[Attribute]:
    out = []
    for m in re.finditer(r"\btengo\s+(\d{1,3})\s+anos\b", folded):
        s, e = m.start(1), m.end()
        age = int(m.group(1))
        if not 1 <= age <= 110 or _overlaps((s, e), taken):
            continue
        dec = age // 10
        broad = DECADE.get(dec, "menos de 20") + " años" if dec >= 2 else "menos de 20 años"
        ladder = [Step(None, 1 / 75, 0), Step(broad, DECADE_P.get(dec, 0.14), COST["edad"]),
                  Step("más de 18 años" if age >= 18 else "menos de 18 años", 0.77 if age >= 18 else 0.23,
                       2 * COST["edad"])]
        out.append(Attribute("edad", str(age), s, e, text[s:e], ladder))
        taken.append((s, e))
    for m in re.finditer(r"\bmi (hija|hijo)(?: menor| mayor)? de (\d{1,2}) anos\b", folded):
        s, e = m.span()
        if _overlaps((s, e), taken):
            continue
        child = text[m.start(1):m.end(1)]
        ladder = [Step(None, 0.02, 0), Step(f"mi {child} pequeñ{'a' if child.endswith('a') else 'o'}"
                                            if int(m.group(2)) < 12 else f"mi {child}", 0.15, COST["familia"]),
                  Step(f"mi {child}", 0.4, 2 * COST["familia"])]
        out.append(Attribute("familia", f"{child} de {m.group(2)} años", s, e, text[s:e], ladder))
        taken.append((s, e))
    return out


def health(text: str, folded: str, taken: list) -> list[Attribute]:
    out = []
    for h in sorted(data()["att"]["salud"], key=lambda x: len(x["termino"]), reverse=True):
        for m in _word(h["termino"]).finditer(folded):
            s, e = m.span()
            if _overlaps((s, e), taken):
                continue
            if h["termino"] == "tea" and text[s:e] != "TEA":
                continue
            ladder = [Step(None, h["p"], 0), Step(h["grupo"], HEALTH_GROUP_P[h["grupo"]], COST["salud"]),
                      Step("un problema de salud", 0.6, 2 * COST["salud"])]
            out.append(Attribute("salud", h["termino"], s, e, text[s:e], ladder, sensitive=True,
                                 note="dato sensible (Ley 21.719)"))
            taken.append((s, e))
    return out


def origin(text: str, folded: str, taken: list) -> tuple[list[Attribute], list[Attribute]]:
    out, sex = [], []
    for o in data()["att"]["origen"]:
        forms = [(o["termino"], None)] if "termino" in o else [(o["f"], "f"), (o["m"], "m")]
        for form, g in forms:
            for m in _word(form).finditer(folded):
                s, e = m.span()
                if _overlaps((s, e), taken):
                    continue
                ethnic = "termino" in o
                if not ethnic and not re.search(r"\bsoy\s+$", folded[max(0, s - 6):s]):
                    continue
                group = o["grupo"] if ethnic else ("extranjera" if g == "f" else "extranjero")
                ladder = [Step(None, o["p"], 0), Step(group, o["p_grupo"], COST["origen"])]
                out.append(Attribute("origen", form, s, e, text[s:e], ladder, sensitive=ethnic,
                                     note="origen étnico: dato sensible (Ley 21.719)" if ethnic else "nacionalidad"))
                taken.append((s, e))
                if g == "f":
                    sex.append(Attribute("sexo", "mujer", s, e, text[s:e], [Step(None, 0.5, 0)], source="deducido",
                                         note=f"«{text[s:e]}» está en femenino"))
    return out, sex


def workplaces(text: str, folded: str, taken: list) -> list[Attribute]:
    out = []
    for m in re.finditer(r"\b(una?) (startup|empresa|pyme|oficina|consulta|colegio|jardin|clinica|tienda)"
                         r" de (\d{1,4}) (personas|trabajadores|empleados)\b", folded):
        s, e = m.span()
        if _overlaps((s, e), taken):
            continue
        out.append(Attribute("lugar_trabajo", text[s:e], s, e, text[s:e],
                             [Step(None, 0.05, 0), Step("una empresa", 1.0, COST["lugar_trabajo"])],
                             note="el tamaño de un lugar de trabajo acota mucho el grupo"))
        taken.append((s, e))
    named = re.compile(r"\btrabajo en ((?:el|la|los|las) )?((?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)(?: (?:de |del |la )?"
                       r"[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+){0,4})")
    for m in named.finditer(text):
        s, e = m.start(1) if m.group(1) else m.start(2), m.end(2)
        if _overlaps((s, e), taken):
            continue
        out.append(Attribute("lugar_trabajo", m.group(2), s, e, text[s:e],
                             [Step(None, 300 / chile(), 0), Step("una institución", 1.0, COST["lugar_trabajo"])],
                             note="lugar de trabajo con nombre (se supone de unas 300 personas)"))
        taken.append((s, e))
    return out


def sex_words(text: str, folded: str) -> list[Attribute]:
    m = FEM_WORDS.search(folded)
    if not m:
        return []
    return [Attribute("sexo", "mujer", m.start(), m.end(), text[m.start():m.end()], [Step(None, 0.5, 0)],
                      source="deducido", note=f"«{text[m.start():m.end()]}» está en femenino")]


def detect(text: str) -> list[Attribute]:
    folded = fold(text)
    taken: list[tuple[int, int]] = []
    attrs: list[Attribute] = []
    attrs += places(text, folded, taken)
    attrs += workplaces(text, folded, taken)
    occ, sex1 = occupations(text, folded, taken)
    attrs += occ
    attrs += ages(text, folded, taken)
    attrs += health(text, folded, taken)
    org, sex2 = origin(text, folded, taken)
    attrs += org
    sexes = sex1 + sex2 or sex_words(text, folded)
    if sexes:
        attrs.append(sexes[0])  # el sexo cuenta una sola vez
    return sorted(attrs, key=lambda a: a.start)
