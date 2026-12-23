"""El micrófono siempre abierto: junta lo que dice la persona y, a los dos segundos de silencio, lo pasa a texto.

El detector de voz (Silero, en oido_real.py) corta cada frase; el reconocedor la pasa a texto; filtrar() descarta
ruidos, muletillas, frases de una palabra y lo que acaba de decir la propia voz. Lo que queda espera en una cola
por conversación (la activa al momento de reconocerlo) hasta que el plugin lo retira.

Mientras la voz habla: con auriculares se sigue escuchando y hablar encima la calla; con parlantes (o sin saber
todavía) el micrófono queda sordo, y también 300 ms después, para no mandarse a sí misma la cola del eco.
El audio vive sólo en memoria.
"""
from __future__ import annotations

import logging
import math
import queue
import re
import threading
import time
from collections import deque
from difflib import SequenceMatcher
from typing import Callable, Protocol

import numpy as np

from .eco import Eco, envolvente

log = logging.getLogger("voz")
FRECUENCIA = 16000
TOLERANCIA_ECO_S = 0.3
INTERRUMPIR_S = 0.3
DICHOS_S = 10.0
PARECIDO_MAX = 0.6
MULETILLAS = {"eh", "ehh", "eeh", "em", "emm", "mm", "mmm", "hm", "hmm", "ah", "uh", "este", "o", "sea", "aja", "ajá"}


def _palabras(texto: str) -> list[str]:
    return re.findall(r"[\wáéíóúüñ]+", texto.lower())


def filtrar(texto: str, dichos: list[str]) -> str | None:
    """El texto para mandar, o None si es ruido, sólo muletillas, una palabra suelta o eco de la voz."""
    limpio = " ".join(str(texto or "").split())
    palabras = _palabras(limpio)
    if len(palabras) < 2 or all(p in MULETILLAS for p in palabras):
        return None
    junto = " ".join(palabras)
    for dicho in dichos:
        if SequenceMatcher(None, junto, " ".join(_palabras(dicho))).ratio() > PARECIDO_MAX:
            return None
    return limpio


class Detector(Protocol):
    def alimentar(self, muestras: np.ndarray) -> list[np.ndarray]: ...

    def hablando(self) -> bool: ...

    def reiniciar(self) -> None: ...


class Oido:
    def __init__(self, detector: Detector, reconocer: Callable[[np.ndarray], str], locutor, eco: Eco,
                 ahora: Callable[[], float] = time.monotonic, frecuencia: int = FRECUENCIA):
        self.detector = detector
        self.reconocer = reconocer
        self.locutor = locutor
        self.eco = eco
        self.ahora = ahora
        self.frecuencia = frecuencia
        self.prendido = True
        self.ambiente = 0.005
        self._candado = threading.Lock()
        self._pendientes: dict[str, list[str]] = {}
        self._dichos: deque[tuple[float, str]] = deque()
        self._salida: list[np.ndarray] = []
        self._entrada: list[np.ndarray] = []
        self._sonaba = False
        self._fin_sonido = -math.inf
        self._voz_desde: float | None = None
        self._interrumpio = False

    # lo que dice la voz (lo avisan el locutor y el reproductor, desde sus hilos)
    def anotar_dicho(self, texto: str) -> None:
        with self._candado:
            self._dichos.append((self.ahora(), texto))

    def anotar_salida(self, audio: np.ndarray, frecuencia: int) -> None:
        with self._candado:
            self._salida.append(envolvente(audio, frecuencia))

    def _dichos_recientes(self) -> list[str]:
        limite = self.ahora() - DICHOS_S
        with self._candado:
            while self._dichos and self._dichos[0][0] < limite:
                self._dichos.popleft()
            return [t for _, t in self._dichos]

    def _medir_eco(self) -> None:
        with self._candado:
            salida, entrada = self._salida, self._entrada
            self._salida, self._entrada = [], []
        if salida and entrada:
            self.eco.registrar(np.concatenate(salida), np.concatenate(entrada), self.ambiente)
            log.info("micrófono: modo %s", self.eco.modo)

    def alimentar(self, cuadro: np.ndarray, sonando: bool) -> None:
        if not self.prendido:
            return
        t = self.ahora()
        if sonando:
            with self._candado:
                self._entrada.append(envolvente(cuadro, self.frecuencia))
        elif self._sonaba:
            self._fin_sonido = t
            self._interrumpio = False
            self._voz_desde = None
            self._medir_eco()
        self._sonaba = sonando

        escucha_encima = self.eco.modo == "auriculares"
        if not escucha_encima and (sonando or t - self._fin_sonido < TOLERANCIA_ECO_S):
            self.detector.reiniciar()
            return
        if not sonando and not self.detector.hablando():
            energia = float(np.sqrt(np.mean(np.asarray(cuadro, dtype=np.float32) ** 2))) if len(cuadro) else 0.0
            self.ambiente = 0.95 * self.ambiente + 0.05 * energia

        frases = self.detector.alimentar(cuadro)
        if sonando and escucha_encima and not self._interrumpio:
            if self.detector.hablando():
                if self._voz_desde is None:
                    self._voz_desde = t
                elif t - self._voz_desde >= INTERRUMPIR_S:
                    self._interrumpio = True
                    self.locutor.callar()
            else:
                self._voz_desde = None
        for frase in frases:
            self._guardar(frase)

    def _guardar(self, frase: np.ndarray) -> None:
        try:
            texto = self.reconocer(frase)
        except Exception:
            log.exception("no se pudo pasar a texto")
            return
        listo = filtrar(texto, self._dichos_recientes())
        if listo is None:
            return
        sesion = getattr(self.locutor, "activa", None) or ""
        log.info("escuché una frase (%d palabras)", len(listo.split()))  # lo dicho no va al registro
        with self._candado:
            self._pendientes.setdefault(sesion, []).append(listo)

    def retirar(self, sesion: str) -> list[str]:
        with self._candado:
            return self._pendientes.pop(sesion, [])


MUDO_S = 3.0  # tanto tiempo de ceros exactos es un micrófono que no manda sonido (en Mac, sin permiso)
MUDO = (
    "no llega sonido del micrófono: fijate que no esté silenciado. En Mac, dale permiso de Micrófono a la "
    "aplicación desde la que usás Claude Code (Ajustes del Sistema › Privacidad y seguridad › Micrófono) "
    "y apagá y prendé el micrófono"
)


class Microfono:
    """Prende y apaga la escucha. Preparar el oído (bajar y cargar los modelos) corre en segundo plano."""

    def __init__(self, crear_oido: Callable[[], Oido], abrir_entrada: Callable[[Callable[[np.ndarray], None]], object],
                 marcar_activa: Callable[[str], None], sonando: Callable[[], bool]):
        self._crear_oido = crear_oido
        self._abrir = abrir_entrada
        self._marcar_activa = marcar_activa
        self._sonando = sonando
        self._candado = threading.Lock()
        self.oido: Oido | None = None
        self._entrada = None
        self._vuelta = 0
        self._estado = "apagado"
        self._detalle = ""

    def estado(self) -> dict:
        with self._candado:
            return {
                "microfono": self._estado,
                "microfono_detalle": self._detalle,
                "audio": self.oido.eco.modo if self.oido else "desconocido",
            }

    def prender(self, sesion: str) -> None:
        if sesion:
            self._marcar_activa(sesion)
        with self._candado:
            if self._estado in ("preparando", "escuchando"):
                return
            self._vuelta += 1
            vuelta = self._vuelta
            self._estado, self._detalle = "preparando", "preparando el micrófono"
        threading.Thread(target=self._arrancar, args=(vuelta,), daemon=True).start()

    def _arrancar(self, vuelta: int) -> None:
        try:
            if self.oido is None:
                self.oido = self._crear_oido()
            oido = self.oido
            cuadros: queue.Queue = queue.Queue(maxsize=400)

            def recibir(cuadro: np.ndarray) -> None:
                try:
                    cuadros.put_nowait(cuadro)
                except queue.Full:
                    pass  # si el reconocimiento se atrasa, se pierde audio en vez de trabar la captura

            with self._candado:
                if vuelta != self._vuelta:
                    return  # lo apagaron mientras se preparaba
            entrada = self._abrir(recibir)
            with self._candado:
                if vuelta != self._vuelta:
                    entrada.close()
                    return
                self._entrada = entrada
                oido.prendido = True
                self._estado, self._detalle = "escuchando", ""
            log.info("micrófono prendido")
            ceros = 0.0  # segundos de ceros exactos seguidos; un micrófono de verdad siempre tiene algo de ruido
            while True:
                with self._candado:
                    if vuelta != self._vuelta:
                        return
                try:
                    cuadro = cuadros.get(timeout=0.5)
                except queue.Empty:
                    continue
                if not np.any(cuadro):
                    ceros += len(cuadro) / oido.frecuencia
                    if ceros >= MUDO_S:
                        with self._candado:
                            if vuelta == self._vuelta and self._estado == "escuchando":
                                self._estado, self._detalle = "error", MUDO
                                log.warning("el micrófono no manda sonido")
                else:
                    if ceros >= MUDO_S:
                        with self._candado:
                            if vuelta == self._vuelta and self._estado == "error":
                                self._estado, self._detalle = "escuchando", ""
                    ceros = 0.0
                oido.alimentar(cuadro, self._sonando())
        except Exception as e:
            log.exception("no se pudo prender el micrófono")
            with self._candado:
                if vuelta == self._vuelta:
                    self._estado, self._detalle = "error", f"no se pudo prender el micrófono: {e}"[:300]

    def apagar(self) -> None:
        with self._candado:
            self._vuelta += 1
            entrada, self._entrada = self._entrada, None
            self._estado, self._detalle = "apagado", ""
            if self.oido:
                self.oido.prendido = False
        if entrada is not None:
            try:
                entrada.close()
            except Exception:
                log.exception("al cerrar el micrófono")
        log.info("micrófono apagado")

    def retirar(self, sesion: str) -> list[str]:
        return self.oido.retirar(sesion) if self.oido else []
