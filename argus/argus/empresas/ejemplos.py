"""Archivos de ejemplo SINTÉTICOS para la demostración (ningún dato es real).

Correos en ejemplo.cl, tarjetas de prueba de los procesadores de pago, teléfonos
+569 0000 xxxx y RUT con dígito verificador válido generados al azar con semilla fija.
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

from argus.core import config

from .demo import APELLIDOS, CALLES, COMUNAS, NOMBRES, TARJETAS_PRUEBA, _rut
from .demo import create as create_clinic

CATALOG = {
    "clinica": {"nombre": "Clínica dental (base de datos)", "formato": "sqlite",
                "descripcion": "Pacientes, atenciones con notas clínicas, pagos con tarjeta y agenda.",
                "archivo": "clinica_dental.db"},
    "tienda": {"nombre": "Clientes de una tienda (Excel)", "formato": "excel",
               "descripcion": "Planilla de clientes con RUT, contacto, tarjeta y observaciones.",
               "archivo": "clientes_tienda.xlsx"},
    "kine": {"nombre": "Pacientes de kinesiología (CSV)", "formato": "csv",
             "descripcion": "Planilla exportada de una agenda: contacto, diagnóstico y notas.",
             "archivo": "pacientes_kinesiologia.csv"},
    "ficha": {"nombre": "Ficha de atención psicológica (Word)", "formato": "docx",
              "descripcion": "Documento con identificación, contacto y antecedentes de salud.",
              "archivo": "ficha_atencion.docx"},
    "contrato": {"nombre": "Contrato de trabajo con anexo (PDF)", "formato": "pdf",
                 "descripcion": "Contrato con RUT, domicilio, cuenta bancaria y licencia médica.",
                 "archivo": "contrato_trabajo.pdf"},
}

NOTAS = ["Cliente frecuente, prefiere retiro en tienda.", "Paga en cuotas, llamar antes del despacho.",
         "Diabético, pide productos sin azúcar.", "Compra para su hija; embarazada, pide tallas maternales.",
         "Sin observaciones.", "Pidió factura a nombre de su empresa.",
         "Toma anticoagulantes, evitar productos con ginkgo."]
DIAGNOSTICOS = ["Lumbago mecánico", "Esguince de tobillo", "Tendinitis de hombro", "Cervicalgia",
                "Rehabilitación post operatoria de rodilla"]
NOTAS_KINE = ["Paciente con depresión en tratamiento, faltó a dos sesiones.", "Buena evolución.",
              "Diabética tipo 2, controlar glicemia antes de ejercicio.", "Hipertensión controlada.",
              "Derivado por traumatólogo.", "Embarazada de 20 semanas, adaptar ejercicios."]


def _person(rng: random.Random, i: int) -> dict:
    nombre = f"{rng.choice(NOMBRES)} {rng.choice(APELLIDOS)} {rng.choice(APELLIDOS)}"
    user = nombre.lower().split()[0].translate(str.maketrans("áéíóúñ", "aeioun"))
    return {"nombre": nombre, "rut": _rut(rng), "correo": f"{user}{i}@ejemplo.cl",
            "telefono": f"+56900{rng.randint(100000, 999999)}",
            "direccion": f"{rng.choice(CALLES)} {rng.randint(100, 2500)}, {rng.choice(COMUNAS)}"}


def _tienda(path: Path, rng: random.Random) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Clientes"
    ws.append(["Nombre", "RUT", "Correo", "Telefono", "Direccion", "Tarjeta", "Observaciones"])
    for i in range(1, 41):
        p = _person(rng, i)
        ws.append([p["nombre"], p["rut"], p["correo"], p["telefono"], p["direccion"],
                   rng.choice(TARJETAS_PRUEBA), rng.choice(NOTAS)])
    v = wb.create_sheet("Ventas")
    v.append(["Fecha", "Cliente", "Monto"])
    for i in range(1, 31):
        v.append([f"2026-11-{rng.randint(1, 28):02d}", f"Cliente {rng.randint(1, 40)}", rng.randint(5, 90) * 1000])
    wb.save(path)


def _kine(path: Path, rng: random.Random) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["nombre", "rut", "telefono", "correo", "diagnostico", "notas"])
        for i in range(1, 31):
            p = _person(rng, i)
            w.writerow([p["nombre"], p["rut"], p["telefono"], p["correo"], rng.choice(DIAGNOSTICOS),
                        rng.choice(NOTAS_KINE)])


def _ficha(path: Path, rng: random.Random) -> None:
    import docx

    p = _person(rng, 7)
    d = docx.Document()
    d.add_heading("Ficha de atención psicológica", 0)
    d.add_paragraph("Centro de Salud Mental Ejemplo SpA · documento ficticio para demostración")
    d.add_paragraph(f"Paciente: {p['nombre']}, RUT {p['rut']}.")
    d.add_paragraph(f"Contacto: {p['correo']} · {p['telefono']} · {p['direccion']}.")
    d.add_paragraph("Motivo de consulta: cuadro de ansiedad y episodios de depresión desde marzo de 2026, "
                    "asociados a sobrecarga laboral.")
    d.add_paragraph("Tratamiento: psicoterapia semanal. Indicado por psiquiatra: sertralina 50 mg.")
    d.add_paragraph("Antecedentes: hipertensión en control. Sin otros antecedentes relevantes.")
    d.add_paragraph("Próxima sesión: martes 16 de diciembre, 18:00 horas.")
    d.save(str(path))


def _contrato(path: Path, rng: random.Random) -> None:
    from .archivos import write_pdf

    p = _person(rng, 3)
    lines = [
        "En Concepción, a 1 de marzo de 2026, entre Comercial Ejemplo SpA, RUT 76.000.000-0, y "
        f"don(ña) {p['nombre']}, RUT {p['rut']}, domiciliado(a) en {p['direccion']}, se celebra el siguiente contrato.",
        "PRIMERO: El trabajador se desempeñará como vendedor en la sucursal del centro.",
        "SEGUNDO: La remuneración será de $650.000 mensuales, depositada en la cuenta RUT del Banco Ejemplo.",
        f"TERCERO: Para comunicaciones, el trabajador fija el correo {p['correo']} y el teléfono {p['telefono']}.",
        "ANEXO 1: Registro de licencias. Licencia médica de 14 días por depresión (junio 2026). "
        "Licencia de 5 días por cirugía (septiembre 2026).",
        "Firmado en dos ejemplares. Documento ficticio para demostración.",
    ]
    write_pdf(path, "Contrato de trabajo (ficticio)", lines)


def catalog() -> list[dict]:
    return [{"id": k, **{x: v[x] for x in ("nombre", "descripcion", "formato")}} for k, v in CATALOG.items()]


def build(example_id: str) -> Path:
    if example_id not in CATALOG:
        raise KeyError(example_id)
    folder = config.DB_PATH.parent / "demo"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / CATALOG[example_id]["archivo"]
    rng = random.Random(21719 + sorted(CATALOG).index(example_id))
    if example_id == "clinica":
        return create_clinic(path)
    {"tienda": _tienda, "kine": _kine, "ficha": _ficha, "contrato": _contrato}[example_id](path, rng)
    return path
