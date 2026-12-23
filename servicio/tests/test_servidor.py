import json
import threading
import urllib.error
import urllib.request

import pytest

from voz.cola import Cola
from voz.servidor import crear_servidor


@pytest.fixture
def servicio():
    cola = Cola()
    llamadas = {"callar": 0, "apagar": 0, "detalles": [], "sesiones": [], "activas": []}
    srv = crear_servidor(
        0,
        cola,
        callar=lambda: llamadas.__setitem__("callar", llamadas["callar"] + 1),
        apagar=lambda: llamadas.__setitem__("apagar", llamadas["apagar"] + 1),
        motor_nombre="falso",
        guardar_detalle=lambda texto, sesion=None: (llamadas["detalles"].append(texto), llamadas["sesiones"].append(sesion)),
        marcar_activa=lambda sesion: llamadas["activas"].append(sesion),
    )
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    yield url, cola, llamadas, srv
    srv.shutdown()
    srv.server_close()


def pedir(url, metodo="GET", cuerpo=None):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(url, data=datos, method=metodo, headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, None


def test_estado(servicio):
    url, *_ = servicio
    estado, cuerpo = pedir(f"{url}/estado")
    assert estado == 200
    assert cuerpo == {"ok": True, "motor": "falso", "teclas": True}


def test_decir_encola(servicio):
    url, cola, *_ = servicio
    estado, _ = pedir(f"{url}/decir", "POST", {"texto": "Añadí la sección de reseñas."})
    assert estado == 202
    assert cola.siguiente(timeout=0.5) == "Añadí la sección de reseñas."


def test_decir_vacio_400(servicio):
    url, cola, *_ = servicio
    assert pedir(f"{url}/decir", "POST", {"texto": "   "})[0] == 400
    assert pedir(f"{url}/decir", "POST", {})[0] == 400
    assert cola.siguiente(timeout=0.05) is None


def test_decir_json_roto_400(servicio):
    url, *_ = servicio
    req = urllib.request.Request(f"{url}/decir", data=b"{roto", method="POST", headers={"content-type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=2)
    assert e.value.code == 400


def test_callar_llama(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/callar", "POST", {})[0] == 200
    assert llamadas["callar"] == 1


def test_apagar_llama(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/apagar", "POST", {})[0] == 200
    assert llamadas["apagar"] == 1


def test_ruta_desconocida_404(servicio):
    url, *_ = servicio
    assert pedir(f"{url}/nada")[0] == 404


def test_solo_localhost(servicio):
    *_, srv = servicio
    assert srv.server_address[0] == "127.0.0.1"


def test_cliente_que_corta_no_ensucia_stderr(servicio, capsys):
    *_, srv = servicio
    try:
        raise ConnectionAbortedError("el cliente cortó")
    except ConnectionAbortedError:
        srv.handle_error(None, ("127.0.0.1", 1))
    assert capsys.readouterr().err == ""


def pedir_crudo(url, metodo="POST", datos=b'{"texto":"hola"}', cabeceras=None):
    req = urllib.request.Request(url, data=datos if metodo == "POST" else None, method=metodo, headers=cabeceras or {})
    try:
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_rechaza_pedidos_de_un_navegador(servicio):
    url, cola, *_ = servicio
    estado = pedir_crudo(f"{url}/decir", cabeceras={"content-type": "application/json", "origin": "https://ejemplo.com"})
    assert estado == 403
    assert cola.siguiente(timeout=0.05) is None


def test_rechaza_otro_nombre_de_servidor(servicio):
    url, *_ = servicio
    puerto = url.rsplit(":", 1)[1]
    assert pedir_crudo(f"{url}/estado", "GET", cabeceras={"host": f"ataque.ejemplo.com:{puerto}"}) == 403
    assert pedir_crudo(f"{url}/estado", "GET", cabeceras={"host": f"localhost:{puerto}"}) == 200


def test_post_sin_json_415(servicio):
    url, cola, *_ = servicio
    assert pedir_crudo(f"{url}/decir", cabeceras={"content-type": "text/plain"}) == 415
    assert cola.siguiente(timeout=0.05) is None


def test_segundo_servidor_en_el_mismo_puerto_falla(servicio):
    *_, srv = servicio
    with pytest.raises(OSError):
        crear_servidor(srv.server_address[1], Cola(), callar=lambda: None, apagar=lambda: None, motor_nombre="otro")


def test_decir_guarda_el_detalle(servicio):
    url, cola, llamadas, _ = servicio
    estado, _ = pedir(f"{url}/decir", "POST", {"texto": "Hola.", "detalle": "Todo el detalle."})
    assert estado == 202
    assert cola.siguiente(timeout=0.5) == "Hola."
    assert llamadas["detalles"] == ["Todo el detalle."]


def test_decir_sin_detalle_no_lo_toca(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/decir", "POST", {"texto": "Hola."})[0] == 202
    assert llamadas["detalles"] == []


def test_detalle_que_no_es_texto_se_ignora(servicio):
    url, cola, llamadas, _ = servicio
    assert pedir(f"{url}/decir", "POST", {"texto": "Hola.", "detalle": 5})[0] == 202
    assert cola.siguiente(timeout=0.5) == "Hola."
    assert llamadas["detalles"] == []


def test_detalle_largo_se_recorta(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/decir", "POST", {"texto": "Hola.", "detalle": "a" * 30000})[0] == 202
    assert len(llamadas["detalles"][0]) == 20000


def test_decir_con_sesion(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/decir", "POST", {"texto": "Hola.", "detalle": "Todo.", "sesion": "abc"})[0] == 202
    assert llamadas["sesiones"] == ["abc"]


def test_sesion_que_no_es_texto_se_ignora(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/decir", "POST", {"texto": "Hola.", "detalle": "Todo.", "sesion": 7})[0] == 202
    assert llamadas["detalles"] == ["Todo."]
    assert llamadas["sesiones"] == [None]


def test_activa(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/activa", "POST", {"sesion": "abc"})[0] == 200
    assert llamadas["activas"] == ["abc"]


def test_activa_sin_sesion_400(servicio):
    url, _, llamadas, _ = servicio
    assert pedir(f"{url}/activa", "POST", {})[0] == 400
    assert pedir(f"{url}/activa", "POST", {"sesion": 3})[0] == 400
    assert llamadas["activas"] == []


def test_estado_dice_si_las_teclas_no_andan():
    srv = crear_servidor(0, Cola(), callar=lambda: None, apagar=lambda: None, motor_nombre="falso", teclas=lambda: False)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    try:
        estado, cuerpo = pedir(f"http://127.0.0.1:{srv.server_address[1]}/estado")
        assert estado == 200
        assert cuerpo["teclas"] is False
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.fixture
def servicio_con_voces():
    pedidas = []
    srv = crear_servidor(
        0, Cola(), callar=lambda: None, apagar=lambda: None, motor_nombre="piper",
        elegir_voz=lambda voz: (pedidas.append(voz), voz in ("daniela", "claude"))[1],
        estado_extra=lambda: {"voz": "daniela", "voz_estado": "lista"},
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", pedidas
    srv.shutdown()
    srv.server_close()


def test_post_voz_pide_el_cambio(servicio_con_voces):
    url, pedidas = servicio_con_voces
    assert pedir(f"{url}/voz", "POST", {"voz": "claude"})[0] == 202
    assert pedidas == ["claude"]


def test_post_voz_desconocida_400(servicio_con_voces):
    url, pedidas = servicio_con_voces
    assert pedir(f"{url}/voz", "POST", {"voz": "otra"})[0] == 400
    assert pedir(f"{url}/voz", "POST", {"voz": 3})[0] == 400


def test_estado_suma_lo_extra(servicio_con_voces):
    url, _ = servicio_con_voces
    assert pedir(f"{url}/estado")[1] == {"ok": True, "motor": "piper", "teclas": True, "voz": "daniela", "voz_estado": "lista"}


class MicrofonoFalso:
    def __init__(self):
        self.llamadas = []
        self.pendientes = {"s1": ["corré las pruebas"]}

    def prender(self, sesion):
        self.llamadas.append(("prender", sesion))

    def apagar(self):
        self.llamadas.append(("apagar",))

    def retirar(self, sesion):
        return self.pendientes.pop(sesion, [])


@pytest.fixture
def servicio_con_microfono():
    mic = MicrofonoFalso()
    srv = crear_servidor(0, Cola(), callar=lambda: None, apagar=lambda: None, motor_nombre="piper", microfono=mic)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", mic
    srv.shutdown()
    srv.server_close()


def test_post_microfono_prende_y_apaga(servicio_con_microfono):
    url, mic = servicio_con_microfono
    assert pedir(f"{url}/microfono", "POST", {"prendido": True, "sesion": "s1"})[0] == 202
    assert pedir(f"{url}/microfono", "POST", {"prendido": False})[0] == 200
    assert pedir(f"{url}/microfono", "POST", {"prendido": "sí"})[0] == 400
    assert mic.llamadas == [("prender", "s1"), ("apagar",)]


def test_escuchado_entrega_una_vez_y_solo_a_su_sesion(servicio_con_microfono):
    url, _ = servicio_con_microfono
    assert pedir(f"{url}/escuchado?sesion=otra")[1] == {"textos": []}
    assert pedir(f"{url}/escuchado?sesion=s1")[1] == {"textos": ["corré las pruebas"]}
    assert pedir(f"{url}/escuchado?sesion=s1")[1] == {"textos": []}
    assert pedir(f"{url}/escuchado")[0] == 400


def test_sin_microfono_responde_vacio(servicio):
    url, *_ = servicio
    assert pedir(f"{url}/escuchado?sesion=s1")[1] == {"textos": []}
    assert pedir(f"{url}/microfono", "POST", {"prendido": True, "sesion": "s1"})[0] == 503


CLAVE = "clave-de-prueba"


def _sha(texto: bytes | str) -> str:
    import hashlib

    return hashlib.sha256(texto if isinstance(texto, bytes) else texto.encode("utf-8")).hexdigest()


def prueba_de(metodo: str, ruta: str, cuerpo: bytes, hora: int) -> str:
    return _sha(f"{CLAVE}\n{hora}\n{metodo}\n{ruta}\n{_sha(cuerpo)}")


@pytest.fixture
def con_clave():
    escuchados = {"s1": ["corré las pruebas"]}

    class Mic:
        def retirar(self, sesion):
            return escuchados.pop(sesion, [])

    srv = crear_servidor(0, Cola(), callar=lambda: None, apagar=lambda: None, motor_nombre="falso", microfono=Mic(),
                         clave=CLAVE)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def pedir_firmado(url, ruta, metodo="GET", cuerpo=None, hora=None, prueba=None):
    import time

    datos = b"" if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    hora = int(time.time() * 1000) if hora is None else hora
    prueba = prueba or prueba_de(metodo, ruta, datos, hora)
    req = urllib.request.Request(url + ruta, data=datos if metodo == "POST" else None, method=metodo,
                                 headers={"content-type": "application/json", "x-voz-hora": str(hora), "x-voz-prueba": prueba})
    try:
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status, r.read(), r.headers.get("x-voz-firma"), prueba
    except urllib.error.HTTPError as e:
        return e.code, b"", None, prueba


def test_con_clave_rechaza_lo_que_no_trae_prueba(con_clave):
    assert pedir(f"{con_clave}/escuchado?sesion=s1")[0] == 401
    assert pedir(f"{con_clave}/microfono", "POST", {"prendido": True})[0] == 401
    estado, *_ = pedir_firmado(con_clave, "/escuchado?sesion=s1", prueba="0" * 64)
    assert estado == 401


def test_con_clave_atiende_y_firma_la_respuesta(con_clave):
    estado, cuerpo, firma, prueba = pedir_firmado(con_clave, "/escuchado?sesion=s1")
    assert estado == 200 and json.loads(cuerpo) == {"textos": ["corré las pruebas"]}
    assert firma == _sha(f"{CLAVE}\n{prueba}\n".encode("utf-8") + cuerpo)


def test_con_clave_no_acepta_pruebas_repetidas_ni_viejas(con_clave):
    import time

    hora = int(time.time() * 1000)
    assert pedir_firmado(con_clave, "/estado", hora=hora)[0] == 200
    assert pedir_firmado(con_clave, "/estado", hora=hora)[0] == 401  # la misma otra vez
    assert pedir_firmado(con_clave, "/estado", hora=hora - 120_000)[0] == 401  # de hace dos minutos
    otro = prueba_de("POST", "/microfono", b'{"prendido": false}', hora)  # la prueba de otro pedido
    assert pedir_firmado(con_clave, "/estado", hora=hora, prueba=otro)[0] == 401
