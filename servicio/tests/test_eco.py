import numpy as np

from voz.eco import Eco, envolvente, se_oye

F = 16000


def voz_sintetica(segundos=2.0, semilla=1, ritmo=5.0):
    """Ruido con una envolvente que sube y baja como el habla (sílabas de ~200 ms)."""
    rng = np.random.default_rng(semilla)
    n = int(F * segundos)
    silabas = (np.sin(np.linspace(0, segundos * 2 * np.pi * ritmo, n)) > 0).astype(np.float32)
    return (rng.standard_normal(n).astype(np.float32) * 0.3) * silabas


def test_envolvente_un_valor_cada_20ms():
    assert len(envolvente(np.zeros(F, dtype=np.float32), F)) == 50


def test_se_oye_con_eco_retrasado():
    salida = voz_sintetica()
    retraso = int(0.12 * F)
    entrada = np.concatenate([np.zeros(retraso, dtype=np.float32), salida[:-retraso] * 0.4])
    entrada += np.random.default_rng(9).standard_normal(len(entrada)).astype(np.float32) * 0.005
    assert se_oye(envolvente(salida, F), envolvente(entrada, F), ambiente=0.005)


def test_no_se_oye_con_ruido_independiente():
    salida = voz_sintetica(semilla=1)
    entrada = np.random.default_rng(5).standard_normal(len(salida)).astype(np.float32) * 0.005
    assert not se_oye(envolvente(salida, F), envolvente(entrada, F), ambiente=0.005)


def test_no_se_oye_si_la_persona_habla_encima_con_auriculares():
    salida = voz_sintetica(semilla=1)
    persona = voz_sintetica(semilla=7, ritmo=3.1)  # otra voz, con otro ritmo, sin relación con la que sale
    assert not se_oye(envolvente(salida, F), envolvente(persona, F), ambiente=0.005)


def test_eco_pide_tres_medidas_limpias_para_auriculares_y_una_para_parlantes():
    # lo seguro (parlantes: el micrófono no se oye a sí mismo) gana: una medida con eco alcanza para volver
    eco = Eco()
    assert eco.modo == "desconocido"
    salida = voz_sintetica()
    limpia = (envolvente(salida, F), envolvente(np.zeros_like(salida) + 0.001, F))
    eco.registrar(*limpia, ambiente=0.005)
    eco.registrar(*limpia, ambiente=0.005)
    assert eco.modo == "desconocido"
    eco.registrar(*limpia, ambiente=0.005)
    assert eco.modo == "auriculares"
    eco.registrar(envolvente(salida, F), envolvente(salida * 0.5, F), ambiente=0.005)
    assert eco.modo == "parlantes"
    eco.registrar(*limpia, ambiente=0.005)
    eco.registrar(*limpia, ambiente=0.005)
    assert eco.modo == "parlantes"


def silabas_al_azar(segundos=3.0, semilla=4):
    """Sílabas de largo al azar: sin ritmo fijo, el eco sólo coincide con su retraso verdadero."""
    rng = np.random.default_rng(semilla)
    partes = []
    while sum(len(p) for p in partes) < F * segundos:
        largo = int(F * rng.uniform(0.08, 0.35))
        partes.append(rng.standard_normal(largo).astype(np.float32) * 0.3 * (len(partes) % 2))
    return np.concatenate(partes)[: int(F * segundos)]


def test_se_oye_con_eco_de_medio_segundo():
    salida = silabas_al_azar()
    retraso = int(0.5 * F)
    entrada = np.concatenate([np.zeros(retraso, dtype=np.float32), salida * 0.4])
    assert se_oye(envolvente(salida, F), envolvente(entrada, F), ambiente=0.005)


def test_eco_no_decide_con_menos_de_un_segundo():
    eco = Eco()
    corta = voz_sintetica(0.5)
    eco.registrar(envolvente(corta, F), envolvente(corta, F), ambiente=0.005)
    assert eco.modo == "desconocido"


def test_eco_recuerda_los_auriculares_entre_arranques(tmp_path):
    # cada arranque del servicio empezaba en «desconocido»: hablar encima no cortaba la voz hasta medir tres veces
    ruta = tmp_path / "eco.json"
    salida = voz_sintetica()
    limpia = (envolvente(salida, F), envolvente(np.zeros_like(salida) + 0.001, F))
    eco = Eco(ruta)
    for _ in range(3):
        eco.registrar(*limpia, ambiente=0.005)
    assert Eco(ruta).modo == "auriculares"
    otro = Eco(ruta)
    otro.se_oyo()  # pasó a los parlantes: lo seguro también se recuerda
    assert Eco(ruta).modo == "parlantes"


def test_eco_sin_archivo_o_roto_arranca_desconocido(tmp_path):
    assert Eco().modo == "desconocido"
    assert Eco(tmp_path / "no-esta.json").modo == "desconocido"
    (tmp_path / "roto.json").write_text("{no", encoding="utf-8")
    assert Eco(tmp_path / "roto.json").modo == "desconocido"
    (tmp_path / "raro.json").write_text('{"modo": "cualquiera"}', encoding="utf-8")
    assert Eco(tmp_path / "raro.json").modo == "desconocido"
