"""Las piezas reales del micrófono: los modelos (bajados con huella), el detector de voz Silero y el reconocedor
Parakeet, los dos en onnxruntime (ver reconocedor.py), y la captura con sounddevice. Lo que se puede probar sin
micrófono ni modelos vive en oido.py."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tarfile
from pathlib import Path
from typing import Callable

import numpy as np

from collections import deque

from .eco import Eco
from .oido import FRECUENCIA, Oido

log = logging.getLogger("voz")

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


UMBRAL = 0.5  # probabilidad de voz para empezar una frase
UMBRAL_BAJO = 0.35  # por debajo, cuenta como silencio dentro de la frase
VOZ_MIN_S = 0.25
VOZ_CLARA_MIN_S = 0.5  # con probabilidad de voz alta (UMBRAL): un golpe, una tos o un murmullo no llegan
FRASE_MAX_S = 60.0
ANTES_S = 0.6  # lo que se guarda de antes de que arranque: la primera palabra suele salir floja y Silero tarda en afirmarse
DESPUES_S = 0.2
CALLADO_PARA_HABLANDO_S = 0.25


class DetectorSilero:
    """Corta frases: arranca cuando la probabilidad de voz pasa UMBRAL y la entrega a los SILENCIO_PARA_MANDAR_S
    de silencio (o a los 60 s). <probabilidad> toma ventanas de 512 muestras a 16 kHz."""

    def __init__(self, probabilidad: Callable[[np.ndarray], float]):
        self.probabilidad = probabilidad
        self.reiniciar()

    def reiniciar(self) -> None:
        if hasattr(self.probabilidad, "reiniciar"):
            self.probabilidad.reiniciar()
        self._resto = np.zeros(0, dtype=np.float32)
        self._antes: deque[np.ndarray] = deque(maxlen=max(1, round(ANTES_S * FRECUENCIA / VENTANA)))
        self._frase: list[np.ndarray] = []
        self._en_voz = False
        self._callado = 0
        self._voz = 0
        self._clara = 0
        self._listas: list[np.ndarray] = []

    def alimentar(self, muestras: np.ndarray) -> list[np.ndarray]:
        self._resto = np.concatenate([self._resto, np.asarray(muestras, dtype=np.float32).reshape(-1)])
        while len(self._resto) >= VENTANA:
            self._ventana(self._resto[:VENTANA])
            self._resto = self._resto[VENTANA:]
        listas, self._listas = self._listas, []
        return listas

    def _ventana(self, ventana: np.ndarray) -> None:
        p = float(self.probabilidad(ventana))
        if not self._en_voz:
            self._antes.append(ventana)
            if p >= UMBRAL:
                self._en_voz, self._frase, self._callado, self._voz, self._clara = True, list(self._antes), 0, VENTANA, VENTANA
                self._antes.clear()
            return
        self._frase.append(ventana)
        if p >= UMBRAL_BAJO:
            self._callado = 0
            self._voz += VENTANA
            if p >= UMBRAL:
                self._clara += VENTANA
        else:
            self._callado += VENTANA
        if self._callado >= SILENCIO_PARA_MANDAR_S * FRECUENCIA:
            self._terminar(recortar=True)
        elif len(self._frase) * VENTANA >= FRASE_MAX_S * FRECUENCIA:
            self._terminar(recortar=False)

    def _terminar(self, recortar: bool) -> None:
        audio = np.concatenate(self._frase)
        if recortar:
            audio = audio[: len(audio) - self._callado + int(DESPUES_S * FRECUENCIA)]
        if self._voz >= VOZ_MIN_S * FRECUENCIA and self._clara >= VOZ_CLARA_MIN_S * FRECUENCIA:
            self._listas.append(audio)
        elif self._voz >= VOZ_MIN_S * FRECUENCIA:
            log.info("descarté un sonido: %.2f s de voz clara, hace falta %.1f", self._clara / FRECUENCIA, VOZ_CLARA_MIN_S)
        self._en_voz, self._frase, self._callado, self._voz, self._clara = False, [], 0, 0, 0

    def hablando(self) -> bool:
        return self._en_voz and self._callado < CALLADO_PARA_HABLANDO_S * FRECUENCIA


class ProbabilidadSilero:
    """Silero VAD v4 (16 kHz) en onnxruntime; guarda su estado entre ventanas."""

    def __init__(self, ruta: Path):
        from .reconocedor import sesion_onnx

        self.sesion = sesion_onnx(ruta)
        self.reiniciar()

    def reiniciar(self) -> None:
        self.h = np.zeros((2, 1, 64), dtype=np.float32)
        self.c = np.zeros((2, 1, 64), dtype=np.float32)

    def __call__(self, ventana: np.ndarray) -> float:
        p, self.h, self.c = self.sesion.run(None, {"x": ventana.reshape(1, -1).astype(np.float32), "h": self.h, "c": self.c})
        return float(np.asarray(p).reshape(-1)[0])


def crear_reconocedor(rutas: dict[str, Path], tipo: str) -> Callable[[np.ndarray], str]:
    if tipo != "nemo_transducer":
        raise ValueError(f"tipo de modelo desconocido: {tipo}")
    from .reconocedor import cargar_parakeet

    return cargar_parakeet(rutas)


def crear_detector(ruta: Path) -> DetectorSilero:
    return DetectorSilero(ProbabilidadSilero(ruta))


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
