"""Cola de textos a decir: como mucho `maximo_espera` en espera; si llega otro, se descarta el más viejo."""
from __future__ import annotations

import threading
from collections import deque


class Cola:
    def __init__(self, maximo_espera: int = 2):
        self._items: deque[str] = deque(maxlen=maximo_espera)
        self._cond = threading.Condition()

    def agregar(self, texto: str) -> None:
        with self._cond:
            self._items.append(texto)  # deque con maxlen descarta el más viejo
            self._cond.notify()

    def siguiente(self, timeout: float | None = None) -> str | None:
        with self._cond:
            if not self._items:
                self._cond.wait(timeout)
            return self._items.popleft() if self._items else None

    def vaciar(self) -> None:
        with self._cond:
            self._items.clear()
