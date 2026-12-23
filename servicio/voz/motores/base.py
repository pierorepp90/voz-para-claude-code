"""Interfaz común de los motores de voz (texto → audio)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

import numpy as np


class Motor(Protocol):
    nombre: str
    frecuencia: int  # Hz

    def sintetizar(self, texto: str) -> np.ndarray:
        """Devuelve audio mono float32 en [-1, 1]."""
        ...


def carpeta_modelos(motor: str) -> Path:
    """modelos/<motor>/ en la raíz del repo (fuera de git). VOZ_MODELOS la pisa."""
    raiz = Path(os.environ.get("VOZ_MODELOS") or Path(__file__).resolve().parents[3] / "modelos")
    carpeta = raiz / motor
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def normalizar(audio: np.ndarray) -> np.ndarray:
    """Asegura mono float32 dentro de [-1, 1]."""
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    return np.clip(audio, -1.0, 1.0)
