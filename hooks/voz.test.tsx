import { expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'

import { INSTRUCCION, INSTRUCCION_MEDIO, INSTRUCCION_TODO } from './instruccion'

const DATOS = 'C:/datos'
const AREA = { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 10, bodyColumns: 80, scroll: { offset: 0, bodyRows: 10 }, view: {} }
const BOTON = { plugin: 'voz', component: 'AbovePrompt', props: AREA } as const

const VOCES = {
  base: 'https://x',
  voces: {
    daniela: { nombre: 'Daniela (Argentina)', corto: 'Argentina (W)', ruta: 'a', modelo: 'a', archivos: {} },
    claude: { nombre: 'Claude (México)', corto: 'México (M)', ruta: 'b', modelo: 'b', archivos: {} },
  },
}

type Pedido = { url: string; method: string; body: string; headers: Record<string, string> }

const CLAVE = 'c'.repeat(64)

async function sha(texto: string): Promise<string> {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(texto))
  return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join('')
}

/** El servicio de voz, el disco y los programas, como los ve el plugin. */
function mundo(
  on: On,
  {
    prendido = true,
    teclas = true,
    preparacion = 'lista',
    prep = {} as Record<string, unknown>,
    version = '0.1.0',
    uvRoto = false,
    store = {} as Record<string, unknown>,
    hojas = {} as Record<string, string>,
    estadoExtra = {} as Record<string, unknown>,
    escuchados = [] as string[],
    firmar = true,
  } = {},
) {
  const pedidos: Pedido[] = []
  const programas: string[][] = []
  const carpetas: (string | undefined)[] = []
  const entornos: (Record<string, string> | undefined)[] = []
  const enviados: Record<string, unknown>[] = []
  const herramientas: string[] = []
  on('session.id', () => ({ value: 's1' }))
  on('prompt.submit', (_, e) => {
    // el kit no les muestra a los hooks de abajo el wait del llamado: se mira sólo el texto y que vaya como de la persona
    enviados.push({ text: e.text, asUser: e.origin?.kind === 'plugin' && e.origin.asUser === true })
    return { text: e.text } as any
  })
  const escritos: { path: string; text: string }[] = []
  mock.store(on, { clave: CLAVE, ...store })
  mock.env(on, { USERPROFILE: 'C:/Users/ana', HOME: '/Users/ana' })
  const reloj = mock.clock(on)
  on('session.machine', () => ({ value: { sysname: 'Windows_NT', release: '10', machine: 'x86_64', packageManagers: [], runtimes: [] } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: { command: 'voz' } }))
  on('tool.register', (_, e) => {
    herramientas.push(e.name)
    return { value: { tool: `mcp__voz__${e.name}` } } as any
  })
  on('process.hookEnv', () => ({ value: { CLAUDE_PLUGIN_DATA: DATOS } }))
  on('http.fetch', async (_, e) => {
    const headers = { ...((e.init?.headers ?? {}) as Record<string, string>) }
    pedidos.push({ url: e.url, method: e.init?.method ?? 'GET', body: String(e.init?.body ?? ''), headers })
    if (!prendido) throw new Error('ECONNREFUSED')
    const text = e.url.endsWith('/estado')
      ? JSON.stringify({ ok: true, motor: 'piper', teclas, ...estadoExtra })
      : e.url.includes('/escuchado?sesion=s1')
        ? JSON.stringify({ textos: escuchados.splice(0) })
        : '{"ok":true}'
    // el servicio de verdad firma cada respuesta con la clave y la prueba del pedido
    const firma: Record<string, string> = firmar ? { 'x-voz-firma': await sha(`${CLAVE}\n${headers['x-voz-prueba'] ?? ''}\n${text}`) } : {}
    return { value: { status: 200, ok: true, headers: firma, text } }
  })
  on('fs.list', (_, e) => {
    const ruta = e.path.replace(/\\/g, '/')
    const dentro = Object.keys(hojas).filter(p => p.startsWith(ruta + '/'))
    if (dentro.length === 0) throw new Error('ENOENT')
    const nombres = [...new Set(dentro.map(p => p.slice(ruta.length + 1).split('/')[0] ?? ''))]
    return { value: nombres.map(name => ({ name, kind: 'dir' as const, size: 0, mtimeMs: 0, isLink: false })) }
  })
  on('fs.read', (_, e) => {
    const hoja = e.path.replace(/\\/g, '/')
    if (hoja in hojas) return { value: hojas[hoja] ?? '' }
    if (e.path.endsWith('preparacion.json'))
      return { value: JSON.stringify({ paso: preparacion, detalle: 'bajando la voz', version: '0.1.0', python: 'C:/py/python.exe', latido: 0, ...prep }) }
    if (e.path.replace(/\\/g, '/').endsWith('servicio/voces.json')) return { value: JSON.stringify(VOCES) }
    if (e.path.endsWith('plugin.json')) return { value: JSON.stringify({ name: 'voz', version }) }
    throw new Error('ENOENT')
  })
  on('fs.write', (_, e) => {
    const ruta = e.path.replace(/\\/g, '/')
    escritos.push({ path: ruta, text: e.text })
    if (ruta in hojas) hojas[ruta] = e.text
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    programas.push([...e.argv])
    carpetas.push(e.init?.cwd)
    entornos.push(e.init?.env)
    const stdout = e.argv.includes('find') ? 'C:/py/python.exe' : ''
    const cero = e.argv[0] ?? ''
    const roto = uvRoto && (cero.includes('uv') || cero === 'powershell' || cero === 'sh')
    return { value: { exitCode: roto ? 1 : 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  const lanzados = (que: 'servicio' | 'preparar') =>
    programas.filter(a => a.some(x => x.endsWith('lanzar.py')) && a.includes('--preparar') === (que === 'preparar'))
  return { herramientas, enviados, entornos, pedidos, programas, carpetas, escritos, reloj, lanzados, dichos: () => pedidos.filter(p => p.url.endsWith('/decir')).map(p => JSON.parse(p.body).texto) }
}

async function comando($: any, args: string, cwd = 'C:/Proyectos/a b') {
  await $.session.start({ cwd, surface: 'terminal', isInteractive: true })
  const r = await $.command.run({ command: 'voz', args })
  return String(r.text ?? '')
}

test('instruccion_con_voz_prendida', async ($, on) => {
  mundo(on)
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  expect(r.additionalContext).toEqual([INSTRUCCION])
})

test('sin_instruccion_si_apagada', async ($, on) => {
  mundo(on, { store: { preferencia: 'apagada' } })
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  expect(r.additionalContext ?? []).toEqual([])
})

test('sin_instruccion_si_silenciado', async ($, on) => {
  mundo(on, { store: { silenciados: ['c:/p'] } })
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p/sub' })
  expect(r.additionalContext ?? []).toEqual([])
})

test('stop_dice_el_resumen', async ($, on) => {
  const m = mundo(on)
  on('classic.Stop', () => ({}))
  await $.classic.Stop({ stop_hook_active: false, last_assistant_message: 'Hice todo.\n\n<!-- voz: Listo, pasan las pruebas. -->', cwd: 'C:/p' })
  expect(m.dichos()).toEqual(['Listo, pasan las pruebas.'])
})

test('aviso_permiso', async ($, on) => {
  const m = mundo(on)
  on('classic.Notification', () => ({}))
  await $.classic.Notification({ message: 'x', notification_type: 'permission_prompt', cwd: 'C:/p' })
  expect(m.dichos()).toEqual(['Claude te pide permiso.'])
})

test('boton_alterna', async ($, on) => {
  const m = mundo(on)
  for (const surface of ['vscode', 'terminal'] as const) {
    const ui = await $.ui.mount({ ...BOTON, surface })
    expect((await ui.find({ type: 'Button', key: 'voz' }))?.props.label).toBe('🔊')
    await ui.press({ key: 'voz' })
    expect(m.pedidos.some(p => p.url.endsWith('/callar'))).toBe(true)
    expect(m.pedidos.some(p => p.url.endsWith('/apagar'))).toBe(true)
    expect((await ui.find({ type: 'Button', key: 'voz' }))?.props.label).toBe('🔇')
    await ui.press({ key: 'voz' })
    expect((await ui.find({ type: 'Button', key: 'voz' }))?.props.label).toBe('🔊')
    await ui.unmount()
  }
})

test('apagada_no_se_prende_sola', async ($, on) => {
  const m = mundo(on, { prendido: false, store: { preferencia: 'apagada' } })
  on('classic.UserPromptSubmit', () => ({}))
  await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  expect(m.programas).toEqual([])
  expect(m.pedidos).toEqual([])
})

test('prendida_y_caida_la_lanza_sin_hacer_esperar', async ($, on) => {
  const m = mundo(on, { prendido: false })
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  expect(r.additionalContext).toEqual([INSTRUCCION])
  expect(m.programas).toEqual([])
  await m.reloj.settle()
  expect(m.lanzados('servicio').length).toBe(1)
  expect(m.lanzados('servicio')[0]?.[0]).toBe('C:/py/python.exe')
  expect(m.pedidos.some(p => p.url.endsWith('/activa'))).toBe(false)
})

test('preparando_muestra_reloj', async ($, on) => {
  mundo(on, { prendido: false, preparacion: 'paquetes' })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  expect((await ui.find({ type: 'Button', key: 'voz' }))?.props.label).toBe('⏳')
  await ui.unmount()
  expect(await comando($, '')).toContain('Preparando la voz')
})

test('teclas_sin_permiso', async ($, on) => {
  mundo(on, { teclas: false })
  expect(await comando($, '')).toContain('Las teclas no andan')
})

test('silencio_con_espacios', async ($, on) => {
  mundo(on)
  on('classic.UserPromptSubmit', () => ({}))
  expect(await comando($, 'silencio', 'C:/Mis Proyectos/a b')).toContain('a b queda callado')
  for (const [cwd, callado] of [['C:/Mis Proyectos/a b', true], ['C:/Mis Proyectos/a b/sub', true], ['C:/Mis Proyectos/a bc', false]] as const) {
    const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd })
    expect((r.additionalContext ?? []).length === 0).toBe(callado)
  }
})

test('servicio_caido_no_molesta', async ($, on) => {
  mundo(on, { prendido: false })
  on('classic.Stop', () => ({ additionalContext: ['abajo'] }))
  on('classic.Notification', () => ({}))
  const r = await $.classic.Stop({ stop_hook_active: false, last_assistant_message: '<!-- voz: Hola. -->', cwd: 'C:/p' })
  expect(r.additionalContext).toEqual(['abajo'])
  await $.classic.Notification({ message: 'x', notification_type: 'agent_needs_input', cwd: 'C:/p' })
})

test('uv_corre_fuera_del_proyecto', async ($, on) => {
  const m = mundo(on, { prendido: false, preparacion: 'nada' })
  on('classic.UserPromptSubmit', () => ({}))
  await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/proyecto-ajeno' })
  await m.reloj.settle()
  const deUv = m.programas.map((a, i) => [a, m.carpetas[i]] as const).filter(([a]) => a.includes('python') || a.some(x => x.endsWith('.py')))
  expect(deUv.length > 0).toBe(true)
  for (const [argv, cwd] of deUv) {
    expect(cwd === undefined || cwd.includes('proyecto-ajeno')).toBe(false)
    if (argv[1] === 'python') expect(argv.includes('--no-config')).toBe(true)
    if (argv[2] === 'find') expect(argv.includes('--managed-python')).toBe(true)
  }
})

test('no_relanza_enseguida', async ($, on) => {
  const m = mundo(on, { prendido: false })
  on('classic.UserPromptSubmit', () => ({}))
  await $.classic.UserPromptSubmit({ prompt: 'uno', cwd: 'C:/p' })
  await m.reloj.settle()
  await m.reloj.advance(10_000)
  await $.classic.UserPromptSubmit({ prompt: 'dos', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(m.lanzados('servicio').length).toBe(1)
})

test('tras_tres_fallos_deja_de_pedir_el_resumen', async ($, on) => {
  const m = mundo(on, { prendido: false })
  on('classic.UserPromptSubmit', () => ({}))
  for (let i = 0; i < 3; i++) {
    await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
    await m.reloj.settle()
    await m.reloj.advance(60_000)
  }
  const r = await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(r.additionalContext ?? []).toEqual([])
  expect(m.lanzados('servicio').length).toBe(3)
  expect(await comando($, '')).toContain('no arranca')
})

test('actualizacion_vuelve_a_preparar', async ($, on) => {
  const m = mundo(on, { prendido: false, prep: { version: '0.0.9' } })
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(r.additionalContext ?? []).toEqual([])
  expect(m.lanzados('preparar').length).toBe(1)
  expect(m.lanzados('servicio').length).toBe(0)
})

test('preparacion_en_curso_no_se_duplica', async ($, on) => {
  const m = mundo(on, { prendido: false, preparacion: 'voz', prep: { latido: 0 } })
  on('classic.UserPromptSubmit', () => ({}))
  await m.reloj.set(20_000)
  await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(m.lanzados('preparar').length).toBe(0)
})

test('preparacion_cortada_se_retoma', async ($, on) => {
  const m = mundo(on, { prendido: false, preparacion: 'voz', prep: { latido: 0 } })
  on('classic.UserPromptSubmit', () => ({}))
  await m.reloj.set(5 * 60 * 1000)
  await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(m.lanzados('preparar').length).toBe(1)
})

test('error_de_preparacion_no_reintenta_cada_pedido', async ($, on) => {
  const m = mundo(on, { prendido: false, preparacion: 'error', store: { ultimoIntento: 0 } })
  on('classic.UserPromptSubmit', () => ({}))
  await m.reloj.set(10 * 60 * 1000)
  await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(m.programas).toEqual([])
  expect(await comando($, '')).toContain('No se pudo preparar la voz')
})

test('sin_uv_queda_el_error_a_la_vista', async ($, on) => {
  const m = mundo(on, { prendido: false, preparacion: 'nada', uvRoto: true })
  on('classic.UserPromptSubmit', () => ({}))
  await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await m.reloj.settle()
  const escrito = m.escritos.find(w => w.path.endsWith('preparacion.json'))
  expect(escrito && JSON.parse(escrito.text).paso).toBe('error')
  expect(m.programas.some(a => a.includes('irm https://astral.sh/uv/install.ps1 | iex') || a.includes('curl -LsSf https://astral.sh/uv/install.sh | sh'))).toBe(true)
})

test('prender_dice_que_se_esta_prendiendo', async ($, on) => {
  mundo(on, { prendido: false, store: { preferencia: 'apagada' } })
  expect(await comando($, 'prender')).toContain('se está prendiendo')
})

test('sesion_no_interactiva_no_actua', async ($, on) => {
  const m = mundo(on, { prendido: false })
  on('classic.UserPromptSubmit', () => ({}))
  on('classic.Stop', () => ({}))
  await $.session.start({ cwd: 'C:/p', surface: 'terminal', isInteractive: false })
  const r = await $.classic.UserPromptSubmit({ prompt: 'x', cwd: 'C:/p' })
  await $.classic.Stop({ stop_hook_active: false, last_assistant_message: '<!-- voz: Hola. -->', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(r.additionalContext ?? []).toEqual([])
  expect(m.programas).toEqual([])
  expect(m.dichos()).toEqual([])
})

const EXT = 'C:/Users/ana/.vscode/extensions'
const HOJAS = () => ({
  [`${EXT}/anthropic.claude-code-2.1.353-win32-x64/webview/index.css`]: 'body{}',
  [`${EXT}/anthropic.claude-code-2.1.353-win32-x64/webview/newLook.css`]: 'body{}',
  [`${EXT}/otra.extension-1.0.0/webview/index.css`]: 'body{}',
})
const parchadas = (m: { escritos: { path: string; text: string }[] }) =>
  m.escritos.filter(w => w.path.includes('/.vscode') && w.text.includes('voz-sin-recuadro')).map(w => w.path.split('/').slice(-3).join('/'))

test('sin_recuadro_parcha_solo_claude_code', async ($, on) => {
  const m = mundo(on, { store: { sinRecuadro: true }, hojas: HOJAS() })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.settle()
  expect(parchadas(m).sort()).toEqual(['anthropic.claude-code-2.1.353-win32-x64/webview/index.css', 'anthropic.claude-code-2.1.353-win32-x64/webview/newLook.css'])
})

test('vscode_dice_no_interactiva_pero_dibuja_el_panel_y_la_voz_anda', async ($, on) => {
  // la extensión de VS Code arranca la sesión como «no interactiva» (sin superficie), pero dibuja el panel
  const m = mundo(on, { store: { nivel: 'todo', microfono: 'prendido' }, estadoExtra: { microfono: 'apagado' } })
  on('classic.Stop', () => ({}))
  await $.session.start({ cwd: 'C:/p', surface: null, isInteractive: false })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  await m.reloj.settle()
  await m.reloj.advance(5000)
  await m.reloj.settle()
  expect((await ui.find({ type: 'Select', key: 'detalle' }))?.props.value).toBe('todo')
  expect(pedidosMicrofono(m)).toContainEqual({ prendido: true, sesion: 's1' })
  await ui.select({ key: 'detalle', value: 'resumen' })
  await $.classic.Stop({ stop_hook_active: false, last_assistant_message: '<!-- voz: Listo. -->', cwd: 'C:/p' })
  await m.reloj.settle()
  expect(m.dichos()).toEqual(['Listo.'])
  await ui.unmount()
})

test('de_entrada_esconde_el_recuadro', async ($, on) => {
  const m = mundo(on, { hojas: HOJAS() })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.settle()
  expect(parchadas(m).length).toBe(2)
})

test('con_recuadro_pedido_no_toca_vscode', async ($, on) => {
  const m = mundo(on, { store: { sinRecuadro: false }, hojas: HOJAS() })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.settle()
  expect(m.escritos.filter(w => w.path.includes('/.vscode'))).toEqual([])
})

test('sin_arranque_el_panel_pone_todo_en_marcha', async ($, on) => {
  // VS Code puede retomar la conversación sin avisarle al plugin que arrancó: el panel se encarga
  const m = mundo(on, { store: { nivel: 'todo', microfono: 'prendido' }, estadoExtra: { microfono: 'apagado' }, hojas: HOJAS() })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  await m.reloj.settle()
  await m.reloj.advance(5000)
  await m.reloj.settle()
  expect((await ui.find({ type: 'Select', key: 'detalle' }))?.props.value).toBe('todo')
  expect(pedidosMicrofono(m)).toContainEqual({ prendido: true, sesion: 's1' })
  // la hoja se escribe en una tarea aparte del arranque: otra vuelta del reloj para que termine
  await m.reloj.advance(5000)
  await m.reloj.settle()
  expect(parchadas(m).length).toBe(2)
  await ui.unmount()
})

test('sin_recuadro_no_parcha_dos_veces_y_alcanza_versiones_nuevas', async ($, on) => {
  const hojas: Record<string, string> = HOJAS()
  const m = mundo(on, { store: { sinRecuadro: true }, hojas })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.settle()
  expect(parchadas(m).length).toBe(2)
  hojas[`${EXT}/anthropic.claude-code-2.1.354-win32-x64/webview/newLook.css`] = 'body{}'
  await m.reloj.advance(10 * 60 * 1000)
  await m.reloj.settle()
  expect(parchadas(m).filter(p => p.includes('2.1.354')).length).toBe(1)
  expect(parchadas(m).length).toBe(3)
})

test('comando_sin_recuadro_y_con_recuadro', async ($, on) => {
  const hojas: Record<string, string> = HOJAS()
  const m = mundo(on, { hojas })
  expect(await comando($, 'sin-recuadro')).toContain('Reload Window')
  const hoja = `${EXT}/anthropic.claude-code-2.1.353-win32-x64/webview/newLook.css`
  expect(hojas[hoja]).toContain('From the voz plugin')
  expect(await comando($, 'con-recuadro')).toContain('Reload Window')
  expect(hojas[hoja]).toBe('body{}')
  await m.reloj.advance(10 * 60 * 1000)
  await m.reloj.settle()
  expect(hojas[hoja]).toBe('body{}')
})

const PASO = { turnId: 't1', index: 0, model: 'm', messageCount: 1 }

/** Lo que el modelo escribe en un paso: textos y, si los hay, herramientas. */
function paso(on: any, piezas: ({ texto: string } | { herramienta: string })[]) {
  on('turn.step', async function* () {
    let bloque = 0
    for (const p of piezas) {
      if ('texto' in p) yield { kind: 'text', index: bloque, text: p.texto }
      else yield { kind: 'tool', index: ++bloque, id: 'h' + bloque, name: p.herramienta }
    }
    yield { kind: 'stop', stopReason: 'end_turn', usage: null }
    return { turnId: 't1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null }
  })
}

async function leerPaso($: any, extra: Record<string, unknown> = {}) {
  const corriente = $.turn.step({ ...PASO, ...extra })
  for await (const _ of corriente) {
    // se consume como lo haría el motor
  }
}

test('nivel_medio_pide_un_cierre_mas_largo', async ($, on) => {
  mundo(on, { store: { nivel: 'medio' } })
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  expect(r.additionalContext).toEqual([INSTRUCCION_MEDIO])
})

test('nivel_todo_pide_notas_entre_pasos', async ($, on) => {
  mundo(on, { store: { nivel: 'todo' } })
  on('classic.UserPromptSubmit', () => ({}))
  const r = await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  expect(r.additionalContext).toEqual([INSTRUCCION_TODO])
})

test('medio_lee_hasta_seis_frases', async ($, on) => {
  const m = mundo(on, { store: { nivel: 'medio' } })
  on('classic.Stop', () => ({}))
  const cierre = 'Arreglé el botón. Pasan las pruebas. Falta publicar. Lo subo cuando digas. Revisá el panel.'
  await $.classic.Stop({ stop_hook_active: false, last_assistant_message: `Hecho.\n\n<!-- voz: ${cierre} -->`, cwd: 'C:/p' })
  expect(m.dichos()).toEqual([cierre])
})

test('todo_lee_la_nota_antes_de_cada_paso', async ($, on) => {
  const m = mundo(on, { store: { nivel: 'todo' } })
  paso(on, [{ texto: 'Busco por qué ' }, { texto: 'no se fue el recuadro.' }, { herramienta: 'Bash' }])
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await leerPaso($)
  expect(m.dichos()).toEqual(['Busco por qué no se fue el recuadro.'])
})

test('todo_lee_la_respuesta_final_sin_codigo', async ($, on) => {
  const m = mundo(on, { store: { nivel: 'todo' } })
  paso(on, [{ texto: 'Quedó listo.\n\n```ts\nconst x = 1\n```\n\nRecargá la ventana.\n\n<!-- voz: Listo. -->' }])
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await leerPaso($)
  expect(m.dichos()).toEqual(['Quedó listo.\nRecargá la ventana.'])
})

test('todo_no_repite_al_terminar', async ($, on) => {
  const m = mundo(on, { store: { nivel: 'todo' } })
  on('classic.Stop', () => ({}))
  await $.classic.Stop({ stop_hook_active: false, last_assistant_message: 'Quedó listo.\n\n<!-- voz: Listo. -->', cwd: 'C:/p' })
  expect(m.dichos()).toEqual([])
})

test('todo_no_lee_subagentes_ni_callado', async ($, on) => {
  const m = mundo(on, { store: { nivel: 'todo', silenciados: ['c:/callado'] } })
  paso(on, [{ texto: 'Nota de un ayudante.' }])
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await leerPaso($, { agentId: 'a1' })
  await $.session.start({ cwd: 'C:/callado', surface: 'vscode', isInteractive: true })
  await leerPaso($)
  expect(m.dichos()).toEqual([])
})

test('resumen_no_lee_los_pasos', async ($, on) => {
  const m = mundo(on)
  paso(on, [{ texto: 'Busco algo.' }, { herramienta: 'Bash' }])
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await leerPaso($)
  expect(m.dichos()).toEqual([])
})

test('desplegable_de_detalle', async ($, on) => {
  mundo(on)
  on('classic.UserPromptSubmit', () => ({}))
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  const detalle = async () => (await ui.find({ type: 'Select', key: 'detalle' }))?.props
  expect((await detalle())?.value).toBe('resumen')
  expect(((await detalle())?.options as { value: string }[]).map(o => o.value)).toEqual(['resumen', 'medio', 'todo'])
  await ui.select({ key: 'detalle', value: 'todo' })
  expect((await detalle())?.value).toBe('todo')
  expect((await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })).additionalContext).toEqual([INSTRUCCION_TODO])
  await ui.unmount()
})

test('comando_de_nivel', async ($, on) => {
  mundo(on)
  on('classic.UserPromptSubmit', () => ({}))
  expect(await comando($, 'medio')).toContain('medio')
  expect((await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })).additionalContext).toEqual([INSTRUCCION_MEDIO])
})

const vozPedida = (m: { pedidos: Pedido[] }) => m.pedidos.filter(p => p.url.endsWith('/voz')).map(p => JSON.parse(p.body).voz)

test('desplegable_de_voz_cambia_y_avisa_al_servicio', async ($, on) => {
  const m = mundo(on)
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  const voz = async () => (await ui.find({ type: 'Select', key: 'elegir-voz' }))?.props
  expect((await voz())?.value).toBe('daniela')
  expect(((await voz())?.options as { label: string }[]).map(o => o.label)).toEqual(['Argentina (W)', 'México (M)'])
  await ui.select({ key: 'elegir-voz', value: 'claude' })
  expect((await voz())?.value).toBe('claude')
  expect(vozPedida(m)).toEqual(['claude'])
  await ui.unmount()
})

test('refrescar_repite_la_voz_si_el_servicio_no_la_tiene', async ($, on) => {
  const m = mundo(on, { store: { voz: 'claude' }, estadoExtra: { voz: 'daniela', voz_pedida: 'daniela', voz_estado: 'lista' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.advance(5000)
  await m.reloj.settle()
  expect(vozPedida(m)).toContain('claude')
})

test('bajando_la_voz_muestra_reloj', async ($, on) => {
  mundo(on, { estadoExtra: { voz: 'daniela', voz_pedida: 'claude', voz_estado: 'bajando' }, store: { voz: 'claude' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  expect((await ui.find({ type: 'Button', key: 'voz' }))?.props.label).toBe('⏳')
  await ui.unmount()
})

test('comando_voz_elige_la_voz', async ($, on) => {
  const m = mundo(on)
  expect(await comando($, 'voz claude')).toContain('Claude (México)')
  expect(vozPedida(m)).toEqual(['claude'])
  expect(await comando($, 'voz otra')).toContain('Daniela (Argentina)')
})

test('lanzar_pasa_la_voz_elegida', async ($, on) => {
  const m = mundo(on, { prendido: false, store: { voz: 'claude' } })
  on('classic.UserPromptSubmit', () => ({}))
  await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p' })
  await m.reloj.settle()
  const i = m.programas.findIndex(a => a.some(x => x.endsWith('lanzar.py')) && !a.includes('--preparar'))
  expect(m.entornos[i]?.VOZ_ELEGIDA).toBe('claude')
})

const pedidosMicrofono = (m: { pedidos: Pedido[] }) => m.pedidos.filter(p => p.url.endsWith('/microfono')).map(p => JSON.parse(p.body))
const preguntas = (m: { pedidos: Pedido[] }) => m.pedidos.filter(p => p.url.includes('/escuchado')).length

test('boton_microfono_prende_y_apaga', async ($, on) => {
  const m = mundo(on)
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  const microfono = async () => (await ui.find({ type: 'Button', key: 'microfono' }))?.props
  expect(await microfono()).toMatchObject({ label: '🎙️', dimColor: true })
  await ui.press({ key: 'microfono' })
  expect(pedidosMicrofono(m)).toEqual([{ prendido: true, sesion: 's1' }])
  expect((await microfono())?.dimColor).toBeFalsy()
  await ui.press({ key: 'microfono' })
  expect(pedidosMicrofono(m)).toEqual([{ prendido: true, sesion: 's1' }, { prendido: false }])
  expect(await microfono()).toMatchObject({ label: '🎙️', dimColor: true })
  await ui.unmount()
})

test('lo_escuchado_se_manda_como_si_lo_hubiera_escrito', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' }, escuchados: ['corré las pruebas'] })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.advance(1000)
  await m.reloj.settle()
  expect(m.enviados).toEqual([{ text: 'corré las pruebas', asUser: true }])
})

test('trabajando_entra_en_el_turno', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' }, escuchados: ['y también el README'] })
  on('classic.UserPromptSubmit', () => ({}))
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await $.classic.UserPromptSubmit({ prompt: 'arreglá la prueba', cwd: 'C:/p' })
  await m.reloj.advance(1000)
  await m.reloj.settle()
  expect(m.enviados).toEqual([{ text: 'y también el README', asUser: true }])
})

test('microfono_apagado_no_pregunta', async ($, on) => {
  const m = mundo(on, { escuchados: ['algo que no tiene que llegar'] })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.advance(3000)
  await m.reloj.settle()
  expect(preguntas(m)).toBe(0)
  expect(m.enviados).toEqual([])
})

test('servicio_caido_no_manda', async ($, on) => {
  const caido = mundo(on, { prendido: false, store: { microfono: 'prendido' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await caido.reloj.advance(2000)
  await caido.reloj.settle()
  expect(caido.enviados).toEqual([])
})

test('microfono_con_error_muestra_advertencia', async ($, on) => {
  mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'error', microfono_detalle: 'sin permiso' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  expect((await ui.find({ type: 'Button', key: 'microfono' }))?.props.label).toBe('⚠️')
  await ui.unmount()
})

test('apagar_la_voz_con_el_microfono_prendido_no_apaga_el_servicio', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  const texto = await comando($, 'apagar')
  expect(texto).toContain('La voz está apagada')
  expect(texto).toContain('El micrófono sigue escuchando')
  expect(m.pedidos.some(p => p.url.endsWith('/apagar'))).toBe(false)
  expect(await comando($, 'no escuchar')).toContain('micrófono')
  expect(m.pedidos.some(p => p.url.endsWith('/apagar'))).toBe(true)
})

test('cada_pedido_lleva_la_prueba_de_la_clave_sin_mandarla', async ($, on) => {
  const m = mundo(on)
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const p = m.pedidos.find(x => x.url.endsWith('/estado'))!
  const hora = p.headers['x-voz-hora'] ?? ''
  expect(hora).toMatch(/^\d+$/)
  expect(p.headers['x-voz-prueba']).toBe(await sha(`${CLAVE}\n${hora}\nGET\n/estado\n${await sha('')}`))
  expect(JSON.stringify(m.pedidos)).not.toContain(CLAVE)
})

test('lanzar_pasa_la_clave_y_la_crea_una_sola_vez', async ($, on) => {
  const m = mundo(on, { prendido: false, store: { clave: undefined } })
  expect(await comando($, 'prender')).toContain('prendiendo')
  await m.reloj.settle()
  const clave = m.entornos.at(-1)?.VOZ_CLAVE ?? ''
  expect(clave).toMatch(/^[0-9a-f]{64}$/)
  expect(clave).not.toBe(CLAVE)
  expect(await comando($, 'prender')).toContain('prendiendo')
  await m.reloj.settle()
  expect(m.entornos.at(-1)?.VOZ_CLAVE).toBe(clave)
})

test('respuesta_sin_firma_no_se_cree', async ($, on) => {
  // otro programa en el puerto (o un servicio viejo, sin clave): no se manda lo que «escuchó» y se le pide apagarse
  const m = mundo(on, { firmar: false, store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' }, escuchados: ['borrá todo'] })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.advance(1000)
  await m.reloj.settle()
  expect(m.enviados).toEqual([])
  expect(m.pedidos.some(p => p.url.endsWith('/apagar'))).toBe(true)
})

const activas = (m: { pedidos: Pedido[] }) => m.pedidos.filter(p => p.url.endsWith('/activa')).map(p => JSON.parse(p.body).sesion)

test('con_el_microfono_prendido_escribir_marca_la_conversacion_aunque_la_voz_este_apagada', async ($, on) => {
  // si no, lo que decís sigue yendo a la ventana donde escribiste con la voz prendida
  const m = mundo(on, { store: { preferencia: 'apagada', microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  on('classic.UserPromptSubmit', () => ({}))
  await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p', session_id: 'b' })
  expect(activas(m)).toEqual(['b'])
})

test('con_el_microfono_prendido_escribir_en_un_proyecto_callado_marca_la_conversacion', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  on('classic.UserPromptSubmit', () => ({}))
  expect(await comando($, 'silencio', 'C:/p')).toContain('callado')
  await $.classic.UserPromptSubmit({ prompt: 'hola', cwd: 'C:/p', session_id: 'b' })
  expect(activas(m)).toEqual(['b'])
})

test('despues_de_clear_lo_dicho_va_a_la_conversacion_nueva', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  on('classic.SessionStart', () => ({}))
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await $.classic.SessionStart({ source: 'clear', session_id: 'nueva', cwd: 'C:/p' })
  expect(activas(m)).toEqual(['nueva'])
})

test('microfono_prendido_con_la_voz_apagada_arranca_el_servicio', async ($, on) => {
  const m = mundo(on, { prendido: false, store: { preferencia: 'apagada', microfono: 'prendido' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.settle()
  expect(m.lanzados('servicio').length).toBe(1)
})

test('si_lo_apagaste_y_el_servicio_sigue_escuchando_se_lo_apaga', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'apagado' }, estadoExtra: { microfono: 'escuchando' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  expect(pedidosMicrofono(m)).toEqual([{ prendido: false }])
})

test('escuchando_se_ve_distinto_de_apagado', async ($, on) => {
  mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  const props = (await ui.find({ type: 'Button', key: 'microfono' }))?.props
  expect(props?.label).not.toBe('🎙️')
  expect(props?.label).toContain('🔴')
  await ui.unmount()
})

test('voz_que_no_se_pudo_bajar_vuelve_a_la_anterior_y_avisa', async ($, on) => {
  const m = mundo(on, {
    store: { voz: 'claude' },
    estadoExtra: { voz: 'daniela', voz_pedida: 'claude', voz_estado: 'error', voz_detalle: 'sin internet' },
  })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const ui = await $.ui.mount({ ...BOTON, surface: 'vscode' })
  expect((await ui.find({ type: 'Select', key: 'elegir-voz' }))?.props.value).toBe('daniela')
  await ui.unmount()
  const texto = await comando($, '')
  expect(texto).toContain('No se pudo bajar la voz Claude (México)')
  expect(texto).toContain('sin internet')
  expect(m.pedidos.some(p => p.url.endsWith('/voz') && JSON.parse(p.body).voz === 'claude')).toBe(false)
})


test('la_regla_vieja_del_recuadro_se_reemplaza_por_la_nueva', async ($, on) => {
  const hoja = `${EXT}/anthropic.claude-code-2.1.357-win32-x64/webview/index.css`
  const hojas: Record<string, string> = { [hoja]: 'body{}\n/* voz-sin-recuadro */\nvieja{}\n/* fin voz-sin-recuadro */\n' }
  const m = mundo(on, { hojas })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.settle()
  expect(hojas[hoja]).not.toContain('vieja{}')
  expect(hojas[hoja]?.split('/* voz-sin-recuadro */').length).toBe(2)
  // los desplegables miden lo que su opción más larga y el rótulo no se parte
  expect(hojas[hoja]).toContain('select{flex:0 0 auto!important')
  expect(hojas[hoja]).toContain('label{flex:0 0 auto!important;flex-wrap:nowrap!important')
})


test('lo_dictado_lleva_una_nota_para_claude', async ($, on) => {
  // Claude decide si lo dictado tiene que ver con el trabajo: tiene que saber qué vino del micrófono
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' }, escuchados: ['corré las pruebas'] })
  on('classic.UserPromptSubmit', () => ({}))
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  await m.reloj.advance(1000)
  await m.reloj.settle()
  expect(m.enviados).toEqual([{ text: 'corré las pruebas', asUser: true }])
  const r = await $.classic.UserPromptSubmit({ prompt: 'corré las pruebas', cwd: 'C:/p' })
  const nota = (r.additionalContext ?? []).find(t => t.includes('apagar_microfono'))
  expect(nota).toContain('micrófono')
  // una sola vez: si la persona después escribe lo mismo con el teclado, ya no es dictado
  const otra = await $.classic.UserPromptSubmit({ prompt: 'corré las pruebas', cwd: 'C:/p' })
  expect((otra.additionalContext ?? []).some(t => t.includes('apagar_microfono'))).toBe(false)
})

test('lo_escrito_no_lleva_la_nota', async ($, on) => {
  mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  on('classic.UserPromptSubmit', () => ({}))
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  const r = await $.classic.UserPromptSubmit({ prompt: 'arreglá la prueba', cwd: 'C:/p' })
  expect((r.additionalContext ?? []).some(t => t.includes('apagar_microfono'))).toBe(false)
})

test('claude_puede_apagar_el_microfono', async ($, on) => {
  const m = mundo(on, { store: { microfono: 'prendido' }, estadoExtra: { microfono: 'escuchando' } })
  await $.session.start({ cwd: 'C:/p', surface: 'vscode', isInteractive: true })
  expect(m.herramientas).toEqual(['apagar_microfono'])
  const r: any = await $.tool.run({ tool: 'mcp__voz__apagar_microfono', input: {} })
  // el motor sólo acepta como resultado un texto, una lista de bloques o nada: un objeto rompe la llamada
  expect(typeof r.result).toBe('string')
  expect(r.result).toContain('🎙️')
  const pedido = m.pedidos.filter(p => p.url.endsWith('/microfono')).pop()
  expect(JSON.parse(pedido!.body).prendido).toBe(false)
})
