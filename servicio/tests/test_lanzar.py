import json
import os

from lanzar import entorno, orden


def test_entorno_del_servicio(tmp_path):
    datos, raiz = tmp_path / "datos", tmp_path / "raiz"
    paquetes = datos / "paquetes-abc"
    datos.mkdir()
    (datos / "preparacion.json").write_text(json.dumps({"paquetes": str(paquetes)}), encoding="utf-8")
    env = entorno(datos, raiz)
    assert env["PYTHONPATH"] == f"{paquetes}{os.pathsep}{raiz / 'servicio'}"
    assert env["VOZ_CONFIG"] == str(datos / "config.toml")
    assert env["VOZ_REGISTRO"] == str(datos / "registro.txt")
    assert env["VOZ_MODELOS"] == str(datos / "modelos")
    assert env["VOZ_SIN_DESCARGA"] == "1"


def test_el_servicio_no_corre_en_la_carpeta_versionada(tmp_path):
    datos, raiz = tmp_path / "datos", tmp_path / "raiz"
    argv, cwd = orden(datos, raiz, uv=None)
    assert argv[-2:] == ["-m", "voz.principal"]
    assert cwd == datos


def test_preparar_desacoplado(tmp_path):
    datos, raiz = tmp_path / "datos", tmp_path / "raiz"
    argv, cwd = orden(datos, raiz, uv="/u/uv")
    assert argv[1] == str(raiz / "servicio" / "preparar.py")
    assert argv[-2:] == ["--uv", "/u/uv"]
    assert cwd == datos
