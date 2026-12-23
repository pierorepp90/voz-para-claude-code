import hashlib
import io
import json
import shutil
import tarfile
from pathlib import Path

import numpy as np

from voz.oido_real import DetectorSilero, asegurar_modelos, leer_manifiesto_oido


def test_manifiesto_del_oido_con_huellas():
    m = leer_manifiesto_oido()
    assert len(m["detector"]["sha256"]) == 64 and len(m["modelo"]["sha256"]) == 64
    assert m["modelo"]["tipo"] == "nemo_transducer"
    assert set(m["modelo"]["archivos"]) >= {"encoder", "decoder", "joiner", "tokens"}


def _tar_bz2(carpeta: str, archivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tar:
        for nombre, datos in archivos.items():
            info = tarfile.TarInfo(f"{carpeta}/{nombre}")
            info.size = len(datos)
            tar.addfile(info, io.BytesIO(datos))
    return buf.getvalue()


def test_asegurar_baja_descomprime_y_no_repite(tmp_path):
    paquete = _tar_bz2("modelo-x", {"encoder.onnx": b"e", "decoder.onnx": b"d", "tokens.txt": b"t"})
    servidos = {"https://x/vad.onnx": b"vad", "https://x/modelo.tar.bz2": paquete}
    manifiesto = {
        "detector": {"url": "https://x/vad.onnx", "sha256": hashlib.sha256(b"vad").hexdigest(), "archivo": "vad.onnx"},
        "modelo": {"url": "https://x/modelo.tar.bz2", "sha256": hashlib.sha256(paquete).hexdigest(), "carpeta": "modelo-x",
                   "tipo": "whisper", "archivos": {"encoder": "encoder.onnx", "decoder": "decoder.onnx", "tokens": "tokens.txt"}},
    }
    bajadas = []

    def bajar(url, destino, huella):
        bajadas.append(url)
        datos = servidos[url]
        assert hashlib.sha256(datos).hexdigest() == huella
        destino.write_bytes(datos)

    rutas = asegurar_modelos(tmp_path, manifiesto, bajar)
    assert rutas["detector"].read_bytes() == b"vad"
    assert rutas["encoder"].read_bytes() == b"e" and rutas["tokens"].read_bytes() == b"t"
    assert not list(tmp_path.glob("*.tar.bz2"))
    asegurar_modelos(tmp_path, manifiesto, bajar)
    assert bajadas == ["https://x/vad.onnx", "https://x/modelo.tar.bz2"]


def detector_falso():
    # «hay voz» si la ventana tiene energía: así se prueba el corte sin el modelo
    return DetectorSilero(lambda ventana: 0.9 if float(np.abs(ventana).mean()) > 0.1 else 0.05)


def alimentar_de_a_30ms(det, audio):
    frases = []
    for i in range(0, len(audio), 480):
        frases += det.alimentar(audio[i:i + 480])
    return frases


VOZ = np.full(16000, 0.5, dtype=np.float32)  # 1 s
CALLADO = np.zeros(16000, dtype=np.float32)


def test_detector_corta_la_frase_a_los_dos_segundos_de_silencio():
    det = detector_falso()
    assert alimentar_de_a_30ms(det, np.concatenate([CALLADO[:8000], VOZ])) == []
    assert det.hablando()
    assert alimentar_de_a_30ms(det, CALLADO[:16000 * 1]) == []  # un segundo callado: todavía no
    frases = alimentar_de_a_30ms(det, np.concatenate([CALLADO, CALLADO]))
    assert len(frases) == 1
    assert 1.0 <= len(frases[0]) / 16000 <= 2.2  # la frase, con un poco antes y después
    assert not det.hablando()


def test_detector_ignora_lo_muy_corto_y_se_reinicia():
    det = detector_falso()
    assert alimentar_de_a_30ms(det, np.concatenate([VOZ[:1600], CALLADO, CALLADO, CALLADO])) == []  # 0,1 s
    alimentar_de_a_30ms(det, VOZ)
    det.reiniciar()
    assert not det.hablando()
    assert alimentar_de_a_30ms(det, np.concatenate([CALLADO, CALLADO, CALLADO])) == []


def test_detector_corta_las_frases_muy_largas():
    det = detector_falso()
    frases = alimentar_de_a_30ms(det, np.tile(VOZ, 61))
    assert len(frases) == 1 and len(frases[0]) / 16000 <= 60.5


def test_detector_pide_medio_segundo_de_voz_clara():
    # un golpe o un murmullo dudoso no alcanza: hace falta medio segundo con probabilidad de voz alta
    det = DetectorSilero(lambda v: 0.9 if float(np.abs(v).mean()) > 0.1 else (0.4 if float(np.abs(v).mean()) > 0.02 else 0.05))
    dudoso = np.full(16000, 0.05, dtype=np.float32)
    assert alimentar_de_a_30ms(det, np.concatenate([VOZ[:4800], dudoso, CALLADO, CALLADO, CALLADO])) == []  # 0,3 s claros
    frases = alimentar_de_a_30ms(det, np.concatenate([VOZ[:9600], dudoso, CALLADO, CALLADO, CALLADO]))  # 0,6 s claros
    assert len(frases) == 1


def test_detector_no_se_come_la_primera_palabra_suave():
    # la primera palabra suele salir floja («lo», «che»): Silero la ve dudosa hasta que la voz se afirma
    det = DetectorSilero(lambda v: 0.9 if float(np.abs(v).mean()) > 0.1 else (0.4 if float(np.abs(v).mean()) > 0.02 else 0.05))
    suave = np.full(8000, 0.05, dtype=np.float32)  # medio segundo
    frases = alimentar_de_a_30ms(det, np.concatenate([CALLADO[:8000], suave, VOZ, CALLADO, CALLADO, CALLADO]))
    assert len(frases) == 1
    assert int(np.sum(np.isclose(frases[0], 0.05))) >= 8000  # la palabra suave entera, no sólo su final
