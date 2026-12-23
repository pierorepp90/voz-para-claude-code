"""API HTTP del servicio, sólo en 127.0.0.1."""
from __future__ import annotations

import json
import logging
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from .cola import Cola

log = logging.getLogger("voz")
MAX_DETALLE = 20000  # caracteres; el gancho ya corta en 1500 palabras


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
) -> ThreadingHTTPServer:
    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *args):  # sin ruido en consola
            pass

        def _responder(self, estado: int, cuerpo: dict | None = None) -> None:
            datos = json.dumps(cuerpo or {"ok": estado < 400}).encode("utf-8")
            self.send_response(estado)
            self.send_header("content-type", "application/json; charset=utf-8")
            self.send_header("content-length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def _leer_json(self) -> dict | None:
            largo = int(self.headers.get("content-length") or 0)
            try:
                valor = json.loads(self.rfile.read(largo).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                return None
            return valor if isinstance(valor, dict) else None

        def _rechazado(self, es_post: bool) -> bool:
            """Sólo programas locales: nada que venga de un navegador ni con otro nombre de servidor (DNS rebinding)."""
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
