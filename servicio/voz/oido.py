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

from .eco import CUADRO_S, RETRASO_MAX_S, Eco, en_rejilla, energia, envolvente, se_oye

log = logging.getLogger("voz")
FRECUENCIA = 16000
TOLERANCIA_ECO_S = 0.3
INTERRUMPIR_S = 0.3
DICHOS_S = 10.0
PARECIDO_MAX = 0.6
COBERTURA_MAX = 0.6
ECO_RECIENTE_S = 1.0
PENDIENTE_S = 120.0
VOLUMEN_MIN = 0.01  # pico de una frase: por debajo, el micrófono llega casi mudo y el reconocedor inventa
# Con sonido malo, el reconocedor (que conoce varios idiomas) inventa frases en inglés: la voz es en castellano.
CASTELLANO = {
    "de", "la", "que", "el", "en", "y", "a", "los", "las", "se", "del", "lo", "le", "un", "una", "por", "con", "no",
    "es", "para", "al", "mi", "me", "te", "tu", "su", "si", "sí", "ya", "pero", "como", "más", "esto", "eso", "este",
    "esta", "está", "hay", "qué", "cómo", "dónde", "nada", "todo", "algo", "ahora", "bien", "dale", "vos", "yo",
    "estoy", "hacé", "hace", "fijate", "otra", "otro", "muy", "también", "cuando", "donde", "porque", "favor",
}
INGLES = {
    "the", "you", "i", "it", "it's", "that", "this", "is", "are", "was", "be", "to", "of", "and", "for", "with",
    "what", "why", "how", "do", "did", "don't", "didn't", "can", "would", "should", "have", "had", "mean", "know",
    "wanna", "gonna", "never", "really", "other", "than", "way", "put", "my", "your", "we", "they", "he", "she",
    "one", "two", "three", "four", "five", "hundred", "thousand", "because", "about", "there", "here", "so", "just",
}
LLAMADO_S = 8.0  # tras decir «Claude» solo, la frase siguiente vale sin repetirlo
# Sólo se manda lo que empieza con «Claude»: así no se cuelan conversaciones de la habitación ni frases que el
# reconocedor inventa con ruido. Dicho en castellano, «Claude» sale de muchas formas (cloud, clou, clod, claud,
# klaud, glaud…) y a veces con algo delante («bueno, cloud…»): vale cualquiera de esas en las primeras palabras.
PARECE_CLAUDE = re.compile(r"^[ckg]l(?:au|ou|ao|a|o|á|ó)u?(?:d|t|th)?(?:e|i)?(?:'?s)?$", re.IGNORECASE)
PALABRAS_DELANTE = 2  # cuántas palabras puede haber antes de «Claude»
TRAS_LA_PALABRA = re.compile(r"^[\s,.:;!¡?-]*")
MULETILLAS = {"eh", "ehh", "eeh", "em", "emm", "mm", "mmm", "hm", "hmm", "ah", "uh", "este", "o", "sea", "aja", "ajá"}


def _palabras(texto: str) -> list[str]:
    return re.findall(r"[\wáéíóúüñ]+", texto.lower())


def _parece_ingles(texto: str) -> bool:
    """Más palabras comunes del inglés que del castellano, sin tildes ni signos que lo delaten como castellano.
    Los términos técnicos sueltos (test, deploy, commit) no cuentan para ninguno de los dos."""
    if re.search(r"[áéíóúñ¿¡]", texto.lower()):
        return False
    palabras = re.findall(r"[a-z']+", texto.lower())
    ingles = sum(p in INGLES for p in palabras)
    return ingles > 0 and ingles > sum(p in CASTELLANO for p in palabras)


def palabra_clave(texto: str) -> str | None:
    """Lo que sigue a «Claude» al principio de la frase ("" si se dijo sólo eso), o None si no empieza así."""
    texto = str(texto or "")
    for i, m in enumerate(re.finditer(r"[\wáéíóúüñ']+", texto)):
        if i > PALABRAS_DELANTE:
            return None
        if PARECE_CLAUDE.match(m.group()):
            resto = texto[m.end():]
            return resto[TRAS_LA_PALABRA.match(resto).end():].strip()
    return None


def filtrar(texto: str, dichos: list[str]) -> str | None:
    """El texto para mandar, o None si es ruido, sólo muletillas, una palabra suelta o eco de la voz (entera o
    un pedazo de una frase que acaba de decir)."""
    limpio = " ".join(str(texto or "").split())
    palabras = _palabras(limpio)
    if len(palabras) < 2 or all(p in MULETILLAS for p in palabras):
        return None
    if _parece_ingles(limpio):
        return None
    junto = " ".join(palabras)
    for dicho in dichos:
        otras = _palabras(dicho)
        if SequenceMatcher(None, junto, " ".join(otras)).ratio() > PARECIDO_MAX:
            return None
        iguales = sum(b.size for b in SequenceMatcher(None, palabras, otras, autojunk=False).get_matching_blocks())
        if iguales / len(palabras) > COBERTURA_MAX:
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
        self._pendientes: dict[str, list[tuple[float, str]]] = {}
        self._llamado_hasta = 0.0
        self._dichos: deque[tuple[float, str]] = deque()
        # (hora, energía cada 20 ms): lo que se escribió al parlante y lo que entró por el micrófono
        self._salida: list[tuple[float, float]] = []
        self._entrada: list[tuple[float, float]] = []
        self._sonaba = False
        self._por_medir = False
        self._fin_sonido = -math.inf
        self._voz_desde: float | None = None
        self._interrumpio = False

    # lo que dice la voz (lo avisan el locutor y el reproductor, desde sus hilos)
    def anotar_dicho(self, texto: str) -> None:
        with self._candado:
            self._dichos.append((self.ahora(), texto))

    def anotar_salida(self, audio: np.ndarray, frecuencia: int, t: float | None = None) -> None:
        t = self.ahora() if t is None else t
        valores = envolvente(audio, frecuencia)
        with self._candado:
            self._salida.extend((t + k * CUADRO_S, float(v)) for k, v in enumerate(valores))

    def _dichos_recientes(self) -> list[str]:
        limite = self.ahora() - DICHOS_S
        with self._candado:
            while self._dichos and self._dichos[0][0] < limite:
                self._dichos.popleft()
            return [t for _, t in self._dichos]

    def _rejillas(self, salida, entrada, desde: float, hasta: float, extra_s: float):
        n = int(round((hasta - desde) / CUADRO_S)) + 1
        return (en_rejilla(salida, desde, n, rellenar=False),
                en_rejilla(entrada, desde, n + int(extra_s / CUADRO_S), rellenar=True))

    def _medir_eco(self) -> None:
        with self._candado:
            salida, entrada = self._salida, self._entrada
            self._salida, self._entrada = [], []
        self._por_medir = False
        if not salida or not entrada:
            return
        s, e = self._rejillas(salida, entrada, salida[0][0], salida[-1][0], RETRASO_MAX_S)
        self.eco.registrar(s, e, self.ambiente)
        log.info("micrófono: modo %s", self.eco.modo)

    def _es_eco_reciente(self, t: float) -> bool:
        """¿Lo que «habla encima» es la voz misma? Compara el último segundo del micrófono con lo que salió."""
        desde = t - ECO_RECIENTE_S - RETRASO_MAX_S
        with self._candado:
            salida = [p for p in self._salida if p[0] >= desde]
            entrada = [p for p in self._entrada if p[0] >= desde]
        if not salida or not entrada:
            return False
        s, e = self._rejillas(salida, entrada, desde, t, 0.0)
        return se_oye(s, e, self.ambiente)

    def alimentar(self, cuadro: np.ndarray, sonando: bool, t: float | None = None) -> None:
        """Un cuadro del micrófono. <sonando> y <t> son de cuando se grabó, no de cuando se procesa."""
        if not self.prendido:
            return
        t = self.ahora() if t is None else t
        if sonando and not self._sonaba and self._por_medir:
            self._medir_eco()  # volvió a sonar antes de terminar de medir lo anterior
        if sonando or self._por_medir:
            with self._candado:
                self._entrada.append((t, energia(cuadro)))
        if not sonando and self._sonaba:
            self._fin_sonido = t
            self._interrumpio = False
            self._voz_desde = None
            self._por_medir = True
        if self._por_medir and not sonando and t - self._fin_sonido >= RETRASO_MAX_S:
            self._medir_eco()  # el eco llega con retraso: se mide cuando ya entró la cola
        self._sonaba = sonando

        escucha_encima = self.eco.modo == "auriculares"
        if not escucha_encima and (sonando or t - self._fin_sonido < TOLERANCIA_ECO_S):
            self.detector.reiniciar()
            return
        if not sonando and not self.detector.hablando():
            self.ambiente = 0.95 * self.ambiente + 0.05 * energia(cuadro)

        frases = self.detector.alimentar(cuadro)
        if sonando and escucha_encima and not self._interrumpio:
            if self.detector.hablando():
                if self._voz_desde is None:
                    self._voz_desde = t
                elif t - self._voz_desde >= INTERRUMPIR_S:
                    if self._es_eco_reciente(t):
                        # no eran auriculares: es la voz que vuelve por el micrófono; no se corta ni se manda
                        log.info("micrófono: se oye la voz, modo parlantes")
                        self.eco.se_oyo()
                        self.detector.reiniciar()
                        self._voz_desde = None
                        return
                    self._interrumpio = True
                    self.locutor.callar()
            else:
                self._voz_desde = None
        for frase in frases:
            self._guardar(frase)

    def _guardar(self, frase: np.ndarray) -> None:
        pico = float(np.abs(frase).max()) if len(frase) else 0.0
        if pico < VOLUMEN_MIN:
            log.info("descarté una frase: llega muy baja (pico %.4f)", pico)
            return
        try:
            texto = self.reconocer(frase)
        except Exception:
            log.exception("no se pudo pasar a texto")
            return
        resto = palabra_clave(texto)
        if resto == "":
            self._llamado_hasta = self.ahora() + LLAMADO_S
            log.info("me llamaron: la frase siguiente va sin «Claude»")
            return
        if resto is None:
            if self.ahora() > self._llamado_hasta:
                # sólo las dos primeras palabras, para ver cómo escribe el reconocedor «Claude»; el resto no va al registro
                log.info("descarté una frase de %d palabras: no empieza con «Claude» (empieza «%s», pico %.3f)",
                         len(_palabras(texto)), " ".join(_palabras(texto)[:2]), pico)
                return
            resto = texto
        self._llamado_hasta = 0.0
        texto = resto
        listo = filtrar(texto, self._dichos_recientes())
        if listo is None:
            log.info("descarté una frase de %d palabras: ruido, eco o no parece castellano (pico %.3f)", len(_palabras(texto)), pico)
            return
        sesion = getattr(self.locutor, "activa", None) or ""
        log.info("escuché una frase (%d palabras, pico %.3f)", len(listo.split()), pico)  # lo dicho no va al registro
        with self._candado:
            self._pendientes.setdefault(sesion, []).append((self.ahora(), listo))

    def retirar(self, sesion: str) -> list[str]:
        """Lo escuchado para esa conversación, una sola vez. Lo que nadie retiró en dos minutos se descarta."""
        limite = self.ahora() - PENDIENTE_S
        with self._candado:
            for otra in [k for k, v in self._pendientes.items() if all(t < limite for t, _ in v)]:
                del self._pendientes[otra]
            return [texto for t, texto in self._pendientes.pop(sesion, []) if t >= limite]

    def vaciar(self) -> None:
        with self._candado:
            self._pendientes.clear()


MUDO_S = 3.0  # tanto tiempo de ceros exactos es un micrófono que no manda sonido (en Mac, sin permiso)
MUDO = (
    "no llega sonido del micrófono: fijate que no esté silenciado. En Mac, dale permiso de Micrófono a la "
    "aplicación desde la que usás Claude Code (Ajustes del Sistema › Privacidad y seguridad › Micrófono) "
    "y apagá y prendé el micrófono"
)


class Microfono:
    """Prende y apaga la escucha. Preparar el oído (bajar y cargar los modelos) corre en segundo plano, una sola
    vez aunque se prenda y apague varias veces mientras tanto. Cada vuelta cierra la entrada que abrió."""

    def __init__(self, crear_oido: Callable[[], Oido], abrir_entrada: Callable[[Callable[[np.ndarray], None]], object],
                 marcar_activa: Callable[[str], None], sonando: Callable[[], bool]):
        self._crear_oido = crear_oido
        self._abrir = abrir_entrada
        self._marcar_activa = marcar_activa
        self._sonando = sonando
        self._candado = threading.Lock()
        self._preparando = threading.Lock()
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
            self._vuelta += 1  # la vuelta anterior (con error) ve que ya no es la actual y cierra lo suyo
            vuelta = self._vuelta
            self._estado, self._detalle = "preparando", "preparando el micrófono"
        threading.Thread(target=self._arrancar, args=(vuelta,), daemon=True).start()

    def _preparar_oido(self) -> Oido:
        with self._preparando:
            if self.oido is None:
                self.oido = self._crear_oido()
            return self.oido

    def _es_actual(self, vuelta: int) -> bool:
        with self._candado:
            return vuelta == self._vuelta

    def _arrancar(self, vuelta: int) -> None:
        entrada = None
        try:
            oido = self._preparar_oido()
            cuadros: queue.Queue = queue.Queue(maxsize=400)

            def recibir(cuadro: np.ndarray) -> None:
                try:
                    # la hora y si sonaba la voz, de cuando se grabó: el reconocimiento puede atrasar el proceso
                    cuadros.put_nowait((oido.ahora(), self._sonando(), cuadro))
                except queue.Full:
                    pass  # si el reconocimiento se atrasa, se pierde audio en vez de trabar la captura

            if not self._es_actual(vuelta):
                return  # lo apagaron mientras se preparaba
            entrada = self._abrir(recibir)
            with self._candado:
                if vuelta != self._vuelta:
                    return
                self._entrada = entrada
                oido.prendido = True
                self._estado, self._detalle = "escuchando", ""
            log.info("micrófono prendido")
            ceros = 0.0  # segundos de ceros exactos seguidos; un micrófono de verdad siempre tiene algo de ruido
            while self._es_actual(vuelta):
                try:
                    t, sonando, cuadro = cuadros.get(timeout=0.5)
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
                oido.alimentar(cuadro, sonando, t)
        except Exception as e:
            log.exception("no se pudo prender el micrófono")
            with self._candado:
                if vuelta == self._vuelta:
                    self._estado, self._detalle = "error", f"no se pudo prender el micrófono: {e}"[:300]
        finally:
            if entrada is not None:
                with self._candado:
                    if self._entrada is entrada:
                        self._entrada = None
                _cerrar(entrada)

    def apagar(self) -> None:
        with self._candado:
            self._vuelta += 1
            entrada, self._entrada = self._entrada, None
            self._estado, self._detalle = "apagado", ""
            if self.oido:
                self.oido.prendido = False
                self.oido.vaciar()  # lo que se terminó de reconocer al apagar no se manda la próxima vez
        if entrada is not None:
            _cerrar(entrada)  # ya mismo, para que se apague la luz del micrófono
        log.info("micrófono apagado")

    def retirar(self, sesion: str) -> list[str]:
        return self.oido.retirar(sesion) if self.oido else []


def _cerrar(entrada) -> None:
    try:
        entrada.close()
    except Exception:
        log.exception("al cerrar el micrófono")
