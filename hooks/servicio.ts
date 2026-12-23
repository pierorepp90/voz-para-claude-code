// El servicio de voz local (Python, en 127.0.0.1:17890): hablarle, prenderlo y prepararlo.
// Nada de esto lanza errores ni hace esperar a Claude: lo que tarda (lanzar, preparar) corre aparte, en un
// $.clock.after(0), y el servicio y la preparación quedan desacoplados de Claude Code (lanzar.py).
import type { EngineInterface } from 'claude-code'

import { carpetaDatos, leerClave, leerPreparacion, leerVoz, type Preparacion } from './datos'

type $ = EngineInterface

export const URL_VOZ = 'http://127.0.0.1:17890'
const ESPERA_RELANZAR_MS = 30_000 // el servicio tarda unos segundos en cargar a Daniela
const MAX_FALLOS = 3 // lanzamientos seguidos sin que responda: deja de intentar hasta /voz prender
const LATIDO_VIEJO_S = 60 // preparar.py renueva el latido cada 15 s
const ESPERA_TRAS_ERROR_MS = 60 * 60 * 1000 // una preparación fallida se reintenta como mucho una vez por hora
const CANDADO_MS = 10 * 60 * 1000 // sólo cubre buscar o instalar uv y Python; preparar.py lleva su latido

export type EstadoServicio = {
  ok: boolean
  teclas: boolean
  voz?: string
  vozPedida?: string
  vozEstado?: string
  vozDetalle?: string
  microfono?: string
  microfonoDetalle?: string
}
export type Resultado = 'prendida' | 'lanzada' | 'preparando' | 'error'

async function sha(texto: string): Promise<string> {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(texto))
  return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join('')
}

type Respuesta = { text: string; firmada: boolean }

/** Un pedido al servicio con la prueba de que conocemos la clave (sin mandarla); dice si la respuesta vino
 *  firmada por el servicio de verdad. */
async function pedirFirmado($: $, ruta: string, cuerpo: object | undefined, ms: number): Promise<Respuesta | null> {
  try {
    const clave = await leerClave($)
    const metodo = cuerpo === undefined ? 'GET' : 'POST'
    const body = cuerpo === undefined ? '' : JSON.stringify(cuerpo)
    const hora = String(Math.round(await $.clock.now()))
    const prueba = await sha(`${clave}\n${hora}\n${metodo}\n${ruta}\n${await sha(body)}`)
    const headers: Record<string, string> = { 'x-voz-hora': hora, 'x-voz-prueba': prueba }
    const r = await $.http.fetch(`${URL_VOZ}${ruta}`, metodo === 'GET'
      ? { headers, timeoutMs: ms }
      : { method: 'POST', headers: { ...headers, 'content-type': 'application/json; charset=utf-8' }, body, timeoutMs: ms })
    if (!r.ok) return null
    const recibida = Object.entries(r.headers ?? {}).find(([k]) => k.toLowerCase() === 'x-voz-firma')?.[1]
    return { text: r.text, firmada: recibida === (await sha(`${clave}\n${prueba}\n${r.text}`)) }
  } catch {
    return null // apagado o colgado: no pasa nada
  }
}

async function pedir($: $, ruta: string, cuerpo?: object, ms = 500): Promise<string | null> {
  return (await pedirFirmado($, ruta, cuerpo, ms))?.text ?? null
}

/** Un servicio que contesta sin firmar es uno viejo (de antes de la clave) u otro programa en el puerto: se le
 *  pide que se apague, como mucho una vez por minuto, para que arranque el nuestro. */
async function apagarSinFirma($: $): Promise<void> {
  const ahora = await $.clock.now()
  if (ahora - Number((await $.store.get('apagueSinFirma')) ?? -Infinity) < 60_000) return
  await $.store.set('apagueSinFirma', ahora)
  await pedir($, '/apagar', {}, 500)
}

export async function estadoServicio($: $, ms = 300): Promise<EstadoServicio | null> {
  const r = await pedirFirmado($, '/estado', undefined, ms)
  if (r === null) return null
  if (!r.firmada) {
    await apagarSinFirma($)
    return null
  }
  try {
    const v = JSON.parse(r.text)
    return {
      ok: true,
      teclas: v.teclas !== false,
      voz: typeof v.voz === 'string' ? v.voz : undefined,
      vozPedida: typeof v.voz_pedida === 'string' ? v.voz_pedida : undefined,
      vozEstado: typeof v.voz_estado === 'string' ? v.voz_estado : undefined,
      vozDetalle: typeof v.voz_detalle === 'string' ? v.voz_detalle : undefined,
      microfono: typeof v.microfono === 'string' ? v.microfono : undefined,
      microfonoDetalle: typeof v.microfono_detalle === 'string' ? v.microfono_detalle : undefined,
    }
  } catch {
    return { ok: true, teclas: true }
  }
}

export async function estaPrendida($: $, ms = 300): Promise<boolean> {
  return (await estadoServicio($, ms)) !== null
}

/** Pide al servicio que pase a otra voz (la baja si falta). */
export async function pedirVoz($: $, voz: string): Promise<void> {
  await pedir($, '/voz', { voz }, 1000)
}

/** Prende o apaga la escucha del servicio; al prender, esta conversación pasa a ser la activa. */
export async function pedirMicrofono($: $, prendido: boolean, sesion?: string): Promise<void> {
  await pedir($, '/microfono', prendido ? { prendido, sesion: sesion ?? '' } : { prendido }, 1000)
}

/** Lo que el servicio escuchó para esta conversación (y lo saca de su cola). */
export async function retirarEscuchado($: $, sesion: string): Promise<string[]> {
  const r = await pedirFirmado($, `/escuchado?sesion=${encodeURIComponent(sesion)}`, undefined, 500)
  if (r === null || !r.firmada) return [] // sólo lo que escuchó nuestro servicio se manda como dicho por la persona
  try {
    const v = JSON.parse(r.text)
    return Array.isArray(v.textos) ? v.textos.filter((x: unknown): x is string => typeof x === 'string' && x.trim() !== '') : []
  } catch {
    return []
  }
}

export async function decir($: $, texto: string, { detalle, sesion }: { detalle?: string; sesion?: string } = {}) {
  const cuerpo: Record<string, string> = { texto }
  if (detalle) cuerpo.detalle = detalle
  if (sesion) cuerpo.sesion = sesion
  await pedir($, '/decir', cuerpo)
}

export async function marcarActiva($: $, sesion: string | undefined) {
  if (sesion) await pedir($, '/activa', { sesion }, 300)
}

export async function callar($: $) {
  await pedir($, '/callar', {})
}

export async function apagarServicio($: $) {
  await pedir($, '/apagar', {})
}

/** Corre un programa desde la carpeta del plugin: nunca desde el proyecto abierto, que podría traer su propia configuración de uv o su Python. */
async function correr($: $, argv: string[], timeoutMs = 30000, env?: Record<string, string>): Promise<{ ok: boolean; salida: string }> {
  try {
    const r = await $.process.run(argv, env ? { timeoutMs, cwd: $.plugin.root, env } : { timeoutMs, cwd: $.plugin.root })
    return { ok: r.exitCode === 0, salida: r.stdout.trim() }
  } catch {
    return { ok: false, salida: '' }
  }
}

async function esWindows($: $): Promise<boolean> {
  return (await $.session.machine()).sysname.startsWith('Windows')
}

/** uv en el PATH o donde lo deja su instalador (~/.local/bin). */
export async function buscarUv($: $): Promise<string | null> {
  if ((await correr($, ['uv', '--version'])).ok) return 'uv'
  const windows = await esWindows($)
  const casa = (windows ? await $.env.get('USERPROFILE') : await $.env.get('HOME')) ?? ''
  const ruta = windows ? `${casa}/.local/bin/uv.exe` : `${casa}/.local/bin/uv`
  return casa && (await correr($, [ruta, '--version'])).ok ? ruta : null
}

/** Instala uv en ~/.local/bin sin tocar el PATH ni los perfiles de la persona. */
export async function instalarUv($: $): Promise<string | null> {
  const argv = (await esWindows($))
    ? ['powershell', '-NoProfile', '-ExecutionPolicy', 'ByPass', '-c', 'irm https://astral.sh/uv/install.ps1 | iex']
    : ['sh', '-c', 'curl -LsSf https://astral.sh/uv/install.sh | sh']
  await correr($, argv, 300000, { UV_NO_MODIFY_PATH: '1' })
  return buscarUv($)
}

/** El Python 3.11 de uv (firmado en Windows: el Control de aplicaciones no lo bloquea). */
export async function pythonDeUv($: $, uv: string): Promise<string | null> {
  await correr($, [uv, 'python', 'install', '--no-config', '3.11'], 600000)
  const r = await correr($, [uv, 'python', 'find', '--no-config', '--no-project', '--managed-python', '3.11'])
  return r.ok && r.salida ? r.salida : null
}

async function versionPlugin($: $): Promise<string> {
  try {
    return String(JSON.parse(String(await $.fs.read(`${$.plugin.root}/.claude-plugin/plugin.json`))).version ?? '')
  } catch {
    return ''
  }
}

async function anotarError($: $, detalle: string) {
  try {
    const datos = await carpetaDatos($)
    await $.fs.write(`${datos}/preparacion.json`, JSON.stringify({ paso: 'error', detalle, latido: (await $.clock.now()) / 1000 }))
  } catch {
    // sin carpeta de datos no hay dónde anotarlo
  }
}

/** Busca o instala uv y Python y lanza preparar.py desacoplado. Una sola a la vez. */
async function lanzarPreparacion($: $) {
  const ahora = await $.clock.now()
  const previo = await $.store.get('preparando', { isVersioned: true })
  if (typeof previo.value === 'number' && ahora - previo.value < CANDADO_MS) return
  const { isSet } = await $.store.set('preparando', ahora, { ifVersion: previo.version })
  if (!isSet) return
  await $.store.set('ultimoIntento', ahora)
  try {
    const uv = (await buscarUv($)) ?? (await instalarUv($))
    if (!uv) return await anotarError($, 'no se pudo instalar uv (hace falta internet la primera vez)')
    const python = await pythonDeUv($, uv)
    if (!python) return await anotarError($, 'uv no pudo instalar Python 3.11')
    const datos = await carpetaDatos($)
    const r = await correr($, [python, `${$.plugin.root}/servicio/lanzar.py`, '--datos', datos, '--raiz', $.plugin.root, '--preparar', uv], 15000)
    if (!r.ok) await anotarError($, 'no se pudo empezar a preparar la voz')
  } finally {
    await $.store.delete('preparando')
  }
}

async function lanzarServicio($: $, prep: Preparacion) {
  const uv = prep.python ? null : await buscarUv($)
  const python = prep.python ?? (uv && (await pythonDeUv($, uv)))
  if (!python) return
  const datos = await carpetaDatos($)
  await correr($, [python, `${$.plugin.root}/servicio/lanzar.py`, '--datos', datos, '--raiz', $.plugin.root], 15000, {
    VOZ_ELEGIDA: await leerVoz($),
    VOZ_CLAVE: await leerClave($),
  })
}

function enSegundoPlano($: $, trabajo: () => Promise<unknown>) {
  $.clock.after(0, () => {
    trabajo().catch(() => {})
  })
}

type Lanzamientos = { ultimo: number; fallos: number }

async function leerLanzamientos($: $): Promise<Lanzamientos> {
  const v = (await $.store.get('lanzamientos')) as Partial<Lanzamientos> | undefined
  return { ultimo: typeof v?.ultimo === 'number' ? v.ultimo : -Infinity, fallos: Number(v?.fallos ?? 0) }
}

/** Si el servicio no arranca después de varios intentos (lo muestra /voz). */
export async function noArranca($: $): Promise<boolean> {
  return (await leerLanzamientos($)).fallos >= MAX_FALLOS
}

/**
 * Deja la voz andando si se puede, sin hacer esperar:
 * - responde → 'prendida';
 * - falta preparar (primera vez, actualización, preparación cortada) → la prepara aparte, 'preparando';
 * - la preparación falló hace menos de una hora, o el servicio no arrancó tras varios intentos → 'error';
 * - si no, lo lanza aparte → 'lanzada' (el cierre de este pedido puede perderse).
 * `forzar` (/voz prender, el botón) reintenta aunque haya error.
 */
export async function asegurarServicio($: $, { forzar = false } = {}): Promise<Resultado> {
  if (await estaPrendida($)) {
    if ((await leerLanzamientos($)).fallos) await $.store.set('lanzamientos', { fallos: 0 })
    return 'prendida'
  }
  const ahora = await $.clock.now()
  const prep = await leerPreparacion($)
  const corriendo = prep && (prep.paso === 'paquetes' || prep.paso === 'voz') && ahora / 1000 - Number(prep.latido ?? 0) < LATIDO_VIEJO_S
  if (corriendo) return 'preparando'
  if (!prep || prep.paso !== 'lista' || (prep.version ?? '') !== (await versionPlugin($))) {
    const ultimo = Number((await $.store.get('ultimoIntento')) ?? -Infinity)
    if (prep?.paso === 'error' && !forzar && ahora - ultimo < ESPERA_TRAS_ERROR_MS) return 'error'
    enSegundoPlano($, () => lanzarPreparacion($))
    return 'preparando'
  }
  let l = await leerLanzamientos($)
  if (forzar) l = { ultimo: -Infinity, fallos: 0 }
  if (l.fallos >= MAX_FALLOS) return 'error'
  if (ahora - l.ultimo < ESPERA_RELANZAR_MS) return 'lanzada'
  await $.store.set('lanzamientos', { ultimo: ahora, fallos: l.fallos + 1 })
  enSegundoPlano($, () => lanzarServicio($, prep))
  return 'lanzada'
}
