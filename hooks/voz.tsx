// La voz de Claude Code: le pide a Claude un cierre hablado, lo dice al terminar, avisa cuando Claude espera,
// registra /voz y dibuja el botón 🔊/🔇 arriba a la derecha de la caja de escribir.
// Ningún hook molesta a Claude Code: cada uno atrapa sus errores y sigue con next(e). En sesiones no
// interactivas (claude -p, el SDK) la voz no hace nada.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { VozEstado } from '../types'
import {
  activar,
  estaSilenciado,
  guardarPreferencia,
  importarSilenciados,
  leerPreferencia,
  leerPreparacion,
  nombre,
  silenciar,
} from './datos'
import { INSTRUCCION } from './instruccion'
import { aplicarRecuadro, CADA_MS, guardarSinRecuadro, quiereSinRecuadro } from './recuadro'
import {
  apagarServicio,
  asegurarServicio,
  callar,
  decir,
  estadoServicio,
  marcarActiva,
  noArranca,
  type Resultado,
} from './servicio'
import { textoDetalle, textoParaDecir } from './texto.mjs'

type $ = EngineInterface

const estado = atom({ plugin: 'voz', key: 'estado' } as const, 'prendida' as VozEstado)

const AVISOS: Record<string, string> = {
  permission_prompt: 'Claude te pide permiso.',
  elicitation_dialog: 'Claude te hace una pregunta.',
  agent_needs_input: 'Claude te necesita.',
}

const ICONO: Record<VozEstado, string> = { prendida: '🔊', apagada: '🔇', preparando: '⏳', error: '⚠️' }

const RECARGAR = 'Recargá VS Code para verlo (Ctrl+Shift+P › Developer: Reload Window).'

/** Si la persona lo pidió, vuelve a esconder el recuadro en las hojas de VS Code que no lo tengan (actualizaciones). */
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
  if (await estadoServicio($)) return 'prendida'
  const prep = await leerPreparacion($)
  if (prep?.paso === 'error' || (await noArranca($))) return 'error'
  if (prep?.paso !== 'lista') return 'preparando'
  return 'prendida'
}

async function refrescar($: $): Promise<void> {
  try {
    const antes = await read($, estado)
    const ahora = await calcularEstado($)
    if (ahora !== antes) await update($, estado, () => ahora)
    // terminó la preparación: lanzarla ya, para que el próximo pedido la encuentre andando
    if (antes === 'preparando' && ahora === 'prendida') await asegurarServicio($)
  } catch {
    // el botón queda como estaba
  }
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
  await apagarServicio($)
}

async function textoEstado($: $, cwd: string | undefined, recien?: Resultado): Promise<string> {
  const servicio = await estadoServicio($, 500)
  const prep = await leerPreparacion($)
  const voz = servicio
    ? 'La voz está prendida'
    : recien === 'lanzada'
      ? 'La voz se está prendiendo'
      : (await leerPreferencia($)) === 'prendida' && prep?.paso === 'lista' && !(await noArranca($))
        ? 'La voz se prende con tu próximo pedido'
        : 'La voz está apagada'
  const partes = [`${voz}, y ${(await estaSilenciado($, cwd)) ? 'este proyecto está callado' : 'este proyecto habla'}.`]
  if (prep && prep.paso === 'error') partes.push(`No se pudo preparar la voz: ${prep.detalle ?? ''}. Para reintentar: /voz prender.`)
  else if (prep && prep.paso !== 'lista') partes.push(`Preparando la voz: ${prep.detalle ?? ''}`)
  else if (!servicio && (await noArranca($))) partes.push('La voz no arranca: mirá registro.txt en la carpeta de datos del plugin. Para reintentar: /voz prender.')
  if (servicio && !servicio.teclas) partes.push(SIN_TECLAS)
  return partes.join(' ')
}

export const register: Register = on => {
  let cwd: string | undefined
  let interactiva = true

  on('session.start', async ($, e, next) => {
    cwd = e.cwd
    interactiva = e.isInteractive !== false
    try {
      await $.command.register({
        name: 'voz',
        description: 'Voz de Claude: silencio, activar, prender, apagar o el estado',
        argumentHint: '[silencio | activar | prender | apagar | sin-recuadro | con-recuadro]',
        immediate: true,
      })
      if (!interactiva) return next(e)
      await importarSilenciados($)
      await refrescar($)
      $.clock.every(5000, () => {
        refrescar($).catch(() => {})
      })
      $.clock.after(0, () => {
        cuidarRecuadro($)
      })
      $.clock.every(CADA_MS, () => {
        cuidarRecuadro($)
      })
      if ((await leerPreferencia($)) === 'prendida') {
        $.clock.after(0, () => {
          asegurarServicio($).then(() => refrescar($), () => {})
        })
      }
    } catch {
      // la voz no molesta al arrancar
    }
    return next(e)
  })

  on('classic.UserPromptSubmit', async ($, e, next) => {
    const r = await next(e)
    try {
      cwd = e.cwd
      if (!interactiva || e.agent_id || (await estaSilenciado($, e.cwd)) || (await leerPreferencia($)) === 'apagada') return r
      const servicio = await asegurarServicio($)
      if (servicio === 'prendida') await marcarActiva($, e.session_id)
      if (servicio !== 'prendida' && servicio !== 'lanzada') return r
      return { ...r, additionalContext: [...(r.additionalContext ?? []), INSTRUCCION] }
    } catch {
      return r
    }
  })

  on('classic.Stop', async ($, e, next) => {
    try {
      if (interactiva && !e.agent_id && !e.stop_hook_active && !(await estaSilenciado($, e.cwd)) && (await leerPreferencia($)) === 'prendida') {
        const mensaje = e.last_assistant_message ?? ''
        const texto = textoParaDecir(mensaje)
        if (texto) await decir($, texto, { detalle: textoDetalle(mensaje), sesion: e.session_id })
      }
    } catch {
      // nada que decir
    }
    return next(e)
  })

  on('classic.Notification', async ($, e, next) => {
    try {
      const frase = AVISOS[e.notification_type]
      if (interactiva && frase && !e.agent_id && !(await estaSilenciado($, e.cwd)) && (await leerPreferencia($)) === 'prendida') await decir($, frase)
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
      case 'sin-recuadro':
        await guardarSinRecuadro($, true)
        await aplicarRecuadro($, true)
        return { text: `Listo: en VS Code el botón queda sin recuadro, también después de cada actualización. ${RECARGAR} Para volver atrás: /voz con-recuadro.` }
      case 'con-recuadro':
        await guardarSinRecuadro($, false)
        await aplicarRecuadro($, false)
        return { text: `Listo: el botón vuelve a tener su recuadro. ${RECARGAR}` }
      case '':
      case 'estado':
        return { text: await textoEstado($, aqui) }
      default:
        return { text: 'Opciones de /voz: silencio, activar, prender, apagar, sin-recuadro, con-recuadro (sin nada, dice el estado).' }
    }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const { Box, Button } = $.ui.resolve(e)
    const actual = await read($, estado)
    return (
      <Box justifyContent="flex-end">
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
      </Box>
    )
  })
}
