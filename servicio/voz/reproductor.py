"""Reproduce audio por los parlantes en bloques cortos, para poder pausarlo o cortarlo al instante."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Callable

import numpy as np

BLOQUE_S = 0.1


def _salida_por_defecto(frecuencia: int):
    import sounddevice as sd

    return sd.OutputStream(samplerate=frecuencia, channels=1, dtype="float32", latency="low")


class Reproductor:
    def __init__(self, abrir_salida: Callable[[int], object] | None = None):
        self._abrir = abrir_salida or _salida_por_defecto
        self._detener = threading.Event()
        self._sigue = threading.Event()
        self._sigue.set()
        self._reproduciendo = False
        self._escribio = False
        # quien quiera saber qué suena (el micrófono, para medir el eco); se llama con cada bloque escrito
        self.al_sonar: Callable[[np.ndarray, int], None] | None = None

    @property
    def sonando(self) -> bool:
        """Sale sonido: ya se escribió algo de este texto y no está en pausa (armar la frase no es sonar)."""
        return self._reproduciendo and self._escribio and self._sigue.is_set()

    @contextmanager
    def sesion(self, frecuencia: int):
        """Una sola salida de sonido para todo un texto. Al terminar espera a que suene todo; si la cortaron, aborta."""
        self._detener.clear()
        self._escribio = False
        self._reproduciendo = True
        try:
            with self._abrir(frecuencia) as salida:
                sesion = _Sesion(self, salida, frecuencia)
                try:
                    yield sesion
                finally:
                    if sesion.cortada or self._detener.is_set():
                        salida.abort()
                    else:
                        salida.stop()  # espera a que suene todo (sounddevice también lo hace al salir del with)
        finally:
            self._reproduciendo = False
            self._escribio = False

    def reproducir(self, audio: np.ndarray, frecuencia: int) -> None:
        """Bloquea hasta terminar o hasta que se llame a detener(). En pausa, espera sin avanzar."""
        with self.sesion(frecuencia) as sesion:
            sesion.reproducir(audio)

    def detener(self) -> None:
        self._detener.set()

    def alternar_pausa(self) -> bool:
        """Pausa o reanuda. Devuelve True si quedó en pausa. Si no está sonando nada, no pausa."""
        if not self._reproduciendo:
            self._sigue.set()
            return False
        if self._sigue.is_set():
            self._sigue.clear()
            return True
        self._sigue.set()
        return False

    def reanudar(self) -> None:
        self._sigue.set()


class _Sesion:
    def __init__(self, reproductor: Reproductor, salida, frecuencia: int):
        self._rep = reproductor
        self._salida = salida
        self._paso = max(1, int(frecuencia * BLOQUE_S))
        self._frecuencia = frecuencia
        self.cortada = False

    def reproducir(self, audio: np.ndarray) -> bool:
        """Escribe el audio en bloques cortos. Devuelve False si lo cortaron."""
        rep = self._rep
        for i in range(0, max(len(audio), 1), self._paso):
            while not rep._sigue.wait(0.05) and not rep._detener.is_set():
                pass
            if rep._detener.is_set():
                self.cortada = True
                return False
            if len(audio):
                bloque = np.ascontiguousarray(audio[i : i + self._paso], dtype=np.float32)
                self._salida.write(bloque)
                rep._escribio = True
                if rep.al_sonar is not None:
                    try:
                        rep.al_sonar(bloque, self._frecuencia)
                    except Exception:
                        pass  # quien escucha no corta la voz
        return True
