"""Arranque del servicio de voz: python -m voz.principal"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import tomllib
from pathlib import Path

from .cola import Cola
from .locutor import Locutor
from .motores import crear_motor
from .motores.base import carpeta_modelos
from .reproductor import Reproductor
from .servidor import crear_servidor
from .oido import Microfono
from .voces import CambioDeVoz, Voces, leer_manifiesto

CARPETA_VOZ = Path(__file__).resolve().parents[1]  # servicio/: config.toml por defecto; en el plugin mandan las VOZ_*
log = logging.getLogger("voz")


def leer_config() -> dict:
    ruta = Path(os.environ.get("VOZ_CONFIG") or CARPETA_VOZ / "config.toml")
    with open(ruta, "rb") as f:
        return tomllib.load(f)


def leer_pausa(config: dict, clave: str, defecto_ms: int) -> float:
    """Pausa en segundos; un valor mal escrito usa el normal y uno negativo queda en cero."""
    try:
        return max(0.0, float(config.get(clave, defecto_ms))) / 1000
    except (TypeError, ValueError):
        log.warning("%s inválido en config.toml, uso %s ms", clave, defecto_ms)
        return defecto_ms / 1000


def escucha_andando(escucha, espera: float = 0.3) -> bool:
    """Si una escucha de pynput quedó andando. En Mac sin permiso no lanza error: sin Accesibilidad queda
    con IS_TRUSTED = False, y sin Monitoreo de entrada su hilo termina enseguida."""
    try:
        escucha.wait()
        time.sleep(espera)
        return bool(escucha.is_alive()) and getattr(escucha, "IS_TRUSTED", True) is not False
    except Exception:
        return False


class _MicrofonoDiferido:
    """El servidor se crea antes que el locutor (para avisar enseguida si el puerto está ocupado); el micrófono,
    después. Mientras tanto, esto le pasa los pedidos al que haya."""

    def __init__(self):
        self.real: Microfono | None = None

    def prender(self, sesion: str) -> None:
        if self.real:
            self.real.prender(sesion)

    def apagar(self) -> None:
        if self.real:
            self.real.apagar()

    def retirar(self, sesion: str) -> list[str]:
        return self.real.retirar(sesion) if self.real else []

    def estado(self) -> dict:
        return self.real.estado() if self.real else {"microfono": "apagado", "microfono_detalle": "", "audio": "desconocido"}


def main() -> int:
    logging.basicConfig(
        filename=os.environ.get("VOZ_REGISTRO") or CARPETA_VOZ / "registro.txt",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        config = leer_config()
        config["motor"]
    except Exception as e:
        log.error("config.toml inválido: %s", e)
        return 1
    puerto = int(config.get("puerto", 17890))
    cola = Cola()
    apagando = threading.Event()
    teclas_ok = {"valor": True}  # en Mac, sin permiso de Accesibilidad las teclas no se registran
    microfono = _MicrofonoDiferido()

    try:
        servidor = crear_servidor(
            puerto, cola, callar=lambda: locutor.callar(), apagar=lambda: apagar(), motor_nombre=config["motor"],
            guardar_detalle=lambda texto, sesion=None: locutor.guardar_detalle(texto, sesion),
            marcar_activa=lambda sesion: locutor.marcar_activa(sesion),
            teclas=lambda: teclas_ok["valor"],
            elegir_voz=lambda voz: cambio.pedir(voz),
            estado_extra=lambda: {**cambio.estado(), **microfono.estado()},
            microfono=microfono,
            clave=os.environ.get("VOZ_CLAVE") or None,
        )
    except OSError as e:
        log.error("el puerto %s está ocupado (¿la voz ya está prendida?): %s", puerto, e)
        return 1

    def apagar():
        apagando.set()
        threading.Thread(target=servidor.shutdown, daemon=True).start()

    # la voz elegida en el plugin (VOZ_ELEGIDA) si ya está bajada; si no, Daniela, y la elegida se baja por detrás
    voces = Voces(carpeta_modelos("piper"), leer_manifiesto())
    elegida = os.environ.get("VOZ_ELEGIDA") or "daniela"
    if not voces.existe(elegida):
        elegida = "daniela"
    inicial = elegida if not voces.faltan(elegida) else "daniela"
    opciones = voces.opciones(inicial) if config["motor"] == "piper" else config.get("opciones", {})
    log.info("cargando motor %s %s", config["motor"], opciones)
    try:
        motor = crear_motor(config["motor"], opciones)
        motor.sintetizar("Hola.")  # calienta el modelo
    except Exception:
        log.exception("no se pudo cargar el motor")
        servidor.server_close()
        return 1
    reproductor = Reproductor()
    locutor = Locutor(
        motor,
        reproductor,
        cola,
        pausa_frase=leer_pausa(config, "pausa_frase_ms", 250),
        pausa_parrafo=leer_pausa(config, "pausa_parrafo_ms", 400),
    )

    def trabajar():
        while not apagando.is_set():
            try:
                locutor.procesar_uno(timeout=0.5)
            except Exception:
                log.exception("error al reproducir")

    threading.Thread(target=trabajar, daemon=True).start()
    cambio = CambioDeVoz(voces, locutor, lambda o: crear_motor(config["motor"], o), actual=inicial)
    microfono.real = _armar_microfono(locutor, reproductor)
    if elegida != inicial:
        cambio.pedir(elegida)

    try:
        from pynput import keyboard

        teclas = keyboard.GlobalHotKeys(
            {
                config.get("tecla_callar", "<ctrl>+<alt>+m"): locutor.callar,
                config.get("tecla_pausa", "<ctrl>+<alt>+n"): locutor.alternar_pausa,
                config.get("tecla_detalle", "<ctrl>+<alt>+d"): locutor.leer_detalle,
            }
        )
        teclas.start()
        if not escucha_andando(teclas):
            teclas_ok["valor"] = False
            log.warning("las teclas de la voz no andan (en Mac: falta permiso de Accesibilidad o de Monitoreo de entrada)")
    except Exception:
        teclas_ok["valor"] = False
        log.exception("no se pudieron registrar las teclas de la voz")

    if config.get("callar_al_escribir", True):
        try:
            from pynput import keyboard

            from .teclado import Escritura

            escritura = Escritura(locutor.callar)
            escucha = keyboard.Listener(on_press=escritura.al_apretar, on_release=escritura.al_soltar)
            escucha.start()
            if not escucha_andando(escucha):
                teclas_ok["valor"] = False
                log.warning("no se puede escuchar el teclado para callar al escribir (en Mac: falta permiso)")
        except Exception:
            teclas_ok["valor"] = False
            log.exception("no se pudo escuchar el teclado para callar al escribir")

    log.info("voz prendida en 127.0.0.1:%s", puerto)
    try:
        servidor.serve_forever()
    finally:
        servidor.server_close()
        log.info("voz apagada")
    return 0


def _armar_microfono(locutor: Locutor, reproductor: Reproductor) -> Microfono:
    """El micrófono real: los modelos y sounddevice se cargan recién al prenderlo por primera vez."""

    def crear():
        from .oido_real import crear_oido

        from .eco import Eco

        registro = os.environ.get("VOZ_REGISTRO")
        eco = Eco(Path(registro).parent / "eco.json" if registro else None)
        return crear_oido(carpeta_modelos("oido"), locutor, eco)

    def abrir(recibir):
        from .oido_real import abrir_microfono

        return abrir_microfono(recibir)

    mic = Microfono(crear, abrir, locutor.marcar_activa, lambda: reproductor.sonando)

    def escuchando():
        return mic.oido if mic.oido is not None and mic.oido.prendido else None

    def al_decir(texto: str) -> None:
        oido = escuchando()
        if oido:
            oido.anotar_dicho(texto)

    def al_sonar(audio, frecuencia: int) -> None:
        oido = escuchando()
        if oido:
            oido.anotar_salida(audio, frecuencia)

    locutor.al_decir = al_decir
    reproductor.al_sonar = al_sonar
    return mic


if __name__ == "__main__":
    sys.exit(main())
