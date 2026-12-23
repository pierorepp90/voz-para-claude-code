// Lo que la voz recuerda: la preferencia prendida/apagada y los proyectos callados viven en $.store
// (se conservan entre sesiones y actualizaciones); la preparación la escribe preparar.py en la carpeta de datos.
import type { EngineInterface } from 'claude-code'

import type { VozNivel } from '../types'

type $ = EngineInterface

export type Preferencia = 'prendida' | 'apagada'
export type Preparacion = { paso: string; detalle?: string; version?: string; python?: string; latido?: number }

export async function carpetaDatos($: $): Promise<string> {
  return ((await $.process.hookEnv()).CLAUDE_PLUGIN_DATA ?? '').replaceAll('\\', '/')
}

export async function leerPreferencia($: $): Promise<Preferencia> {
  return (await $.store.get('preferencia')) === 'apagada' ? 'apagada' : 'prendida'
}

export async function guardarPreferencia($: $, p: Preferencia): Promise<void> {
  await $.store.set('preferencia', p)
}

export async function leerPreparacion($: $): Promise<Preparacion | null> {
  try {
    const v = JSON.parse(String(await $.fs.read(`${await carpetaDatos($)}/preparacion.json`)))
    return v && typeof v.paso === 'string' ? v : null
  } catch {
    return null
  }
}

/** Ruta comparable: barras /, sin barra final, en minúsculas (Windows y Mac no distinguen). */
export function normalizar(p: string): string {
  return p.replaceAll('\\', '/').replace(/\/+$/, '').toLowerCase()
}

/** El último segmento de una ruta, para nombrar el proyecto. */
export function nombre(p: string): string {
  return p.replaceAll('\\', '/').replace(/\/+$/, '').split('/').pop() || p
}

async function leerSilenciados($: $): Promise<string[]> {
  const v = await $.store.get('silenciados')
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []
}

export async function estaSilenciado($: $, cwd: string | undefined): Promise<boolean> {
  if (!cwd) return false
  const n = normalizar(cwd)
  return (await leerSilenciados($)).some(r => n === r || n.startsWith(r + '/'))
}

/** Raíz del repositorio git que contiene la carpeta; si no hay repositorio, la carpeta misma. */
async function raizProyecto($: $, cwd: string): Promise<string> {
  try {
    const r = await $.process.run(['git', 'rev-parse', '--show-toplevel'], { cwd, timeoutMs: 2000 })
    const raiz = r.exitCode === 0 ? r.stdout.trim() : ''
    if (raiz) return raiz.replaceAll('\\', '/')
  } catch {
    // no es un repositorio, o no hay git
  }
  return cwd.replaceAll('\\', '/')
}

/** Calla el proyecto que contiene la carpeta. Devuelve su raíz. */
export async function silenciar($: $, cwd: string): Promise<string> {
  const raiz = await raizProyecto($, cwd)
  const lista = new Set([...(await leerSilenciados($)), normalizar(raiz)])
  await $.store.set('silenciados', [...lista].sort())
  return raiz
}

/** Vuelve a hacer hablar el proyecto que contiene la carpeta. Devuelve su raíz. */
export async function activar($: $, cwd: string): Promise<string> {
  const raiz = await raizProyecto($, cwd)
  const n = normalizar(cwd)
  const r = normalizar(raiz)
  const lista = (await leerSilenciados($)).filter(x => !(n === x || n.startsWith(x + '/')) && x !== r)
  await $.store.set('silenciados', lista)
  return raiz
}

/** La primera vez, trae la lista de proyectos callados de una instalación anterior (<datos>/silenciados.json). */
export async function importarSilenciados($: $): Promise<void> {
  if ((await $.store.get('silenciados')) !== undefined) return
  try {
    const v = JSON.parse(String(await $.fs.read(`${await carpetaDatos($)}/silenciados.json`)))
    if (Array.isArray(v)) await $.store.set('silenciados', v.filter(x => typeof x === 'string').map(normalizar))
  } catch {
    // no hay instalación anterior
  }
}

/** Cuánto lee la voz: el resumen (lo de siempre), un cierre más largo, o todo. Vale para todos los proyectos. */
export async function leerNivel($: $): Promise<VozNivel> {
  const v = await $.store.get('nivel')
  return v === 'medio' || v === 'todo' ? v : 'resumen'
}

export async function guardarNivel($: $, nivel: VozNivel): Promise<void> {
  await $.store.set('nivel', nivel)
}

/** La voz elegida (un id de servicio/voces.json). Vale para todos los proyectos. */
export async function leerVoz($: $): Promise<string> {
  const v = await $.store.get('voz')
  return typeof v === 'string' && v ? v : 'daniela'
}

export async function guardarVoz($: $, voz: string): Promise<void> {
  await $.store.set('voz', voz)
}

/** Una voz: value es su id; label, el nombre corto del desplegable; nombre, el largo de los mensajes de /voz. */
export type OpcionVoz = { value: string; label: string; nombre: string }
const DANIELA: OpcionVoz = { value: 'daniela', label: 'Argentina (W)', nombre: 'Daniela (Argentina)' }

/** Las voces para el desplegable, en el orden de servicio/voces.json. */
export async function leerVoces($: $): Promise<OpcionVoz[]> {
  try {
    const m = JSON.parse(String(await $.fs.read(`${$.plugin.root}/servicio/voces.json`))) as { voces: Record<string, { nombre: string; corto?: string }> }
    const voces = Object.entries(m.voces).map(([value, v]) => ({ value, label: v.corto ?? v.nombre, nombre: v.nombre }))
    return voces.length ? voces : [DANIELA]
  } catch {
    return [DANIELA]
  }
}

/** Si la persona dejó el micrófono prendido. Vale para todos los proyectos; empieza apagado. */
export async function leerMicrofono($: $): Promise<'prendido' | 'apagado'> {
  return (await $.store.get('microfono')) === 'prendido' ? 'prendido' : 'apagado'
}

export async function guardarMicrofono($: $, valor: 'prendido' | 'apagado'): Promise<void> {
  await $.store.set('microfono', valor)
}

/** La clave que comparten el plugin y el servicio (ver servidor.py). Se crea una vez por instalación. */
export async function leerClave($: $): Promise<string> {
  const guardada = await $.store.get('clave')
  if (typeof guardada === 'string' && /^[0-9a-f]{64}$/.test(guardada)) return guardada
  const nueva = [...crypto.getRandomValues(new Uint8Array(32))].map(b => b.toString(16).padStart(2, '0')).join('')
  await $.store.set('clave', nueva)
  return nueva
}
