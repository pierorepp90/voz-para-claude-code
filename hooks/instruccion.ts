// Lo que se le pide a Claude cuando la voz está prendida: cerrar con un comentario que la voz lee.
export const INSTRUCCION =
  'La voz está prendida: la persona va a escuchar el cierre de esta respuesta. ' +
  'Terminá la respuesta con una o dos frases en castellano, como máximo 40 palabras, dentro de un comentario al final, así: <!-- voz: … -->. ' +
  'Decí qué hiciste y en qué quedó: si pasan las pruebas, si falta algo, si necesitás que decida algo. ' +
  'Sin código, rutas, nombres de archivos o funciones, ni símbolos; escribí los nombres técnicos como se pronuncian. ' +
  'Si no hiciste nada, resumí la respuesta.'

// Nivel medio: el mismo comentario, con un cierre más completo.
export const INSTRUCCION_MEDIO =
  'La voz está prendida: la persona va a escuchar el cierre de esta respuesta. ' +
  'Terminá la respuesta con un cierre de tres a seis frases en castellano, como máximo 120 palabras, dentro de un comentario al final, así: <!-- voz: … -->. ' +
  'Contá qué hiciste, qué encontraste y en qué quedó: si pasan las pruebas, qué falta, si necesitás que decida algo. ' +
  'Sin código, rutas, nombres de archivos o funciones, ni símbolos; escribí los nombres técnicos como se pronuncian. ' +
  'Si no hiciste nada, resumí la respuesta.'

// Nivel todo: la voz lee las notas entre pasos y la respuesta entera.
export const INSTRUCCION_TODO =
  'La voz está prendida y lee todo: la persona escucha, mientras trabajás, cada nota que escribís antes de un paso, y al final la respuesta entera. ' +
  'Antes de cada paso de trabajo escribí una nota corta en castellano, una o dos frases, que diga qué vas a hacer y por qué, como se lo contarías a alguien que te escucha sin mirar la pantalla. ' +
  'Escribí la respuesta final en tono conversacional. Al leer se saltean el código, las tablas y las rutas, así que lo importante tiene que entenderse sin ellos; ' +
  'escribí los nombres técnicos como se pronuncian. No hace falta el comentario de voz al final.'
