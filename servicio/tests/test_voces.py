import json
import re
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from voz.cola import Cola
from voz.locutor import Locutor
from voz.voces import CambioDeVoz, Voces, leer_manifiesto

MANIFIESTO = {
    "base": "https://ejemplo/es",
    "voces": {
        "daniela": {"nombre": "Daniela", "ruta": "es_AR/daniela/high", "modelo": "es_AR-daniela-high",
                    "archivos": {"es_AR-daniela-high.onnx": "a" * 64, "MODEL_CARD": "b" * 64}},
        "sharvard-mujer": {"nombre": "Sharvard mujer", "ruta": "es_ES/sharvard/medium", "modelo": "es_ES-sharvard-medium",
                           "hablante": 1, "archivos": {"es_ES-sharvard-medium.onnx": "c" * 64}},
    },
}


def test_manifiesto_tiene_siete_voces_con_huellas():
    m = leer_manifiesto()
    assert list(m["voces"]) == ["daniela", "claude", "ald", "davefx", "carlfm", "sharvard-mujer", "sharvard-hombre"]
    assert "97f2183611472245675bc257b5849a85ad0e853e" in m["base"]
    for voz in m["voces"].values():
        assert len(voz["archivos"]) == 3
        assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in voz["archivos"].values())
    assert m["voces"]["sharvard-mujer"]["hablante"] == 1
    assert m["voces"]["sharvard-hombre"]["hablante"] == 0


def test_faltan_y_asegurar_baja_solo_lo_que_falta(tmp_path):
    bajados = []
    (tmp_path / "MODEL_CARD").write_text("ya estaba")
    voces = Voces(tmp_path, MANIFIESTO, bajar=lambda url, destino, huella: (bajados.append((url, destino.name, huella)), destino.write_text("x")))
    assert voces.faltan("daniela") == ["es_AR-daniela-high.onnx"]
    voces.asegurar("daniela")
    assert bajados == [("https://ejemplo/es/es_AR/daniela/high/es_AR-daniela-high.onnx", "es_AR-daniela-high.onnx", "a" * 64)]
    assert voces.faltan("daniela") == []


def test_opciones_de_sharvard_llevan_hablante(tmp_path):
    voces = Voces(tmp_path, MANIFIESTO, bajar=lambda *a: None)
    assert voces.opciones("sharvard-mujer") == {"voz": "es_ES-sharvard-medium", "hablante": 1}
    assert voces.opciones("daniela") == {"voz": "es_AR-daniela-high"}
    assert voces.existe("daniela") and not voces.existe("otra")


class MotorFalso:
    def __init__(self, nombre):
        self.nombre = nombre
        self.frecuencia = 100

    def sintetizar(self, texto):
        return np.zeros(10, dtype=np.float32)


class ReproductorFalso:
    def __init__(self):
        self.sonado = []

    def sesion(self, frecuencia):
        rep = self

        class S:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def reproducir(self, audio):
                rep.sonado.append(len(audio))
                return True

        return S()

    def detener(self):
        pass

    def reanudar(self):
        pass


def esperar(condicion, tope=2.0):
    fin = time.time() + tope
    while time.time() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return False


def test_post_voz_cambia_el_motor_sin_tocar_la_cola(tmp_path):
    for nombre in ("es_AR-daniela-high.onnx", "MODEL_CARD", "es_ES-sharvard-medium.onnx"):
        (tmp_path / nombre).write_text("x")
    cola = Cola()
    cola.agregar("algo pendiente")
    locutor = Locutor(MotorFalso("daniela"), ReproductorFalso(), cola)
    creados = []

    def crear(opciones):
        creados.append(opciones)
        return MotorFalso(opciones["voz"])

    cambio = CambioDeVoz(Voces(tmp_path, MANIFIESTO, bajar=lambda *a: None), locutor, crear, actual="daniela")
    assert cambio.pedir("sharvard-mujer") is True
    assert esperar(lambda: cambio.estado()["voz"] == "sharvard-mujer")
    assert creados == [{"voz": "es_ES-sharvard-medium", "hablante": 1}]
    assert locutor.motor.nombre == "es_ES-sharvard-medium"
    assert cambio.estado() == {"voz": "sharvard-mujer", "voz_pedida": "sharvard-mujer", "voz_estado": "lista", "voz_detalle": ""}
    assert cola.siguiente(0) == "algo pendiente"


def test_voz_desconocida_no_se_pide(tmp_path):
    cambio = CambioDeVoz(Voces(tmp_path, MANIFIESTO, bajar=lambda *a: None), None, lambda o: None, actual="daniela")
    assert cambio.pedir("otra") is False
    assert cambio.estado()["voz_pedida"] == "daniela"


def test_si_falla_la_bajada_queda_el_error_y_sigue_la_anterior(tmp_path):
    def bajar(url, destino, huella):
        raise ValueError("sin internet")

    locutor = Locutor(MotorFalso("daniela"), ReproductorFalso(), Cola())
    cambio = CambioDeVoz(Voces(tmp_path, MANIFIESTO, bajar=bajar), locutor, lambda o: MotorFalso(o["voz"]), actual="daniela")
    cambio.pedir("sharvard-mujer")
    assert esperar(lambda: cambio.estado()["voz_estado"] == "error")
    assert "sin internet" in cambio.estado()["voz_detalle"]
    assert cambio.estado()["voz"] == "daniela"
    assert locutor.motor.nombre == "daniela"
