# Voz para Claude Code

Claude Code te habla en castellano. Cuando termina una respuesta, Daniela (una voz argentina que corre en tu computadora, sin internet) te dice en una o dos frases qué hizo y en qué quedó. También te avisa cuando Claude te pide permiso, te hace una pregunta o te necesita. Así podés trabajar sin mirar la pantalla todo el tiempo. Y si prendés el micrófono, le hablás a Claude en vez de escribirle.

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

**Cuánto lee.** En el desplegable **Detalle**, al lado del parlante, elegís el nivel. Vale para todos los proyectos:

- **Resumen:** una o dos frases al final de cada respuesta: qué hizo y en qué quedó.
- **Medio:** un cierre más completo, de hasta seis frases: qué hizo, qué encontró y qué falta.
- **Todo:** mientras trabaja, lee cada nota corta que Claude escribe antes de un paso («ahora busco por qué falla la prueba…»), y al final la respuesta entera en tono de charla. Saltea el código, las tablas y las rutas. Sirve para estar al tanto sin mirar la pantalla.

**Qué voz.** En el desplegable **Voz** elegís quién te habla, por país y con (W) para mujer o (M) para hombre: Argentina (W) es Daniela; México (M) y México (M) 2 son Claude y Ald; España (M), (M) 2 y (M) 3 son Davefx, Carlfm y Sharvard hombre, y España (W) es Sharvard mujer. `/voz voz` las lista con su nombre. Cada voz se baja la primera vez que la elegís (entre 60 y 115 MB); mientras tanto el parlante muestra ⏳ y sigue la voz anterior. Vale para todos los proyectos.

**El micrófono.** A la derecha del parlante está el 🎙️: tenue, está apagado; con el punto rojo (🎙️🔴), escucha. Prendido, escucha todo el tiempo. Hablás y, cuando hacés una pausa de dos segundos, pasa lo que dijiste a texto y se lo manda a Claude como si lo hubieras escrito. Si Claude está trabajando, lo que dijiste entra en ese trabajo, como un mensaje escrito a mitad de camino. Las toses, los ruidos, las muletillas («eh», «este») y las frases de una sola palabra no se mandan. Tampoco lo que el reconocedor inventa cuando el sonido llega mal: se descarta lo que llega casi mudo, lo que no sobresale del ruido de la habitación (una tele, alguien que habla lejos), lo que no tiene al menos medio segundo de voz clara, lo que el reconocedor escribe sin seguridad y lo que sale en inglés.

- La primera vez que lo prendés baja el modelo que pasa la voz a texto (unos 500 MB) y muestra ⏳ hasta que está listo.
- **Con auriculares o con parlantes, solo.** Cada vez que la voz habla, mide si el micrófono la oye. Mientras no está seguro, hace como si fueran parlantes, y lo que aprendió lo recuerda para la próxima vez. Con auriculares podés hablarle encima: la voz se calla y te escucha. Con parlantes el micrófono no escucha mientras la voz habla, para no mandarse a sí mismo lo que dice; para cortarla, Ctrl+Alt+M, y con Ctrl+Alt+N la pausás y el micrófono te escucha mientras tanto. Si te sacás los auriculares a mitad de camino, se da cuenta solo.
- Lo que decís va a la conversación donde escribiste último (o donde prendiste el micrófono).
- **Si se cuela otra conversación.** Claude sabe qué mensajes llegaron por el micrófono. Si uno no tiene nada que ver con el trabajo, no hace nada con él y te avisa que el micrófono está escuchando; si el siguiente tampoco, lo apaga. Lo prendés de nuevo con el 🎙️.
- **Todo queda en tu computadora:** el audio no sale de ella, no se graba ni se guarda en ningún archivo, y no hace falta ninguna clave ni cuenta. El registro anota cuántas palabras escuchó, no qué dijiste.
- Si muestra ⚠️, `/voz` dice qué pasó.

**El comando `/voz`.**

- `/voz` dice cómo está: prendida o apagada, si este proyecto habla y si el micrófono escucha.
- `/voz silencio` calla el proyecto donde estás (y sus subcarpetas). `/voz activar` lo hace hablar de nuevo.
- `/voz prender` y `/voz apagar` hacen lo mismo que el botón.
- `/voz resumen`, `/voz medio` y `/voz todo` eligen cuánto lee, como el desplegable Detalle.
- `/voz voz <nombre>` elige la voz (por ejemplo `/voz voz davefx`); `/voz voz` lista las que hay.
- `/voz escuchar` y `/voz no escuchar` prenden y apagan el micrófono, como el 🎙️. Apagar la voz no apaga el micrófono, ni al revés.
- En Visual Studio Code, la voz saca de entrada el recuadro «From the voz plugin» que la extensión dibuja alrededor de los botones. Para eso agrega una regla de estilo a los archivos de la extensión de Claude Code, y la vuelve a poner sola después de cada actualización. La primera vez, y después de cada actualización de la extensión, hay que recargar la ventana para verlo (Ctrl+Shift+P › Developer: Reload Window). `/voz con-recuadro` lo deja como estaba y `/voz sin-recuadro` lo vuelve a sacar.

**Las teclas** (andan desde cualquier programa):

- Ctrl+Alt+M: se calla.
- Ctrl+Alt+N: pausa y sigue.
- Ctrl+Alt+D: lee entera la última respuesta de la conversación a la que le escribiste último.

Además se calla sola cuando empezás a escribir: con Enter, con la barra espaciadora o con tres teclas seguidas. Una tecla suelta, las flechas, los atajos y el volumen no la callan.

## En Mac

Para las teclas y para callarse al escribir, macOS pide permiso una vez. Andá a Ajustes del Sistema › Privacidad y seguridad y dale **Accesibilidad** y **Monitoreo de entrada** a la aplicación desde la que usás Claude Code (la Terminal, iTerm o Visual Studio Code). Después apagá y prendé la voz con el botón. Sin ese permiso la voz habla igual, pero sin teclas; `/voz` te lo recuerda.

Para el micrófono, la primera vez que lo prendés macOS pregunta si esa aplicación puede usarlo: decile que sí. Si dijiste que no, dale **Micrófono** en Ajustes del Sistema › Privacidad y seguridad y apagá y prendé el 🎙️. Sin permiso el micrófono no oye nada, y el 🎙️ muestra ⚠️ con este mismo consejo.

## Cambiar algo

La configuración está en `config.toml`, dentro de la carpeta de datos del plugin (`~/.claude/plugins/data/` y la carpeta de `voz`). Ahí se cambian las teclas y las pausas entre frases. Después de cambiarla, apagá y prendé la voz.

## Si algo no anda

- `/voz` dice si la voz está prendida, si se está preparando o si la preparación falló.
- El registro del servicio es `registro.txt`, en la misma carpeta de datos.
- Si la preparación se cortó (sin internet, por ejemplo), sigue sola desde donde quedó. Si falló, vuelve a intentar sola cada hora, o ya mismo con `/voz prender`.

## Créditos y licencias

Las voces son de [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices). Ninguna viene en este repo: cada una se baja de Hugging Face la primera vez que se usa, con su huella verificada y su `MODEL_CARD`, que dice de dónde sale y con qué licencia.

- [Daniela (es_AR, high)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_AR/daniela/high): se entrenó con el corpus [OpenSLR 61](https://www.openslr.org/61/) (CC BY-SA 4.0) a partir de una voz inglesa cuyo corpus se permite usar sólo para investigación; la voz no tiene licencia propia. Usala para tu uso personal.
- [Claude (es_MX, high)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_MX/claude/high): Apache 2.0.
- [Ald (es_MX, medium)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_MX/ald/medium): Unlicense (dominio público).
- [Davefx (es_ES, medium)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_ES/davefx/medium): CC0 (dominio público).
- [Carlfm (es_ES, medium)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_ES/carlfm/medium): dominio público.
- [Sharvard (es_ES, medium)](https://huggingface.co/rhasspy/piper-voices/tree/main/es/es_ES/sharvard/medium): se entrenó con el [Sharvard Corpus](https://datashare.ed.ac.uk/handle/10283/574) de Vincent Aubanel, María Luisa García Lecumberri y Martin Cooke ([2014](https://www.tandfonline.com/doi/abs/10.3109/14992027.2014.907507)), bajo CC BY 3.0. Si la usás en algo que publicás, nombralos.

Para el micrófono:

- El detector de voz es [Silero VAD](https://github.com/snakers4/silero-vad) (MIT) y el que pasa la voz a texto es [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) de NVIDIA (CC BY 4.0), en la versión ONNX que publica el proyecto [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0). Los dos corren con [onnxruntime](https://github.com/microsoft/onnxruntime) (MIT), el mismo motor que usa la voz. Se bajan la primera vez que prendés el micrófono (unos 500 MB, que ocupan unos 670 MB), con su huella verificada.

Además:

- El motor es [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0-or-later).
- Este plugin es software libre bajo la [GPL-3.0-or-later](LICENSE).
