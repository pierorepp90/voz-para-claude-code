# Desplegables y micrófono: plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La fila del panel pasa a `Detalle ▾  Voz ▾  🔊  🎙️`: nivel de lectura y voz en desplegables, y un micrófono local siempre abierto que manda lo dicho a Claude a los dos segundos de silencio, con o sin auriculares.

**Architecture:** El plugin (módulo TS) dibuja los desplegables y botones, guarda las elecciones en `$.store` y habla con el servicio por HTTP. El servicio (Python, el mismo proceso que habla) cambia de voz bajándola con huella, y escucha el micrófono con sherpa-onnx (Silero para detectar voz, un modelo en castellano para pasarla a texto). Lo escuchado queda en una cola por sesión que el plugin retira y manda con `$.prompt.submit({ asUser: true })`. Como escucha y habla en el mismo proceso, mide el eco para saber si hay auriculares.

**Tech Stack:** Claude Code mods (TS, `claude plugin test`), Python 3.11 con sounddevice, numpy, piper-tts y sherpa-onnx (nuevo), pytest.

**Spec:** `docs/superpowers/specs/2026-12-23-desplegables-y-microfono-design.md`

## Global Constraints

- Todo lo que ve o escucha la persona, en castellano rioplatense; sin numerar pasos ni secciones.
- Ninguna prueba hace sonar nada ni abre ventanas; las pruebas pesadas (bajar modelos, pasar audio a texto) sólo con la PC libre y con permiso de Piero.
- Nada se baja sin huella SHA-256 fija. Voces: commit `97f2183611472245675bc257b5849a85ad0e853e` de rhasspy/piper-voices.
- Voces y licencias: Daniela (Argentina; dataset CC BY-SA 4.0), Claude (México; Apache 2.0), Ald (México; Unlicense), Davefx (España; CC0), Carlfm (España; dominio público), Sharvard mujer y hombre (España; CC BY 3.0, hablantes F=1 y M=0). El README nombra cada licencia.
- Micrófono: manda a los **2 s** de silencio; ignora frases de una palabra y las que son sólo muletillas; el audio nunca se guarda en disco.
- Eco: modo `desconocido` se trata como `parlantes` (sordo mientras habla la voz). Sólo en `auriculares` hablar encima la calla.
- Si algo del micrófono falla, Claude Code sigue igual y el 🎙️ muestra ⚠️.
- Commits con el correo noreply de GitHub (ya configurado en el repo).

## Review Focus

- Dos ventanas de Claude abiertas con el micrófono prendido: lo dicho tiene que llegar sólo a la conversación activa, una vez.
- Cambiar de voz mientras la voz está hablando: no tiene que cortarse a mitad de palabra ni perder lo que estaba en cola.
- Una descarga de voz o de modelo cortada a mitad: se retoma y nunca queda un archivo a medias con su nombre final.
- Parlantes: la voz no se tiene que mandar a sí misma lo que dice, tampoco la cola de audio de los últimos 300 ms.
- Micrófono prendido y servicio caído o sin modelo: el plugin no tiene que mandar nada ni trabarse; muestra ⚠️.

---

### Task 1: Desplegable de detalle

**Files:** Modify `hooks/voz.tsx`, `hooks/voz.test.tsx`

**Interfaces:** Produces: `Select key="detalle"` con opciones `resumen|medio|todo` (etiquetas Resumen, Medio, Todo), `label="Detalle"`.

- [ ] Test `desplegable_de_detalle`: montado en vscode, `find({ type: 'Select', key: 'detalle' })` tiene `value: 'resumen'`; `$.ui.select({ key: 'detalle', value: 'todo' })` hace que el siguiente `UserPromptSubmit` lleve `INSTRUCCION_TODO`. Reemplaza `botones_de_nivel`.
- [ ] Verlo fallar; reemplazar los tres botones por el `Select`; verlo pasar; suite verde; commit.

### Task 2: Voces

**Files:** Create `servicio/voces.json`, `servicio/voz/voces.py`, `servicio/tests/test_voces.py`. Modify `servicio/preparar.py` (lee `voces.json`, voz `daniela`; `VOZ_DANIELA` pasa a `VOZ_VOCES`), `servicio/voz/motores/piper_motor.py` (`hablante: int | None`), `servicio/voz/principal.py`, `servicio/voz/servidor.py`, `hooks/servicio.ts`, `hooks/voz.tsx`, tests. Delete `servicio/daniela.json`.

**Interfaces:**
- `voces.json`: `{ "base": "<url a es/ en el commit fijo>", "voces": { "<id>": { "nombre": str, "ruta": "es_AR/daniela/high", "modelo": "es_AR-daniela-high", "hablante"?: int, "archivos": { nombre: sha256 } } } }`. Ids: `daniela, claude, ald, davefx, carlfm, sharvard-mujer, sharvard-hombre`.
- `voz/voces.py`: `class Voces(carpeta: Path, manifiesto: dict, bajar: Callable[[str, Path, str], None])` con `faltan(id) -> list[str]`, `asegurar(id) -> None` (baja lo que falte con `preparar._bajar`) y `opciones(id) -> dict` (`{"voz": modelo, "hablante": n}` para `crear_motor`).
- Servidor: `POST /voz {"voz": id}` → 202; cambia en segundo plano (baja si falta, carga el motor nuevo y recién ahí lo cambia en el locutor). `GET /estado` suma `"voz": id actual`, `"voz_pedida": id`, `"voz_estado": "lista"|"bajando"|"error"`, `"voz_detalle": str`.
- Arranque: `VOZ_ELEGIDA=<id>` (lo pasa el plugin al lanzar) si sus archivos están; si no, Daniela.
- Plugin: store `voz` (default `daniela`); `Select key="voz" label="Voz"`; al elegir, guarda y `POST /voz`; `refrescar` vuelve a pedirla si `/estado.voz_pedida` no coincide; `/voz voz <id>`.

- [ ] Tests Python: `test_faltan_y_asegurar_baja_solo_lo_que_falta`, `test_opciones_de_sharvard_llevan_hablante`, `test_manifiesto_tiene_siete_voces_con_huellas` (64 hex cada una), `test_post_voz_cambia_el_motor_sin_cortar` (motor falso; el locutor recibe el motor nuevo; la cola queda), `test_post_voz_desconocida_400`, `test_preparar_baja_daniela_de_voces_json`.
- [ ] Tests plugin: `desplegable_de_voz_cambia_y_avisa_al_servicio` (POST `/voz` con `{"voz":"claude"}`), `refrescar_repite_la_voz_si_el_servicio_no_la_tiene`, `comando_voz_claude`.
- [ ] Rojo, implementar, verde, suites, commit.

### Task 3: El oído del servicio

**Files:** Create `servicio/voz/oido.py`, `servicio/voz/eco.py`, `servicio/oido.json`, `servicio/tests/test_oido.py`, `servicio/tests/test_eco.py`. Modify `servicio/voz/reproductor.py` (avisa cada bloque que suena), `servicio/voz/principal.py`, `servicio/voz/servidor.py`, `servicio/pyproject.toml`, `requirements.txt`, `uv.lock` (sherpa-onnx con huellas, universal).

**Interfaces:**
- `eco.py`: `envolvente(audio, frecuencia, cuadro_s=0.02) -> np.ndarray`; `se_oye(salida: np.ndarray, entrada: np.ndarray, ambiente: float) -> bool` (correlación máxima de envolventes con retardo 0 a 300 ms > 0,5 y energía de entrada > 2× ambiente); `class Eco` con `modo` (`desconocido|auriculares|parlantes`) y `registrar(salida, entrada)` tras cada texto dicho de al menos 1 s.
- `oido.py`: `filtrar(texto, dichos_recientes) -> str | None` (None si tiene menos de dos palabras, si es sólo muletillas `eh, em, mm, mmm, ah, este, o sea, ajá`, o si se parece más de 60 % a algo que la voz dijo en los últimos 10 s); `class Oido(detector, reconocer, locutor, eco)` con `alimentar(cuadro: np.ndarray, sonando: bool)`, `retirar(sesion) -> list[str]`, `prendido`, `estado`. Mientras suena la voz: en `auriculares`, voz detectada por más de 300 ms llama `locutor.callar()`; si no, descarta lo que entra y 300 ms después.
- `oido.json`: modelo elegido en la Task 5, con `url`, `sha256`, `carpeta`, `archivos` y `tipo` (`nemo_transducer` o `whisper`), más `silero_vad.onnx` (`sha256 9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6`).
- Servidor: `POST /microfono {"prendido": bool, "sesion": str}` (prender baja el modelo si falta, en segundo plano; marca la sesión activa); `GET /escuchado?sesion=<id>` → `{"textos": [...]}` (sólo los de esa sesión, y los saca); `/estado` suma `"microfono": "apagado"|"preparando"|"escuchando"|"error"`, `"microfono_detalle"`, `"audio": modo`.
- [ ] Tests (detector y reconocedor falsos, audio sintético): `test_se_oye_con_eco_retrasado`, `test_no_se_oye_con_ruido_independiente`, `test_filtra_muletillas_y_una_palabra`, `test_filtra_lo_que_dijo_la_voz`, `test_frase_entera_llega_a_la_sesion_activa_una_vez`, `test_parlantes_sordo_mientras_suena_y_300ms_despues`, `test_auriculares_hablar_encima_calla`, `test_desconocido_se_trata_como_parlantes`, `test_microfono_sin_modelo_queda_preparando`, `test_escuchado_de_otra_sesion_vacio`.
- [ ] Rojo, implementar, verde, suite, commit.

### Task 4: El micrófono en el plugin

**Files:** Modify `hooks/servicio.ts`, `hooks/voz.tsx`, `hooks/datos.ts`, `types/index.d.ts`, `hooks/voz.test.tsx`

**Interfaces:** store `microfono` (`prendido|apagado`, default apagado); atom `microfono` (`apagado|escuchando|preparando|error`); `Button key="microfono"` a la derecha del parlante: 🎙️ con `variant="primary"` escuchando, 🎙️ `secondary` apagado, ⏳ preparando, ⚠️ error. Mientras está prendido, cada 1 s `GET /escuchado?sesion=<$.session.id()>` y cada texto va con `$.prompt.submit({ text, asUser: true, wait: trabajando ? false : undefined })`; `trabajando` se prende en `UserPromptSubmit` y se apaga en `Stop`. `/voz escuchar` y `/voz no-escuchar`.

- [ ] Tests: `boton_microfono_prende_y_apaga` (POST `/microfono`), `lo_escuchado_se_manda_como_si_lo_hubiera_escrito`, `trabajando_entra_en_el_turno` (`wait: false`), `microfono_apagado_no_pregunta`, `servicio_caido_no_manda_y_muestra_error`.
- [ ] Rojo, implementar, verde, suite, commit.

### Task 5: Elegir el modelo y probar de punta a punta (con la PC libre y permiso de Piero)

- [ ] Prueba descartable: audios con dos voces de Piper (sin reproducir), pasados a texto con Parakeet v3 int8 y con Whisper base; anotar precisión y demora. Ruling en el registro.
- [ ] Completar `oido.json` con el elegido (huella publicada o calculada).
- [ ] Prueba real: servicio en otro puerto, micrófono prendido sin hablar no manda nada; reconocer un audio de archivo inyectado.

### Task 6: README, versión y publicación

- [ ] README: desplegables, voces con licencias, micrófono (auriculares o parlantes, Mac pide permiso de micrófono, privacidad), comandos nuevos. `plugin.json` 0.3.0.
- [ ] Suites completas, revisión final de la rama, unir a main, publicar, actualizar la instalación de Piero.
