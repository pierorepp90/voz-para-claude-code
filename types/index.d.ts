export type VozEstado = 'prendida' | 'apagada' | 'preparando' | 'error'

declare module 'claude-code' {
  interface PluginState {
    voz: { estado: VozEstado }
  }
}
