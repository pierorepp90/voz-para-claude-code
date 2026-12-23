// Lo que se le pide a Claude cuando la voz está prendida: cerrar con un comentario que la voz lee.
export const INSTRUCCION =
  'La voz está prendida: la persona va a escuchar el cierre de esta respuesta. ' +
  'Terminá la respuesta con una o dos frases en castellano, como máximo 40 palabras, dentro de un comentario al final, así: <!-- voz: … -->. ' +
  'Decí qué hiciste y en qué quedó: si pasan las pruebas, si falta algo, si necesitás que decida algo. ' +
  'Sin código, rutas, nombres de archivos o funciones, ni símbolos; escribí los nombres técnicos como se pronuncian. ' +
  'Si no hiciste nada, resumí la respuesta.'
