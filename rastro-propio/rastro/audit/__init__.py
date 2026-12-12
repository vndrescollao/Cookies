"""Bitácora firmada con hash encadenado.

Cada entrada guarda el hash de la anterior: si alguien borra o edita una
línea, la cadena se rompe y /audit lo muestra. Además, cada hash va firmado
con HMAC usando RASTRO_SECRET.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone

from .. import config, db

GENESIS = "0" * 64


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(prev_hash: str, ts: str, actor: str, action: str, detail: str) -> str:
    payload = json.dumps([prev_hash, ts, actor, action, detail], ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def _sign(h: str) -> str:
    return hmac.new(config.SECRET.encode(), h.encode(), hashlib.sha256).hexdigest()


def log(actor: str, action: str, **detail) -> dict:
    """Agrega una entrada. `detail` nunca debe llevar secretos ni códigos OTP."""
    detail_s = json.dumps(detail, ensure_ascii=False, sort_keys=True)
    with db._lock:  # la lectura del último hash y la inserción van juntas
        c = db.conn()
        last = c.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = last["hash"] if last else GENESIS
        ts = _now()
        h = _digest(prev, ts, actor, action, detail_s)
        c.execute(
            "INSERT INTO audit (ts, actor, action, detail, prev_hash, hash, signature)"
            " VALUES (?,?,?,?,?,?,?)",
            (ts, actor, action, detail_s, prev, h, _sign(h)),
        )
        c.commit()
    return {"ts": ts, "actor": actor, "action": action, "hash": h}


def entries(limit: int = 500) -> list[dict]:
    rows = db.all_rows("SELECT * FROM audit ORDER BY seq ASC LIMIT ?", (limit,))
    for r in rows:
        r["detail"] = json.loads(r["detail"])
    return rows


def verify() -> dict:
    """Recorre la cadena completa y dice dónde se rompe, si se rompe."""
    prev = GENESIS
    rows = db.all_rows("SELECT * FROM audit ORDER BY seq ASC")
    for r in rows:
        expected = _digest(prev, r["ts"], r["actor"], r["action"], r["detail"])
        if r["prev_hash"] != prev or r["hash"] != expected:
            return {"ok": False, "broken_at": r["seq"], "entries": len(rows)}
        if not hmac.compare_digest(r["signature"], _sign(r["hash"])):
            return {"ok": False, "broken_at": r["seq"], "reason": "firma", "entries": len(rows)}
        prev = r["hash"]
    return {"ok": True, "entries": len(rows), "head": prev}
