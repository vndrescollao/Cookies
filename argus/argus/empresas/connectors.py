"""Conectores de SOLO LECTURA: SQLite, Postgres, MySQL, CSV, Excel, PDF y Word.

La solo lectura se impone en la conexión, no solo en la buena intención:
  * SQLite: se abre con `mode=ro` (el archivo no se puede modificar).
  * Postgres: `default_transaction_read_only=on` en la sesión.
  * MySQL: `SET SESSION TRANSACTION READ ONLY` al conectar.
  * CSV/Excel: se leen como archivos; nunca se escriben.
Recomendación para producción: además, un usuario de base de datos con
permiso solo de SELECT, creado por la PYME.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SAMPLE_ROWS = 200  # filas que se miran por columna para descubrir datos
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ConnectorError(RuntimeError):
    pass


def _safe(name: str) -> str:
    if not _IDENT.match(name):
        raise ConnectorError(f"Nombre de tabla o columna no permitido: {name!r}")
    return name


@dataclass
class Table:
    name: str
    columns: list[str]
    rows: int


class Connector:
    type = "base"

    def tables(self) -> list[Table]:
        raise NotImplementedError

    def sample(self, table: str, column: str, n: int = SAMPLE_ROWS) -> list[Any]:
        raise NotImplementedError

    def find(self, table: str, column: str, value: str, limit: int = 50) -> list[dict]:
        """Filas donde `column` coincide con `value` (para atender derechos)."""
        raise NotImplementedError


class SQLConnector(Connector):
    def __init__(self, url: str):
        try:
            from sqlalchemy import create_engine, event, inspect
        except ImportError as exc:
            raise ConnectorError("Instala SQLAlchemy: pip install sqlalchemy") from exc
        self.url = url
        if url.startswith("sqlite"):
            path = url.split("///", 1)[1]
            if not Path(path).exists():
                raise ConnectorError(f"No existe la base {path}")
            self.type = "sqlite"
            self.engine = create_engine(f"sqlite:///file:{path}?mode=ro&uri=true")
        elif url.startswith("postgresql"):
            self.type = "postgres"  # pip install psycopg[binary]
            self.engine = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})
        elif url.startswith("mysql"):
            self.type = "mysql"  # pip install pymysql  (url mysql+pymysql://...)
            self.engine = create_engine(url)

            @event.listens_for(self.engine, "connect")
            def _ro(dbapi_conn, _):  # pragma: no cover - requiere MySQL
                cur = dbapi_conn.cursor()
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                cur.close()
        else:
            raise ConnectorError("URL no soportada (sqlite:///, postgresql://, mysql+pymysql://)")
        self._inspect = inspect

    def _q(self, sql: str, params: dict | None = None) -> list[dict]:
        from sqlalchemy import text

        with self.engine.connect() as c:
            return [dict(r._mapping) for r in c.execute(text(sql), params or {})]

    def tables(self) -> list[Table]:
        insp = self._inspect(self.engine)
        out = []
        for t in insp.get_table_names():
            if t.startswith(("sqlite_", "argus_respaldo")):
                continue
            cols = [c["name"] for c in insp.get_columns(t)]
            n = self._q(f'SELECT COUNT(*) AS n FROM "{_safe(t)}"')[0]["n"]
            out.append(Table(t, cols, n))
        return out

    def sample(self, table, column, n=SAMPLE_ROWS):
        t, c = _safe(table), _safe(column)
        rows = self._q(f'SELECT "{c}" AS v FROM "{t}" WHERE "{c}" IS NOT NULL LIMIT :n', {"n": n})
        return [r["v"] for r in rows]

    def find(self, table, column, value, limit=50):
        t, c = _safe(table), _safe(column)
        as_text = "CHAR" if self.type == "mysql" else "TEXT"
        return self._q(f'SELECT * FROM "{t}" WHERE LOWER(CAST("{c}" AS {as_text})) = LOWER(:v) LIMIT :n',
                       {"v": value, "n": limit})


class FileConnector(Connector):
    """CSV (una tabla) o Excel (una tabla por hoja)."""

    def __init__(self, path: str):
        p = Path(path)
        if not p.exists():
            raise ConnectorError(f"No existe el archivo {path}")
        self.path = p
        self._data: dict[str, list[dict]] = {}
        if p.suffix.lower() == ".csv":
            self.type = "csv"
            with p.open(encoding="utf-8-sig", newline="") as fh:
                self._data[_table_name(p.stem)] = list(csv.DictReader(fh))
        elif p.suffix.lower() in {".xlsx", ".xlsm"}:
            self.type = "excel"
            try:
                import openpyxl
            except ImportError as exc:
                raise ConnectorError("Instala openpyxl: pip install openpyxl") from exc
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
            for ws in wb.worksheets:
                rows = list(ws.iter_rows(values_only=True))
                if not rows:
                    continue
                head = [str(h or f"col{i}") for i, h in enumerate(rows[0])]
                self._data[_table_name(ws.title)] = [dict(zip(head, r)) for r in rows[1:]]
        else:
            raise ConnectorError("Formato no soportado (usa .csv o .xlsx)")

    def tables(self):
        return [Table(t, list(rows[0].keys()) if rows else [], len(rows)) for t, rows in self._data.items()]

    def sample(self, table, column, n=SAMPLE_ROWS):
        return [r.get(column) for r in self._data.get(table, [])[:n] if r.get(column) not in (None, "")]

    def find(self, table, column, value, limit=50):
        v = str(value).lower()
        return [r for r in self._data.get(table, []) if str(r.get(column, "")).lower() == v][:limit]


DOCUMENT_TYPES = {"pdf", "docx", "txt"}


class DocumentConnector(Connector):
    """PDF o Word como una tabla «documento» con un párrafo por fila (columna «texto»)."""

    def __init__(self, path: str):
        p = Path(path)
        if not p.exists():
            raise ConnectorError(f"No existe el archivo {path}")
        self.path = p
        self.paragraphs = read_paragraphs(p)
        self.type = {".pdf": "pdf", ".txt": "txt"}.get(p.suffix.lower(), "docx")

    def tables(self):
        return [Table("documento", ["texto"], len(self.paragraphs))]

    def sample(self, table, column, n=SAMPLE_ROWS):
        return self.paragraphs[:n]

    def find(self, table, column, value, limit=50):
        v = str(value).lower()
        return [{"parrafo": i + 1, "texto": t} for i, t in enumerate(self.paragraphs) if v in t.lower()][:limit]


def read_paragraphs(p: Path) -> list[str]:
    suffix = p.suffix.lower()
    if suffix == ".docx":
        try:
            import docx
        except ImportError as exc:
            raise ConnectorError("Instala python-docx: pip install python-docx") from exc
        return [t for t in (par.text.strip() for par in docx.Document(str(p)).paragraphs) if t]
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ConnectorError("Instala pypdf: pip install pypdf") from exc
        out = []
        for page in PdfReader(str(p)).pages:
            for line in (page.extract_text() or "").splitlines():
                if line.strip():
                    out.append(" ".join(line.split()))
        return out
    if suffix == ".txt":
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        return [" ".join(t.split()) for t in text.splitlines() if t.strip()]
    raise ConnectorError("Documento no soportado (usa .pdf, .docx o .txt)")


def _table_name(s: str) -> str:
    return re.sub(r"\W+", "_", s).strip("_") or "hoja"


def open_connector(type_: str, target: str) -> Connector:
    if type_ in {"sqlite", "postgres", "mysql"}:
        if type_ == "sqlite" and not target.startswith("sqlite"):
            target = f"sqlite:///{target}"
        return SQLConnector(target)
    if type_ in {"csv", "excel"}:
        return FileConnector(target)
    if type_ in DOCUMENT_TYPES:
        return DocumentConnector(target)
    raise ConnectorError(f"Tipo de conexión desconocido: {type_}")
