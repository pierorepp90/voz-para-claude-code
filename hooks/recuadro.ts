// VS Code dibuja un recuadro con «From the voz plugin» alrededor de lo que pone cada plugin, y ningún plugin
// lo puede sacar. Salvo que la persona lo quiera (/voz con-recuadro), se agrega una regla de estilo a las hojas de
// la extensión de Claude Code que esconde ese recuadro sólo para la voz. Como cada actualización de la extensión
// trae hojas nuevas, se vuelve a aplicar al arrancar y cada diez minutos.
import type { EngineInterface } from 'claude-code'

type $ = EngineInterface

const INICIO = '/* voz-sin-recuadro */'
const FIN = '/* fin voz-sin-recuadro */'
const ETIQUETA = '[aria-label="From the voz plugin"]'
const REGLA = [
  '',
  INICIO,
  `[role="group"]${ETIQUETA}{border:none!important;background:transparent!important;margin-bottom:0!important}`,
  `${ETIQUETA}>[data-engine-mark]{display:none!important}`,
  `${ETIQUETA}>[data-engine-site]{padding:0!important;margin:0!important;background:transparent!important;overflow:visible!important}`,
  // cada desplegable mide lo que su opción más larga, con el rótulo en el mismo renglón
  `${ETIQUETA} label{flex:0 0 auto!important;flex-wrap:nowrap!important}`,
  `${ETIQUETA} select{flex:0 0 auto!important;min-width:0!important;width:auto!important}`,
  FIN,
  '',
].join('\n')

export const CADA_MS = 10 * 60 * 1000
const CLAVE = 'sinRecuadro'
const EDITORES = ['.vscode', '.vscode-insiders']
const HOJAS = ['index.css', 'newLook.css']

/** De entrada sin recuadro; sólo queda si la persona lo pidió (/voz con-recuadro). */
export async function quiereSinRecuadro($: $): Promise<boolean> {
  return (await $.store.get(CLAVE)) !== false
}

export async function guardarSinRecuadro($: $, si: boolean): Promise<void> {
  await $.store.set(CLAVE, si)
}

async function casa($: $): Promise<string> {
  const windows = (await $.session.machine()).sysname.startsWith('Windows')
  return ((windows ? await $.env.get('USERPROFILE') : await $.env.get('HOME')) ?? '').replace(/\\/g, '/')
}

/** Las hojas de estilo de cada versión instalada de la extensión de Claude Code. */
async function hojas($: $): Promise<string[]> {
  const inicio = await casa($)
  if (!inicio) return []
  const todas: string[] = []
  for (const editor of EDITORES) {
    const carpeta = `${inicio}/${editor}/extensions`
    const entradas = await $.fs.list(carpeta).catch(() => [])
    for (const e of entradas) {
      if (e.kind !== 'dir' || !e.name.startsWith('anthropic.claude-code-')) continue
      for (const hoja of HOJAS) todas.push(`${carpeta}/${e.name}/webview/${hoja}`)
    }
  }
  return todas
}

function sinLaRegla(texto: string): string {
  if (texto.includes(REGLA)) return texto.replace(REGLA, '')
  const a = texto.indexOf(INICIO)
  const b = texto.indexOf(FIN)
  if (a < 0 || b < a) return texto
  return (texto.slice(0, a) + texto.slice(b + FIN.length)).replace(/\n+$/, '') + (texto.endsWith('\n') ? '\n' : '')
}

/** Agrega la regla donde falte (si) o la saca donde esté (no). Devuelve cuántas hojas cambió. */
export async function aplicarRecuadro($: $, si: boolean): Promise<number> {
  let cambiadas = 0
  for (const hoja of await hojas($)) {
    const texto = await $.fs.read(hoja).catch(() => null)
    if (texto === null) continue
    // con la regla de una versión anterior, se cambia por la de ahora
    if (si ? texto.includes(REGLA) : !texto.includes(INICIO)) continue
    try {
      await $.fs.write(hoja, si ? sinLaRegla(texto) + REGLA : sinLaRegla(texto))
      cambiadas++
    } catch {
      // una hoja que no se puede escribir queda como estaba
    }
  }
  return cambiadas
}
