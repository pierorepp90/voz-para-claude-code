# Voz para Claude Code

Claude Code te habla en castellano. Cuando termina una respuesta, Daniela (una voz argentina que corre en tu computadora, sin internet) te dice en una o dos frases qué hizo y en qué quedó. También te avisa cuando Claude te pide permiso, te hace una pregunta o te necesita. Así podés trabajar sin mirar la pantalla todo el tiempo.

Anda en Windows (con procesador Intel o AMD) y en Mac con chip de Apple y macOS 14 Sonoma o posterior, en la terminal y en la extensión de VS Code. En sesiones automáticas (`claude -p`, scripts) no hace nada.

## Instalarla

Dentro de Claude Code, escribí estos dos comandos:

```
/plugin marketplace add pierorepp90/voz-para-claude-code
/plugin install voz@voz-para-claude-code
```

Después cerrá Claude Code y volvé a abrirlo. La primera vez se prepara sola, en segundo plano: instala [uv](https://docs.astral.sh/uv/) si no lo tenés, Python 3.11, las librerías de la voz y a Daniela. Son unos 250 MB y tarda unos minutos. Mientras tanto el botón muestra ⏳ y Claude funciona como siempre. Cuando está lista, el botón pasa a 🔊 y desde el pedido siguiente te habla.

Para que te lleguen las versiones nuevas sin hacer nada, prendé las actualizaciones automáticas una vez: `/plugin` › Marketplaces › voz-para-claude-code. Si no, actualizá a mano con `/plugin` cuando quieras.

## Usarla

**El botón.** Arriba a la derecha de la caja donde escribís hay un parlante. Con ondas (🔊) la voz está prendida; tachado (🔇), apagada. Tocalo para cambiar. Apagada no se vuelve a prender sola. Si muestra ⚠️, algo falló: `/voz` dice qué, y tocar el botón vuelve a intentar.

**Cuánto lee.** Al lado del parlante elegís el nivel; el marcado es el que está en uso, y vale para todos los proyectos:

- **Resumen:** una o dos frases al final de cada respuesta: qué hizo y en qué quedó.
- **Medio:** un cierre más completo, de hasta seis frases: qué hizo, qué encontró y qué falta.
- **Todo:** mientras trabaja, lee cada nota corta que Claude escribe antes de un paso («ahora busco por qué falla la prueba…»), y al final la respuesta entera en tono de charla. Saltea el código, las tablas y las rutas. Sirve para estar al tanto sin mirar la pantalla.

**El comando `/voz`.**

- `/voz` dice cómo está: prendida o apagada, y si este proyecto habla.
- `/voz silencio` calla el proyecto donde estás (y sus subcarpetas). `/voz activar` lo hace hablar de nuevo.
- `/voz prender` y `/voz apagar` hacen lo mismo que el botón.
- `/voz resumen`, `/voz medio` y `/voz todo` eligen cuánto lee, como los botones.
- `/voz sin-recuadro` (sólo en Visual Studio Code) saca el recuadro «From the voz plugin» que la extensión dibuja alrededor de los botones. Para eso agrega una regla de estilo a los archivos de la extensión de Claude Code, y la vuelve a poner sola después de cada actualización. Hay que recargar la ventana para verlo (Ctrl+Shift+P › Developer: Reload Window). `/voz con-recuadro` lo deja como estaba.

**Las teclas** (andan desde cualquier programa):

- Ctrl+Alt+M: se calla.
- Ctrl+Alt+N: pausa y sigue.
- Ctrl+Alt+D: lee entera la última respuesta de la conversación a la que le escribiste último.

Además se calla sola cuando empezás a escribir: con Enter, con la barra espaciadora o con tres teclas seguidas. Una tecla suelta, las flechas, los atajos y el volumen no la callan.

## En Mac

Para las teclas y para callarse al escribir, macOS pide permiso una vez. Andá a Ajustes del Sistema › Privacidad y seguridad y dale **Accesibilidad** y **Monitoreo de entrada** a la aplicación desde la que usás Claude Code (la Terminal, iTerm o Visual Studio Code). Después apagá y prendé la voz con el botón. Sin ese permiso la voz habla igual, pero sin teclas; `/voz` te lo recuerda.

## Cambiar algo

La configuración está en `config.toml`, dentro de la carpeta de datos del plugin (`~/.claude/plugins/data/` y la carpeta de `voz`). Ahí se cambian las teclas y las pausas entre frases. Después de cambiarla, apagá y prendé la voz.

## Si algo no anda

- `/voz` dice si la voz está prendida, si se está preparando o si la preparación falló.
- El registro del servicio es `registro.txt`, en la misma carpeta de datos.
- Si la preparación se cortó (sin internet, por ejemplo), sigue sola desde donde quedó. Si falló, vuelve a intentar sola cada hora, o ya mismo con `/voz prender`.

## Créditos y licencias

- La voz es [Daniela (es_AR, high)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_AR/daniela/high), de rhasspy/piper-voices. No viene en este repo: se baja de Hugging Face la primera vez, con su huella verificada y su `MODEL_CARD`. Se entrenó con el corpus [OpenSLR 61](https://www.openslr.org/61/) (CC BY-SA 4.0) a partir de una voz inglesa cuyo corpus se permite usar sólo para investigación; la voz no tiene licencia propia. Usala para tu uso personal.
- El motor es [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0-or-later).
- Este plugin es software libre bajo la [GPL-3.0-or-later](LICENSE).
