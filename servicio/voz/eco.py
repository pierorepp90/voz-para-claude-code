"""¿El micrófono oye a la voz? Con parlantes sí (eco); con auriculares no.

Mientras la voz habla se guardan dos envolventes (energía cada 20 ms), cada valor con la hora en que se escribió
al parlante o se grabó en el micrófono, y se comparan sobre una misma línea de tiempo: si se parecen con un
retraso de hasta 600 ms y lo que entra está bien por encima del ruido de fondo, hay eco: son parlantes.

Lo seguro gana: una sola medida con eco alcanza para «parlantes» (el micrófono no escucha mientras la voz
habla); para «auriculares» hacen falta tres medidas limpias seguidas. Lo aprendido se guarda en un archivo y vale
para el próximo arranque: si cambiaron los auriculares por parlantes, la primera medida con eco lo corrige.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("voz")
MODOS_GUARDABLES = ("auriculares", "parlantes")

CUADRO_S = 0.02
RETRASO_MIN_S = -0.1
RETRASO_MAX_S = 0.6
CORRELACION_MIN = 0.5
VECES_AMBIENTE = 2.0
MEDIDA_MIN_S = 1.0
LIMPIAS_PARA_AURICULARES = 3
SOLAPE_MIN = 10


def envolvente(audio: np.ndarray, frecuencia: int, cuadro_s: float = CUADRO_S) -> np.ndarray:
    """Energía (raíz cuadrática media) de cada cuadro de 20 ms."""
    paso = max(1, int(frecuencia * cuadro_s))
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    n = len(audio) // paso
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    return np.sqrt(np.mean(audio[: n * paso].reshape(n, paso) ** 2, axis=1)).astype(np.float32)


def energia(audio: np.ndarray) -> float:
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    return float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0


def en_rejilla(pares: list[tuple[float, float]], desde: float, n: int, rellenar: bool) -> np.ndarray:
    """Pone valores con hora sobre una rejilla de 20 ms que arranca en <desde>. Con rellenar, los huecos entre
    valores se interpolan (el micrófono da un valor cada 30 ms); sin rellenar quedan en cero (pausas de la voz)."""
    rejilla = np.zeros(max(n, 0), dtype=np.float32)
    if not pares or n <= 0:
        return rejilla
    horas = np.array([t for t, _ in pares], dtype=np.float64)
    valores = np.array([v for _, v in pares], dtype=np.float32)
    if rellenar:
        orden = np.argsort(horas)
        puntos = desde + np.arange(n) * CUADRO_S
        dentro = (puntos >= horas[orden[0]]) & (puntos <= horas[orden[-1]])
        rejilla[dentro] = np.interp(puntos[dentro], horas[orden], valores[orden])
        return rejilla
    indices = np.round((horas - desde) / CUADRO_S).astype(int)
    validos = (indices >= 0) & (indices < n)
    np.maximum.at(rejilla, indices[validos], valores[validos])
    return rejilla


def _correlacion(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 2 or a.std() == 0 or b.std() == 0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def se_oye(salida: np.ndarray, entrada: np.ndarray, ambiente: float) -> bool:
    """salida y entrada sobre la misma rejilla (entrada puede seguir después). ¿Entra lo que sale, algo después?"""
    n = len(salida)
    if n < SOLAPE_MIN or len(entrada) < SOLAPE_MIN:
        return False
    tramo = entrada[: n + int(RETRASO_MAX_S / CUADRO_S)]
    if float(tramo.mean()) <= VECES_AMBIENTE * max(ambiente, 1e-6):
        return False
    mejor = 0.0
    for r in range(int(RETRASO_MIN_S / CUADRO_S), int(RETRASO_MAX_S / CUADRO_S) + 1):
        desde = max(0, -r)
        hasta = min(n, len(entrada) - r)
        if hasta - desde < SOLAPE_MIN:
            continue
        mejor = max(mejor, _correlacion(salida[desde:hasta], entrada[desde + r : hasta + r]))
    return mejor > CORRELACION_MIN


class Eco:
    """El modo de escucha: «desconocido» hasta saberlo (se trata como parlantes), «auriculares» o «parlantes»."""

    def __init__(self, ruta: Path | None = None):
        self._ruta = ruta
        self.modo = "desconocido"
        self._limpias = 0
        if ruta is not None:
            try:
                guardado = json.loads(Path(ruta).read_text(encoding="utf-8")).get("modo")
            except (OSError, ValueError, AttributeError):
                guardado = None
            if guardado in MODOS_GUARDABLES:
                self.modo = guardado

    def _cambiar(self, modo: str) -> None:
        if modo == self.modo:
            return
        self.modo = modo
        if self._ruta is not None:
            try:
                Path(self._ruta).write_text(json.dumps({"modo": modo}), encoding="utf-8")
            except OSError as error:
                log.warning("no pude guardar el modo del micrófono: %s", error)

    def registrar(self, salida: np.ndarray, entrada: np.ndarray, ambiente: float) -> None:
        if len(salida) * CUADRO_S < MEDIDA_MIN_S:
            return
        if se_oye(salida, entrada, ambiente):
            self.se_oyo()
            return
        self._limpias += 1
        if self._limpias >= LIMPIAS_PARA_AURICULARES:
            self._cambiar("auriculares")

    def se_oyo(self) -> None:
        self._cambiar("parlantes")
        self._limpias = 0
