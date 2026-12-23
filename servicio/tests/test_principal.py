import os
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parents[1]


def test_config_rota_sale_con_error_y_lo_anota(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text("motor = \n", encoding="utf-8")
    registro = tmp_path / "registro.txt"
    env = {**os.environ, "VOZ_CONFIG": str(config), "VOZ_REGISTRO": str(registro)}
    r = subprocess.run([sys.executable, "-m", "voz.principal"], cwd=AQUI, env=env, timeout=30)
    assert r.returncode == 1
    assert "config" in registro.read_text(encoding="utf-8").lower()


def test_pausas_mal_escritas_usan_el_valor_normal():
    sys.path.insert(0, str(AQUI))
    from voz.principal import leer_pausa

    assert leer_pausa({"p": 300}, "p", 250) == 0.3
    assert leer_pausa({}, "p", 250) == 0.25
    assert leer_pausa({"p": -5}, "p", 250) == 0.0
    assert leer_pausa({"p": "mucho"}, "p", 250) == 0.25


class _EscuchaFalsa:
    def __init__(self, viva=True, confiable=None):
        self._viva = viva
        if confiable is not None:
            self.IS_TRUSTED = confiable

    def wait(self):
        pass

    def is_alive(self):
        return self._viva


def test_escucha_que_murio_no_anda():
    # En Mac sin Monitoreo de entrada, pynput no lanza error: el hilo termina solo.
    from voz.principal import escucha_andando
    assert escucha_andando(_EscuchaFalsa(viva=False), espera=0) is False


def test_escucha_sin_confianza_no_anda():
    # En Mac sin Accesibilidad, pynput marca IS_TRUSTED = False y sigue viva sin escuchar.
    from voz.principal import escucha_andando
    assert escucha_andando(_EscuchaFalsa(confiable=False), espera=0) is False


def test_escucha_normal_anda():
    from voz.principal import escucha_andando
    assert escucha_andando(_EscuchaFalsa(), espera=0) is True
