"""Genera los archivos de ejemplo del prototipo (argus/web/ejemplos/) y prototipo-datos.js.

Todo es SINTÉTICO, como exigen las bases de Hackaconce (11.1):
- RUT entre 45.000.000 y 49.999.999: válidos en su dígito verificador pero fuera del rango
  asignado a personas naturales hoy, para no calzar con nadie real.
- Teléfonos +56 9 0000 xxxx y correos en el dominio reservado .example.
- Tarjetas: números de prueba públicos de las redes (Visa, Mastercard, Amex).

Uso: python scripts/generar_ejemplos_prototipo.py
"""
from __future__ import annotations

import csv
import io
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from argus.core.chile import rut_dv  # noqa: E402

WEB = ROOT / "argus" / "web" if (ROOT / "argus" / "web").exists() else ROOT / "web"
OUT = WEB / "ejemplos"
PRE = ROOT / "argus" / "personas" / "preenvio"

NOMBRES = ["Camila", "Matías", "Valentina", "Benjamín", "Antonia", "Vicente", "Fernanda", "Tomás",
           "Josefa", "Martín", "Catalina", "Joaquín", "Isidora", "Agustín", "Florencia", "Diego"]
APELLIDOS = ["Soto", "Muñoz", "Rojas", "Díaz", "Pérez", "Contreras", "Silva", "Martínez", "Sepúlveda",
             "Morales", "Fuentes", "Valenzuela", "Araya", "Castillo", "Tapia", "Reyes"]
CALLES = ["O'Higgins", "Barros Arana", "Freire", "Colo Colo", "Caupolicán", "Paicaví", "Chacabuco"]
COMUNAS = ["Concepción", "Talcahuano", "San Pedro de la Paz", "Chiguayante", "Hualpén"]
PREVISION = ["Fonasa A", "Fonasa B", "Fonasa C", "Isapre Banmédica", "Isapre Colmena", "Particular"]
TRATAMIENTOS = ["Limpieza", "Tapadura", "Endodoncia", "Extracción", "Ortodoncia control", "Blanqueamiento"]
OBS = [
    "Paciente puntual, sin novedades.",
    "Paciente diabético, controlar sangrado.",
    "Embarazada de 20 semanas, evitar radiografía.",
    "Toma sertralina por depresión; avisar si hay interacción con anestesia.",
    "VIH positivo en tratamiento, usar protocolo estándar.",
    "Alergia a la penicilina.",
    "Pide factura a nombre de la empresa del marido.",
    "Ansiedad severa, se sugiere sedación consciente.",
    "Hipertenso, toma losartán.",
    "Llamar al celular de la mamá para confirmar.",
    "Sin observaciones.",
    "Prefiere horario de tarde.",
]
TARJETAS = ["4111111111111111", "5555555555554444", "4012888888881881", "378282246310005", ""]
SIN_TILDE = str.maketrans("áéíóúñ", "aeioun")


def rut(rng: random.Random) -> str:
    n = rng.randint(45_000_000, 49_999_999)
    return f"{n:,}".replace(",", ".") + f"-{rut_dv(n)}"


def clinica(rng: random.Random) -> list[dict]:
    rows = []
    for i in range(1, 41):
        nom, ap1, ap2 = rng.choice(NOMBRES), rng.choice(APELLIDOS), rng.choice(APELLIDOS)
        user = f"{nom}.{ap1}".lower().translate(SIN_TILDE)
        rows.append({
            "ficha": f"F-{1000 + i}",
            "rut": rut(rng),
            "nombre": f"{nom} {ap1} {ap2}",
            "email": f"{user}{i}@correo.example",
            "telefono": f"+56 9 0000 {rng.randint(1000, 9999)}",
            "direccion": f"{rng.choice(CALLES)} {rng.randint(100, 2500)}",
            "comuna": rng.choice(COMUNAS),
            "fecha_nacimiento": f"{rng.randint(1950, 2012)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            "prevision": rng.choice(PREVISION),
            "ultima_atencion": f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
            "tratamiento": rng.choice(TRATAMIENTOS),
            "observaciones": rng.choice(OBS),
            "tarjeta": rng.choice(TARJETAS),
            "monto": rng.choice([25000, 35000, 48000, 120000, 180000, 320000]),
        })
    return rows


FICHA = """CLÍNICA DENTAL SONRISA DEL SUR (FICTICIA)
Ficha clínica N° F-1007 · Documento sintético para la demo de Argus

Paciente: Josefa Araya Tapia
RUT: {rut1}
Fecha de nacimiento: 1988-03-14
Domicilio: Paicaví 1340, depto 52, Concepción
Teléfono: +56 9 0000 4471
Correo: josefa.araya7@correo.example
Previsión: Isapre Colmena

Antecedentes mórbidos: diabetes tipo 2 en tratamiento con metformina. Depresión en control
psiquiátrico, toma sertralina 50 mg. Alergia a la penicilina.
Antecedentes gineco-obstétricos: embarazada de 14 semanas al momento de la consulta.

Motivo de consulta: dolor en pieza 3.6.
Plan: endodoncia en dos sesiones. Evitar radiografía hasta el segundo trimestre.

Contacto de emergencia: Rodrigo Araya (hermano), +56 9 0000 8812.
Pago: tarjeta 4111 1111 1111 1111, 3 cuotas.
Profesional tratante: Dra. Isidora Fuentes, RUT {rut2}
"""

CONTRATO = """CONTRATO INDIVIDUAL DE TRABAJO (FICTICIO)
Documento sintético para la demo de Argus

En Concepción, a 2 de marzo de 2026, entre Clínica Dental Sonrisa del Sur SpA, RUT 76.000.000-0
(ficticio), representada por Isidora Fuentes, y don Tomás Reyes Silva, RUT {rut3}, de
nacionalidad chilena, nacido el 1995-07-21, domiciliado en Colo Colo 880, Chiguayante, correo
tomas.reyes3@correo.example, teléfono +56 9 0000 2290, se acuerda lo siguiente:

PRIMERO: El trabajador se desempeñará como asistente dental.
SEGUNDO: Remuneración bruta de $780.000, depositada en la cuenta corriente N° 00-123-45678-9
del Banco Ejemplo.
TERCERO: Cotiza en AFP Modelo y en Fonasa B.
CUARTO: El trabajador declara estar afiliado al Sindicato de Trabajadores de la Salud del
Biobío, para efectos del descuento de cuota sindical.
QUINTO: El trabajador informa que tiene una licencia médica previa por lumbago crónico.
"""


def write_xlsx(rows: list[dict], path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Pacientes"
    cols = list(rows[0])
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([r[c] for c in cols])
    wb.save(path)


def main() -> None:
    rng = random.Random(21719)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = clinica(rng)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    csv_text = buf.getvalue()
    (OUT / "clinica_dental.csv").write_text(csv_text, encoding="utf-8")
    write_xlsx(rows, OUT / "clinica_dental.xlsx")
    ficha = FICHA.format(rut1=rut(rng), rut2=rut(rng))
    contrato = CONTRATO.format(rut3=rut(rng))
    (OUT / "ficha_clinica.txt").write_text(ficha, encoding="utf-8")
    (OUT / "contrato_trabajo.txt").write_text(contrato, encoding="utf-8")

    perfiles = []
    pdir = ROOT / "argus" / "personas" / "perfiles"
    for f in sorted(pdir.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        perfiles.append({"id": d["id"], "nombre": d["nombre"], "descripcion": d.get("descripcion", "")})
    datos = {
        "ejemplos": [
            {"id": "clinica_csv", "nombre": "Base de pacientes de la clínica", "formato": "csv",
             "archivo": "clinica_dental.csv", "contenido": csv_text},
            {"id": "ficha", "nombre": "Ficha clínica escaneada a texto", "formato": "txt",
             "archivo": "ficha_clinica.txt", "contenido": ficha},
            {"id": "contrato", "nombre": "Contrato de trabajo", "formato": "txt",
             "archivo": "contrato_trabajo.txt", "contenido": contrato},
        ],
        "atributos": json.loads((PRE / "atributos.json").read_text(encoding="utf-8")),
        "poblacion": json.loads((PRE / "poblacion.json").read_text(encoding="utf-8")),
        "perfiles": perfiles,
    }
    js = "// Generado por scripts/generar_ejemplos_prototipo.py. Todo es ficticio.\n"
    js += "window.ARGUS_DATOS = " + json.dumps(datos, ensure_ascii=False) + ";\n"
    (WEB / "prototipo-datos.js").write_text(js, encoding="utf-8")
    print("ok:", OUT, WEB / "prototipo-datos.js")


if __name__ == "__main__":
    main()
