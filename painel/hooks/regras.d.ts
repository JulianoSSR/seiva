import type { Memoria, Saude } from '../types'

export type Fase = { id: string; nome: string; min: number }
export type Corpo = { falhas: number; acertos: number; doenteDesde: number }
export type Olhar = [number, number]
export const FASES: readonly Fase[]
export const JEITOS: readonly string[]
export const NOME_JEITO: Readonly<Record<string, string>>
export const PRESENTES: readonly string[]
export const MS_RESFRIADO: number
export const SAO: Corpo
export const EXPLICA_SAUDE: Readonly<Record<Saude, string>>
export const SETAS: Readonly<Record<string, Olhar>>
export const PASSATEMPOS: readonly string[]
export const GOSTOS: Readonly<Record<string, Readonly<Record<string, number>>>>
export const DESVIOS: readonly string[]
export function faseDoProjeto(linhas: number): number
export function contarLinhas(saida: string): number
export function codigo(raiz: string): string
export function diaDe(ms: number): number
export function viver(
  antes: Memoria | undefined,
  agora: { linhas: number | null; commits: number | null; dia: number; sorte: number },
): { memoria: Memoria; novidade: string }
export function sentir(corpo: Corpo, tipo: 'acerto' | 'falha' | 'turno', agora: number): Corpo
export function saude(corpo: Corpo, uso: { cincoHoras?: number; contexto?: number }, agora: number): Saude
export function podeChicotear(s: { agindo: boolean; humor: string }): boolean
export function olharPara(dx: number, dy: number): Olhar
export function criarTeclado(): (tipo: string, agora: number) => { olhar?: Olhar; reacao?: string } | null
export function criarSacola(itens: readonly string[], pesos?: Readonly<Record<string, number>>, acaso?: () => number): () => string
