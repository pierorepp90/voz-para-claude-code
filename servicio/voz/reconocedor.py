"""Pasa una frase a texto con Parakeet TDT 0.6B v3 (NVIDIA) corriendo en onnxruntime, sin otras librerías.

onnxruntime ya viene con Piper y está firmado por Microsoft: en Windows con Control inteligente de aplicaciones
anda, mientras que librerías sin firma (como sherpa-onnx) quedan bloqueadas. Los rasgos del audio se calculan
acá con numpy, igual que el preprocesador de NeMo con el que se entrenó el modelo: preénfasis 0,97, ventana
Hann de 25 ms cada 10 ms, FFT de 512, 128 filtros mel «slaney», logaritmo y normalización por filtro.
La decodificación es la codiciosa de TDT: en cada paso el modelo dice qué token sigue y cuántos cuadros saltar.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

FRECUENCIA = 16000
DURACIONES = 5  # TDT: saltos de 0 a 4 cuadros
MAX_SEGUIDOS = 10  # tokens seguidos sin avanzar de cuadro, por las dudas


def filtros_mel(frecuencia: int, n_fft: int, n_mels: int, fmin: float = 0.0, fmax: float | None = None) -> np.ndarray:
    """Banco de filtros mel como librosa (htk=False, norm="slaney")."""
    fmax = fmax or frecuencia / 2
    lineal = 200.0 / 3
    corte = 1000.0
    corte_mel = corte / lineal
    paso_log = np.log(6.4) / 27.0

    def a_mel(f):
        f = np.asarray(f, dtype=np.float64)
        return np.where(f >= corte, corte_mel + np.log(np.maximum(f, 1e-10) / corte) / paso_log, f / lineal)

    def a_hz(m):
        m = np.asarray(m, dtype=np.float64)
        return np.where(m >= corte_mel, corte * np.exp(paso_log * (m - corte_mel)), m * lineal)

    freqs = np.linspace(0, frecuencia / 2, 1 + n_fft // 2)
    puntos = a_hz(np.linspace(a_mel(fmin), a_mel(fmax), n_mels + 2))
    ancho = np.diff(puntos)
    rampas = puntos[:, None] - freqs[None, :]
    w = np.maximum(0, np.minimum(-rampas[:-2] / ancho[:-1, None], rampas[2:] / ancho[1:, None]))
    w *= (2.0 / (puntos[2:] - puntos[:-2]))[:, None]
    return w.astype(np.float32)


def _potencia(x: np.ndarray, n_fft: int, salto: int, largo_ventana: int) -> np.ndarray:
    """Espectro de potencia (filas: frecuencias), centrado como torch.stft con relleno de ceros."""
    x = np.pad(x, (n_fft // 2, n_fft // 2))
    ventana = np.zeros(n_fft, dtype=np.float32)
    inicio = (n_fft - largo_ventana) // 2
    ventana[inicio : inicio + largo_ventana] = np.hanning(largo_ventana + 1)[:-1]  # Hann periódica
    n = 1 + (len(x) - n_fft) // salto
    cuadros = np.lib.stride_tricks.as_strided(x, (n, n_fft), (x.strides[0] * salto, x.strides[0]))
    return (np.abs(np.fft.rfft(cuadros * ventana, axis=1)) ** 2).T.astype(np.float32)


def rasgos_parakeet(audio: np.ndarray, filtros: np.ndarray) -> np.ndarray:
    """[1, 128, cuadros] para el codificador de Parakeet."""
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    x = np.concatenate([audio[:1], audio[1:] - 0.97 * audio[:-1]]).astype(np.float32)
    mel = np.log(filtros @ _potencia(x, 512, 160, 400) + 2.0**-24)
    media = mel.mean(axis=1, keepdims=True)
    desvio = mel.std(axis=1, ddof=1, keepdims=True) + 1e-5
    return ((mel - media) / desvio)[None].astype(np.float32)


def probabilidad_de(logits: np.ndarray, token: int, cuantos: int) -> float:
    """La probabilidad que el modelo le dio al pedacito elegido, entre los <cuantos> primeros (el resto son duraciones)."""
    x = np.asarray(logits[:cuantos], dtype=np.float64)
    x = np.exp(x - x.max())
    return float(x[token] / x.sum())


class Parakeet:
    def __init__(self, codificador, decodificador, juntador, vocabulario: dict[int, str], filtros: np.ndarray | None = None):
        self.enc = codificador
        self.dec = decodificador
        self.jun = juntador
        self.vocabulario = vocabulario
        meta = codificador.get_modelmeta().custom_metadata_map
        self.blanco = int(meta["vocab_size"])
        self.capas = int(meta["pred_rnn_layers"])
        self.oculto = int(meta["pred_hidden"])
        self.filtros = filtros if filtros is not None else filtros_mel(FRECUENCIA, 512, int(meta.get("feat_dim", 128)))
        self._entradas_dec = [e.name for e in decodificador.get_inputs()]
        self._entradas_enc = [e.name for e in codificador.get_inputs()]
        self._entradas_jun = [e.name for e in juntador.get_inputs()]

    def _decodificar(self, token: int, s1: np.ndarray, s2: np.ndarray):
        n = self._entradas_dec
        salida = self.dec.run(None, {n[0]: np.array([[token]], np.int32), n[1]: np.array([1], np.int32), n[2]: s1, n[3]: s2})
        return salida[0], salida[2], salida[3]

    def __call__(self, audio: np.ndarray) -> str:
        r = rasgos_parakeet(audio, self.filtros)
        cod, largos = self.enc.run(None, {self._entradas_enc[0]: r, self._entradas_enc[1]: np.array([r.shape[2]], np.int64)})
        s1 = np.zeros((self.capas, 1, self.oculto), np.float32)
        s2 = np.zeros_like(s1)
        dec, n1, n2 = self._decodificar(self.blanco, s1, s2)
        tokens: list[int] = []
        seguridades: list[float] = []
        t, total, seguidos = 0, int(np.asarray(largos).reshape(-1)[0]), 0
        while t < total:
            logits = self.jun.run(None, {self._entradas_jun[0]: cod[:, :, t : t + 1], self._entradas_jun[1]: dec})[0].reshape(-1)
            token = int(np.argmax(logits[: self.blanco + 1]))
            salto = int(np.argmax(logits[self.blanco + 1 : self.blanco + 1 + DURACIONES]))
            if token != self.blanco:
                tokens.append(token)
                seguridades.append(probabilidad_de(logits, token, self.blanco + 1))
                s1, s2 = n1, n2
                dec, n1, n2 = self._decodificar(token, s1, s2)
                seguidos += 1
            if salto == 0 and (token == self.blanco or seguidos >= MAX_SEGUIDOS):
                salto = 1
            if salto:
                seguidos = 0
            t += salto
        # qué tan seguro estuvo, en promedio por pedacito: con ruido inventa frases con poca seguridad
        self.confianza = float(np.mean(seguridades)) if seguridades else 0.0
        return "".join(self.vocabulario.get(k, "") for k in tokens).replace("\u2581", " ").strip()


def sesion_onnx(ruta: Path):
    import onnxruntime as ort

    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
    opciones.log_severity_level = 3
    return ort.InferenceSession(str(ruta), opciones, providers=["CPUExecutionProvider"])


def leer_vocabulario(ruta: Path) -> dict[int, str]:
    vocabulario = {}
    for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
        partes = linea.rsplit(" ", 1)
        if len(partes) == 2 and partes[1].isdigit():
            vocabulario[int(partes[1])] = partes[0]
    return vocabulario


def cargar_parakeet(rutas: dict[str, Path]) -> Parakeet:
    return Parakeet(sesion_onnx(rutas["encoder"]), sesion_onnx(rutas["decoder"]), sesion_onnx(rutas["joiner"]),
                    leer_vocabulario(rutas["tokens"]))
