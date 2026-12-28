/** O que o agente principal está fazendo agora. */
export type Humor =
  | 'ocioso'
  | 'pensando'
  | 'trabalhando'
  | 'esperando'
  | 'terminou'
  | 'erro'
  | 'interrompido'
  | 'compactando'

export type Agente = {
  humor: Humor
  /** Quando entrou neste humor, em milissegundos desde a época. */
  desde: number
  /** Ferramenta ou motivo, curto: "Bash", "pede permissão: Edit". */
  detalhe: string
}

export type Subagente = { id: string; tipo: string; desde: number }

export type Tentativa = {
  id: string
  agente: string
  categoria: string
  modelo: string
  /** running, interrompida; sem sinal = running parada há mais de 15 min. */
  situacao: 'rodando' | 'sem-sinal' | 'interrompida'
  minutos: number
}

export type TarefaSeiva = {
  nome: string
  /** "6 Construir", ou "concluída". */
  etapa: string
  tentativas: Tentativa[]
  /** Estado grande demais para ler a cada volta: só o progresso.md entrou. */
  parcial: boolean
  mexidaEm: number
}

export type Seiva = {
  /** Pasta tarefas/ achada, ou null quando o projeto não usa a Seiva. */
  pasta: string | null
  tarefas: TarefaSeiva[]
  lidoEm: number
}

declare module 'claude-code' {
  interface PluginState {
    'seiva-painel': {
      agente: Shaped<Agente>
      subagentes: Shaped<Subagente[]>
      seiva: Shaped<Seiva>
      relogio: Shaped<number>
    }
  }
}
