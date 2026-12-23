"""Las voces de Piper en castellano que se pueden elegir, y el cambio de voz con el servicio andando.

voces.json fija cada archivo con su huella en un commit de rhasspy/piper-voices. Una voz se baja la primera vez
que se elige (con la misma bajada de la preparación: retoma y nunca deja un archivo a medias con su nombre).
El cambio corre en segundo plano: el texto que se está diciendo termina con la voz anterior y la cola no se toca.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Callable

log = logging.getLogger("voz")
AQUI = Path(__file__).resolve().parents[1]


def leer_manifiesto() -> dict:
    ruta = Path(os.environ.get("VOZ_VOCES") or AQUI / "voces.json")
    return json.loads(ruta.read_text(encoding="utf-8"))


def _bajar_con_huella(url: str, destino: Path, huella: str) -> None:
    from preparar import _bajar

    _bajar(url, destino, huella)


class Voces:
    def __init__(self, carpeta: Path, manifiesto: dict, bajar: Callable[[str, Path, str], None] = _bajar_con_huella):
        self.carpeta = Path(carpeta)
        self.manifiesto = manifiesto
        self._bajar = bajar

    def existe(self, voz: str) -> bool:
        return voz in self.manifiesto["voces"]

    def faltan(self, voz: str) -> list[str]:
        return [n for n in self.manifiesto["voces"][voz]["archivos"] if not (self.carpeta / n).exists()]

    def asegurar(self, voz: str) -> None:
        datos = self.manifiesto["voces"][voz]
        self.carpeta.mkdir(parents=True, exist_ok=True)
        for nombre in self.faltan(voz):
            self._bajar(f"{self.manifiesto['base']}/{datos['ruta']}/{nombre}", self.carpeta / nombre, datos["archivos"][nombre])

    def opciones(self, voz: str) -> dict:
        datos = self.manifiesto["voces"][voz]
        opciones: dict = {"voz": datos["modelo"]}
        if "hablante" in datos:
            opciones["hablante"] = datos["hablante"]
        return opciones


class CambioDeVoz:
    """Atiende los pedidos de cambiar de voz: baja lo que falte, carga el motor nuevo y recién ahí lo pone."""

    def __init__(self, voces: Voces, locutor, crear_motor: Callable[[dict], object], actual: str):
        self.voces = voces
        self.locutor = locutor
        self._crear = crear_motor
        self._candado = threading.Lock()
        self._actual = actual
        self._pedida = actual
        self._estado = "lista"
        self._detalle = ""
        self._trabajando = False

    def estado(self) -> dict:
        with self._candado:
            return {"voz": self._actual, "voz_pedida": self._pedida, "voz_estado": self._estado, "voz_detalle": self._detalle}

    def pedir(self, voz: str) -> bool:
        if not self.voces.existe(voz):
            return False
        with self._candado:
            self._pedida = voz
            if voz == self._actual and self._estado != "error":
                return True
            if self._trabajando:
                return True  # el trabajo en curso toma el último pedido al terminar
            self._trabajando = True
        threading.Thread(target=self._trabajar, daemon=True).start()
        return True

    def _trabajar(self) -> None:
        while True:
            with self._candado:
                voz = self._pedida
                if voz == self._actual and self._estado != "error":
                    self._trabajando = False
                    return
                faltan = self.voces.faltan(voz)
                self._estado, self._detalle = ("bajando", f"bajando la voz {voz}") if faltan else ("cargando", "")
            try:
                self.voces.asegurar(voz)
                motor = self._crear(self.voces.opciones(voz))
                self.locutor.cambiar_motor(motor)
                with self._candado:
                    self._actual, self._estado, self._detalle = voz, "lista", ""
                log.info("voz cambiada a %s", voz)
            except Exception as e:
                log.exception("no se pudo cambiar a la voz %s", voz)
                with self._candado:
                    self._estado, self._detalle = "error", f"no se pudo poner la voz {voz}: {e}"[:300]
                    if self._pedida == voz:
                        self._trabajando = False
                        return
