import numpy as np

from voz.reconocedor import Parakeet, filtros_mel, rasgos_parakeet

F = 16000


def test_filtros_mel_cubren_el_espectro_con_area_pareja():
    w = filtros_mel(F, 512, 128)
    assert w.shape == (128, 257)
    picos = w.argmax(axis=1)
    assert all(np.diff(picos) >= 0)  # cada filtro un poco más agudo que el anterior
    df = (F / 2) / 256
    area = w.sum(axis=1) * df  # normalización «slaney»: cada filtro con área ~1
    # los más graves son más angostos que la distancia entre frecuencias de la FFT (igual que en librosa)
    assert np.allclose(area[64:], 1.0, atol=0.12)  # cada triángulo cae distinto sobre la grilla de la FFT
    assert abs(float(area[40:].mean()) - 1.0) < 0.02


def test_rasgos_de_parakeet_un_cuadro_cada_10ms_y_normalizados():
    audio = np.random.default_rng(1).standard_normal(F).astype(np.float32) * 0.1
    r = rasgos_parakeet(audio, filtros_mel(F, 512, 128))
    assert r.shape == (1, 128, 1 + F // 160)
    assert np.allclose(r[0].mean(axis=1), 0, atol=1e-3)
    assert np.allclose(r[0].std(axis=1, ddof=1), 1, atol=1e-2)


class SesionFalsa:
    def __init__(self, nombres, correr, meta=None):
        self._nombres = nombres
        self._correr = correr
        self._meta = meta or {}

    def get_inputs(self):
        class Entrada:
            def __init__(self, n):
                self.name = n

        return [Entrada(n) for n in self._nombres]

    def run(self, _, entradas):
        return self._correr(entradas)

    def get_modelmeta(self):
        meta = self._meta

        class Meta:
            custom_metadata_map = meta

        return Meta()


def test_parakeet_decodifica_con_los_saltos_de_tdt():
    # 4 cuadros codificados; el joiner dice qué token y cuántos cuadros saltar en cada paso
    blank, vocab = 3, {0: "▁hola", 1: "▁mun", 2: "do"}
    guion = [(0, 1), (1, 0), (2, 2), (blank, 1)]  # (token, salto): «hola» y salta 1; «mun» sin saltar; «do» salta 2
    pasos = iter(guion)

    def joiner(e):
        tok, salto = next(pasos)
        logits = np.full(blank + 1 + 5, -10.0, np.float32)
        logits[tok] = 10
        logits[blank + 1 + salto] = 10
        return [logits.reshape(1, 1, 1, -1)]

    enc = SesionFalsa(["audio_signal", "length"], lambda e: [np.zeros((1, 1024, 4), np.float32), np.array([4])],
                      {"vocab_size": str(blank), "pred_rnn_layers": "2", "pred_hidden": "640"})
    dec = SesionFalsa(["targets", "target_length", "states.1", "s2"],
                      lambda e: [np.zeros((1, 640, 1), np.float32), None, e["states.1"], e["s2"]])
    jun = SesionFalsa(["encoder_outputs", "decoder_outputs"], joiner)
    p = Parakeet(enc, dec, jun, vocab, filtros=filtros_mel(F, 512, 128))
    assert p(np.zeros(F, np.float32)) == "hola mundo"


def test_probabilidad_del_pedacito_elegido():
    from voz.reconocedor import probabilidad_de

    logits = np.array([0.0, 0.0, 10.0, 0.0, 99.0], dtype=np.float32)  # el último no es un pedacito (es una duración)
    assert probabilidad_de(logits, 2, 4) > 0.99
    assert abs(probabilidad_de(np.zeros(5, np.float32), 1, 4) - 0.25) < 1e-6
