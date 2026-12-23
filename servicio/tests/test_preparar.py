import functools
import hashlib
import http.server
import json
import sys
import threading
from pathlib import Path

import pytest

import preparar

AQUI = Path(__file__).resolve().parents[1]


@pytest.fixture
def voces(tmp_path, monkeypatch):
    """Un servidor local con los tres archivos de Daniela (contenido falso) y voces.json apuntando a él."""
    raiz_hf = tmp_path / "hf"
    carpeta = raiz_hf / "es_AR" / "daniela" / "high"
    carpeta.mkdir(parents=True)
    contenido = {"es_AR-daniela-high.onnx": b"onnx", "es_AR-daniela-high.onnx.json": b"{}", "MODEL_CARD": b"card"}
    for nombre, datos in contenido.items():
        (carpeta / nombre).write_bytes(datos)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Silencioso, directory=str(raiz_hf)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    daniela = {
        "nombre": "Daniela",
        "ruta": "es_AR/daniela/high",
        "modelo": "es_AR-daniela-high",
        "archivos": {n: hashlib.sha256(d).hexdigest() for n, d in contenido.items()},
    }
    manifiesto = {"base": f"http://127.0.0.1:{srv.server_address[1]}", "voces": {"daniela": daniela}}
    ruta = tmp_path / "voces.json"
    ruta.write_text(json.dumps(manifiesto), encoding="utf-8")
    monkeypatch.setenv("VOZ_VOCES", str(ruta))
    yield carpeta, daniela
    srv.shutdown()
    srv.server_close()


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def uv_falso(tmp_path):
    """Un «uv» que anota sus argumentos y no instala nada."""
    anotador = tmp_path / "uv_falso.py"
    anotador.write_text(
        "import sys, json, pathlib\n"
        f"pathlib.Path({str(tmp_path / 'llamadas.jsonl')!r}).open('a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "a = sys.argv[1:]\n"
        "pathlib.Path(a[a.index('--target') + 1]).mkdir(parents=True, exist_ok=True)\n",
        encoding="utf-8",
    )
    llamadas = tmp_path / "llamadas.jsonl"
    return [sys.executable, str(anotador)], llamadas


def correr(datos, uv):
    return preparar.preparar(datos=datos, raiz=AQUI.parent, uv=uv)


def leer_estado(datos):
    return json.loads((datos / "preparacion.json").read_text(encoding="utf-8"))


def test_baja_y_verifica_la_voz(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    for nombre in voces[1]["archivos"]:
        assert (datos / "modelos" / "piper" / nombre).exists()
    assert leer_estado(datos)["paso"] == "lista"


def test_huella_mala_no_deja_archivo(tmp_path, voces, uv_falso):
    carpeta, manifiesto = voces
    (carpeta / "es_AR-daniela-high.onnx").write_bytes(b"otra cosa")
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    piper = datos / "modelos" / "piper"
    assert not (piper / "es_AR-daniela-high.onnx").exists()
    assert list(piper.glob("*.parte")) == []
    assert leer_estado(datos)["paso"] == "error"


def test_no_reinstala_si_requisitos_iguales(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    correr(datos, uv_falso[0])
    instalaciones = [l for l in uv_falso[1].read_text().splitlines() if '"install"' in l]
    assert len(instalaciones) == 1


def test_reinstala_si_cambian_requisitos(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    estado = leer_estado(datos)
    estado["requisitos"] = "viejo"
    (datos / "preparacion.json").write_text(json.dumps(estado), encoding="utf-8")
    correr(datos, uv_falso[0])
    instalaciones = [l for l in uv_falso[1].read_text().splitlines() if '"install"' in l]
    assert len(instalaciones) == 2


def test_no_pisa_config_existente(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    datos.mkdir()
    (datos / "config.toml").write_text("motor = \"piper\"\n# mía\n", encoding="utf-8")
    correr(datos, uv_falso[0])
    assert "# mía" in (datos / "config.toml").read_text(encoding="utf-8")


def test_copia_config_si_falta(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    assert 'motor = "piper"' in (datos / "config.toml").read_text(encoding="utf-8")


def test_instala_con_huellas_en_la_carpeta_de_paquetes(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    args = json.loads(uv_falso[1].read_text().splitlines()[0])
    assert args[:2] == ["pip", "install"]
    assert "--require-hashes" in args
    destino = Path(args[args.index("--target") + 1])
    assert destino.parent == datos and destino.name.startswith("paquetes-")


class _ConRango(http.server.SimpleHTTPRequestHandler):
    """Sirve archivos y respeta «Range: bytes=N-», como Hugging Face."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        rango = self.headers.get("Range")
        ruta = Path(self.translate_path(self.path))
        if not rango or not ruta.exists():
            return super().do_GET()
        desde = int(rango.split("=")[1].rstrip("-"))
        datos = ruta.read_bytes()[desde:]
        type(self).rangos.append(desde)
        self.send_response(206)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)


def test_reanuda_una_descarga_cortada(tmp_path):
    carpeta = tmp_path / "hf"
    carpeta.mkdir()
    contenido = b"0123456789" * 1000
    (carpeta / "voz.onnx").write_bytes(contenido)
    _ConRango.rangos = []
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_ConRango, directory=str(carpeta)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        destino = tmp_path / "voz.onnx"
        (tmp_path / "voz.onnx.parte").write_bytes(contenido[:4000])
        preparar._bajar(f"http://127.0.0.1:{srv.server_address[1]}/voz.onnx", destino, hashlib.sha256(contenido).hexdigest())
        assert destino.read_bytes() == contenido
        assert _ConRango.rangos == [4000]
    finally:
        srv.shutdown()
        srv.server_close()


def test_registra_version_python_y_paquetes(tmp_path, voces, uv_falso):
    datos = tmp_path / "datos"
    correr(datos, uv_falso[0])
    estado = leer_estado(datos)
    version = json.loads((AQUI.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert estado["version"] == version
    assert estado["python"] == sys.executable
    assert Path(estado["paquetes"]).name.startswith("paquetes-")
    assert isinstance(estado["latido"], (int, float))


def test_el_error_de_uv_queda_en_el_detalle(tmp_path, voces):
    fallido = tmp_path / "uv_roto.py"
    fallido.write_text("import sys\nsys.stderr.write('no hay rueda para esta Mac\\n')\nsys.exit(2)\n", encoding="utf-8")
    datos = tmp_path / "datos"
    assert correr(datos, [sys.executable, str(fallido)]) is False
    estado = leer_estado(datos)
    assert estado["paso"] == "error"
    assert "no hay rueda para esta Mac" in estado["detalle"]


def test_parte_completa_no_vuelve_a_pedir(tmp_path, monkeypatch):
    # se cortó después de bajar todo y antes de ponerle el nombre: pedir «desde el final» da 416 para siempre
    contenido = b"modelo entero"
    destino = tmp_path / "m.bin"
    (tmp_path / "m.bin.parte").write_bytes(contenido)

    def no_pedir(*a, **k):
        raise AssertionError("no tenía que pedir nada")

    monkeypatch.setattr(preparar.urllib.request, "urlopen", no_pedir)
    preparar._bajar("http://x/m.bin", destino, hashlib.sha256(contenido).hexdigest())
    assert destino.read_bytes() == contenido
