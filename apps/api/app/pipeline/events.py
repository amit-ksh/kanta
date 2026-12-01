"""In-process async pub/sub for run events (feeds the SSE endpoint)."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

SENTINEL: dict[str, Any] = {"type": "__end__"}


class EventBus:
    def __init__(self, history_limit: int = 500) -> None:
        self._subs: dict[str, list[asyncio.Queue]] = defaultdict(list)
        self._history: dict[str, list[dict]] = defaultdict(list)
        self._done: set[str] = set()
        self._limit = history_limit

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        h = self._history[run_id]
        h.append(event)
        if len(h) > self._limit:
            del h[0]
        for q in list(self._subs[run_id]):
            q.put_nowait(event)

    def finish(self, run_id: str) -> None:
        self._done.add(run_id)
        for q in list(self._subs[run_id]):
            q.put_nowait(SENTINEL)

    def active(self, run_id: str) -> bool:
        """True while this process is running the run (history seen, not finished)."""
        return run_id in self._history and run_id not in self._done

    async def subscribe(self, run_id: str):
        """Yield history first, then live events until the run finishes."""
        q: asyncio.Queue = asyncio.Queue()
        self._subs[run_id].append(q)
        try:
            for e in list(self._history[run_id]):
                yield e
            if run_id in self._done:
                return
            while True:
                e = await q.get()
                if e is SENTINEL:
                    return
                yield e
        finally:
            self._subs[run_id].remove(q)


bus = EventBus()
