import hashlib
import io
import json
import shutil
import tarfile
from pathlib import Path

import numpy as np

from voz.oido_real import DetectorSilero, asegurar_modelos, leer_manifiesto_oido


def test_manifiesto_del_oido_con_huellas():
    m = leer_manifiesto_oido()
    assert len(m["detector"]["sha256"]) == 64 and len(m["modelo"]["sha256"]) == 64
    assert m["modelo"]["tipo"] in ("nemo_transducer", "whisper")
    assert set(m["modelo"]["archivos"]) >= {"encoder", "decoder", "tokens"}


def _tar_bz2(carpeta: str, archivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tar:
        for nombre, datos in archivos.items():
            info = tarfile.TarInfo(f"{carpeta}/{nombre}")
            info.size = len(datos)
            tar.addfile(info, io.BytesIO(datos))
    return buf.getvalue()


def test_asegurar_baja_descomprime_y_no_repite(tmp_path):
    paquete = _tar_bz2("modelo-x", {"encoder.onnx": b"e", "decoder.onnx": b"d", "tokens.txt": b"t"})
    servidos = {"https://x/vad.onnx": b"vad", "https://x/modelo.tar.bz2": paquete}
    manifiesto = {
        "detector": {"url": "https://x/vad.onnx", "sha256": hashlib.sha256(b"vad").hexdigest(), "archivo": "vad.onnx"},
        "modelo": {"url": "https://x/modelo.tar.bz2", "sha256": hashlib.sha256(paquete).hexdigest(), "carpeta": "modelo-x",
                   "tipo": "whisper", "archivos": {"encoder": "encoder.onnx", "decoder": "decoder.onnx", "tokens": "tokens.txt"}},
    }
    bajadas = []

    def bajar(url, destino, huella):
        bajadas.append(url)
        datos = servidos[url]
        assert hashlib.sha256(datos).hexdigest() == huella
        destino.write_bytes(datos)

    rutas = asegurar_modelos(tmp_path, manifiesto, bajar)
    assert rutas["detector"].read_bytes() == b"vad"
    assert rutas["encoder"].read_bytes() == b"e" and rutas["tokens"].read_bytes() == b"t"
    assert not list(tmp_path.glob("*.tar.bz2"))
    asegurar_modelos(tmp_path, manifiesto, bajar)
    assert bajadas == ["https://x/vad.onnx", "https://x/modelo.tar.bz2"]


class VadFalso:
    """Como sherpa_onnx.VoiceActivityDetector: acepta ventanas de 512 y deja frases en una cola."""

    def __init__(self):
        self.ventanas = []
        self.cola = []

    def accept_waveform(self, muestras):
        assert len(muestras) == 512
        self.ventanas.append(muestras)
        if len(self.ventanas) == 3:
            self.cola.append(np.concatenate(self.ventanas))

    def empty(self):
        return not self.cola

    @property
    def front(self):
        class Segmento:
            samples = self.cola[0]

        return Segmento()

    def pop(self):
        self.cola.pop(0)

    def is_speech_detected(self):
        return bool(self.ventanas)

    def reset(self):
        self.ventanas, self.cola = [], []


def test_detector_silero_arma_ventanas_de_512_y_entrega_frases():
    vad = VadFalso()
    det = DetectorSilero(vad)
    assert det.alimentar(np.ones(480, dtype=np.float32)) == []
    assert det.alimentar(np.ones(480, dtype=np.float32)) == []
    frases = det.alimentar(np.ones(700, dtype=np.float32))
    assert len(frases) == 1 and len(frases[0]) == 1536
    assert det.hablando()
    det.reiniciar()
    assert not det.hablando() and det.alimentar(np.ones(100, dtype=np.float32)) == []


def _manifiesto(paquete):
    return {
        "detector": {"url": "https://x/vad.onnx", "sha256": hashlib.sha256(b"vad").hexdigest(), "archivo": "vad.onnx"},
        "modelo": {"url": "https://x/modelo.tar.bz2", "sha256": hashlib.sha256(paquete).hexdigest(), "carpeta": "modelo-x",
                   "tipo": "whisper", "archivos": {"encoder": "encoder.onnx", "decoder": "decoder.onnx", "tokens": "tokens.txt"}},
    }


def test_extraccion_cortada_no_deja_archivos_con_nombre_final_y_no_vuelve_a_bajar(tmp_path, monkeypatch):
    import pytest

    paquete = _tar_bz2("modelo-x", {"encoder.onnx": b"e" * 1000, "decoder.onnx": b"d", "tokens.txt": b"t"})
    servidos = {"https://x/vad.onnx": b"vad", "https://x/modelo.tar.bz2": paquete}
    bajadas = []

    def bajar(url, destino, huella):
        bajadas.append(url)
        destino.write_bytes(servidos[url])

    original = tarfile.TarFile.extractall

    def se_corta(self, path=".", *a, **k):
        Path(path, "modelo-x").mkdir(parents=True, exist_ok=True)
        Path(path, "modelo-x", "encoder.onnx").write_bytes(b"e" * 10)  # a medias
        raise KeyboardInterrupt("se apagó el servicio")

    monkeypatch.setattr(tarfile.TarFile, "extractall", se_corta)
    with pytest.raises(KeyboardInterrupt):
        asegurar_modelos(tmp_path, _manifiesto(paquete), bajar)
    assert not (tmp_path / "modelo-x").exists()
    monkeypatch.setattr(tarfile.TarFile, "extractall", original)
    rutas = asegurar_modelos(tmp_path, _manifiesto(paquete), bajar)
    assert rutas["encoder"].read_bytes() == b"e" * 1000
    assert bajadas == ["https://x/vad.onnx", "https://x/modelo.tar.bz2"]  # el paquete bueno no se vuelve a bajar
