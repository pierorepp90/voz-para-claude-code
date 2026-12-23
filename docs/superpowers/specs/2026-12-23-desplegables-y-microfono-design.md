# Desplegables de detalle y de voz, y micrófono siempre abierto

## Para qué

Piero quiere programar conversando: hablarle a Claude sin tocar el teclado y escucharlo. La fila del panel
(arriba a la derecha de la caja de escribir, en VS Code ya sin recuadro) pasa a tener:

    Detalle: Resumen ▾   Voz: Daniela ▾   🔊   🎙️

Es para él y para sus amigos (Windows y Mac con chip de Apple), con o sin auriculares.

## Objetivos

- **Desplegable «Detalle».** Reemplaza los tres botones Resumen / Medio / Todo, con el mismo comportamiento.
  `/voz resumen|medio|todo` sigue andando.
- **Desplegable «Voz».** Daniela y las demás voces de Piper en castellano cuya licencia permita usarlas:
  Daniela (Argentina), Claude y Ald (México), Davefx, Carlfm y Sharvard (España). Cada voz se baja la primera
  vez que se elige (60 a 115 MB), con su huella SHA-256 fija como Daniela. Mientras se baja, el parlante muestra
  ⏳ y sigue hablando la voz anterior. La elección vale para todos los proyectos. También `/voz voz <nombre>`.
- **Micrófono 🎙️** a la derecha del parlante, tachado cuando está apagado. Prendido, escucha todo el tiempo:
  - detecta cuándo empezás y cuándo terminás de hablar; a los **dos segundos de silencio** pasa lo dicho a
    texto y se lo manda a Claude **como si lo hubieras escrito**;
  - si Claude está trabajando, lo dicho entra en el trabajo en curso, como un mensaje escrito a mitad de camino;
  - ignora ruidos, toses, muletillas y frases de una palabra;
  - todo en la máquina: sin claves, sin costo, el audio no sale de la computadora.
- **Auriculares o parlantes, solo.** Cada vez que la voz habla, el servicio compara lo que sale por el parlante
  con lo que entra por el micrófono:
  - **no se oye a sí misma (auriculares):** el micrófono sigue abierto mientras habla; si la persona habla
    encima, la voz se calla y la escucha;
  - **se oye (parlantes):** el micrófono queda sordo mientras la voz habla y se abre al terminar; para cortarla,
    Ctrl+Alt+M (Ctrl+Alt+N la pausa, y en pausa el micrófono escucha).
  Se vuelve a medir cada vez, así que sacarse los auriculares a mitad de la sesión se nota solo.

## Lo que no se hace

- No se usa el micrófono de VS Code ni la «llamada de voz» escondida de la extensión: ningún plugin ni skill
  llega a ellos (están del lado de la pantalla, detrás de una prueba interna de Anthropic).
- No hay palabra para despertarlo ni palabra para mandar: manda al callarse, como eligió Piero.
- No se leen en voz alta ni se guardan las grabaciones; el audio vive en memoria hasta pasarlo a texto.

## Anti-objetivos (fallaría aunque funcione)

- Que se mande a sí mismo lo que dice la voz (eco con parlantes).
- Que mande a Claude conversaciones con otra persona en la habitación como pedidos sueltos de una palabra o ruido.
- Que el micrófono quede prendido sin que se note: el 🎙️ tiene que mostrar claramente que escucha.
- Que trabe a Claude Code: si el micrófono o el servicio fallan, Claude sigue como siempre y el 🎙️ muestra ⚠️.

## Enfoques considerados

- **Micrófono de VS Code o llamada de voz de la extensión.** Sería lo más natural, pero ningún plugin ni skill
  puede prenderlo ni dejarlo abierto; forzarlo tocando la extensión se rompe en cada actualización y manda audio
  sin parar a Anthropic. Descartado.
- **Servicio de reconocimiento en la nube (Deepgram, OpenAI).** Mejor precisión en ruido, pero cada amigo
  necesitaría una clave y pagaría por minuto con el micrófono siempre abierto. Descartado.
- **Elegido: reconocimiento local en el servicio de voz** (Python, el mismo proceso que habla), con
  sherpa-onnx: detector de voz Silero y un modelo de reconocimiento en castellano. Hay ruedas para Windows y Mac
  con chip de Apple. Al vivir en el mismo proceso que habla, sabe exactamente cuándo y qué está diciendo la voz,
  que es lo que permite medir el eco y callarse cuando la interrumpen.

## Cómo se arma (lo decidido)

- **Servicio:**
  - captura con sounddevice (ya es dependencia);
  - detector de voz y reconocimiento con sherpa-onnx (dependencia nueva, con huellas en requirements.txt);
  - el modelo de reconocimiento se baja la primera vez que se prende el micrófono, con huella fija;
  - lo reconocido queda en una cola para la sesión activa (la misma idea que ya usa la voz para saber a qué
    sesión hablarle), y el plugin lo retira.
- **Plugin:**
  - cada segundo, mientras el micrófono está prendido, pregunta al servicio si hay algo reconocido para esta
    sesión;
  - si hay, lo manda con `$.prompt.submit({ text, asUser: true })`; si Claude está trabajando, con
    `wait: false` para que entre en el trabajo en curso.
- **Panel:** dos `Select` (Detalle, Voz) y dos botones (parlante, micrófono). Estados del 🎙️: apagado
  (tachado), escuchando, preparando ⏳, error ⚠️.
- **Mac:** pide permiso de micrófono a la aplicación desde la que se usa Claude Code; el README lo explica y
  `/voz` lo recuerda si falta.
- **Comandos:** `/voz escuchar` y `/voz no escuchar` hacen lo mismo que el 🎙️.

## Lo que queda para quien lo construya

- Qué modelo de reconocimiento: Parakeet v3 multilingüe (mejor y rápido, unos 650 MB) o Whisper small (unos
  250 MB). Se decide midiendo precisión y demora en la PC de Piero con audios de prueba hechos con las voces de
  Piper (sin que suene nada).
- Los umbrales: duración mínima de una frase, qué cuenta como muletilla, cuánto eco alcanza para decidir
  «parlantes».
- Cómo se ve cada estado del 🎙️ en la terminal y en VS Code.
