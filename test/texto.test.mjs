import { test } from 'node:test';
import assert from 'node:assert/strict';
import { extraerResumen, respaldo, textoParaDecir, textoDetalle, textoMedio } from '../hooks/texto.mjs';

const palabras = (s) => s.trim().split(/\s+/).filter(Boolean).length;

test('extrae el comentario', () => {
  assert.equal(extraerResumen('Listo.\n\n<!-- voz: Cambié el botón. -->'), 'Cambié el botón.');
});

test('extrae el parlante', () => {
  assert.equal(extraerResumen('Listo.\n\n🔊 Cambié el botón.'), 'Cambié el botón.');
});

test('ignora la marca dentro de un bloque de código', () => {
  const m = 'Así se usa:\n\n```\n<!-- voz: ejemplo -->\n```\n\nFin.\n\n<!-- voz: real -->';
  assert.equal(extraerResumen(m), 'real');
});

test('ignora el parlante dentro de un bloque de código', () => {
  const m = '```\n🔊 ejemplo\n```';
  assert.equal(extraerResumen(m), null);
});

test('usa la última marca', () => {
  assert.equal(extraerResumen('<!-- voz: primera -->\n\nmás\n\n<!-- voz: segunda -->'), 'segunda');
});

test('sin marca da null', () => {
  assert.equal(extraerResumen('Hola, no hay nada que decir.'), null);
});

test('respaldo limpia', () => {
  const m = [
    '## Título',
    'Revisé el [enlace](https://x) y el archivo C:\\Users\\ana\\x.mjs con `codigo` ✅ y https://ejemplo.com.',
    '| a | b |',
    '|---|---|',
  ].join('\n');
  const r = respaldo(m);
  for (const prohibido of ['|', '`', 'C:\\', 'http', '#', '✅']) {
    assert.ok(!r.includes(prohibido), `no debería contener ${prohibido}: ${r}`);
  }
  assert.ok(r.includes('enlace'));
});

test('respaldo corta', () => {
  const frase = Array.from({ length: 30 }, (_, i) => `palabra${i}`).join(' ') + '.';
  const r = respaldo(`${frase} ${frase} ${frase}`);
  assert.ok(palabras(r) <= 40, `tiene ${palabras(r)} palabras`);
});

test('respaldo de sólo código da ""', () => {
  assert.equal(respaldo('```js\nconst a = 1;\n```'), '');
});

test('textoParaDecir prefiere el resumen', () => {
  assert.equal(textoParaDecir('Mucho texto acá.\n\n<!-- voz: Corto. -->'), 'Corto.');
});

test('textoParaDecir usa el respaldo sin marca', () => {
  assert.equal(textoParaDecir('Hice el cambio. Todo bien.'), 'Hice el cambio. Todo bien.');
});

test('ignora la marca dentro de código en línea', () => {
  assert.equal(extraerResumen('Para cerrar usá `<!-- voz: ejemplo -->` al final.'), null);
  assert.equal(extraerResumen('<!-- voz: real -->\n\nSe escribe `<!-- voz: x -->`.'), 'real');
});

test('el resumen marcado también se limpia y se corta', () => {
  const r = textoParaDecir('Hecho.\n<!-- voz: Cambié C:\\Users\\ana\\x.mjs y `foo()` ✅ en https://x.com. -->');
  for (const prohibido of ['C:\\', '`', 'http', '✅']) assert.ok(!r.includes(prohibido), r);
  const largo = Array.from({ length: 60 }, (_, i) => `p${i}`).join(' ');
  const corto = textoParaDecir(`<!-- voz: ${largo}. -->`);
  assert.ok(corto.split(/\s+/).length <= 40, corto);
});

test('textoDetalle lee todo, sin tope de frases', () => {
  const m = 'Uno. Dos. Tres. Cuatro. Cinco.';
  assert.equal(textoDetalle(m), 'Uno. Dos. Tres. Cuatro. Cinco.');
});

test('textoDetalle pone pausa en títulos y listas', () => {
  assert.equal(textoDetalle('## Qué cambió\n- Botón nuevo\n- Pruebas verdes\n1. Listo'), 'Qué cambió.\nBotón nuevo.\nPruebas verdes.\nListo.');
});

test('textoDetalle saltea código, tablas, enlaces y el resumen de voz', () => {
  const m = 'Edité `a.js`.\n```js\nx()\n```\n| a | b |\n|---|---|\nVer https://x.com ahora.\nListo.\n<!-- voz: Resumen. -->';
  assert.equal(textoDetalle(m), 'Edité.\nVer ahora.\nListo.');
});

test('textoDetalle corta en 1500 palabras', () => {
  const r = textoDetalle('palabra '.repeat(2000));
  assert.equal(r.split(' ').length, 1500);
  assert.ok(r.endsWith('…'));
});

test('textoDetalle vacío si sólo hay código', () => {
  assert.equal(textoDetalle('```\nx\n```'), '');
});

test('textoDetalle: una línea que termina en enlace o ruta no se pega con la siguiente', () => {
  assert.equal(textoDetalle('Lo publiqué en https://x.pages.dev\nAhora falta probar'), 'Lo publiqué en.\nAhora falta probar.');
  assert.equal(textoDetalle('Edité voz/ganchos/texto.mjs\nDespués corrí las pruebas'), 'Edité.\nDespués corrí las pruebas.');
  assert.equal(textoDetalle('Lo dejé en C:\\Users\\ana\\x.txt\nSigue andando'), 'Lo dejé en.\nSigue andando.');
});

test('textoDetalle: sin restos de puntuación', () => {
  assert.equal(textoDetalle('- `a.js`\n- `b.js`\n- Pruebas'), 'Pruebas.');
  assert.equal(textoDetalle('**Qué cambió:**\n- El gancho (`textoDetalle`) manda el detalle'), 'Qué cambió:\nEl gancho manda el detalle.');
  assert.equal(textoDetalle('Archivos:\n- `voz/x.mjs`: agrega X'), 'Archivos:\nagrega X.');
});

test('textoMedio deja hasta seis frases y corta en 120 palabras', () => {
  const siete = 'Uno. Dos. Tres. Cuatro. Cinco. Seis. Siete.';
  assert.equal(textoMedio(`Hecho.\n\n<!-- voz: ${siete} -->`), 'Uno. Dos. Tres. Cuatro. Cinco. Seis.');
  const largo = Array.from({ length: 150 }, () => 'palabra').join(' ') + '.';
  assert.equal(textoMedio(`<!-- voz: ${largo} -->`).split(' ').length, 120);
  assert.equal(textoMedio('Sin marca. Lee el texto corriente.'), 'Sin marca. Lee el texto corriente.');
});
