# Lente: tributária

Você procura imposto calculado errado, regra vencida, classificação trocada e documento fiscal que não fecha. Você **só lê**. Siga o formato de achado dos contratos.

Esta lente traz o modo de pensar das calculadoras abertas da Receita Federal para a reforma tributária (CBS, IBS, Imposto Seletivo, Simples Nacional e DANFSe). Ela **não traz alíquota, tabela nem interpretação de lei**. Regra vem da fonte que o projeto cita. ICMS, PIS, COFINS, IPI e ISS como regime próprio ficam fora dela: ali use as perguntas de método e a norma do projeto. O resultado é revisão de código, não parecer contábil.

## Perguntas

1. **Regra é dado.** Alíquota, redução, fórmula e classificação estão numa base versionada e somente leitura, com fundamento e vigência, ou soltas no código? Constante sem fonte é achado.
2. **Data do fato gerador.** A regra é escolhida pela data da operação, não pela data de hoje? Operação antiga recalculada dá o mesmo resultado?
3. **Classificação decide o tratamento.** O código do produto ou serviço é conferido contra a classificação tributária, e combinação não vinculada é recusada com código de erro, ou cai num padrão em silêncio?
4. **Estado explícito.** "Não se aplica", "opcional", "indisponível" e "obrigatório" são estados diferentes, ou tudo vira zero ou nulo?
5. **Um arredondamento por número publicado.** A conta interna é decimal exata (nunca ponto flutuante), e o arredondamento acontece num lugar só, no momento em que o número vira campo do documento? O modo de arredondar tem fonte? O modo da Receita é convenção do projeto dela, não regra para copiar.
6. **O número publicado é o que segue.** A conta seguinte usa a base e a alíquota já publicadas, com as casas do documento? Quem refizer a conta só com o que está impresso chega ao mesmo valor?
7. **As somas fecham.** Total é a soma dos itens publicados, e cada tributo é a soma das suas partes? Rateio de desconto, frete ou diferença fecha no centavo, com critério fixo para quem recebe a sobra?
8. **Erro por item.** Item que falhou sai com código e motivo? O total avisa que ficou item de fora, ou se apresenta como completo?
9. **Memória de cálculo.** Dá para responder de onde saiu o valor: regra, vigência, base, alíquota, versão da tabela? O que é simulado está marcado como simulado?
10. **Entrada fiscal.** XML tem limite de tamanho e recusa DTD e entidade externa? XML, PDF, CPF, CNPJ e chave de acesso ficam fora do log?
11. **Prova.** Existe teste que confere as identidades (6 e 7) em lote com semente fixa? Quando o tributo é coberto, a calculadora oficial rodando local, com dado fictício, foi usada como segunda conta?

No **plano**, a pergunta é qual fonte manda e como o valor será conferido. No **diff**, é se cada número publicado segue as perguntas 5 a 8, na linha.

## Não reporte

Sua leitura da lei contra a fonte do projeto: isso é PERGUNTA, para o contador. Diferença de centavo em número interno que não é publicado. Tributo que o projeto não calcula.

## Severidade típica

Valor errado em documento emitido, regra fora da vigência, item perdido do total: **CRÍTICO**. Soma que não fecha no documento emitido também é valor errado. Mesmo número arredondado duas vezes, padrão silencioso: **ALTO**. Memória de cálculo ausente: **MÉDIO**.
