"""Callar la voz cuando la persona empieza a escribir: Enter, la barra espaciadora, tres teclas de escribir seguidas o Ctrl+D (el dictado).

Una tecla suelta, las flechas, Tab, Esc, las teclas F, los atajos con Ctrl, Alt o Windows, una tecla que queda
apretada y las de volumen y música no la callan. Las combinaciones con Ctrl+Alt (las teclas de la voz) y AltGr tampoco.
"""
from __future__ import annotations

import time
from typing import Callable

from pynput.keyboard import Key, KeyCode

_CTRL = {Key.ctrl, Key.ctrl_l, Key.ctrl_r}
_ALT = {Key.alt, Key.alt_l, Key.alt_r}
_CMD = {Key.cmd, Key.cmd_l, Key.cmd_r}
# volumen y música: subir el volumen para escuchar mejor no tiene que callarla
_IGNORADAS = {
    getattr(Key, n)
    for n in ("media_volume_up", "media_volume_down", "media_volume_mute", "media_play_pause", "media_next", "media_previous")
    if hasattr(Key, n)
}
_MODIFICADORES = _CTRL | _ALT | _CMD | {Key.alt_gr, Key.shift, Key.shift_l, Key.shift_r}
_AL_INSTANTE = {Key.enter, Key.space}
SEGUIDAS = 3  # teclas de escribir seguidas que la callan
VENTANA = 1.0  # segundos como máximo entre una tecla y la siguiente
_VK_D = 0x44


def _es_d(tecla) -> bool:
    # con Ctrl apretado Windows puede mandar la D como carácter de control (\x04) o solo con su código de tecla
    return isinstance(tecla, KeyCode) and (tecla.char in ("d", "D", "\x04") or tecla.vk == _VK_D)


def _es_de_escribir(tecla) -> bool:
    # letras, números y signos llegan como KeyCode; las teclas especiales (flechas, Tab, F…) como Key
    return isinstance(tecla, KeyCode) or tecla == Key.backspace


class Escritura:
    def __init__(self, callar: Callable[[], None], reloj: Callable[[], float] = time.monotonic):
        self._callar = callar
        self._reloj = reloj
        self._apretadas: set = set()  # modificadores apretados
        self._abajo = None  # última tecla apretada que todavía no se soltó: si vuelve a llegar, es la repetición de Windows
        self._racha = 0
        self._ultima = 0.0

    def _ctrl_alt(self) -> bool:
        if Key.alt_gr in self._apretadas:  # en Windows, AltGr es Ctrl+Alt
            return True
        return bool(self._apretadas & _CTRL) and bool(self._apretadas & _ALT)

    def _callar_ya(self) -> None:
        self._racha = 0
        self._callar()

    def al_apretar(self, tecla) -> None:
        if tecla in _IGNORADAS:
            return
        if tecla in _MODIFICADORES:
            self._apretadas.add(tecla)
            return
        if tecla == self._abajo:
            return
        self._abajo = tecla
        if self._ctrl_alt():
            return
        if self._apretadas & (_CTRL | _ALT | _CMD):
            self._racha = 0
            if self._apretadas & _CTRL and not self._apretadas & (_ALT | _CMD) and _es_d(tecla):
                self._callar_ya()
            return
        if tecla in _AL_INSTANTE:
            self._callar_ya()
            return
        if not _es_de_escribir(tecla):
            self._racha = 0
            return
        ahora = self._reloj()
        self._racha = self._racha + 1 if self._racha and ahora - self._ultima <= VENTANA else 1
        self._ultima = ahora
        if self._racha >= SEGUIDAS:
            self._callar_ya()

    def al_soltar(self, tecla) -> None:
        self._apretadas.discard(tecla)
        if tecla == self._abajo:
            self._abajo = None
