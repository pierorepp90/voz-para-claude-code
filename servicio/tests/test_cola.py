from voz.cola import Cola


def test_orden():
    c = Cola()
    c.agregar("a")
    c.agregar("b")
    assert c.siguiente(timeout=0.05) == "a"
    assert c.siguiente(timeout=0.05) == "b"


def test_descarta_el_mas_viejo():
    c = Cola(maximo_espera=2)
    for t in ("a", "b", "c"):
        c.agregar(t)
    assert c.siguiente(timeout=0.05) == "b"
    assert c.siguiente(timeout=0.05) == "c"


def test_vaciar():
    c = Cola()
    c.agregar("a")
    c.vaciar()
    assert c.siguiente(timeout=0.05) is None


def test_siguiente_espera_hasta_que_llega():
    import threading

    c = Cola()
    threading.Timer(0.05, lambda: c.agregar("tarde")).start()
    assert c.siguiente(timeout=1) == "tarde"
