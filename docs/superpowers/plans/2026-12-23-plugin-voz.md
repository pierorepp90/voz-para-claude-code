# La voz de Claude como plugin — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un plugin público de Claude Code, `voz`, que cualquiera instala con dos comandos y que lee en voz alta (Daniela) el cierre de cada respuesta, en Windows y Mac, con un botón 🔊/🔇 arriba a la derecha de la caja de escribir.

**Architecture:** Un módulo de funciones del plugin (`hooks/voz.tsx`, un «mod») corre dentro de Claude Code, sin Node: recibe `classic.UserPromptSubmit`, `classic.Stop` y `classic.Notification` con la misma entrada que los ganchos de hoy, registra `/voz`, dibuja el botón en `AbovePrompt` y le habla al servicio local por `$.http.fetch`. El servicio es el Python de hoy (`voz/servicio/voz`, sin Kokoro ni Chatterbox), instalado por uv en `${CLAUDE_PLUGIN_DATA}` y lanzado desacoplado por un script de la biblioteca estándar.

**Tech Stack:** Claude Code 2.1.353 (mods: `claude-code` API, `claude plugin validate` / `claude plugin test`), TypeScript/JSX, Python 3.11 + uv, piper-tts, sounddevice, pynput, Node (sólo para las pruebas de desarrollo de `texto.mjs`).

**Spec:** `docs/superpowers/specs/2026-12-23-plugin-voz-design.md`

## Global Constraints

- Repo público `pierorepp90/voz-para-claude-code`, rama `main`; marketplace `voz-para-claude-code`, plugin `voz`. Instalación: `/plugin marketplace add pierorepp90/voz-para-claude-code` y `/plugin install voz@voz-para-claude-code`.
- Nada de Piero en el repo: ni su nombre en textos que vea o ejecute la persona, ni `registro.txt`, `silenciados.json`, caminos a su carpeta de usuario, notas personales ni secretos. La historia de git arranca de cero.
- Daniela (`es_AR-daniela-high`) no va en el repo: se baja de `https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_AR/daniela/high/` (`.onnx`, `.onnx.json`, `MODEL_CARD`) con SHA-256 fijado, junto con su `MODEL_CARD`.
- Todo lo que cambia o pesa va en la carpeta de datos (`CLAUDE_PLUGIN_DATA`, que da `$.process.hookEnv()`): `config.toml`, `silenciados.json`, `preferencia.json`, `preparacion.json`, `registro.txt`, `paquetes/`, `modelos/piper/`.
- Puerto `127.0.0.1:17890`. Pausas 250 ms / 400 ms. Teclas `<ctrl>+<alt>+m` callar, `<ctrl>+<alt>+n` pausa, `<ctrl>+<alt>+d` detalle. Cierre hablado: máximo 40 palabras y dos frases.
- Instrucción a Claude, texto fijo: «La voz está prendida: la persona va a escuchar el cierre de esta respuesta. Terminá la respuesta con una o dos frases en castellano, como máximo 40 palabras, dentro de un comentario al final, así: <!-- voz: … -->. Decí qué hiciste y en qué quedó: si pasan las pruebas, si falta algo, si necesitás que decida algo. Sin código, rutas, nombres de archivos o funciones, ni símbolos; escribí los nombres técnicos como se pronuncian. Si no hiciste nada, resumí la respuesta.»
- Avisos, texto fijo: `permission_prompt` → «Claude te pide permiso.», `elicitation_dialog` → «Claude te hace una pregunta.», `agent_needs_input` → «Claude te necesita.»
- Ningún hook de la voz bloquea ni falla hacia Claude Code: cada uno termina con `next(e)` y atrapa sus errores; los `fetch` al servicio llevan `timeoutMs` ≤ 500.
- Botón: un único `Button` `plain`, alineado a la derecha, etiqueta `🔊` (prendida), `🔇` (apagada) o `⏳` (preparándose). Nada más en la fila.
- Licencia del repo: GPL-3.0-or-later (el servicio importa piper-tts, que es GPL-3.0-or-later).
- Ejecutable de Claude para validar y probar: el `claude` 2.1.353 o posterior (en adelante `$CLAUDE`).

## Review Focus

- La persona aprieta 🔇 mientras la voz está hablando: se calla al instante y no vuelve a prenderse sola con el próximo pedido.
- Primera vez sin uv, sin Python y sin Daniela, con Claude abierto: Claude no espera; el botón muestra ⏳ hasta terminar; si se corta la descarga o la red, la próxima sesión retoma y no queda un `.onnx` a medias que el motor cargue.
- Actualización del plugin con el servicio ya corriendo desde la versión anterior: no se vuelve a bajar nada; el servicio viejo sigue hasta que se apague.
- Proyecto en una carpeta con espacios o sin git: `/voz silencio` calla esa carpeta y sus subcarpetas, nada más.
- Mac sin permiso de Accesibilidad: la voz habla igual, y `/voz` dice una vez cómo dar el permiso.

---

### Task 1: Prueba de que el módulo sirve (spike, Windows)

Lo primero, antes de mudar nada: un mod mínimo que demuestra cada pieza de la que depende el diseño. Si alguna falla, parar y avisar a Piero (el diseño prevé volver a ganchos Node).

**Files:**
- Create: `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `hooks/hooks.json`, `hooks/voz.tsx`

- [ ] **Step 1:** Manifiestos. `plugin.json`: `{ "name": "voz", "version": "0.1.0", "description": "Claude Code te habla en castellano: lee el cierre de cada respuesta y te avisa cuando te necesita.", "license": "GPL-3.0-or-later" }`. `marketplace.json`: `name` `voz-para-claude-code`, `owner` `{ "name": "pierorepp90" }`, `plugins: [{ "name": "voz", "source": "./", "description": … }]`. `hooks.json`: `{ "modules": ["./voz.tsx"] }`.
- [ ] **Step 2:** `hooks/voz.tsx` provisorio que: en `classic.UserPromptSubmit` devuelve `{ additionalContext: 'PRUEBA-VOZ' }` además de `next`; en `classic.Stop` escribe `e.last_assistant_message` en `${CLAUDE_PLUGIN_DATA}/prueba-stop.txt` con `$.fs.write`; registra `/vozprueba` con `$.command.register` que responde `{ text }` con `$.session.machine()` y `CLAUDE_PLUGIN_DATA`; dibuja en `AbovePrompt` un `Button plain label="🔊"` a la derecha que al tocarlo alterna a `🔇`.
- [ ] **Step 3:** `"$CLAUDE" plugin validate .` → sin errores; `"$CLAUDE" plugin test .` con un test que monta `AbovePrompt` en `vscode` y `terminal`, encuentra el botón `🔊`, lo aprieta y encuentra `🔇`.
- [ ] **Step 4:** Prueba real sin sonido: en una carpeta temporal, `"$CLAUDE" -p --plugin-dir <repo> "decí hola"` y comprobar que la respuesta muestra que vio `PRUEBA-VOZ` (pedirle «si en tu contexto hay la palabra PRUEBA-VOZ, decí SI») y que `prueba-stop.txt` tiene la respuesta.
- [ ] **Step 5:** Desacople: un `$.process.run` que lanza `python3.11 -c` (el de uv) con un script stdlib que hace `subprocess.Popen` desacoplado de `python -c "import time; time.sleep(120)"` y sale; comprobar con `tasklist` que el hijo sigue vivo después de terminar la sesión `-p`.
- [ ] **Step 6:** Piero mira el botón en VS Code (se carga con `CLAUDE_CODE_PLUGIN_DIRS` apuntando al repo, en una ventana nueva) y confirma que aparece arriba a la derecha y alterna. Hasta que lo confirme, seguir con las tareas 2–5, que no dependen del aspecto.
- [ ] **Step 7:** Commit `chore: prueba de que el módulo del plugin sirve`.

### Task 2: Servicio Python dentro del plugin

**Files:**
- Create: `servicio/` copiado de `voz-plugin/voz/servicio/` (`voz/`, `tests/`, `pyproject.toml`, `uv.lock`) sin `motores/kokoro_motor.py`, `motores/chatterbox_motor.py`, sus pruebas, `instalar`, `py`, `__pycache__`.
- Modify: `servicio/pyproject.toml` (sólo extra `piper`; sin índices de PyTorch ni `conflicts`), `servicio/voz/motores/__init__.py` (sólo piper), `servicio/voz/principal.py`, `servicio/voz/motores/base.py`, docstrings que nombran a Piero (`locutor.py`, `teclado.py`).
- Create: `servicio/requirements.txt` (exportado), `servicio/config.toml` (por defecto, igual al de hoy), `servicio/lanzar.py`.
- Test: `servicio/tests/test_principal.py`, `servicio/tests/test_lanzar.py`

**Interfaces:**
- Produces: `python lanzar.py --datos <carpeta> --raiz <raiz del plugin>` arranca el servicio desacoplado y sale con 0 en menos de 2 s. Entorno del hijo: `PYTHONPATH=<datos>/paquetes{os.pathsep}<raiz>/servicio`, `VOZ_CONFIG=<datos>/config.toml`, `VOZ_REGISTRO=<datos>/registro.txt`, `VOZ_MODELOS=<datos>/modelos`, `VOZ_SIN_DESCARGA=1`. Windows: `creationflags=DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP|CREATE_NO_WINDOW`; Mac: `start_new_session=True`; stdin/stdout/stderr a `DEVNULL`.
- Produces: el servicio ya no lee nada fuera de las variables `VOZ_*` cuando están puestas.
- Produces: `GET /estado` agrega `"teclas": bool` (false si pynput no pudo registrar las teclas o escuchar el teclado, p. ej. Mac sin permiso).

- [ ] **Step 1:** Copiar y recortar como dice **Files**. `uv lock` y `uv export --no-emit-project --extra piper --format requirements-txt -o requirements.txt` (con hashes, universal: tiene que listar ruedas para `win_amd64` y `macosx_11_0_arm64`; comprobar con `grep -c macosx requirements.txt` > 0 o, si `export` no trae marcas por plataforma, que `onnxruntime` y `piper-tts` sí estén).
- [ ] **Step 2:** Test `test_lanzar.py::test_entorno_del_servicio`: `entorno(datos, raiz)` devuelve las cinco variables de arriba con `os.pathsep`. Test `test_principal.py::test_motor_no_baja_con_sin_descarga`: con `VOZ_SIN_DESCARGA=1` y sin `.onnx`, `PiperMotor()` lanza `FileNotFoundError` en vez de descargar.
- [ ] **Step 3:** Implementar `entorno(datos: Path, raiz: Path) -> dict[str, str]` y `main()` en `lanzar.py`; en `piper_motor.py`, respetar `VOZ_SIN_DESCARGA` (la descarga la hace la preparación, con huella).
- [ ] **Step 4:** `uv run --extra piper --group dev pytest` en `servicio/` → todo pasa (las pruebas de Kokoro/Chatterbox ya no existen).
- [ ] **Step 5:** Commit `feat(servicio): servicio de voz dentro del plugin`.

### Task 3: Preparación la primera vez

**Files:**
- Create: `servicio/preparar.py` (sólo biblioteca estándar), `servicio/daniela.json` (urls y SHA-256 de los tres archivos)
- Test: `servicio/tests/test_preparar.py`

**Interfaces:**
- Consumes: `requirements.txt` (Task 2).
- Produces: `python preparar.py --datos <carpeta> --raiz <raiz> --uv <ruta de uv>`: pasos idempotentes, cada uno escribe `<datos>/preparacion.json` = `{ "paso": "paquetes"|"voz"|"lista"|"error", "detalle": str, "requisitos": <sha256 de requirements.txt> }`. Paquetes: `uv pip install --python <sys.executable> --target <datos>/paquetes -r requirements.txt --require-hashes` (se rehace sólo si cambió el sha de `requirements.txt`). Voz: baja cada archivo a `*.parte`, verifica SHA-256 y recién ahí renombra; si no coincide, borra y marca `error`. Copia `config.toml` por defecto si falta. Al final `paso: "lista"`.

- [ ] **Step 1:** Tests con un servidor HTTP local de prueba y un `uv` falso (script que anota sus argumentos): `test_baja_y_verifica_la_voz`, `test_huella_mala_no_deja_archivo`, `test_no_reinstala_si_requisitos_iguales`, `test_reinstala_si_cambian_requisitos`, `test_no_pisa_config_existente`.
- [ ] **Step 2:** Correr → fallan.
- [ ] **Step 3:** Implementar `preparar.py` con `urllib.request`, `hashlib`, `subprocess`; las urls se leen de `daniela.json` (y se pueden pisar en las pruebas con `VOZ_URL_VOCES`).
- [ ] **Step 4:** Llenar `daniela.json` con los SHA-256 reales (bajar una vez y calcular). Tests pasan.
- [ ] **Step 5:** Commit `feat(servicio): preparación con huellas`.

### Task 4: El módulo de verdad (ganchos, /voz, botón)

**Files:**
- Create: `hooks/texto.mjs` (copia de `voz/ganchos/texto.mjs`, sin cambios), `hooks/instruccion.ts` (texto de Global Constraints), `hooks/datos.ts`, `hooks/servicio.ts`, `hooks/voz.tsx` (reemplaza al del spike), `types/index.d.ts`
- Test: `hooks/voz.test.tsx`, `test/texto.test.mjs` (copia de `voz/ganchos/test/texto.test.mjs`, ajustado el import)

**Interfaces:**
- `datos.ts`:
  - `carpetaDatos($): Promise<string>` (de `$.process.hookEnv()`),
  - `leerPreferencia($): Promise<'prendida'|'apagada'>` (falta el archivo → `'prendida'`), `guardarPreferencia($, p)`,
  - `estaSilenciado($, cwd: string): Promise<boolean>`, `silenciar($, cwd): Promise<string>`, `activar($, cwd): Promise<string>`. Misma normalización que hoy `silencio.mjs` (absoluta, `/`, sin barra final, minúsculas); la raíz sale de `git rev-parse --show-toplevel` por `$.process.run` con `timeoutMs: 2000`, si no la carpeta.
  - `leerPreparacion($): Promise<{ paso: string, detalle?: string } | null>`.
- `servicio.ts` (todas atrapan errores y nunca lanzan):
  - `estaPrendida($, ms = 300): Promise<boolean>` (`GET /estado`),
  - `decir($, texto, { detalle?, sesion? })` (`POST /decir`), `marcarActiva($, sesion)` (`POST /activa`), `callar($)` (`POST /callar`), `apagarServicio($)` (`POST /apagar`),
  - `asegurarServicio($): Promise<'prendida'|'preparando'|'error'>`: si responde → `'prendida'`; si `preparacion.paso !== 'lista'` → lanza la preparación (si no hay una corriendo) y `'preparando'`; si no → `lanzar.py` y `'prendida'`.
  - `buscarUv($): Promise<string|null>` (`uv` en el PATH, luego `~/.local/bin/uv(.exe)`), `instalarUv($)` (Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`; Mac: `sh -c "curl -LsSf https://astral.sh/uv/install.sh | sh"`), `pythonDeUv($, uv)` (`uv python install 3.11` y `uv python find --no-project 3.11`).
  - La preparación corre con `$.process.spawn` desde un `$.clock.after(0, …)` para no atar a ningún hook; un candado `<datos>/preparando.lock` (con `$.fs.write` `ifVersion: 0`, vencido a los 20 min) evita dos a la vez.
- `voz.tsx`:
  - `classic.UserPromptSubmit`: si `e.agent_id` o silenciado o preferencia apagada → `next(e)`. Si no, `asegurarServicio`; si quedó `'prendida'`, `marcarActiva(e.session_id)` y devolver `{ ...(await next(e)), additionalContext: instruccion }` (sumando a un `additionalContext` que ya viniera).
  - `session.start`: refresca el botón y, si la preferencia es prendida, `asegurarServicio` sin esperar (así la primera preparación arranca al abrir Claude).
  - `classic.Stop`: si `agent_id`, `stop_hook_active` o silenciado → `next(e)`; si no, `decir(textoParaDecir(msg), { detalle: textoDetalle(msg), sesion })` y `next(e)`.
  - `classic.Notification`: frase según `e.notification_type` (Global Constraints) si no está silenciado.
  - `/voz` (`$.command.register({ name: 'voz', description: 'Voz de Claude: silencio, activar, prender, apagar o estado', argumentHint: '[silencio | activar | prender | apagar]', immediate: true })`): mismas respuestas que hoy `voz.mjs`; `prender`/`apagar` cambian la preferencia, y el estado agrega «Preparando la voz: <detalle>» mientras se prepara, y, si `/estado` dice `teclas: false`, «Las teclas no andan: en Mac, dale permiso de Accesibilidad y de Monitoreo de entrada a la aplicación desde la que usás Claude (Ajustes del Sistema › Privacidad y seguridad) y apagá y prendé la voz.»
  - Botón: `ui.render` sobre `AbovePrompt`; con `e.props.hasSurvey` → `next(e)`. Fila `Box` con `justifyContent="flex-end"` y un `Button plain` (`key="voz"`, `label` `🔊`/`🔇`/`⏳`). Al tocar: prendida → `guardarPreferencia('apagada')`, `callar`, `apagarServicio`; apagada → `guardarPreferencia('prendida')`, `asegurarServicio`. El estado del botón vive en un `atom` `{ plugin: 'voz', key: 'boton' }` declarado en `types/index.d.ts`, refrescado en `session.start`, en cada hook y con `$.clock.every(5000)`.

- [ ] **Step 1:** Tests en `hooks/voz.test.tsx` (en cada uno, el test responde `http.fetch` como el servicio y `process.hookEnv` con una carpeta de datos temporal):
  - `instruccion_con_voz_prendida`: `classic.UserPromptSubmit` devuelve `additionalContext` igual al texto fijo;
  - `sin_instruccion_si_apagada`;
  - `sin_instruccion_si_silenciado`;
  - `stop_dice_el_resumen`: con `last_assistant_message` que termina en `<!-- voz: Listo, pasan las pruebas. -->`, el `POST /decir` lleva `texto: "Listo, pasan las pruebas."`;
  - `aviso_permiso`: dice «Claude te pide permiso.»;
  - `boton_alterna`: monta `AbovePrompt` en `vscode` y `terminal`, encuentra `🔊`, lo aprieta, hubo `POST /apagar`, y se ve `🔇`;
  - `apagada_no_se_prende_sola`: con preferencia apagada, un `classic.UserPromptSubmit` no llama a `process.run` ni a `/estado`;
  - `preparando_muestra_reloj`: con `preparacion.json` en `paquetes`, el botón es `⏳` y `/voz` dice «Preparando la voz»;
  - `teclas_sin_permiso`: con `/estado` → `{ teclas: false }`, `/voz` incluye «Las teclas no andan»;
  - `silencio_con_espacios`: `/voz silencio` desde `C:/Mis Proyectos/a b` calla esa carpeta y `…/a b/sub`, no `…/a bc`;
  - `servicio_caido_no_molesta`: con `http.fetch` rechazando, ningún hook lanza y todos devuelven el resultado de `next`.
- [ ] **Step 2:** `"$CLAUDE" plugin test .` → fallan.
- [ ] **Step 3:** Implementar con las firmas de **Interfaces**.
- [ ] **Step 4:** `"$CLAUDE" plugin validate .` sin errores, `"$CLAUDE" plugin test .` pasa, `node --test test/` pasa, `npx -y -p typescript tsc -p .` sin errores si el motor dejó `tsconfig.json`.
- [ ] **Step 5:** Commit `feat: ganchos, /voz y botón en el módulo del plugin`.

### Task 5: README, licencia y publicación

**Files:**
- Create: `README.md`, `LICENSE` (GPL-3.0), `.gitignore` (`__pycache__/`, `.venv/`, `*.parte`, `.claude-plugin/types/`)

- [ ] **Step 1:** README en castellano, para los amigos: qué hace, los dos comandos, que la primera vez baja ~200 MB, el botón, `/voz`, las tres teclas, cómo prender las actualizaciones automáticas (`/plugin` › Marketplaces), permisos en Mac (Accesibilidad y Monitoreo de entrada para la terminal o VS Code), créditos y licencia de Daniela (CC BY-SA 4.0 del corpus, sin licencia propia, se baja de Hugging Face) y de Piper (GPL-3.0). Sin numerar los pasos.
- [ ] **Step 2:** Revisar secretos y datos personales: `scan_secrets` sobre el repo y `grep -ri "piero\|C:/Users" .` → nada fuera de `docs/superpowers` (y en esos docs sólo el nombre de pila, sin caminos ni datos).
- [ ] **Step 3:** `gh repo create pierorepp90/voz-para-claude-code --public --source . --push` y comprobar que `/plugin marketplace add pierorepp90/voz-para-claude-code` funciona desde un `claude -p` limpio (`"$CLAUDE" plugin marketplace add …` y `"$CLAUDE" plugin install voz@voz-para-claude-code`).
- [ ] **Step 4:** Commit y push.

### Task 6: Mudanza de Piero

**Files (fuera del repo):** `~/.claude/settings.json`, `~/.claude/commands/voz.md`.

- [ ] **Step 1:** Copia de respaldo de `settings.json` y `commands/voz.md` en el scratchpad.
- [ ] **Step 2:** Apagar el servicio viejo (`POST /apagar` a 17890), quitar los bloques `Stop`, `Notification` y `UserPromptSubmit` que apuntan a `voz-de-claude` y borrar `~/.claude/commands/voz.md`.
- [ ] **Step 3:** Instalar el plugin desde GitHub (como los amigos); llevar `voz-de-claude/voz/silenciados.json` a `<datos>/silenciados.json` y su `config.toml` a `<datos>/config.toml`.
- [ ] **Step 4:** Abrir una sesión nueva: la preparación instala, el botón pasa de ⏳ a 🔊 y el primer cierre se escucha una sola vez (no dos voces). `modelos-locales` sigue callado.
- [ ] **Step 5:** Actualizar la memoria (`voz-plugin.md`, `modelos-locales.md`): la voz corre desde el plugin; `voz-de-claude` queda como respaldo.
