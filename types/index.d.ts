export type VozEstado = 'prendida' | 'apagada' | 'preparando' | 'error'
export type VozNivel = 'resumen' | 'medio' | 'todo'

declare module 'claude-code' {
  interface PluginState {
    voz: { estado: VozEstado; nivel: VozNivel; voz: string; voces: { value: string; label: string }[] }
  }
}
