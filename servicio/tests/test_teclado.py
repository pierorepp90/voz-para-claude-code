from pynput.keyboard import Key, KeyCode

from voz.teclado import Escritura


class Reloj:
    def __init__(self):
        self.ahora = 0.0

    def __call__(self):
        return self.ahora


def armar():
    calladas = []
    reloj = Reloj()
    e = Escritura(lambda: calladas.append(1), reloj=reloj)
    return e, calladas, reloj


def tocar(e, tecla):
    e.al_apretar(tecla)
    e.al_soltar(tecla)


def letra(c):
    return KeyCode.from_char(c)


def test_enter_y_espacio_callan_al_instante():
    e, calladas, _ = armar()
    tocar(e, Key.enter)
    assert len(calladas) == 1
    tocar(e, Key.space)
    assert len(calladas) == 2


def test_una_tecla_suelta_no_calla():
    e, calladas, reloj = armar()
    tocar(e, letra("a"))
    reloj.ahora = 5
    tocar(e, letra("b"))
    assert calladas == []


def test_tres_teclas_seguidas_callan():
    e, calladas, reloj = armar()
    for i, c in enumerate("hol"):
        reloj.ahora = i * 0.4
        tocar(e, letra(c))
        assert len(calladas) == (1 if i == 2 else 0)


def test_mas_de_un_segundo_entre_teclas_reinicia_la_cuenta():
    e, calladas, reloj = armar()
    tocar(e, letra("a"))
    reloj.ahora = 0.5
    tocar(e, letra("b"))
    reloj.ahora = 1.6
    tocar(e, letra("c"))
    reloj.ahora = 2.0
    tocar(e, letra("d"))
    assert calladas == []
    reloj.ahora = 2.5
    tocar(e, letra("e"))
    assert len(calladas) == 1


def test_borrar_y_signos_cuentan_como_escribir():
    e, calladas, _ = armar()
    tocar(e, letra("1"))
    tocar(e, Key.backspace)
    tocar(e, letra(","))
    assert len(calladas) == 1


def test_despues_de_callar_la_cuenta_empieza_de_nuevo():
    e, calladas, _ = armar()
    for c in "abcde":
        tocar(e, letra(c))
    assert len(calladas) == 1
    tocar(e, letra("f"))
    assert len(calladas) == 2


def test_flechas_tab_esc_y_f_no_callan_y_cortan_la_racha():
    e, calladas, _ = armar()
    for tecla in (Key.up, Key.down, Key.left, Key.right, Key.tab, Key.esc, Key.f5, Key.home, Key.page_down):
        tocar(e, tecla)
    assert calladas == []
    tocar(e, letra("a"))
    tocar(e, letra("b"))
    tocar(e, Key.left)
    tocar(e, letra("c"))
    assert calladas == []


def test_tecla_apretada_que_se_repite_no_cuenta():
    e, calladas, _ = armar()
    a = letra("a")
    for _ in range(10):
        e.al_apretar(a)  # Windows repite el apretar mientras la tecla sigue abajo
    assert calladas == []
    e.al_soltar(a)
    tocar(e, letra("b"))
    tocar(e, letra("c"))
    assert len(calladas) == 1  # la tecla repetida contó una sola vez


def test_atajos_no_callan_y_cortan_la_racha():
    e, calladas, _ = armar()
    tocar(e, letra("a"))
    tocar(e, letra("b"))
    for mod, c in ((Key.ctrl_l, "c"), (Key.ctrl_r, "v"), (Key.alt_l, "x"), (Key.cmd, "e")):
        e.al_apretar(mod)
        tocar(e, letra(c))
        e.al_soltar(mod)
    assert calladas == []
    tocar(e, letra("c"))
    assert calladas == []


def test_ctrl_enter_y_ctrl_espacio_no_callan():
    e, calladas, _ = armar()
    e.al_apretar(Key.ctrl_l)
    tocar(e, Key.enter)
    tocar(e, Key.space)
    e.al_soltar(Key.ctrl_l)
    assert calladas == []


def test_ctrl_d_dictar_calla():
    e, calladas, _ = armar()
    e.al_apretar(Key.ctrl_l)
    tocar(e, letra("d"))
    assert len(calladas) == 1
    # con Ctrl apretado, Windows manda la D como carácter de control o solo con su código de tecla
    tocar(e, letra("\x04"))
    tocar(e, KeyCode.from_vk(0x44))
    assert len(calladas) == 3
    e.al_soltar(Key.ctrl_l)


def test_mayusculas_con_shift_cuentan():
    e, calladas, _ = armar()
    e.al_apretar(Key.shift)
    tocar(e, letra("H"))
    e.al_soltar(Key.shift)
    tocar(e, letra("o"))
    tocar(e, Key.space)
    assert len(calladas) == 1
    tocar(e, letra("l"))
    tocar(e, letra("a"))
    assert len(calladas) == 1  # la racha empezó de cero al callar con el espacio


def test_ctrl_alt_no_calla():
    e, calladas, _ = armar()
    e.al_apretar(Key.ctrl_l)
    e.al_apretar(Key.alt_l)
    for c in "dnm":
        tocar(e, letra(c))
    tocar(e, Key.enter)
    assert calladas == []


def test_modificadores_solos_no_callan():
    e, calladas, _ = armar()
    for tecla in (Key.shift, Key.shift_r, Key.ctrl_r, Key.alt_gr, Key.cmd):
        tocar(e, tecla)
    assert calladas == []


def test_alt_gr_cuenta_como_ctrl_alt():
    e, calladas, _ = armar()
    e.al_apretar(Key.alt_gr)
    tocar(e, letra("2"))
    tocar(e, Key.enter)
    assert calladas == []


def test_teclas_de_volumen_y_musica_no_callan():
    e, calladas, _ = armar()
    for tecla in (Key.media_volume_up, Key.media_volume_down, Key.media_volume_mute, Key.media_play_pause, Key.media_next, Key.media_previous):
        tocar(e, tecla)
    assert calladas == []
