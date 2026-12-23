"""Piper: rápido, corre en CPU. Voces de rhasspy/piper-voices."""
from __future__ import annotations

import os

import numpy as np
from piper_tts import PiperVoice

from .base import carpeta_modelos, normalizar


class PiperMotor:
    nombre = "piper"

    def __init__(self, voz: str = "es_AR-daniela-high"):
        carpeta = carpeta_modelos("piper")
        modelo = carpeta / f"{voz}.onnx"
        if not modelo.exists():
            # En el plugin la voz la baja la preparación, con su huella: el motor no baja nada.
            if os.environ.get("VOZ_SIN_DESCARGA"):
                raise FileNotFoundError(f"falta la voz {modelo}")
            from piper_tts.download_voices import download_voice

            download_voice(voz, carpeta)
        self.voz = voz
        self._voz = PiperVoice.load(modelo)
        self.frecuencia = int(self._voz.config.sample_rate)

    def sintetizar(self, texto: str) -> np.ndarray:
        partes = [c.audio_float_array for c in self._voz.synthesize(texto)]
        if not partes:
            return np.zeros(0, dtype=np.float32)
        return normalizar(np.concatenate(partes))
