"""Toma textos de la cola, los sintetiza frase por frase y los reproduce con pausas.

Mientras suena una frase se arma la siguiente, así la pausa entre frases es pareja.
Callar corta todo, también una síntesis en curso.
"""
from __future__ import annotations

import logging
import re
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import numpy as np

from .cola import Cola

log = logging.getLogger("voz")
SIN_DETALLE = "Todavía no hay nada para leer."
SIN_DETALLE_CONVERSACION = "Todavía no hay nada para leer en esta conversación."
MAX_CONVERSACIONES = 10
COLA_FINAL = 0.15  # silencio al final del texto: algunos parlantes se comen el último pedacito al cerrar


def partir_frases(texto: str) -> list[tuple[str, bool]]:
    """Frases del texto; el bool dice si después viene un salto de línea (pausa larga)."""
    lineas = [l for l in texto.split("\n") if l.strip()]
    frases: list[tuple[str, bool]] = []
    for n, linea in enumerate(lineas):
        partes = [f.strip() for f in re.split(r"(?<=[.!?…])\s+", linea) if f.strip()]
        for i, frase in enumerate(partes):
            frases.append((frase, i == len(partes) - 1 and n < len(lineas) - 1))
    return frases


class Locutor:
    def __init__(self, motor, reproductor, cola: Cola, pausa_frase: float = 0.25, pausa_parrafo: float = 0.4):
        self.motor = motor
        self.reproductor = reproductor
        self.cola = cola
        self.pausa_frase = pausa_frase
        self.pausa_parrafo = pausa_parrafo
        self._turno = 0
        self._candado = threading.Lock()
        self._detalles: OrderedDict[str, str] = OrderedDict()
        self._ultimo: str | None = None
        self._activa: str | None = None
        # quien quiera saber qué frase dice la voz (el micrófono, para no mandarse su propio eco)
        self.al_decir: Callable[[str], None] | None = None

    @property
    def activa(self) -> str | None:
        """La conversación a la que la persona le habló o escribió último."""
        with self._candado:
            return self._activa

    def cambiar_motor(self, motor) -> None:
        """La voz nueva vale desde el próximo texto: el que está sonando termina con la anterior."""
        with self._candado:
            self.motor = motor

    def callar(self) -> None:
        with self._candado:
            self._turno += 1
        self.cola.vaciar()
        self.reproductor.detener()
        self.reproductor.reanudar()  # cortar también saca la pausa

    def guardar_detalle(self, texto: str, sesion: str | None = None) -> None:
        """La última respuesta entera de una conversación, para leerla con la tecla del detalle."""
        with self._candado:
            self._ultimo = texto
            if sesion:
                self._detalles[sesion] = texto
                self._detalles.move_to_end(sesion)
                while len(self._detalles) > MAX_CONVERSACIONES:
                    self._detalles.popitem(last=False)

    def marcar_activa(self, sesion: str) -> None:
        """La conversación a la que la persona le escribió último."""
        with self._candado:
            self._activa = sesion

    def leer_detalle(self) -> None:
        """Corta lo que esté sonando y lee el detalle de la conversación activa desde el principio."""
        with self._candado:
            if self._activa is not None:
                texto = self._detalles.get(self._activa) or SIN_DETALLE_CONVERSACION
            else:
                texto = self._ultimo or SIN_DETALLE
        self.callar()
        self.cola.agregar(texto)

    def alternar_pausa(self) -> None:
        pausado = self.reproductor.alternar_pausa()
        log.info("pausa" if pausado else "sigue")

    def procesar_uno(self, timeout: float | None = None) -> bool:
        """Dice el siguiente texto de la cola. Devuelve False si no había nada."""
        texto = self.cola.siguiente(timeout)
        if texto is None:
            return False
        turno = self._turno
        # el detalle puede ser una respuesta entera: al registro va sólo el principio
        log.info("digo: %s", texto if len(texto) <= 120 else f"{texto[:120]}… ({len(texto.split())} palabras)")
        frases = partir_frases(texto)
        if not frases:
            return True
        motor = self.motor  # un cambio de voz a mitad de texto vale para el próximo
        frecuencia = motor.frecuencia
        with ThreadPoolExecutor(max_workers=1) as armador:
            futuro = armador.submit(motor.sintetizar, frases[0][0])
            with self.reproductor.sesion(frecuencia) as salida:
                for i, (_, parrafo) in enumerate(frases):
                    try:
                        audio = futuro.result()
                    except Exception:
                        log.exception("error al sintetizar")
                        return True
                    if self._turno != turno:
                        return True
                    if i + 1 < len(frases):
                        futuro = armador.submit(motor.sintetizar, frases[i + 1][0])
                        pausa = self.pausa_parrafo if parrafo else self.pausa_frase
                    else:
                        pausa = COLA_FINAL
                    audio = np.concatenate([audio, np.zeros(int(frecuencia * pausa), dtype=np.float32)])
                    if self.al_decir is not None:
                        try:
                            self.al_decir(frases[i][0])
                        except Exception:
                            pass
                    if not salida.reproducir(audio) or self._turno != turno:
                        return True
        return True
