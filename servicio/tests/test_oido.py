import numpy as np
import pytest

from voz.eco import Eco
from voz.oido import Microfono, Oido, filtrar

CUADRO = 480  # 30 ms a 16 kHz
VOZ = np.full(CUADRO, 0.5, dtype=np.float32)
SILENCIO = np.zeros(CUADRO, dtype=np.float32)


def test_filtra_muletillas_y_una_palabra():
    assert filtrar("Eh.", []) is None
    assert filtrar("mmm, este, o sea", []) is None
    assert filtrar("Listo", []) is None
    assert filtrar("  Corré las pruebas  ", []) == "Corré las pruebas"


def test_filtra_lo_que_dijo_la_voz():
    dichos = ["Listo, pasan las pruebas y falta publicar."]
    assert filtrar("listo pasan las pruebas y falta publicar", dichos) is None
    assert filtrar("publicalo ahora por favor", dichos) == "publicalo ahora por favor"


class DetectorFalso:
    """Corta una frase a los N cuadros de silencio, como Silero con su silencio mínimo."""

    def __init__(self, silencio_para_cortar=3):
        self.n = silencio_para_cortar
        self.actual = []
        self.callados = 0
        self._hablando = False

    def alimentar(self, muestras):
        hay_voz = float(np.abs(muestras).mean()) > 0.1
        self._hablando = hay_voz
        if hay_voz:
            self.actual.append(muestras)
            self.callados = 0
            return []
        if self.actual:
            self.callados += 1
            if self.callados >= self.n:
                frase, self.actual, self.callados = np.concatenate(self.actual), [], 0
                return [frase]
        return []

    def hablando(self):
        return self._hablando

    def reiniciar(self):
        self.actual, self.callados, self._hablando = [], 0, False


class LocutorFalso:
    def __init__(self):
        self.activa = "s1"
        self.callado = 0
        self.dichos = []

    def callar(self):
        self.callado += 1


class Reloj:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def oido(textos=("corré las pruebas de nuevo",), modo=None):
    reloj = Reloj()
    textos = list(textos)
    locutor = LocutorFalso()
    eco = Eco()
    if modo:
        eco.modo = modo
    o = Oido(DetectorFalso(), lambda audio: textos.pop(0) if textos else "", locutor, eco, ahora=reloj)
    return o, locutor, reloj


def hablar(o, reloj, cuadros_voz=5, cuadros_silencio=4, sonando=False):
    for c in [VOZ] * cuadros_voz + [SILENCIO] * cuadros_silencio:
        o.alimentar(c, sonando=sonando)
        reloj.t += 0.03


def test_frase_entera_llega_a_la_sesion_activa_una_vez():
    o, _, reloj = oido()
    hablar(o, reloj)
    assert o.retirar("s1") == ["corré las pruebas de nuevo"]
    assert o.retirar("s1") == []


def test_escuchado_de_otra_sesion_vacio():
    o, _, reloj = oido()
    hablar(o, reloj)
    assert o.retirar("otra") == []
    assert o.retirar("s1") == ["corré las pruebas de nuevo"]


def test_parlantes_sordo_mientras_suena_y_300ms_despues():
    o, locutor, reloj = oido(modo="parlantes")
    hablar(o, reloj, sonando=True)
    o.alimentar(SILENCIO, sonando=False)  # terminó de sonar
    reloj.t += 0.1
    hablar(o, reloj, cuadros_voz=3, cuadros_silencio=0)  # cola de eco dentro de los 300 ms
    reloj.t += 0.5
    hablar(o, reloj, cuadros_voz=0, cuadros_silencio=4)
    assert o.retirar("s1") == []
    assert locutor.callado == 0


def test_desconocido_se_trata_como_parlantes():
    o, locutor, reloj = oido()
    hablar(o, reloj, sonando=True)
    assert locutor.callado == 0
    assert o.retirar("s1") == []


def test_auriculares_hablar_encima_calla():
    o, locutor, reloj = oido(modo="auriculares")
    hablar(o, reloj, cuadros_voz=12, cuadros_silencio=0, sonando=True)
    assert locutor.callado == 1
    hablar(o, reloj, cuadros_voz=0, cuadros_silencio=4, sonando=False)
    assert o.retirar("s1") == ["corré las pruebas de nuevo"]


def test_apagado_no_escucha():
    o, _, reloj = oido()
    o.prendido = False
    hablar(o, reloj)
    assert o.retirar("s1") == []


class EntradaFalsa:
    def __init__(self, al_recibir):
        self.al_recibir = al_recibir
        self.cerrada = False

    def close(self):
        self.cerrada = True


def esperar(condicion, tope=2.0):
    import time

    fin = time.time() + tope
    while time.time() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return False


def test_microfono_sin_modelo_queda_preparando_y_despues_escucha():
    import threading

    listo = threading.Event()
    activas = []
    entradas = []

    def crear_oido():
        listo.wait(2)
        return oido()[0]

    mic = Microfono(crear_oido, abrir_entrada=lambda cb: entradas.append(EntradaFalsa(cb)) or entradas[-1],
                    marcar_activa=activas.append, sonando=lambda: False)
    mic.prender("s1")
    assert mic.estado()["microfono"] == "preparando"
    assert activas == ["s1"]
    listo.set()
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    mic.apagar()
    assert mic.estado()["microfono"] == "apagado"
    assert entradas[0].cerrada


def test_microfono_que_no_abre_muestra_error():
    def no_abre(cb):
        raise OSError("sin permiso de micrófono")

    mic = Microfono(lambda: oido()[0], abrir_entrada=no_abre, marcar_activa=lambda s: None, sonando=lambda: False)
    mic.prender("s1")
    assert esperar(lambda: mic.estado()["microfono"] == "error")
    assert "micrófono" in mic.estado()["microfono_detalle"]


def test_microfono_mudo_avisa_y_se_arregla_solo():
    # en Mac, sin permiso, el micrófono abre bien pero manda ceros: eso tiene que verse
    entradas = []
    mic = Microfono(lambda: oido()[0], abrir_entrada=lambda cb: entradas.append(EntradaFalsa(cb)) or entradas[-1],
                    marcar_activa=lambda s: None, sonando=lambda: False)
    mic.prender("s1")
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    for _ in range(101):  # 3 s de ceros exactos
        entradas[0].al_recibir(SILENCIO)
    assert esperar(lambda: mic.estado()["microfono"] == "error")
    assert "permiso" in mic.estado()["microfono_detalle"]
    entradas[0].al_recibir(np.full(CUADRO, 0.001, dtype=np.float32))
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    mic.apagar()
