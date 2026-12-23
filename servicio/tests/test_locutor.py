from contextlib import contextmanager

import numpy as np

from voz.cola import Cola
from voz.locutor import Locutor, partir_frases


class MotorFalso:
    nombre = "falso"
    frecuencia = 1000

    def __init__(self, al_sintetizar=None):
        self.textos = []
        self.al_sintetizar = al_sintetizar

    def sintetizar(self, texto):
        self.textos.append(texto)
        if self.al_sintetizar:
            self.al_sintetizar()
        return np.zeros(500, dtype=np.float32)


class ReproductorFalso:
    def __init__(self):
        self.reproducidos = 0
        self.detenido = 0
        self.largos = []
        self.al_reproducir = None

    @contextmanager
    def sesion(self, frecuencia):
        yield self

    def reproducir(self, audio, frecuencia=None):
        self.reproducidos += 1
        self.largos.append(len(audio))
        if self.al_reproducir:
            self.al_reproducir()
        return True

    def detener(self):
        self.detenido += 1

    def reanudar(self):
        pass


def test_dice_cada_frase():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    cola.agregar("Cambié el botón. Pasan las pruebas.")
    assert loc.procesar_uno(timeout=0.05) is True
    assert motor.textos == ["Cambié el botón.", "Pasan las pruebas."]
    assert rep.reproducidos == 2


def test_cola_vacia_no_hace_nada():
    loc = Locutor(MotorFalso(), ReproductorFalso(), Cola())
    assert loc.procesar_uno(timeout=0.01) is False


def test_callar_vacia_la_cola_y_detiene():
    cola, rep = Cola(), ReproductorFalso()
    loc = Locutor(MotorFalso(), rep, cola)
    cola.agregar("uno")
    cola.agregar("dos")
    loc.callar()
    assert rep.detenido == 1
    assert loc.procesar_uno(timeout=0.01) is False


def test_callar_durante_la_sintesis_no_reproduce():
    cola, rep = Cola(), ReproductorFalso()
    loc = Locutor(None, rep, cola)
    loc.motor = MotorFalso(al_sintetizar=loc.callar)
    cola.agregar("Primera. Segunda.")
    loc.procesar_uno(timeout=0.05)
    assert rep.reproducidos == 0
    assert loc.motor.textos == ["Primera."]


def test_error_del_motor_no_corta_el_servicio():
    class MotorRoto(MotorFalso):
        def sintetizar(self, texto):
            raise RuntimeError("boom")

    cola, rep = Cola(), ReproductorFalso()
    loc = Locutor(MotorRoto(), rep, cola)
    cola.agregar("hola")
    assert loc.procesar_uno(timeout=0.05) is True
    assert rep.reproducidos == 0


def test_partir_frases():
    assert partir_frases("Hola. ¿Todo bien? Sí!  Fin") == [("Hola.", False), ("¿Todo bien?", False), ("Sí!", False), ("Fin", False)]
    assert partir_frases("Hola. Chau.\n\nFin") == [("Hola.", False), ("Chau.", True), ("Fin", False)]
    assert partir_frases("   ") == []


def test_alternar_pausa_delega():
    rep = ReproductorFalso()
    rep.pausas = 0
    rep.alternar_pausa = lambda: rep.__setattr__("pausas", rep.pausas + 1) or True
    loc = Locutor(MotorFalso(), rep, Cola())
    loc.alternar_pausa()
    assert rep.pausas == 1


def test_callar_saca_la_pausa():
    rep = ReproductorFalso()
    rep.reanudado = 0
    rep.reanudar = lambda: rep.__setattr__("reanudado", rep.reanudado + 1)
    loc = Locutor(MotorFalso(), rep, Cola())
    loc.callar()
    assert rep.reanudado == 1


def test_leer_detalle_corta_y_lee_el_ultimo():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    loc.guardar_detalle("Viejo.")
    loc.guardar_detalle("Uno. Dos.")
    loc.leer_detalle()
    assert rep.detenido == 1
    assert loc.procesar_uno(timeout=0)
    assert motor.textos == ["Uno.", "Dos."]


def test_leer_detalle_sin_detalle_avisa():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos == ["Todavía no hay nada para leer."]


def test_leer_detalle_descarta_lo_pendiente():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    cola.agregar("Pendiente.")
    loc.guardar_detalle("Detalle.")
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos == ["Detalle."]
    assert not loc.procesar_uno(timeout=0)


def test_el_registro_no_guarda_el_detalle_entero(caplog):
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    largo = "Frase número uno del detalle. " * 50
    loc.guardar_detalle(largo)
    loc.leer_detalle()
    with caplog.at_level("INFO", logger="voz"):
        loc.procesar_uno(timeout=0)
    assert len(motor.textos) == 50
    assert all(len(r.getMessage()) < 200 for r in caplog.records)


def test_pausa_entre_frases_y_parrafos():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola, pausa_frase=0.25, pausa_parrafo=0.4)
    cola.agregar("Uno. Dos.\nTres.")
    loc.procesar_uno(timeout=0)
    assert rep.largos == [750, 900, 650]  # la última lleva una cola corta para que no se coma el final


def test_callar_mientras_suena_no_sigue():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    rep.al_reproducir = loc.callar
    cola.agregar("Uno. Dos. Tres.")
    loc.procesar_uno(timeout=0)
    assert rep.reproducidos == 1


def test_leer_detalle_lee_la_conversacion_activa():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    loc.guardar_detalle("De la a.", "a")
    loc.guardar_detalle("De la b.", "b")
    loc.marcar_activa("a")
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos == ["De la a."]


def test_detalle_de_conversacion_sin_respuesta_avisa():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    loc.guardar_detalle("De la b.", "b")
    loc.marcar_activa("nueva")
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos == ["Todavía no hay nada para leer en esta conversación."]


def test_sin_activa_lee_el_ultimo():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    loc.guardar_detalle("De la a.", "a")
    loc.guardar_detalle("De la b.", "b")
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos == ["De la b."]


def test_recuerda_10_conversaciones():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    for i in range(11):
        loc.guardar_detalle(f"Detalle {i}.", f"s{i}")
    loc.marcar_activa("s0")
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos == ["Todavía no hay nada para leer en esta conversación."]
    loc.marcar_activa("s1")
    loc.leer_detalle()
    loc.procesar_uno(timeout=0)
    assert motor.textos[-1] == "Detalle 1."


def test_una_sola_frase_lleva_cola():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    cola.agregar("Listo.")
    loc.procesar_uno(timeout=0)
    assert rep.largos == [650]


def test_error_del_motor_en_la_frase_siguiente():
    class MotorQueFallaDespues(MotorFalso):
        def sintetizar(self, texto):
            if self.textos:
                raise RuntimeError("boom")
            return super().sintetizar(texto)

    cola, rep = Cola(), ReproductorFalso()
    loc = Locutor(MotorQueFallaDespues(), rep, cola)
    cola.agregar("Uno. Dos.")
    assert loc.procesar_uno(timeout=0.05) is True
    assert rep.reproducidos == 1


def test_avisa_cada_frase_que_dice_y_la_conversacion_activa():
    cola, motor, rep = Cola(), MotorFalso(), ReproductorFalso()
    loc = Locutor(motor, rep, cola)
    dichas = []
    loc.al_decir = dichas.append
    assert loc.activa is None
    loc.marcar_activa("s1")
    assert loc.activa == "s1"
    cola.agregar("Cambié el botón. Pasan las pruebas.")
    loc.procesar_uno(timeout=0.05)
    assert dichas == ["Cambié el botón.", "Pasan las pruebas."]
