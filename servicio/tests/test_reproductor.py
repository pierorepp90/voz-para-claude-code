import threading
import time

import numpy as np

from voz.reproductor import Reproductor


class SalidaFalsa:
    def __init__(self):
        self.escrito = 0
        self.abortada = False
        self.detenida_bien = False
        self.aperturas = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.stop()  # como sounddevice: al salir espera a que suene todo
        return False

    def write(self, bloque):
        time.sleep(0.01)
        self.escrito += len(bloque)

    def abort(self):
        self.abortada = True

    def stop(self):
        if not self.abortada:  # después de abortar, stop no espera nada
            self.detenida_bien = True


def reproductor_falso():
    salida = SalidaFalsa()
    def abrir(frecuencia):
        salida.aperturas += 1
        return salida

    return Reproductor(abrir_salida=abrir), salida


def test_reproduce_todo():
    rep, salida = reproductor_falso()
    rep.reproducir(np.zeros(1000, dtype=np.float32), 1000)
    assert salida.escrito == 1000


def test_pausa_y_reanuda_desde_donde_quedo():
    rep, salida = reproductor_falso()
    hilo = threading.Thread(target=rep.reproducir, args=(np.zeros(5000, dtype=np.float32), 1000))
    hilo.start()
    time.sleep(0.05)
    assert rep.alternar_pausa() is True
    time.sleep(0.05)
    quieto = salida.escrito
    time.sleep(0.15)
    assert salida.escrito == quieto
    assert 0 < quieto < 5000
    assert rep.alternar_pausa() is False
    hilo.join(timeout=2)
    assert salida.escrito == 5000


def test_detener_en_pausa_corta_enseguida():
    rep, salida = reproductor_falso()
    hilo = threading.Thread(target=rep.reproducir, args=(np.zeros(5000, dtype=np.float32), 1000))
    hilo.start()
    time.sleep(0.05)
    rep.alternar_pausa()
    t = time.perf_counter()
    rep.detener()
    hilo.join(timeout=2)
    assert time.perf_counter() - t < 0.3
    assert salida.abortada


def test_pausa_sin_reproducir_no_traba():
    rep, salida = reproductor_falso()
    assert rep.alternar_pausa() is False
    hilo = threading.Thread(target=rep.reproducir, args=(np.zeros(1000, dtype=np.float32), 1000))
    hilo.start()
    hilo.join(timeout=1)
    assert not hilo.is_alive()
    assert salida.escrito == 1000


def test_termina_esperando_que_suene_todo():
    rep, salida = reproductor_falso()
    rep.reproducir(np.zeros(1000, dtype=np.float32), 1000)
    assert salida.detenida_bien
    assert not salida.abortada


def test_una_salida_para_varias_frases():
    rep, salida = reproductor_falso()
    with rep.sesion(1000) as s:
        for _ in range(3):
            assert s.reproducir(np.zeros(1000, dtype=np.float32)) is True
    assert salida.aperturas == 1
    assert salida.escrito == 3000
    assert salida.detenida_bien


def test_cortada_aborta_y_no_espera():
    rep, salida = reproductor_falso()
    resultado = {}

    def tocar():
        with rep.sesion(1000) as s:
            resultado["primera"] = s.reproducir(np.zeros(5000, dtype=np.float32))

    hilo = threading.Thread(target=tocar)
    hilo.start()
    time.sleep(0.05)
    rep.detener()
    hilo.join(timeout=2)
    assert resultado["primera"] is False
    assert salida.abortada
    assert not salida.detenida_bien


def test_avisa_lo_que_suena_y_si_esta_sonando():
    rep, _ = reproductor_falso()
    avisos = []
    estados = []
    rep.al_sonar = lambda audio, frecuencia: (avisos.append((len(audio), frecuencia)), estados.append(rep.sonando))
    assert rep.sonando is False
    rep.reproducir(np.zeros(250, dtype=np.float32), 1000)
    assert avisos == [(100, 1000), (100, 1000), (50, 1000)]
    assert estados == [True, True, True]
    assert rep.sonando is False


def test_no_cuenta_como_sonando_antes_del_primer_bloque_ni_en_pausa():
    # el micrófono queda sordo mientras «suena»: armar la frase o estar en pausa no es sonar
    rep, salida = reproductor_falso()
    with rep.sesion(1000) as sesion:
        assert rep.sonando is False  # abrió la salida pero Piper todavía arma la primera frase
        hilo = threading.Thread(target=sesion.reproducir, args=(np.zeros(3000, dtype=np.float32),))
        hilo.start()
        time.sleep(0.05)
        assert rep.sonando is True
        rep.alternar_pausa()
        time.sleep(0.05)
        assert rep.sonando is False
        rep.alternar_pausa()
        hilo.join()
    assert rep.sonando is False
