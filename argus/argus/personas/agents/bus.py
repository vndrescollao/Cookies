"""Bus de eventos por escaneo: alimenta el SSE que hace crecer el grafo en vivo."""
from __future__ import annotations

import asyncio
from collections import defaultdict

_history: dict[str, list[dict]] = defaultdict(list)
_subs: dict[str, list[asyncio.Queue]] = defaultdict(list)


def publish(scan_id: str, event: str, data: dict) -> None:
    msg = {"event": event, "data": data}
    _history[scan_id].append(msg)
    for q in list(_subs[scan_id]):
        q.put_nowait(msg)


def subscribe(scan_id: str) -> tuple[list[dict], asyncio.Queue]:
    q: asyncio.Queue = asyncio.Queue()
    _subs[scan_id].append(q)
    return list(_history[scan_id]), q


def unsubscribe(scan_id: str, q: asyncio.Queue) -> None:
    if q in _subs[scan_id]:
        _subs[scan_id].remove(q)
