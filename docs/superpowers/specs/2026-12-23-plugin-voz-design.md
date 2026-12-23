# La voz de Claude como plugin de Claude Code

## Para qué

Hoy la voz de Claude Code (Daniela lee el cierre de cada respuesta, avisa cuando Claude pide permiso, se calla al escribir) anda solamente en la PC de Piero. Está armada a mano: caminos a sus carpetas, arranques en PowerShell, Piper y la voz copiados a mano, ganchos escritos en su `~/.claude/settings.json`.

Piero quiere pasársela a amigos que usan Claude Code, en Windows y en Mac, para que la instalen fácil. Hablan castellano y con Daniela alcanza. Piero también pasa a usar el plugin: un solo código, lo que se arregle para los amigos le llega a él y al revés.

## Qué tiene que lograr

- **Instalación en dos comandos** desde GitHub, dentro de Claude Code (terminal o VS Code):
  `/plugin marketplace add <dueño>/<repo>` y `/plugin install voz@<marketplace>`.
- **La primera vez se prepara sola**: instala uv si no está, Python 3.11, las librerías (piper-tts, numpy, sounddevice, pynput) y baja a Daniela (`es_AR-daniela-high`, ~114 MB) de Hugging Face. Todo va a la carpeta de datos del plugin (`${CLAUDE_PLUGIN_DATA}`), que sobrevive a las actualizaciones. No bloquea Claude Code: mientras se prepara, la voz no habla y el botón lo muestra.
- **Lo mismo que Piero tiene hoy**:
  - con la voz prendida, cada pedido le agrega a Claude la instrucción de cerrar con `<!-- voz: … -->`, y al terminar se dice ese cierre (máximo 40 palabras, dos frases);
  - avisos hablados: «Claude te pide permiso», «Claude te hace una pregunta», «Claude te necesita»;
  - teclas globales: callar, pausar y reanudar, leer entera la última respuesta de la última conversación a la que se le escribió;
  - callarse al escribir (Enter, espacio, tres teclas seguidas o Ctrl+D; no con una tecla suelta, flechas, atajos, volumen ni AltGr);
  - pausas de 250 ms entre frases y 400 ms entre párrafos;
  - callar un proyecto y volver a hacerlo hablar, con el comando `/voz` (silencio, activar, prender, apagar; sin nada, el estado).
- **Se prende sola** la primera vez que hace falta (al mandar un pedido), salvo que la persona la haya dejado apagada. Nadie tiene que acordarse de `/voz prender`.
- **Botón de parlante**: un solo botón, a la derecha, justo encima de la caja donde se escribe (sobre el micrófono de VS Code). Con ondas (🔊) la voz está prendida; tachado (🔇) está apagada. Un toque alterna. Lo eligió Piero: sólo el botón, sin texto ni otros botones.
- **Anda en Windows y en Mac**, en la terminal y en la extensión de VS Code.

## Qué no

- Otras voces o idiomas. Sólo Daniela, en castellano.
- Los motores Kokoro y Chatterbox y el script de comparación: quedan en `modelos-locales`, no viajan al plugin.
- Lo propio de la PC de Piero: apagar sus otras herramientas locales al prender la voz. Si lo sigue queriendo, queda fuera del plugin, en su PC.
- Linux: puede andar, pero no se prueba ni se promete.
- Botón dentro de la barra de abajo de la caja (`+`, `/`, reloj, modelo): Claude Code no deja que un plugin agregue nada ahí en VS Code.

## Qué sería un fracaso aunque ande

- Que una falla de la voz moleste a Claude Code: un gancho que tarda, escribe errores o bloquea un pedido. Los ganchos siempre salen bien y rápido, como hoy.
- Que hablen dos voces a la vez en la PC de Piero (la vieja y la del plugin) durante o después de la mudanza.
- Repartir el archivo de Daniela dentro del repo. No tiene licencia propia: se entrenó con un corpus CC BY-SA 4.0 partiendo de una voz inglesa cuyo corpus es sólo para investigación. Cada uno la baja de Hugging Face, como ya hace hoy el motor si no la encuentra.
- Que los amigos lean u oigan cosas de Piero: la instrucción hoy dice «La voz de Piero está prendida», y comentarios y docstrings nombran a Piero. En el plugin, lo que ve o ejecuta la persona habla de «la persona» o de nadie.
- Que una actualización del plugin vuelva a bajar Python, librerías o Daniela.

## Restricciones conocidas

Sobre los plugins de Claude Code (documentación oficial, consultada el 2026-12-23):

- Los comandos de un plugin quedan con el nombre del plugin delante: `commands/voz.md` del plugin `voz` es `/voz:voz`. Puede que `/voz` a secas también funcione si no choca con otro comando; hay que comprobarlo. Piero tiene hoy un `/voz` propio en `~/.claude/commands/voz.md`, que se borra en la mudanza.
- `${CLAUDE_PLUGIN_ROOT}` cambia con cada versión; `${CLAUDE_PLUGIN_DATA}` (`~/.claude/plugins/data/<id>/`) se conserva entre versiones y se borra al desinstalar. Configuración, lista de proyectos callados, estado prendida/apagada, registro, paquetes y Daniela van en la carpeta de datos.
- Claude Code no instala dependencias de Python: lo hace el propio plugin.
- Los ganchos de un plugin van en `hooks/hooks.json` con la clave `"hooks"` arriba. Los caminos se escriben con `/`.
- Las actualizaciones de marketplaces de terceros no son automáticas: cada uno las prende una vez en `/plugin` › Marketplaces, o actualiza a mano.
- El repo es público (decisión de Piero), así que nadie necesita credenciales de git para instalar. Por lo mismo, nada personal de Piero ni secretos entran al repo.
- El nombre del plugin no puede empezar con `claude-`.

Sobre el botón (tipos de los «mods» de Claude Code, versión 2.1.353):

- Un plugin puede dibujar una fila justo encima de la caja de escribir (`ui.render` sobre `AbovePrompt`), en todas las superficies, VS Code incluido. Ahí va el botón, alineado a la derecha.
- En VS Code un `Button` se dibuja sólo con su `label`: el botón es un `Button` `plain` con la etiqueta 🔊 o 🔇.
- El módulo del botón no tiene Node: llega al servicio con `$.http.fetch` y corre programas con `$.process.run`.
- Un mod se declara en `hooks/hooks.json` con `"modules": [...]`. No está comprobado que un mismo `hooks.json` acepte a la vez `modules` y los ganchos de comando de siempre.

Sobre las máquinas:

- En la PC de Piero, el Control de aplicaciones de Windows bloquea ejecutables y DLL sin firma; por eso no se usa venv sino el `python.exe` firmado de uv con `uv pip install --target`. Los amigos pueden tener lo mismo.
- En Mac, las teclas globales y el «callarse al escribir» (pynput) necesitan que la persona dé permiso de Accesibilidad y de Monitoreo de entrada una vez, a la aplicación desde la que corre el servicio. Hay que avisarle en el momento, no dejar que falle en silencio.
- Piero no tiene Mac. La prueba en Mac la hace un amigo (falta saber quién); hasta entonces Mac queda «armado pero sin probar».
- El servicio escucha en `127.0.0.1:17890`.

## Caminos que se pensaron

- **Servicio en Python con uv (elegido por Piero).** Los ganchos ya son Node y corren igual en los dos sistemas; el servicio Python ya anda y tiene pruebas. Sólo se reescriben los arranques que hoy son PowerShell (prender, apagar, instalar). En contra: la primera vez baja ~200 MB y tarda unos minutos.
- **Reescribir el servicio en Node con el ejecutable de Piper.** Menos cosas que instalar, pero hay que rehacer el sonido, las teclas y el callarse al escribir, justo lo que más costó ajustar, y las teclas globales en Node necesitan piezas compiladas por sistema. Descartado.
- **Extensión de VS Code.** Los avisos salen de Claude Code, no de VS Code: no serviría en la terminal y tendría que tocar la configuración de Claude por su cuenta. Descartado.

## Lo que decidió Piero

- Plugin de Claude Code, no extensión de VS Code.
- Servicio en Python con uv.
- Sólo Daniela, en castellano.
- Piero también pasa al plugin.
- Un solo botón de parlante arriba a la derecha que alterna ondas y tachado. Nada más en esa fila.
- Repo **público** en GitHub: los amigos instalan sin invitación ni credenciales.
- Las Mac de los amigos son con chip de Apple (arm64). Mac Intel no se cubre.

## Decisiones de quien diseña (Piero puede corregirlas)

- **No se puede suponer que los amigos tengan Node.** Claude Code instalado con el instalador nativo o desde VS Code no lo trae, y hoy los ganchos y `/voz` son `.mjs`. Por eso la lógica de los ganchos pasa al módulo del plugin (el mismo «mod» que dibuja el botón), que corre dentro de Claude Code: agregar la instrucción al pedido, decir el cierre al terminar, los avisos, `/voz` como comando registrado por el módulo (`$.command.register`), y hablar con el servicio por `$.http.fetch`. La lógica de texto (extraer el cierre, limpiar, partir en frases) se lleva tal cual con sus pruebas.
- **Lo primero que se construye es una prueba de que el módulo sirve** en VS Code y en la terminal, en Windows: dibuja el botón, recibe el pedido y el cierre de la respuesta, se entera de los avisos de permiso y pregunta, y arranca un proceso que sobrevive. Si algo de eso no anda, se vuelve a los ganchos en Node de hoy, se pide Node en las instrucciones de instalación y el botón queda para cuando se pueda; el resto del diseño no cambia.
- **Estado prendida/apagada**: es una preferencia guardada en la carpeta de datos, prendida por defecto. El botón y `/voz prender` / `/voz apagar` la cambian. Mientras esté prendida, al mandar un pedido o al abrir una sesión, si el servicio no responde se lanza desacoplado (sobrevive al gancho y a la sesión) y ese pedido ya lleva la instrucción; si todavía no terminó de arrancar, ese cierre no se dice. Apagada, nada lo lanza. Después de reiniciar la PC se vuelve a prender solo con el primer pedido.
- **Mac**: el servicio lo lanza Claude Code, así que el permiso de Accesibilidad y Monitoreo de entrada se da a la aplicación desde la que corre Claude (la terminal o VS Code). Si las teclas no se pueden registrar, el servicio lo anota y el botón o `/voz` lo dice una vez, con cómo dar el permiso; la voz sigue hablando sin teclas.

## Lo que queda a quien lo construya

- El nombre del plugin y del marketplace (propuesta: plugin `voz`, marketplace `voz-de-claude`).
- Cómo se arma el repo nuevo a partir de `voz/` de `modelos-locales` (con o sin historia).
- Pasar `prender`, `apagar` e `instalar` a Node (o a Python vía uv), para que sirvan en los dos sistemas.
- Si el botón y los ganchos de comando conviven en un plugin; si no, el botón puede ser un segundo plugin del mismo marketplace, o los ganchos pasar al módulo.
- Qué se ve en el botón mientras se prepara la primera vez (por ejemplo ⏳ con su descripción), siempre como un solo botón.
- Cómo se ven las teclas en Mac (`<ctrl>+<alt>` es Control+Opción; ver que no choquen con atajos del sistema).
- Pasos de la mudanza de Piero: quitar sus ganchos de `settings.json` y su `/voz`, apagar el servicio viejo, instalar el plugin, llevar su `config.toml` y su lista de proyectos callados a la carpeta de datos. `voz-de-claude` queda como respaldo hasta que el plugin ande.
