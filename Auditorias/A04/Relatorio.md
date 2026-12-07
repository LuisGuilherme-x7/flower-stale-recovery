# A04 — Diagnóstico e estabilização

**Situação: aprovada.** 4/4 execuções científicas analisadas. Pendentes: nenhuma. Falhas de execução ou leitura: nenhuma. A versão está em [config.json](config.json) e o manifesto anterior em codigo_anterior.json. O snapshot anterior foi preservado fora deste pacote.

## Diagnóstico histórico

Dos 19 resultados registrados da campanha antiga, 15 atingiram 0,20 em pelo menos uma tarefa normal. A maior queda entre avaliações foi 30.60 p.p., e o maior salto absoluto na loss foi 3.049. Em uma execução, as três origens mais frequentes somaram 74.0% das contribuições. Foram registrados 25 despachos de recuperação após o corte. Isso confirma os fenômenos. Os registros não isolam causalmente o papel da taxa de aprendizado, das partições e da concorrência.

O EC01 com 0% de lentos registrou pico de 100 itens, 95 recuperadas agregadas, 25.51 versões de idade de origem e 68.87 s entre aceitação e uso. O buffer recebe normais elegíveis e candidatos aceitos. O seletor escolhe o primeiro grupo compatível na ordem de entrada, com ao menos uma normal e origens e executores distintos. Recuperadas escolhidas passam novamente pelo Recent; as demais podem continuar acumuladas. O limite da fila se aplica antes da execução da recuperação. São estruturas distintas do buffer, assim como as recuperações e treinos ainda em execução.

A formação em lote limita o consumo dos aceitos. A avaliação global suspende a coleta no servidor; sua duração consta do CSV. A ausência de registros históricos de todos os pares rejeitados impede atribuir espera a uma restrição específica. Nos testes novos, `Grupos_Compativeis.csv` conta grupos estruturalmente compatíveis no instante da formação. Sem pesos, a análise não revalida grupos não escolhidos; o laço do servidor percorre os pares ou grupos e agrega assim que encontra um grupo aprovado. O salto de versões, o tempo de treino e o tamanho das partições podem explicar obsolescência mesmo sem lentidão artificial. Não foi criado limite de capacidade nem política nova.

## Correções e protocolo

Foram desabilitados classificação e SGD adaptativos por padrão. Treino normal e recuperação da A04 usam SGD fixo com taxa 0,01 e momentum 0,0. Os caminhos de reprodução adaptativa e o FedAvg convencional foram mantidos. Os parâmetros de Recent, obsolescência e recuperação são os da matriz. A campanha anterior estava inativa e foi preservada. Passaram 20 testes unitários, incluindo coleta de drenagem e quorum 4 com origens e executores distintos.

A janela começa antes da avaliação da versão zero. A última agregação antecede sua avaliação final. A janela termina depois dessa avaliação. A drenagem coleta exclusivamente tarefas já despachadas. Custos medidos após o corte e tarefas sem custo reportado são registrados separadamente. Pendências não são descartes. Os passos observados pelo servidor incluem apenas a telemetria já disponível no respectivo instante; não há estimativa de passos sem resposta.

A formação mede o intervalo do fim da avaliação anterior até a escolha do grupo, e tempo por agregação divide a janela completa pelo número de versões produzidas. Vazão de contribuições e de agregações é separada. O trecho final usa avaliações entre 64 e 80 contribuições inclusive. O DP nesse trecho mede variação temporal de uma semente. A validação local agregada de todos os clientes não está disponível nesta campanha. Não selecionamos hiperparâmetros com a curva de teste.

## Resultados da matriz

| Teste | q | Contrib. | Acurácia (%) | Final 64–80 média ± DP temporal (p.p.) | Loss | Tempo (s) | MRT (s) | Passos | Desperdício (%) | Recuperadas | Pico do buffer | Origens | Top 3 (%) | Obsoletas (%) | Erros |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T01 | 2 | 80 | 16.97 | 19.52 ± 1.66 | 2.655 | 157.70 | 0.07 | 22037 | 81.53 | 0 | 2 | 7 | 75.00 | 77.25 | N/A |
| T02 | 2 | 80 | 19.02 | 19.08 ± 2.38 | 2.347 | 175.09 | 2.16 | 22054 | 74.98 | 4 | 9 | 12 | 63.75 | 77.11 | N/A |
| T03 | 4 | 80 | 19.59 | 14.90 ± 3.64 | 2.271 | 97.09 | 0.33 | 11563 | 58.54 | 0 | 3 | 10 | 37.50 | 56.76 | N/A |
| T04 | 4 | 80 | 16.51 | 15.42 ± 0.77 | 2.373 | 91.59 | 2.03 | 11390 | 51.59 | 5 | 4 | 13 | 37.50 | 54.07 | N/A |

[Resumo e custos](Dados/Resumo.csv) · [Participação por cliente](Dados/Participacoes.csv) · Grupos compatíveis · [Histórico](Dados/Diagnostico_Historico.csv)

As comparações no eixo tempo e trabalho são recortadas ao intervalo comum observado. Foram preservadas as curvas observadas em degraus e os estilos foram distinguidos sem deslocamentos. Sobreposição registra distâncias entre as curvas e proximidade em 101 pontos da interseção. A meta comum de 40% aparece no resumo, sem custo imputado para quem não a atinge.

![Acuracia Contribuicoes](Selecionados/Acuracia_Contribuicoes.png)

Compara a aprendizagem após o mesmo número de contribuições.

![Acuracia Trabalho](Selecionados/Acuracia_Trabalho.png)

Compara a aprendizagem em função de passos observados em suporte comum.

![Desperdicio](Selecionados/Desperdicio.png)

Mostra a parcela do trabalho definitivamente descartada.

![Participacoes](Selecionados/Participacoes.png)

Mostra a concentração sem confundir executor e origem.

## Decisão

Quorum 4 dominou operacionalmente nas duas políticas. A regra conservadora exige que o quorum escolhido não piore tempo, obsolescência, concentração top 3 ou proporção desperdiçada e melhore ao menos uma dessas medidas dentro de cada política. Esse critério evita desempatar com acurácia de teste. A A04 mede uma semente e 80 contribuições, sem inferência entre sementes.

### Leitura do compromisso

- No descarte, subir de quorum 2 para 4 reduziu a janela de 157,70 para 97,09 s e a concentra??o das tr?s maiores origens de 75,00% para 37,50%. A propor??o obsoleta caiu de 77,25% para 56,76%.
- Na recupera??o, a janela caiu de 175,09 para 91,59 s, a concentra??o de 63,75% para 37,50% e a propor??o obsoleta de 77,11% para 54,07%.
- Formar um grupo levou mais tempo em m?dia com quorum 4. Houve menos avalia??es centrais porque foram necess?rias 20 vers?es para consumir 80 contribui??es, frente a 40 vers?es com quorum 2. Isso explica parte da redu??o de tempo total sem demonstrar que cada vers?o ficou mais r?pida.
- O DP temporal da acur?cia no trecho de 64 a 80 contribui??es subiu de 1,66 para 3,64 p.p. no descarte e caiu de 2,38 para 0,77 p.p. na recupera??o. A estabilidade observada foi mista. As duas pol?ticas permanecem eleg?veis para compara??o cient?fica com quorum 4, escolhido pelo desempenho e participa??o da A04.
