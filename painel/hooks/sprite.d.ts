/** Lado do quadro, em pontos. */
export const LADO: number
export const PE_X: number
export const PE_Y: number
/** Quadros e quadros por segundo de cada ação. */
export const ACOES: Readonly<Record<string, { n: number; fps: number }>>
export type Aparencia = {
  /** Id da fase, como em FASES de regras.js; sem ela, adulto. */
  fase?: string
  /** Direção dos olhos, -1 a 1 em cada eixo; x positivo é a frente dele. */
  olhar?: [number, number]
  /** O que ele traz na mão na ação `presente`. */
  mimo?: string
}
/** Pontos em ABGR (0 é vazio) e a posição da mão do chicote. */
export function desenhar(acao: string, quadro?: number, aparencia?: Aparencia): { px: Uint32Array; maoX: number; maoY: number }
