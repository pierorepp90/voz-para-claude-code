"""API HTTP del servicio, sólo en 127.0.0.1.

Con clave (la que el plugin le pasa al lanzarlo), cada pedido trae su hora y una prueba de que quien pide la
conoce, sin mandarla: sha256 de la clave, la hora, el método, la ruta y el cuerpo. Una prueba sirve una sola vez y
por un minuto. Cada respuesta va firmada con la clave y la prueba del pedido, así el plugin sabe que contestó este
servicio y no otro programa que se puso en el puerto. Sirve contra otras cuentas de la misma computadora.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from .cola import Cola

log = logging.getLogger("voz")
MAX_DETALLE = 20000  # caracteres; el gancho ya corta en 1500 palabras
VIGENCIA_MS = 60_000
MAX_CUERPO = 1 << 20


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def prueba_de(clave: str, hora: str, metodo: str, ruta: str, cuerpo: bytes) -> str:
    return _sha(f"{clave}\n{hora}\n{metodo}\n{ruta}\n{_sha(cuerpo)}".encode("utf-8"))


def firma_de(clave: str, prueba: str, cuerpo: bytes) -> str:
    return _sha(f"{clave}\n{prueba}\n".encode("utf-8") + cuerpo)


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, SO_REUSEADDR deja que otro proceso escuche en el mismo puerto: se pide uso exclusivo.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # un cliente que corta antes de la respuesta (gancho con tiempo de espera) no es un error
        log.debug("conexión cortada por %s", client_address, exc_info=True)


def crear_servidor(
    puerto: int,
    cola: Cola,
    callar: Callable[[], None],
    apagar: Callable[[], None],
    motor_nombre: str,
    guardar_detalle: Callable[..., None] = lambda texto, sesion=None: None,
    marcar_activa: Callable[[str], None] = lambda sesion: None,
    teclas: Callable[[], bool] = lambda: True,
    elegir_voz: Callable[[str], bool] = lambda voz: False,
    estado_extra: Callable[[], dict] = dict,
    microfono=None,
    clave: str | None = None,
) -> ThreadingHTTPServer:
    usadas: dict[str, float] = {}
    candado = threading.Lock()

    def prueba_valida(hora_txt: str, prueba: str, metodo: str, ruta: str, cuerpo: bytes) -> bool:
        try:
            hora = int(hora_txt)
        except ValueError:
            return False
        ahora = time.time() * 1000
        if abs(ahora - hora) > VIGENCIA_MS:
            return False
        if not hmac.compare_digest(prueba.encode(), prueba_de(clave, hora_txt, metodo, ruta, cuerpo).encode()):
            return False
        with candado:
            for vieja in [p for p, t in usadas.items() if ahora - t > 2 * VIGENCIA_MS]:
                del usadas[vieja]
            if prueba in usadas:
                return False
            usadas[prueba] = ahora
        return True

    class Manejador(BaseHTTPRequestHandler):
        _prueba = ""
        _crudo = b""
        def log_message(self, *args):  # sin ruido en consola
            pass

        def _responder(self, estado: int, cuerpo: dict | None = None) -> None:
            datos = json.dumps(cuerpo or {"ok": estado < 400}).encode("utf-8")
            self.send_response(estado)
            self.send_header("content-type", "application/json; charset=utf-8")
            self.send_header("content-length", str(len(datos)))
            if clave and self._prueba:
                self.send_header("x-voz-firma", firma_de(clave, self._prueba, datos))
            self.end_headers()
            self.wfile.write(datos)

        def _leer_crudo(self) -> None:
            """Lee el cuerpo entero antes de contestar nada (si no, Windows corta la conexión al rechazar)."""
            try:
                largo = min(int(self.headers.get("content-length") or 0), MAX_CUERPO)
            except ValueError:
                largo = 0
            self._crudo = self.rfile.read(largo) if largo > 0 else b""

        def _leer_json(self) -> dict | None:
            try:
                valor = json.loads(self._crudo.decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                return None
            return valor if isinstance(valor, dict) else None

        def _rechazado(self, es_post: bool) -> bool:
            """Sólo programas locales: nada que venga de un navegador ni con otro nombre de servidor (DNS rebinding);
            con clave, sólo quien la conoce."""
            self._leer_crudo()
            puerto_real = self.server.server_address[1]
            if self.headers.get("origin") is not None:
                self._responder(403)
                return True
            if self.headers.get("host", "") not in (f"127.0.0.1:{puerto_real}", f"localhost:{puerto_real}"):
                self._responder(403)
                return True
            if es_post and not self.headers.get("content-type", "").lower().startswith("application/json"):
                self._responder(415)
                return True
            if clave:
                prueba = self.headers.get("x-voz-prueba", "")
                metodo = "POST" if es_post else "GET"
                if not prueba_valida(self.headers.get("x-voz-hora", ""), prueba, metodo, self.path, self._crudo):
                    self._responder(401)
                    return True
                self._prueba = prueba
            return False

        def do_GET(self):
            if self._rechazado(es_post=False):
                return
            ruta = urlsplit(self.path)
            if ruta.path == "/estado":
                return self._responder(200, {"ok": True, "motor": motor_nombre, "teclas": bool(teclas()), **estado_extra()})
            if ruta.path == "/escuchado":
                sesion = (parse_qs(ruta.query).get("sesion") or [""])[0]
                if not sesion:
                    return self._responder(400)
                textos = microfono.retirar(sesion) if microfono is not None else []
                return self._responder(200, {"textos": textos})
            self._responder(404)

        def do_POST(self):
            if self._rechazado(es_post=True):
                return
            cuerpo = self._leer_json()
            if self.path == "/decir":
                texto = cuerpo.get("texto") if cuerpo else None
                if not isinstance(texto, str) or not texto.strip():
                    return self._responder(400)
                detalle = cuerpo.get("detalle")
                sesion = cuerpo.get("sesion")
                sesion = sesion if isinstance(sesion, str) and sesion else None
                if isinstance(detalle, str) and detalle.strip():
                    guardar_detalle(detalle.strip()[:MAX_DETALLE], sesion)
                cola.agregar(texto.strip())
                return self._responder(202)
            if self.path == "/activa":
                sesion = cuerpo.get("sesion") if cuerpo else None
                if not isinstance(sesion, str) or not sesion:
                    return self._responder(400)
                marcar_activa(sesion)
                return self._responder(200)
            if self.path == "/voz":
                voz = cuerpo.get("voz") if cuerpo else None
                if not isinstance(voz, str) or not elegir_voz(voz):
                    return self._responder(400)
                return self._responder(202)
            if self.path == "/microfono":
                prendido = cuerpo.get("prendido") if cuerpo else None
                sesion = cuerpo.get("sesion") if cuerpo else None
                if not isinstance(prendido, bool) or (sesion is not None and not isinstance(sesion, str)):
                    return self._responder(400)
                if microfono is None:
                    return self._responder(503)
                if prendido:
                    microfono.prender(sesion or "")
                    return self._responder(202)
                microfono.apagar()
                return self._responder(200)
            if self.path == "/callar":
                callar()
                return self._responder(200)
            if self.path == "/apagar":
                self._responder(200)
                apagar()
                return
            self._responder(404)

    return _Servidor(("127.0.0.1", puerto), Manejador)
