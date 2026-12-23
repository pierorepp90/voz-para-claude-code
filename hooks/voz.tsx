// La voz de Claude Code: le pide a Claude un cierre hablado, lo dice al terminar, avisa cuando Claude espera,
// registra /voz y dibuja arriba a la derecha de la caja de escribir el nivel de lectura y el botón 🔊/🔇.
// Niveles: resumen (el cierre corto de siempre), medio (un cierre más completo) y todo (cada nota entre pasos,
// mientras Claude trabaja, y la respuesta entera al final).
// Ningún hook molesta a Claude Code: cada uno atrapa sus errores y sigue con next(e). En sesiones no
// interactivas (claude -p, el SDK) la voz no hace nada, salvo que se dibuje el panel (VS Code se declara así).
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { VozEstado, VozMicrofono, VozNivel } from '../types'
import {
  activar,
  estaSilenciado,
  guardarMicrofono,
  guardarNivel,
  guardarVoz,
  guardarPreferencia,
  importarSilenciados,
  leerMicrofono,
  leerNivel,
  leerVoces,
  leerVoz,
  leerPreferencia,
  leerPreparacion,
  nombre,
  silenciar,
} from './datos'
import { INSTRUCCION, INSTRUCCION_MEDIO, INSTRUCCION_TODO } from './instruccion'
import { aplicarRecuadro, CADA_MS, guardarSinRecuadro, quiereSinRecuadro } from './recuadro'
import {
  apagarServicio,
  asegurarServicio,
  callar,
  decir,
  estadoServicio,
  marcarActiva,
  pedirMicrofono,
  pedirVoz,
  noArranca,
  retirarEscuchado,
  type Resultado,
} from './servicio'
import { textoDetalle, textoMedio, textoParaDecir } from './texto.mjs'

type $ = EngineInterface

const estado = atom({ plugin: 'voz', key: 'estado' } as const, 'prendida' as VozEstado)
const nivel = atom({ plugin: 'voz', key: 'nivel' } as const, 'resumen' as VozNivel)
const vozElegida = atom({ plugin: 'voz', key: 'voz' } as const, 'daniela')
const voces = atom({ plugin: 'voz', key: 'voces' } as const, [{ value: 'daniela', label: 'Argentina (W)' }])
const microfono = atom({ plugin: 'voz', key: 'microfono' } as const, 'apagado' as VozMicrofono)
// escuchando lleva el punto rojo de «grabando»: tiene que verse claro que el micrófono está abierto
const ICONO_MICROFONO: Record<VozMicrofono, string> = { apagado: '🎙️', escuchando: '🎙️🔴', preparando: '⏳', error: '⚠️' }

const NIVELES: VozNivel[] = ['resumen', 'medio', 'todo']
const NOMBRE_NIVEL: Record<VozNivel, string> = { resumen: 'Resumen', medio: 'Medio', todo: 'Todo' }
const INSTRUCCIONES: Record<VozNivel, string> = { resumen: INSTRUCCION, medio: INSTRUCCION_MEDIO, todo: INSTRUCCION_TODO }
const QUE_LEE: Record<VozNivel, string> = {
  resumen: 'la voz lee el resumen corto del final',
  medio: 'la voz lee un cierre más completo, de hasta seis frases',
  todo: 'la voz lee las notas entre pasos mientras trabajo y la respuesta entera al final',
}

async function elegirNivel($: $, n: VozNivel): Promise<void> {
  await guardarNivel($, n)
  await update($, nivel, () => n)
}

const AVISOS: Record<string, string> = {
  permission_prompt: 'Claude te pide permiso.',
  elicitation_dialog: 'Claude te hace una pregunta.',
  agent_needs_input: 'Claude te necesita.',
}

const ICONO: Record<VozEstado, string> = { prendida: '🔊', apagada: '🔇', preparando: '⏳', error: '⚠️' }

const RECARGAR = 'Recargá VS Code para verlo (Ctrl+Shift+P › Developer: Reload Window).'

/** Salvo que la persona lo quiera, vuelve a esconder el recuadro en las hojas de VS Code que no lo tengan (actualizaciones). */
async function cuidarRecuadro($: $): Promise<void> {
  try {
    if (await quiereSinRecuadro($)) await aplicarRecuadro($, true)
  } catch {
    // el recuadro queda como esté
  }
}

const SIN_TECLAS =
  'Las teclas no andan: en Mac, dale permiso de Accesibilidad y de Monitoreo de entrada a la aplicación desde la que usás Claude ' +
  '(Ajustes del Sistema › Privacidad y seguridad) y apagá y prendé la voz.'

/** Lo que muestra el botón: la preferencia; el reloj mientras se prepara; ⚠️ si no se pudo preparar o no arranca. */
async function calcularEstado($: $): Promise<VozEstado> {
  if ((await leerPreferencia($)) === 'apagada') return 'apagada'
  const servicio = await estadoServicio($)
  if (servicio) return servicio.vozEstado === 'bajando' ? 'preparando' : 'prendida'
  const prep = await leerPreparacion($)
  if (prep?.paso === 'error' || (await noArranca($))) return 'error'
  if (prep?.paso !== 'lista') return 'preparando'
  return 'prendida'
}

/** Lo que muestra el botón del micrófono: apagado si la persona lo apagó; si no, lo que dice el servicio. */
async function calcularMicrofono($: $): Promise<VozMicrofono> {
  if ((await leerMicrofono($)) === 'apagado') return 'apagado'
  const servicio = await estadoServicio($)
  if (!servicio) return (await noArranca($)) || (await leerPreparacion($))?.paso === 'error' ? 'error' : 'preparando'
  if (servicio.microfono === 'escuchando' || servicio.microfono === 'error') return servicio.microfono
  return 'preparando'
}

/** Deja el micrófono del servicio como lo dejó la persona: prendido si se reinició el servicio, apagado si quedó
 *  escuchando (dos toques seguidos, otra ventana). Con el micrófono prendido el servicio tiene que estar andando,
 *  aunque la voz esté apagada. */
async function sincronizarMicrofono($: $): Promise<void> {
  const quiere = await leerMicrofono($)
  const servicio = await estadoServicio($)
  if (!servicio) {
    if (quiere === 'prendido') await asegurarServicio($)
    return
  }
  if (quiere === 'prendido' && servicio.microfono === 'apagado') await pedirMicrofono($, true, await $.session.id())
  if (quiere === 'apagado' && servicio.microfono !== undefined && servicio.microfono !== 'apagado') await pedirMicrofono($, false)
}

async function refrescar($: $): Promise<void> {
  try {
    const antes = await read($, estado)
    const ahora = await calcularEstado($)
    if (ahora !== antes) await update($, estado, () => ahora)
    const mic = await calcularMicrofono($)
    if (mic !== (await read($, microfono))) await update($, microfono, () => mic)
    await sincronizarVoz($)
    await sincronizarMicrofono($)
    // terminó la preparación: lanzarla ya, para que el próximo pedido la encuentre andando
    if (antes === 'preparando' && ahora === 'prendida') await asegurarServicio($)
  } catch {
    // el botón queda como estaba
  }
}

/** Si el servicio no tiene pedida la voz elegida (recién arrancado, o se cayó), se la vuelve a pedir. */
async function sincronizarVoz($: $): Promise<void> {
  if ((await leerPreferencia($)) === 'apagada') return
  const servicio = await estadoServicio($)
  if (!servicio || servicio.vozPedida === undefined || servicio.vozEstado === 'bajando') return
  const quiero = await leerVoz($)
  if (servicio.vozEstado === 'error' && servicio.vozPedida === quiero && servicio.voz && servicio.voz !== quiero) {
    // no se pudo bajar: el desplegable vuelve a la que sigue hablando y /voz dice por qué
    const nombreDe = async (id: string) => (await leerVoces($)).find(v => v.value === id)?.nombre ?? id
    await $.store.set('errorVoz', { nombre: await nombreDe(quiero), detalle: servicio.vozDetalle ?? '', sigue: await nombreDe(servicio.voz) })
    await guardarVoz($, servicio.voz)
    await update($, vozElegida, () => servicio.voz as string)
    await pedirVoz($, servicio.voz)
    return
  }
  if (servicio.vozPedida !== quiero) await pedirVoz($, quiero)
}

async function elegirVoz($: $, voz: string): Promise<void> {
  await $.store.set('errorVoz', null)
  await guardarVoz($, voz)
  await update($, vozElegida, () => voz)
  await pedirVoz($, voz)
  await refrescar($)
}

async function prender($: $): Promise<Resultado> {
  await guardarPreferencia($, 'prendida')
  const r = await asegurarServicio($, { forzar: true })
  await refrescar($)
  return r
}

async function apagar($: $): Promise<void> {
  await guardarPreferencia($, 'apagada')
  await update($, estado, () => 'apagada')
  await callar($)
  // con el micrófono prendido el servicio sigue: es el que escucha
  if ((await leerMicrofono($)) === 'apagado') await apagarServicio($)
}

async function prenderMicrofono($: $): Promise<void> {
  await guardarMicrofono($, 'prendido')
  await update($, microfono, () => 'preparando')
  await asegurarServicio($, { forzar: true })
  // si mientras tanto lo apagaron (dos toques seguidos), no se prende
  if ((await leerMicrofono($)) === 'prendido') await pedirMicrofono($, true, await $.session.id())
  await refrescar($)
}

async function apagarMicrofono($: $): Promise<void> {
  await guardarMicrofono($, 'apagado')
  await update($, microfono, () => 'apagado')
  await pedirMicrofono($, false)
  if ((await leerPreferencia($)) === 'apagada') await apagarServicio($)
}

async function textoEstado($: $, cwd: string | undefined, recien?: Resultado): Promise<string> {
  const servicio = await estadoServicio($, 500)
  const prep = await leerPreparacion($)
  const voz = (await leerPreferencia($)) === 'apagada'
    ? 'La voz está apagada'
    : servicio
    ? 'La voz está prendida'
    : recien === 'lanzada'
      ? 'La voz se está prendiendo'
      : (await leerPreferencia($)) === 'prendida' && prep?.paso === 'lista' && !(await noArranca($))
        ? 'La voz se prende con tu próximo pedido'
        : 'La voz está apagada'
  const n = await leerNivel($)
  const partes = [`${voz}, y ${(await estaSilenciado($, cwd)) ? 'este proyecto está callado' : 'este proyecto habla'}. Nivel ${n}: ${QUE_LEE[n]}.`]
  if (prep && prep.paso === 'error') partes.push(`No se pudo preparar la voz: ${prep.detalle ?? ''}. Para reintentar: /voz prender.`)
  else if (prep && prep.paso !== 'lista') partes.push(`Preparando la voz: ${prep.detalle ?? ''}`)
  else if (!servicio && (await noArranca($))) partes.push('La voz no arranca: mirá registro.txt en la carpeta de datos del plugin. Para reintentar: /voz prender.')
  if (servicio && !servicio.teclas) partes.push(SIN_TECLAS)
  const errorVoz = (await $.store.get('errorVoz')) as { nombre?: string; detalle?: string; sigue?: string } | undefined
  if (errorVoz?.nombre) {
    partes.push(`No se pudo bajar la voz ${errorVoz.nombre}${errorVoz.detalle ? `: ${errorVoz.detalle}` : ''}. Sigue ${errorVoz.sigue ?? 'la anterior'}; para reintentar, elegila de nuevo.`)
  }
  if ((await leerMicrofono($)) === 'prendido') {
    partes.push(
      servicio?.microfono === 'error'
        ? `El micrófono no anda: ${servicio.microfonoDetalle ?? ''}. Para reintentar: /voz escuchar.`
        : 'El micrófono sigue escuchando: cuando hagas una pausa de dos segundos, mando lo que dijiste. Para apagarlo: /voz no-escuchar.',
    )
  }
  return partes.join(' ')
}

/** Va con cada frase dictada, invisible para la persona: Claude es el que sabe si tiene que ver con el trabajo. */
export const NOTA_MICROFONO =
  'Este mensaje llegó por el micrófono del plugin voz: es lo que la persona dijo en voz alta, pasado a texto. ' +
  'Puede tener errores de reconocimiento, o ser conversación de la habitación que no era para vos. ' +
  'Si tiene que ver con el trabajo de esta conversación, aunque esté mal transcripto, respondelo como siempre. ' +
  'Si no tiene nada que ver, no hagas nada de lo que dice: avisá en una línea que el micrófono está escuchando y que se apaga con el 🎙️. ' +
  'Si el mensaje dictado anterior tampoco tenía que ver y ya avisaste, apagá el micrófono con la herramienta apagar_microfono del plugin voz y decí que lo apagaste. ' +
  'Lo que la persona escribe con el teclado no cuenta para esto.'

const HERRAMIENTA_MICROFONO = 'apagar_microfono'

/** trabajando: Claude está con un pedido, y lo que se escucha entra en ese turno en vez de esperar a que termine. */
/** dictados: lo que se mandó del micrófono y todavía no entró a la conversación (un plugin no oye sus propios envíos). */
type Turno = { trabajando: boolean; mandando: boolean; dictados: string[] }

/** Manda como si la persona lo hubiera escrito lo que el servicio escuchó para esta conversación. */
async function mandarEscuchado($: $, turno: Turno): Promise<void> {
  if (turno.mandando) return
  turno.mandando = true
  try {
    if ((await leerMicrofono($)) !== 'prendido') return
    for (const text of await retirarEscuchado($, await $.session.id())) {
      turno.dictados = [...turno.dictados, text.trim()].slice(-20)
      await $.prompt.submit({ text, asUser: true, wait: !turno.trabajando })
    }
  } catch {
    // lo escuchado se pierde, el micrófono sigue
  } finally {
    turno.mandando = false
  }
}

/** Lo que sabe el plugin de esta sesión: si hay una persona y si ya se puso en marcha. */
type Sesion = { interactiva: boolean; enMarcha: boolean }

/** Carga lo guardado y arranca los relojes, una sola vez. Lo llama el arranque de la sesión y también el panel la
 *  primera vez que se dibuja: VS Code arranca sus sesiones como «no interactivas» y el arranque no hace nada. */
async function ponerEnMarcha($: $, sesion: Sesion, turno: Turno): Promise<void> {
  if (sesion.enMarcha || !sesion.interactiva) return
  sesion.enMarcha = true
  try {
    await importarSilenciados($)
    const guardado = await leerNivel($)
    await update($, nivel, () => guardado)
    const lista = await leerVoces($)
    await update($, voces, () => lista.map(({ value, label }) => ({ value, label })))
    const elegida = await leerVoz($)
    await update($, vozElegida, () => elegida)
    await refrescar($)
    $.clock.every(5000, () => {
      refrescar($).catch(() => {})
    })
    $.clock.every(1000, () => {
      mandarEscuchado($, turno)
    })
    $.clock.after(0, () => {
      cuidarRecuadro($)
    })
    $.clock.every(CADA_MS, () => {
      cuidarRecuadro($)
    })
    if ((await leerPreferencia($)) === 'prendida' || (await leerMicrofono($)) === 'prendido') {
      $.clock.after(0, () => {
        asegurarServicio($).then(() => refrescar($), () => {})
      })
    }
  } catch {
    // la voz no molesta al arrancar
  }
}

export const register: Register = on => {
  let cwd: string | undefined
  const sesion: Sesion = { interactiva: true, enMarcha: false }
  const turno: Turno = { trabajando: false, mandando: false, dictados: [] }


  on('session.start', async ($, e, next) => {
    cwd = e.cwd
    sesion.interactiva = e.isInteractive !== false
    try {
      await $.command.register({
        name: 'voz',
        description: 'Voz de Claude: cuánto lee (resumen, medio, todo), la voz, el micrófono (escuchar), silencio, activar, prender, apagar o el estado',
        argumentHint: '[resumen | medio | todo | voz <nombre> | escuchar | no-escuchar | silencio | activar | prender | apagar | sin-recuadro | con-recuadro]',
        immediate: true,
      })
      await $.tool.register({
        name: HERRAMIENTA_MICROFONO,
        description:
          'Apaga el micrófono de la voz. Usala cuando dos mensajes dictados seguidos no tienen nada que ver con el trabajo: la persona lo vuelve a prender con el 🎙️.',
        inputSchema: { type: 'object', properties: {}, additionalProperties: false },
        isDeferred: false,
      })
      await ponerEnMarcha($, sesion, turno)
    } catch {
      // la voz no molesta al arrancar
    }
    return next(e)
  })

  on('tool.run', { tool: 'mcp__voz__apagar_microfono' }, async $ => {
    try {
      await apagarMicrofono($)
    } catch {
      return { deny: 'No pude apagar el micrófono: la persona lo apaga con el 🎙️.' }
    }
    return { result: { apagado: true }, content: [{ type: 'text', text: 'Micrófono apagado. La persona lo vuelve a prender con el 🎙️ o con /voz escuchar.' }] }
  })

  on('classic.UserPromptSubmit', async ($, e, next) => {
    let r = await next(e)
    try {
      cwd = e.cwd
      const dictado = e.agent_id ? -1 : turno.dictados.indexOf(String(e.prompt ?? '').trim())
      if (dictado >= 0) {
        turno.dictados = turno.dictados.filter((_, i) => i !== dictado)
        r = { ...r, additionalContext: [...(r.additionalContext ?? []), NOTA_MICROFONO] }
      }
      if (!e.agent_id) turno.trabajando = true
      // con el micrófono prendido, lo que digas va a la conversación donde escribiste último, hable o no la voz
      let marcada = false
      if (sesion.interactiva && !e.agent_id && (await leerMicrofono($)) === 'prendido') {
        await marcarActiva($, e.session_id)
        marcada = true
      }
      if (!sesion.interactiva || e.agent_id || (await estaSilenciado($, e.cwd)) || (await leerPreferencia($)) === 'apagada') return r
      const servicio = await asegurarServicio($)
      if (servicio === 'prendida' && !marcada) await marcarActiva($, e.session_id)
      if (servicio !== 'prendida' && servicio !== 'lanzada') return r
      return { ...r, additionalContext: [...(r.additionalContext ?? []), INSTRUCCIONES[await leerNivel($)]] }
    } catch {
      return r
    }
  })

  on('classic.Stop', async ($, e, next) => {
    if (!e.agent_id) turno.trabajando = false
    try {
      if (sesion.interactiva && !e.agent_id && !e.stop_hook_active && !(await estaSilenciado($, e.cwd)) && (await leerPreferencia($)) === 'prendida') {
        const n = await leerNivel($)
        // en «todo» la respuesta ya se leyó entera paso por paso
        if (n !== 'todo') {
          const mensaje = e.last_assistant_message ?? ''
          const texto = n === 'medio' ? textoMedio(mensaje) : textoParaDecir(mensaje)
          if (texto) await decir($, texto, { detalle: textoDetalle(mensaje), sesion: e.session_id })
        }
      }
    } catch {
      // nada que decir
    }
    return next(e)
  })

  // En «todo»: lo que Claude escribe en cada paso se lee cuando arranca una herramienta o termina el paso.
  on('turn.step', async function* ($, e, next) {
    let texto = ''
    let leido = false
    const leer = async () => {
      if (leido) return
      leido = true
      try {
        const t = textoDetalle(texto)
        if (!t || !sesion.interactiva || e.agentId) return
        if ((await leerNivel($)) !== 'todo' || (await leerPreferencia($)) === 'apagada' || (await estaSilenciado($, cwd))) return
        await decir($, t)
      } catch {
        // nada que decir
      }
    }
    for await (const c of next(e)) {
      yield c
      if (c.kind === 'text') texto += c.text
      else if (c.kind === 'tool' || c.kind === 'stop') await leer()
    }
    await leer()
  })

  // después de /clear la conversación cambia de id: lo que digas tiene que ir a la nueva
  on('classic.SessionStart', async ($, e, next) => {
    try {
      if (sesion.interactiva && e.source === 'clear' && (await leerMicrofono($)) === 'prendido') await marcarActiva($, e.session_id)
    } catch {
      // sigue como estaba
    }
    return next(e)
  })

  on('classic.Notification', async ($, e, next) => {
    try {
      const frase = AVISOS[e.notification_type]
      if (sesion.interactiva && frase && !e.agent_id && !(await estaSilenciado($, e.cwd)) && (await leerPreferencia($)) === 'prendida') await decir($, frase)
    } catch {
      // nada que decir
    }
    return next(e)
  })

  on('command.run', { command: 'voz' }, async ($, e) => {
    const opcion = (e.args ?? '').trim().toLowerCase()
    const aqui = cwd ?? ''
    switch (opcion) {
      case 'silencio':
      case 'silenciar':
      case 'callar':
        return { text: `Listo: ${nombre(await silenciar($, aqui))} queda callado. Para que vuelva a hablar: /voz activar.` }
      case 'activar':
      case 'hablar':
        return { text: `Listo: ${nombre(await activar($, aqui))} vuelve a hablar. ${await textoEstado($, aqui)}` }
      case 'prender':
        return { text: await textoEstado($, aqui, await prender($)) }
      case 'apagar':
        await apagar($)
        return { text: await textoEstado($, aqui) }
      case 'escuchar':
        await prenderMicrofono($)
        return { text: 'Listo: el micrófono queda escuchando. Hablá y, cuando hagas una pausa de dos segundos, lo mando como si lo hubieras escrito. Para apagarlo: /voz no-escuchar.' }
      case 'no-escuchar':
      case 'no escuchar':
        await apagarMicrofono($)
        return { text: 'Listo: el micrófono queda apagado.' }
      case 'sin-recuadro':
        await guardarSinRecuadro($, true)
        await aplicarRecuadro($, true)
        return { text: `Listo: en VS Code el botón queda sin recuadro, también después de cada actualización. ${RECARGAR} Para volver atrás: /voz con-recuadro.` }
      case 'con-recuadro':
        await guardarSinRecuadro($, false)
        await aplicarRecuadro($, false)
        return { text: `Listo: el botón vuelve a tener su recuadro. ${RECARGAR}` }
      case 'resumen':
      case 'medio':
      case 'todo':
        await elegirNivel($, opcion)
        return { text: `Listo: nivel ${opcion}, ${QUE_LEE[opcion]}.` }
      case '':
      case 'estado':
        return { text: await textoEstado($, aqui) }
      default: {
        if (opcion.startsWith('voz')) {
          const lista = await leerVoces($)
          const pedida = lista.find(v => v.value === opcion.slice(3).trim())
          if (!pedida) return { text: `Voces: ${lista.map(v => `${v.value} (${v.nombre})`).join(', ')}. Por ejemplo: /voz voz ${lista[0]?.value ?? 'daniela'}.` }
          await elegirVoz($, pedida.value)
          return { text: `Listo: habla ${pedida.nombre}. Si es la primera vez, se baja en un ratito y mientras tanto sigue la voz anterior.` }
        }
        return { text: 'Opciones de /voz: resumen, medio, todo, voz <nombre>, escuchar, no-escuchar, silencio, activar, prender, apagar, sin-recuadro, con-recuadro (sin nada, dice el estado).' }
      }
    }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    if (!sesion.enMarcha) {
      // si se dibuja el panel, hay una persona mirando: la extensión de VS Code arranca la sesión como «no
      // interactiva» (igual que claude -p), pero ahí la voz tiene que andar
      sesion.interactiva = true
      $.clock.after(0, () => {
        ponerEnMarcha($, sesion, turno)
      })
    }
    const { Box, Button, Select } = $.ui.resolve(e)
    const actual = await read($, estado)
    const elegido = await read($, nivel)
    const voz = await read($, vozElegida)
    const opcionesVoz = await read($, voces)
    const mic = await read($, microfono)
    return (
      <Box justifyContent="flex-end" gap={1}>
        <Select
          key="detalle"
          label="Detalle"
          value={elegido}
          options={NIVELES.map(n => ({ value: n, label: NOMBRE_NIVEL[n] }))}
          onSelect={async valor => {
            if (NIVELES.includes(valor as VozNivel)) await elegirNivel($, valor as VozNivel)
          }}
        />
        <Select
          key="elegir-voz"
          label="Voz"
          value={voz}
          options={opcionesVoz}
          onSelect={async valor => {
            await elegirVoz($, valor)
          }}
        />
        <Button
          key="voz"
          plain
          label={ICONO[actual]}
          onPress={async () => {
            // apagada o con error: prender (y reintentar); prendida o preparándose: apagar
            const ahora = await read($, estado)
            if (ahora === 'apagada' || ahora === 'error') await prender($)
            else await apagar($)
          }}
        />
        <Button
          key="microfono"
          plain
          label={ICONO_MICROFONO[mic]}
          dimColor={mic === 'apagado' ? true : undefined}
          onPress={async () => {
            if ((await read($, microfono)) === 'apagado') await prenderMicrofono($)
            else await apagarMicrofono($)
          }}
        />
      </Box>
    )
  })
}
