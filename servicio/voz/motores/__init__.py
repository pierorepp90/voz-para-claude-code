"""Fábrica de motores de voz. El motor importa su librería sólo al crearse."""
from __future__ import annotations

from .base import Motor


def crear_motor(nombre: str, opciones: dict) -> Motor:
    if nombre == "piper":
        from .piper_motor import PiperMotor
        return PiperMotor(**opciones)
    raise ValueError(f"motor desconocido: {nombre}")
