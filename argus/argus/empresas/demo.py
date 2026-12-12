"""Base de demo SINTÉTICA: una clínica dental ficticia.

Todo es inventado (nombres, RUT válidos pero generados, tarjetas de prueba).
Lo interesante: hay datos de salud escondidos en la columna libre
`atenciones.observaciones`, y números de tarjeta completos en `pagos`, como
pasa en muchas PYMES reales. Si se pasan las semillas verificadas del titular
de Argus Personas, se agrega como paciente para mostrar el flujo completo.
"""
from __future__ import annotations

import random
import sqlite3
from pathlib import Path

from argus.core import config
from argus.core.chile import rut_dv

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
]
TARJETAS_PRUEBA = ["4111111111111111", "5555555555554444", "4012888888881881", "378282246310005"]


def _rut(rng: random.Random) -> str:
    # 45 a 49 millones: fuera del rango de RUN asignados hoy, para no calzar con una persona real
    n = rng.randint(45_000_000, 49_999_999)
    return f"{n}-{rut_dv(n)}"


def create(path: Path | None = None, titular: dict | None = None, seed: int = 21719) -> Path:
    path = path or config.DB_PATH.parent / "demo" / "clinica_dental.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    rng = random.Random(seed)
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE pacientes (id INTEGER PRIMARY KEY, rut TEXT, nombre TEXT, email TEXT, telefono TEXT,
                            direccion TEXT, fecha_nacimiento TEXT, prevision TEXT);
    CREATE TABLE atenciones (id INTEGER PRIMARY KEY, paciente_id INTEGER, fecha TEXT, tratamiento TEXT,
                             observaciones TEXT);
    CREATE TABLE pagos (id INTEGER PRIMARY KEY, paciente_id INTEGER, fecha TEXT, monto INTEGER,
                        tarjeta TEXT);
    CREATE TABLE agenda (id INTEGER PRIMARY KEY, fecha TEXT, box TEXT, profesional TEXT);
    """)
    patients = []
    for i in range(1, 61):
        nom = f"{rng.choice(NOMBRES)} {rng.choice(APELLIDOS)} {rng.choice(APELLIDOS)}"
        user = nom.lower().split()[0] + "." + nom.lower().split()[1]
        user = user.translate(str.maketrans("áéíóúñ", "aeioun"))
        patients.append((i, _rut(rng), nom, f"{user}{i}@ejemplo.cl", f"+569{rng.randint(10_000_000, 99_999_999)}",
                         f"{rng.choice(CALLES)} {rng.randint(100, 2500)}, {rng.choice(COMUNAS)}",
                         f"{rng.randint(1950, 2015)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                         rng.choice(PREVISION)))
    if titular and (titular.get("email") or titular.get("rut")):
        patients.append((len(patients) + 1, titular.get("rut") or _rut(rng), titular.get("nombre") or "Titular Demo",
                         titular.get("email") or "", "+56911112222", "Paicaví 1000, Concepción", "1995-05-05",
                         "Fonasa B"))
    con.executemany("INSERT INTO pacientes VALUES (?,?,?,?,?,?,?,?)", patients)
    aid = pid = 1
    for p in patients:
        for _ in range(rng.randint(1, 3)):
            con.execute("INSERT INTO atenciones VALUES (?,?,?,?,?)",
                        (aid, p[0], f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
                         rng.choice(TRATAMIENTOS), rng.choice(OBS)))
            aid += 1
        if rng.random() < 0.6:
            con.execute("INSERT INTO pagos VALUES (?,?,?,?,?)",
                        (pid, p[0], "2026-11-15", rng.choice([25000, 45000, 180000]), rng.choice(TARJETAS_PRUEBA)))
            pid += 1
    for i in range(1, 21):
        con.execute("INSERT INTO agenda VALUES (?,?,?,?)", (i, f"2026-12-{i:02d}", f"Box {i % 3 + 1}", "Dra. Ejemplo"))
    con.commit()
    con.close()
    return path
