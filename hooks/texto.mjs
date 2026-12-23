// Qué decir en voz alta a partir de la respuesta final de Claude.

const MAX_PALABRAS = 40;
const MAX_PALABRAS_MEDIO = 120;
const MAX_PALABRAS_DETALLE = 1500;

/** Quita los bloques de código (``` o ~~~), que nunca se leen ni contienen marcas válidas. */
function sinBloques(m) {
  return m.replace(/^\s*(```|~~~)[^\n]*\n[\s\S]*?^\s*\1[^\n]*$/gm, '').replace(/^\s*(```|~~~)[\s\S]*$/m, '');
}

/** Última marca fuera de código (bloques y en línea): `<!-- voz: … -->` o un párrafo `🔊 …`. */
export function extraerResumen(mensaje) {
  const s = sinBloques(String(mensaje ?? '')).replace(/`[^`\n]*`/g, ' ');
  let mejor = null;
  for (const m of s.matchAll(/<!--\s*voz:\s*([\s\S]*?)\s*-->/g)) mejor = { i: m.index, texto: m[1] };
  for (const m of s.matchAll(/^[ \t]*🔊\uFE0F?[ \t]*(.+?)[ \t]*$/gmu)) {
    if (!mejor || m.index > mejor.i) mejor = { i: m.index, texto: m[1] };
  }
  const texto = mejor?.texto.replace(/\s+/g, ' ').trim();
  return texto ? texto : null;
}

/** Deja sólo texto corriente, sin código, rutas, enlaces ni símbolos: hasta `frases` frases y `max` palabras. */
function limpiar(texto, frases = 2, max = MAX_PALABRAS) {
  let s = sinBloques(String(texto ?? ''));
  s = s.replace(/<!--[\s\S]*?-->/g, ' ');
  s = s
    .split('\n')
    .filter((l) => !/^\s*\|/.test(l) && !/^\s*#{1,6}\s/.test(l) && !/^\s*[-*_]{3,}\s*$/.test(l))
    .join('\n');
  s = enLinea(s);
  if (!/\p{L}/u.test(s)) return '';
  return cortar(s.split(/(?<=[.!?…])\s+/).slice(0, frases).join(' '), max);
}

/** Corta en `max` palabras, terminando en «…». */
function cortar(texto, max) {
  const palabras = texto.split(' ');
  if (palabras.length <= max) return texto;
  return palabras.slice(0, max).join(' ').replace(/[,;:.]$/, '') + '…';
}

/** Reemplazos dentro de cada línea: código en línea, enlaces, URLs, rutas, emoji, marcadores y símbolos. */
function enLinea(s) {
  return s
    .replace(/`[^`]*`/g, ' ')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\bhttps?:\/\/\S+/gi, ' ')
    .replace(/\b[A-Za-z]:\\\S*/g, ' ')
    .replace(/\S*[\\/]\S*\.\w{1,5}\b\S*/g, ' ')
    .replace(/\p{Extended_Pictographic}|\uFE0F/gu, ' ')
    .replace(/^\s*(?:[-*+>]|\d+[.)])\s+/gm, '')
    .replace(/[*_~#|<>]/g, ' ')
    .replace(/\s+/g, ' ')
    .replace(/\s+([.,;:!?])/g, '$1')
    .trim();
}

/** Texto corriente de la respuesta, para cuando Claude no dejó el resumen marcado. */
export function respaldo(mensaje) {
  return limpiar(mensaje);
}

export function textoParaDecir(mensaje) {
  const resumen = extraerResumen(mensaje);
  return resumen !== null ? limpiar(resumen) : respaldo(mensaje);
}

/** El cierre del nivel medio: hasta 6 frases y 120 palabras. */
export function textoMedio(mensaje) {
  const resumen = extraerResumen(mensaje);
  return limpiar(resumen !== null ? resumen : mensaje, 6, MAX_PALABRAS_MEDIO);
}

/** La respuesta entera para leer con Ctrl+Alt+D: sin código, tablas, rutas ni el resumen de voz; títulos y puntos con pausa. */
export function textoDetalle(mensaje) {
  let s = sinBloques(String(mensaje ?? '')).replace(/<!--[\s\S]*?-->/g, ' ');
  s = s
    .split('\n')
    .filter((l) => !/^\s*\|/.test(l) && !/^\s*[-*_]{3,}\s*$/.test(l))
    .map((l) => {
      // primero se limpia la línea y después se decide la pausa: así un enlace o una ruta al final no se lleva el punto
      let t = enLinea(l.replace(/^\s*#{1,6}\s+/, '').replace(/^\s*(?:[-*+>]|\d+[.)])\s+/, ''));
      t = t.replace(/\(\s*\)/g, ' ').replace(/^[\s.,;:—–-]+/, '').trim();
      if (!/\p{L}/u.test(t)) return '';
      return /[.!?…:;,]$/.test(t) ? t : t + '.';
    })
    .filter(Boolean)
    .join('\n') // el salto de línea le marca a la voz la pausa larga
    .replace(/[ \t]+/g, ' ')
    .replace(/[ \t]+([.,;:!?])/g, '$1');
  if (!/\p{L}/u.test(s)) return '';
  return cortar(s, MAX_PALABRAS_DETALLE);
}
