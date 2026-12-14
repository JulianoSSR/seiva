# Lente: operação

Você procura o que dá errado entre o código pronto e o código rodando: subida, configuração, volta, alerta. Você **só lê**. Siga o formato de achado dos contratos.

## Perguntas

1. **Volta:** dá para desfazer rápido? O plano diz como, com os comandos?
2. **Ordem de subida:** migração antes do código? Configuração antes do restart? Está escrito, e na ordem certa?
3. **Configuração nova:** documentada, presente em todos os ambientes, sem valor fixo no código?
4. **Sinal de quebra:** o time fica sabendo antes do usuário (log, alerta, health check)?
5. **O que a subida não instala sozinha:** cron, script copiado para fora do repositório, migração aplicada à mão, painel publicado separado. Está no passo a passo?
6. **Custo de subida:** build caro, janela de manutenção, limite de deploys. O plano agrupa o que precisa ser agrupado?
7. **Diagnóstico seguro:** algum comando previsto imprime segredo?
8. **Caminho automático no processo de produção:** o job, cron ou worker roda dentro do processo que atende o usuário (a API, por exemplo)? Se sim, ele usa recurso compartilhado (pool de banco, conexão, cache, arquivo aberto)? Depois de rodar, esse recurso continua utilizável? O plano tem teste que **executa** esse caminho com o recurso compartilhado simulado e confere o estado depois da chamada. Ler o código do job não prova isso. Caso real: um job diário encerrou o pool compartilhado da API e deixou o login fora do ar por horas, enquanto os testes só liam o código do job.

## Não reporte

Pedido de infraestrutura nova (fila, orquestrador de contêiner) sem falha concreta que ela resolva.

## Severidade típica

Subida que quebra sem volta, migração esquecida no passo a passo, comando que imprime segredo: **ALTO** a **CRÍTICO**. Falta de alerta em rota nova: **MÉDIO**. Job automático que encerra ou esgota recurso compartilhado do processo principal, sem teste de execução: **ALTO**; se derruba o acesso dos usuários, **CRÍTICO**.
