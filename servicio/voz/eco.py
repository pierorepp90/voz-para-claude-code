"""¿El micrófono oye a la voz? Con parlantes sí (eco); con auriculares no.

Mientras la voz habla se guardan dos envolventes (energía cada 20 ms): la de lo que sale y la de lo que entra
por el micrófono. Si se parecen con un retraso de hasta 300 ms y lo que entra está bien por encima del ruido de
fondo, hay eco: son parlantes. Se vuelve a medir cada vez que la voz dice algo de al menos un segundo.
"""
from __future__ import annotations

import numpy as np

CUADRO_S = 0.02
RETRASO_MAX_S = 0.3
CORRELACION_MIN = 0.5
VECES_AMBIENTE = 2.0
MEDIDA_MIN_S = 1.0


def envolvente(audio: np.ndarray, frecuencia: int, cuadro_s: float = CUADRO_S) -> np.ndarray:
    """Energía (raíz cuadrática media) de cada cuadro de 20 ms."""
    paso = max(1, int(frecuencia * cuadro_s))
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    n = len(audio) // paso
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    return np.sqrt(np.mean(audio[: n * paso].reshape(n, paso) ** 2, axis=1)).astype(np.float32)


def _correlacion(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 2 or a.std() == 0 or b.std() == 0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def se_oye(salida: np.ndarray, entrada: np.ndarray, ambiente: float) -> bool:
    n = min(len(salida), len(entrada))
    if n < 10:
        return False
    salida, entrada = salida[:n], entrada[:n]
    if float(entrada.mean()) <= VECES_AMBIENTE * max(ambiente, 1e-6):
        return False
    retraso_max = min(int(RETRASO_MAX_S / CUADRO_S), n - 10)
    mejor = max(_correlacion(salida[: n - r], entrada[r:]) for r in range(retraso_max + 1))
    return mejor > CORRELACION_MIN


class Eco:
    """El modo de escucha: «desconocido» hasta la primera medida, después «auriculares» o «parlantes»."""

    def __init__(self):
        self.modo = "desconocido"

    def registrar(self, salida: np.ndarray, entrada: np.ndarray, ambiente: float) -> None:
        if len(salida) * CUADRO_S < MEDIDA_MIN_S:
            return
        self.modo = "parlantes" if se_oye(salida, entrada, ambiente) else "auriculares"
