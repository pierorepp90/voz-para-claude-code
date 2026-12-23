import importlib.util

import numpy as np
import pytest

from voz.motores import crear_motor


def test_crear_motor_desconocido_falla():
    with pytest.raises(ValueError):
        crear_motor("nada", {})


def test_motor_no_baja_con_sin_descarga(tmp_path, monkeypatch):
    if importlib.util.find_spec("piper") is None:
        pytest.skip("extra piper no instalado")
    monkeypatch.setenv("VOZ_MODELOS", str(tmp_path))
    monkeypatch.setenv("VOZ_SIN_DESCARGA", "1")
    with pytest.raises(FileNotFoundError):
        crear_motor("piper", {"voz": "es_AR-daniela-high"})
    assert list((tmp_path / "piper").iterdir()) == []


def test_daniela_devuelve_audio_valido():
    if importlib.util.find_spec("piper") is None:
        pytest.skip("extra piper no instalado")
    motor = crear_motor("piper", {"voz": "es_AR-daniela-high"})
    audio = motor.sintetizar("Hola.")
    assert audio.ndim == 1
    assert audio.dtype == np.float32
    assert audio.shape[0] > 0.3 * motor.frecuencia
    assert np.abs(audio).max() <= 1.0
