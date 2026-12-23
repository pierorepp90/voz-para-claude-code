import numpy as np
import pytest

from voz.eco import Eco
from voz.oido import Microfono, Oido, filtrar, palabra_clave

CUADRO = 480  # 30 ms a 16 kHz
VOZ = np.full(CUADRO, 0.5, dtype=np.float32)
SILENCIO = np.zeros(CUADRO, dtype=np.float32)


def test_filtra_muletillas_y_una_palabra():
    assert filtrar("Eh.", []) is None
    assert filtrar("mmm, este, o sea", []) is None
    assert filtrar("Listo", []) is None
    assert filtrar("  Corré las pruebas  ", []) == "Corré las pruebas"


def test_filtra_un_pedazo_de_lo_que_dijo_la_voz():
    dichos = ["Listo, cambié el archivo de configuración y corrí todas las pruebas, que pasaron bien."]
    assert filtrar("listo cambié el archivo", dichos) is None
    assert filtrar("y corrí todas las pruebas", dichos) is None
    assert filtrar("cambiá el archivo de nuevo", dichos) == "cambiá el archivo de nuevo"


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


def oido(textos=("Claude, corré las pruebas de nuevo",), modo=None):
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


F = 16000


def voz_de_salida(segundos=2.0, semilla=1):
    rng = np.random.default_rng(semilla)
    n = int(F * segundos)
    silabas = (np.sin(np.linspace(0, segundos * 2 * np.pi * 5.0, n)) > 0).astype(np.float32)
    return rng.standard_normal(n).astype(np.float32) * 0.3 * silabas


def sonar_con_parlantes(o, reloj, salida, sintesis_s=0.6, retraso_s=0.1, ganancia=0.4):
    """Como pasa de verdad: la salida abre, Piper tarda en armar la primera frase, y recién ahí suena; el
    micrófono oye lo que sale con un retraso. Cada cuadro de micrófono son 30 ms; cada bloque de salida, 100 ms."""
    ruido = np.random.default_rng(3)
    eco = np.concatenate([np.zeros(int(F * (sintesis_s + retraso_s)), dtype=np.float32), salida * ganancia,
                          np.zeros(int(F * 0.5), dtype=np.float32)])
    t0 = reloj.t
    bloque = int(F * 0.1)
    escrito = 0
    for i in range(0, len(eco) - CUADRO, CUADRO):
        t = t0 + i / F
        while escrito < len(salida) and t0 + sintesis_s + escrito / F <= t:
            o.anotar_salida(salida[escrito:escrito + bloque], F, t=t0 + sintesis_s + escrito / F)
            escrito += bloque
        sonando = t < t0 + sintesis_s + len(salida) / F
        cuadro = eco[i:i + CUADRO] + ruido.standard_normal(CUADRO).astype(np.float32) * 0.002
        reloj.t = t
        o.alimentar(cuadro, sonando=sonando, t=t)
    reloj.t += 0.1
    o.alimentar(np.zeros(CUADRO, dtype=np.float32), sonando=False)


def test_parlantes_con_sintesis_lenta_no_pasan_a_auriculares():
    # antes: el micrófono medía desde que se abría la salida y el eco quedaba fuera de la ventana → «auriculares»
    o, locutor, reloj = oido()
    for vuelta in range(4):
        sonar_con_parlantes(o, reloj, voz_de_salida(semilla=vuelta + 1))
        assert o.eco.modo != "auriculares", f"vuelta {vuelta}"
    assert o.eco.modo == "parlantes"
    assert locutor.callado == 0


def test_auriculares_sin_eco_se_aprenden_con_tres_medidas():
    o, _, reloj = oido()
    for vuelta in range(3):
        sonar_con_parlantes(o, reloj, voz_de_salida(semilla=vuelta + 1), ganancia=0.0)
    assert o.eco.modo == "auriculares"


def test_auriculares_que_resultan_parlantes_no_cortan_la_voz():
    # creía auriculares, pero lo que «habla encima» es el eco de la voz: no se corta, y pasa a parlantes
    o, locutor, reloj = oido(modo="auriculares")
    o.detector = DetectorFalso()
    o.detector.alimentar = lambda m: (setattr(o.detector, "_hablando", float(np.abs(m).mean()) > 0.02), [])[1]
    sonar_con_parlantes(o, reloj, voz_de_salida(3.0), ganancia=0.8)
    assert locutor.callado == 0
    assert o.eco.modo == "parlantes"
    assert o.retirar("s1") == []


def test_apagar_vacia_lo_pendiente():
    entradas = []
    o, _, reloj = oido()
    mic = Microfono(lambda: o, abrir_entrada=lambda cb: entradas.append(EntradaFalsa(cb)) or entradas[-1],
                    marcar_activa=lambda s: None, sonando=lambda: False)
    mic.prender("s1")
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    hablar(o, reloj)  # la frase terminó de reconocerse justo al apagar
    mic.apagar()
    mic.prender("s1")
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    assert mic.retirar("s1") == []


def test_reintentar_tras_error_cierra_el_microfono_anterior():
    entradas = []
    mic = Microfono(lambda: oido()[0], abrir_entrada=lambda cb: entradas.append(EntradaFalsa(cb)) or entradas[-1],
                    marcar_activa=lambda s: None, sonando=lambda: False)
    mic.prender("s1")
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    for _ in range(101):
        entradas[0].al_recibir(SILENCIO)
    assert esperar(lambda: mic.estado()["microfono"] == "error")
    mic.prender("s1")  # «Para reintentar: /voz escuchar»
    assert esperar(lambda: len(entradas) == 2 and mic.estado()["microfono"] == "escuchando")
    assert esperar(lambda: entradas[0].cerrada)
    mic.apagar()
    assert all(e.cerrada for e in entradas)


def test_prender_apagar_prender_mientras_se_baja_prepara_una_sola_vez():
    import threading

    listo = threading.Event()
    creados = []

    def crear_oido():
        creados.append(1)
        listo.wait(2)
        return oido()[0]

    entradas = []
    mic = Microfono(crear_oido, abrir_entrada=lambda cb: entradas.append(EntradaFalsa(cb)) or entradas[-1],
                    marcar_activa=lambda s: None, sonando=lambda: False)
    mic.prender("s1")
    mic.apagar()
    mic.prender("s1")
    listo.set()
    assert esperar(lambda: mic.estado()["microfono"] == "escuchando")
    assert creados == [1]
    assert esperar(lambda: sum(not e.cerrada for e in entradas) == 1)
    mic.apagar()


def test_filtra_frases_en_ingles():
    # lo que inventa el reconocedor cuando el sonido llega mal: la voz es en castellano
    for inventada in ["You never wanna write it.", "I had that.", "Three hundred.", "What did that? Because I don't know.",
                      "Uh this would be careful that", "I mean I didn't awish for the card.", "It's the way.",
                      "You put the blow uh runo. Other than really."]:
        assert filtrar(inventada, []) is None, inventada
    for dicha in ["¿no escuchamos nada de lo que digo?", "corré el test del deploy", "hacé el commit y el push",
                  "publicalo ahora por favor", "estoy hablando y no pasa nada"]:
        assert filtrar(dicha, []) == dicha, dicha


def test_descarta_una_frase_demasiado_baja():
    o, _, _ = oido(textos=("Claude, corré las pruebas de nuevo", "Claude, corré las pruebas de nuevo"))
    o._guardar(np.full(4800, 0.003, dtype=np.float32))  # un micrófono casi mudo: lo que salga es inventado
    assert o.retirar("s1") == []
    o._guardar(np.full(4800, 0.3, dtype=np.float32))
    assert o.retirar("s1") == ["corré las pruebas de nuevo"]


def test_palabra_clave_al_principio():
    assert palabra_clave("Claude, corré las pruebas") == "corré las pruebas"
    assert palabra_clave("cloud corré las pruebas") == "corré las pruebas"
    assert palabra_clave("Che Claude: publicalo") == "publicalo"
    assert palabra_clave("Oye, Claude. ¿Qué hiciste?") == "¿Qué hiciste?"
    assert palabra_clave("Claude.") == ""  # sola: lo que sigue es para Claude
    assert palabra_clave("corré las pruebas") is None
    assert palabra_clave("le dije a Claude que corra las pruebas") is None


def test_palabra_clave_como_la_escribe_el_reconocedor():
    # «Claude» dicho en castellano sale de muchas formas, a veces con algo delante
    for dicha in ["Clouds, corré las pruebas", "Clou corré las pruebas", "Glaud, corré las pruebas", "Claudes corré las pruebas",
                  "Bueno, Cloud, corré las pruebas", "Y cloud corré las pruebas", "Klod. Corré las pruebas", "Cloud's, corré las pruebas"]:
        assert palabra_clave(dicha) == "corré las pruebas" if "Corré" not in dicha else "Corré las pruebas", dicha
    assert palabra_clave("bueno, ahora corré las pruebas y después Claude") is None  # más allá de la tercera palabra no cuenta
    assert palabra_clave("cloro para la pileta") is None
    assert palabra_clave("la clase de mañana") is None


def test_sin_la_palabra_clave_no_se_manda():
    o, _, reloj = oido(textos=("corré las pruebas de nuevo",))
    hablar(o, reloj)
    assert o.retirar("s1") == []


def test_claude_sola_y_despues_la_frase():
    o, _, reloj = oido(textos=("Claude.", "corré las pruebas de nuevo", "y publicalo después"))
    hablar(o, reloj)
    hablar(o, reloj)
    assert o.retirar("s1") == ["corré las pruebas de nuevo"]
    reloj.t += 20  # pasado el rato, hay que volver a llamarlo
    hablar(o, reloj)
    assert o.retirar("s1") == []
