"""Las piezas reales del micrófono: los modelos (bajados con huella), el detector de voz Silero, el reconocedor
de sherpa-onnx y la captura con sounddevice. Lo que se puede probar sin micrófono ni modelos vive en oido.py."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tarfile
from pathlib import Path
from typing import Callable

import numpy as np

from .eco import Eco
from .oido import FRECUENCIA, Oido

AQUI = Path(__file__).resolve().parents[1]
VENTANA = 512  # muestras que Silero toma por vez a 16 kHz
SILENCIO_PARA_MANDAR_S = 2.0
CUADRO_MICROFONO = 480  # 30 ms


def leer_manifiesto_oido() -> dict:
    ruta = Path(os.environ.get("VOZ_OIDO") or AQUI / "oido.json")
    return json.loads(ruta.read_text(encoding="utf-8"))


def _bajar_con_huella(url: str, destino: Path, huella: str) -> None:
    from preparar import _bajar

    _bajar(url, destino, huella)


def asegurar_modelos(carpeta: Path, manifiesto: dict, bajar: Callable[[str, Path, str], None] = _bajar_con_huella) -> dict[str, Path]:
    """Baja (con huella, retomando) y descomprime lo que falte. Devuelve la ruta de cada archivo por su papel."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    det = manifiesto["detector"]
    vad = carpeta / det["archivo"]
    if not vad.exists():
        bajar(det["url"], vad, det["sha256"])
    mod = manifiesto["modelo"]
    base = carpeta / mod["carpeta"]
    rutas = {papel: base / nombre for papel, nombre in mod["archivos"].items()}
    if not all(r.exists() for r in rutas.values()):
        paquete = carpeta / f"{mod['carpeta']}.tar.bz2"
        if not (paquete.exists() and _huella(paquete) == mod["sha256"]):
            bajar(mod["url"], paquete, mod["sha256"])
        # se descomprime aparte y recién completo toma su nombre: si se corta, no queda un modelo a medias
        aparte = carpeta / f"{mod['carpeta']}.parte"
        shutil.rmtree(aparte, ignore_errors=True)
        with tarfile.open(paquete, "r:bz2") as tar:
            tar.extractall(aparte, filter="data")
        armado = aparte / mod["carpeta"]
        faltan = [nombre for nombre in mod["archivos"].values() if not (armado / nombre).exists()]
        if faltan:
            shutil.rmtree(aparte, ignore_errors=True)
            raise FileNotFoundError(f"el modelo no trae {', '.join(faltan)}")
        shutil.rmtree(base, ignore_errors=True)
        os.replace(armado, base)
        shutil.rmtree(aparte, ignore_errors=True)
        paquete.unlink(missing_ok=True)
    return {"detector": vad, **rutas}


def _huella(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


class DetectorSilero:
    """Adapta sherpa_onnx.VoiceActivityDetector a lo que espera el oído: ventanas de 512 y frases enteras."""

    def __init__(self, vad):
        self.vad = vad
        self._resto = np.zeros(0, dtype=np.float32)

    def alimentar(self, muestras: np.ndarray) -> list[np.ndarray]:
        self._resto = np.concatenate([self._resto, np.asarray(muestras, dtype=np.float32).reshape(-1)])
        while len(self._resto) >= VENTANA:
            self.vad.accept_waveform(self._resto[:VENTANA])
            self._resto = self._resto[VENTANA:]
        frases = []
        while not self.vad.empty():
            frases.append(np.asarray(self.vad.front.samples, dtype=np.float32))
            self.vad.pop()
        return frases

    def hablando(self) -> bool:
        return bool(self.vad.is_speech_detected())

    def reiniciar(self) -> None:
        self.vad.reset()
        self._resto = np.zeros(0, dtype=np.float32)


def crear_reconocedor(rutas: dict[str, Path], tipo: str) -> Callable[[np.ndarray], str]:
    import sherpa_onnx

    hilos = max(1, min(4, (os.cpu_count() or 2) // 2))
    if tipo == "nemo_transducer":
        rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(rutas["encoder"]), decoder=str(rutas["decoder"]), joiner=str(rutas["joiner"]),
            tokens=str(rutas["tokens"]), num_threads=hilos, model_type="nemo_transducer",
        )
    elif tipo == "whisper":
        rec = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(rutas["encoder"]), decoder=str(rutas["decoder"]), tokens=str(rutas["tokens"]),
            language="es", task="transcribe", num_threads=hilos,
        )
    else:
        raise ValueError(f"tipo de modelo desconocido: {tipo}")

    def reconocer(audio: np.ndarray) -> str:
        flujo = rec.create_stream()
        flujo.accept_waveform(FRECUENCIA, np.asarray(audio, dtype=np.float32))
        rec.decode_stream(flujo)
        return flujo.result.text.strip()

    return reconocer


def crear_detector(ruta: Path) -> DetectorSilero:
    import sherpa_onnx

    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(ruta)
    config.silero_vad.threshold = 0.5
    config.silero_vad.min_silence_duration = SILENCIO_PARA_MANDAR_S
    config.silero_vad.min_speech_duration = 0.25
    config.silero_vad.max_speech_duration = 60
    config.sample_rate = FRECUENCIA
    return DetectorSilero(sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=90))


def crear_oido(carpeta: Path, locutor, eco: Eco | None = None) -> Oido:
    manifiesto = leer_manifiesto_oido()
    rutas = asegurar_modelos(carpeta, manifiesto)
    return Oido(crear_detector(rutas["detector"]), crear_reconocedor(rutas, manifiesto["modelo"]["tipo"]), locutor, eco or Eco())


def abrir_microfono(recibir: Callable[[np.ndarray], None]):
    """El micrófono por defecto, a 16 kHz mono, en cuadros de 30 ms. Devuelve algo con close()."""
    import sounddevice as sd

    def al_llegar(indata, frames, tiempo, estado):
        recibir(indata[:, 0].copy())

    entrada = sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32", blocksize=CUADRO_MICROFONO, callback=al_llegar)
    entrada.start()
    return entrada
