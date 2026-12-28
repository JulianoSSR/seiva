/** Lado do quadro, em pontos. */
export const LADO: number
export const PE_X: number
export const PE_Y: number
/** Quadros e quadros por segundo de cada ação. */
export const ACOES: Readonly<Record<string, { n: number; fps: number }>>
/** Pontos em ABGR (0 é vazio) e a posição da mão do chicote. */
export function desenhar(acao: string, quadro?: number): { px: Uint32Array; maoX: number; maoY: number }
