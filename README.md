# Flower Stale Recovery

O projeto parte do Quickstart PyTorch oficial do Flower. Usa a mesma CNN e o CIFAR-10. O servidor recebe contribuições pela Message API, agrega com FedAvg por número de amostras e encaminha atualizações obsoletas a clientes federados que também atuam como ajudantes.

```mermaid
flowchart LR
    G["Servidor · modelo global versionado"] --> C["Clientes · treino local adaptativo"]
    C --> V{"Idade dentro do limite?"}
    V -->|Sim| B["Buffer de agregação"]
    V -->|Não| F["Atendimento direto ou fila FIFO"]
    F --> H["Ajudante · treino proximal em dados próprios"]
    H --> R{"Critério Recent"}
    R -->|Aceito| B
    R -->|Rejeitado| D["Nova tentativa ou descarte"]
    D -->|Nova tentativa| F
    B --> A["FedAvg · média por número de amostras"]
    A --> G
    G --> T["Avaliação no teste público"]
```

## Vers?o A06B e protocolo recomendado

A A06 comparou o FedAvg s?ncrono e os dois controles semiss?ncronos da semente 202. O s?ncrono foi mais eficiente no teto comum de passos, enquanto os controles semiss?ncronos tiveram acur?cia final mais alta ap?s 400 contribui??es. Nenhum atingiu 40% nesse diagn?stico. [Relat?rio A06](Auditorias/A06/Relatorio.md)

A A06B manteve o FedAvg e o Recent, avaliou o modelo em v0, a cada dez agrega??es e na vers?o final, e continuou registrando desempenho em todas as vers?es. A configura??o **recomendada para confirma??o multissemente** foi validada nos testes T03 e T04.

| Par?metro | Valor |
|---|---|
| Clientes, vers?es e quorum | 20 clientes, 100 agrega??es, quorum 4 |
| Agrega??o | FedAvg convencional ponderado por amostras |
| Treinamento normal | SGD com learning rate 0,01, momentum 0,9, uma ?poca local, lote 32 |
| Dados e modelo | CIFAR-10 Non-IID com Dirichlet ? = 0,5 e CNN b?sica do Flower |
| Avalia??o global | A cada dez agrega??es, incluindo v0 e a ?ltima vers?o |
| Recupera??o | Momentum 0,0, 20 passos por tentativa, at? duas tentativas |
| Cen?rio de refer?ncia | 40% de lentos, fator 4, dois ajudantes, duas vagas, quatro CPUs l?gicas Ray |
| Adapta??o FedQS | Desabilitada |

| Indicador (semente 202) | Descarte | Recupera??o | Impacto da recupera??o |
|---|---:|---:|---:|
| Acur?cia final | 42,36% | 48,29% | +5,93 p.p. |
| Trabalho desperdi?ado | 36.651 passos | 31.920 passos | ?12,91% |
| Trabalho total | 58.491 passos | 56.890 passos | ?2,74% |
| Primeira avalia??o observada com 40% | v40, 171,75 s | v30, 118,78 s | ?30,84% no tempo |

O tempo acima se refere ? **primeira avalia??o observada** que atingiu a meta. A passagem entre avalia??es n?o foi medida. A recupera??o tamb?m aumentou comunica??o e MRT nesse contraste. A evid?ncia vem de uma ?nica semente e requer confirma??o multissemente. [Relat?rio A06B](Auditorias/A06B/Relatorio.md) ? [Contrastes](Auditorias/A06B/Dados/Contrastes.csv)

Para reproduzir a configura??o efetiva, execute no CMD:

```cmd
.venv\Scripts\python.exe reproduzir.py A06B T03 --listar
.venv\Scripts\python.exe reproduzir.py A06B T03
.venv\Scripts\python.exe reproduzir.py A06B T04
```

### Aplicar o protocolo aos estudos de caso

- **EC01** varia a propor??o de lentos em 0%, 20%, 40% e 60%. A lista de ajudantes ? fixa para os cen?rios da mesma semente.
- **EC02** varia os ajudantes em 1, 2, 4 e 6, mantendo 40% de lentos e duas vagas.
- **EC03** varia a fila em 0, 2, 4 e 8 vagas, mantendo 40% de lentos e dois ajudantes. Zero vagas permite encaminhamento direto sob as regras existentes.

Os scripts EC preservam seus par?metros de origem. Para uma campanha no protocolo A06B, declare `DATA_DISTRIBUTION = "Non-IID"` e configure `AGGREGATION_SIZE=4`, `MOMENTUM=0.9`, `RECOVERY_MOMENTUM=0.0` e `EVALUATION_INTERVAL=10` na chamada a `scientific()`. Fixe os demais par?metros entre condi??es e varie s? o par?metro do estudo. Os padr?es de teste de `run.py` n?o reproduzem a matriz A06B. Os estudos definitivos ainda n?o foram executados nesta vers?o.

Os resultados brutos ficam no projeto de pesquisa. Este reposit?rio armazena os relat?rios, configura??es, tabelas compactas, figuras selecionadas e uma linha do tempo por auditoria.

## Executar no CMD

Execute a partir da raiz do clone. Use Python 3.12 e crie um ambiente virtual próprio.

```cmd
.venv\Scripts\python.exe run.py
.venv\Scripts\python.exe run.py --max-batches 16
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe EC01.py
.venv\Scripts\python.exe EC02.py
.venv\Scripts\python.exe EC03.py
```

Para preparar uma instalação limpa com Python 3.12, execute `python -m venv .venv` e `.venv\Scripts\python.exe -m pip install .`. A primeira execução precisa do CIFAR-10 disponível no Hugging Face ou em cache. O projeto usa CPU e foi exercitado com Flower 1.43.0, Flower Datasets 0.6.1, PyTorch 2.10.0, Torchvision 0.25.0 e Ray 2.55.1. Os comandos Python usam a API de simulação disponível nessa versão do Flower, que está marcada como descontinuada para versões futuras.

## Dados, clientes e versões

Cada partição do CIFAR-10 tem 80% dos exemplos para treino e 20% para validação local. `DATA_DISTRIBUTION` define IID ou Non-IID. `DIRICHLET_ALPHA` controla a distribuição de rótulos no segundo caso. A semente fixa a inicialização, a divisão e a ordem pseudoaleatória das partições lentas. O servidor avalia exclusivamente o conjunto de teste público e a perda global é a média por imagem.

O número de clientes lentos é o percentual multiplicado por `NUM_CLIENTS`, arredondado para o inteiro mais próximo, com meios arredondados para cima. Assim, 33,33% de seis dá dois clientes, ou 33⅓% efetivos. O tempo artificial é `(SLOW_FACTOR - 1) × tempo de treino`. A adaptação FedQS vê a participação nas agregações e a similaridade, independentemente do fator artificial. A execução usa o relógio monotônico e as tarefas de clientes podem ficar à espera de uma CPU Ray. Por isso, a semente mantém dados e inicialização comparáveis, enquanto a ordem das chegadas e os tempos podem variar.

O servidor envia o modelo de versão zero e usa `Grid.push_messages()` e `Grid.pull_messages()` para o fluxo de treinamento. Cada cliente tem até uma tarefa em execução. O servidor agrega assim que houver um grupo elegível de tamanho `AGGREGATION_SIZE`. A versão aumenta após cada agregação e tarefas já enviadas continuam ativas. A identificação das partições usa uma consulta de inicialização. Durante o treinamento, as agregações seguem sem sincronização de todos os participantes.

## Treinamento adaptativo

| Referência | Função | Aplicação |
|---|---|---|
| §3.2 | `history`, `cosine` | Cosseno entre global atual menos anterior e último modelo local menos sua base |
| Equações 1–2 | `indicators` | Frequência relativa e médias da tabela atualizada a cada contribuição agregada |
| §3.3 e Figura 3 | `quadrant`, `class_spread` | Classificação e avaliação local por classe para SSBC |
| §3.3 | `adapt` | LR limitado à faixa configurada e momentum condicionado ao quadrante |
| Equação 3 | `train` | SGD local com momentum e buffer iniciado a cada tarefa normal |

O cliente persiste duas versões globais distintas, o último delta local, a taxa e o último coeficiente de momentum em `Context.state`. Com gradientes locais e coeficiente constante durante a tarefa, o SGD do PyTorch com dampening zero e sem Nesterov acumula a mesma soma geométrica de gradientes da Equação 3. O corte de norma vale para a etapa local FedQS.

A adaptação usa o cosseno do vetor concatenado e as fórmulas de LR e momentum do artigo. O código dos autores usa médias de ângulos por tensor e expressões de momentum diferentes. Adota-se a convenção do artigo para essas duas partes. Sem histórico, direção de norma zero ou sem participações, a classificação fica em `inicial`. Similaridades ainda desconhecidas entram como zero na média de todos os clientes. A igualdade de frequência cai no grupo lento e a igualdade de similaridade cai no grupo alinhado. Para a taxa, a razão de frequências é limitada a 9, inclusive quando a frequência do cliente é zero. Para o momentum, calcula-se `s_cliente / s_media - 1` quando ambas as similaridades são não nulas, preservando seus sinais e limitando o resultado final a `[0, MAX_MOMENTUM]`. Com qualquer uma nula usa-se o coeficiente inicial nas categorias que aplicam momentum.

Na validação SSBC, a dispersão é a diferença entre a maior e a menor acurácia por classe presente. Para classes com menos de dez exemplos, aplica-se metade da acurácia observada. Seguindo o código dos autores, abaixo de 30 pontos percentuais segue a adaptação com momentum. Uma dispersão de 30 pontos ou mais solicita feedback diagnóstico, como FSBC. A agregação usa exclusivamente o número de amostras. O projeto implementa a adaptação local inspirada em FedQS, com FedAvg convencional e recuperação da proposta FLOWER_N2.

## Protocolo A04 e A05

A configuração principal usa SGD fixo com `ENABLE_FEDQS = False`, `LEARNING_RATE = 0.01` e `MOMENTUM = 0.0`. A adaptação histórica continua disponível no código por meio de `ENABLE_FEDQS`.

A04 compara descarte e recuperação com quoruns 2 e 4 sob 80 contribuições efetivamente agregadas. O custo científico termina após a avaliação da última versão. Depois do corte, o servidor apenas recolhe as tarefas pendentes, com custos registrados separadamente. A A05 depende do parecer escrito da A04 e usa somente três pares de sementes.

## Recuperação da proposta FLOWER_N2

Uma atualização normal segue elegível enquanto sua idade estiver entre zero e `MAX_STALENESS`, inclusive. O servidor verifica a idade ao receber e antes de agregar. Ajudantes são clientes rápidos existentes e treinam normalmente quando livres. Quando há trabalho na fila, a recuperação tem prioridade sobre novos despachos normais do ajudante. Uma atualização nunca usa o cliente de origem como ajudante. Ao chegar uma obsoleta, um ajudante livre pode atendê-la diretamente, inclusive com fila de capacidade zero. A capacidade conta apenas vagas adicionais de espera. A fila opera em FIFO, descarta ao lotar e registra as mudanças de ocupação.

A primeira tentativa parte do modelo obsoleto, e a retentativa parte do candidato anterior. O ajudante usa sua própria partição, SGD e uma penalidade proximal para a referência global recebida no despacho. Seu histórico FedQS permanece separado. O servidor usa distância do cosseno entre os modelos completos e a versão global corrente. O candidato deve ter distância estritamente menor que a da atualização original e menor ou igual à média das últimas contribuições normais dos demais registros Recent, com idade entre zero e `RECENT_WINDOW`. Sem referência Recent válida, a tentativa é rejeitada. O critério é reaplicado quando o candidato entra em um grupo prestes a agregar.

Cada grupo pode combinar contribuições normais e recuperadas, com executores distintos e ao menos uma normal, seguindo a composição do FLOWER_N2 nos estudos com grupos de dois. A contribuição recuperada conta para a origem científica e usa seu número de amostras no FedAvg. O ajudante é registrado como executor e a versão de origem é preservada. No momento de agregar a recuperação, aplica-se o critério Recent e registra-se a idade original, inclusive quando excede a janela normal.

## Experimentos e resultados

`run.py` centraliza os parâmetros. O teste padrão usa seis clientes, dois lentos, dez agregações, uma época, dois ajudantes e duas vagas de fila. `--max-batches` limita o treino normal apenas no teste. Os estudos usam por padrão 20 clientes, 100 agregações, uma época, grupos de dois, fator 4, 20 passos por recuperação e até duas tentativas. A taxa inicial dos estudos e a taxa da recuperação são 0,01. As três listas de cenários, o número de agregações e a distribuição podem ser editados nos scripts.

- **EC01** varia a proporção de clientes lentos em 0%, 20%, 40% e 60%, com os mesmos quatro ajudantes e duas vagas.
- **EC02** varia a quantidade de ajudantes em 1, 2, 4 e 6, com 40% de clientes lentos e duas vagas.
- **EC03** varia a fila em 0, 2, 4 e 8 vagas, com 40% de clientes lentos e dois ajudantes.

Os cenários compartilham semente, partições e inicialização do modelo. A configuração Python é a fonte dos parâmetros. Cada execução cria `Resultados/<estudo>/Execucao_DATA_HORA/`, com `config.json`, CSVs em `Dados` e gráficos de 300 DPI em `Graficos`. Para cada métrica as curvas comparáveis aparecem no mesmo gráfico. Os indicadores da seção `METRICS` controlam as saídas derivadas. Os relatórios consolidados, configurações, tabelas e figuras selecionadas ficam em `Auditorias/A04` e `Auditorias/A05`.

| Métrica | Definição |
|---|---|
| Acurácia e perda | Percentual de acertos e entropia cruzada média no teste público, na versão zero e após cada agregação |
| Trabalho computacional | Passos completos de treino normal e recuperação. O desperdício reúne passos de atualizações descartadas e tentativas de recuperação que não foram usadas diretamente; pendências mensuradas após o encerramento aparecem no resumo e no ponto final, separadas do desperdício |
| Comunicação | Bytes lógicos dos tensores de modelos transmitidos pelo servidor e modelos recebidos, separados por modo e direção nos eventos. MB usa 10⁶ bytes. Metadados e sobrecarga do transporte ficam fora |
| Obsolescência | Idade média em versões ao receber a atualização original e no momento de agregar, usando a versão anterior ao incremento |
| Vazão | Chegadas, recuperações efetivamente agregadas, descartes e agregações globais divididos pelo tempo decorrido da janela do cenário. As três primeiras séries contam atualizações, a última conta agregações |
| Descarte | Atualizações originais descartadas definitivamente divididas pelas originais válidas recebidas até o instante. Falhas técnicas são registradas separadamente. Tentativas e pendências não entram no numerador |
| Utilização | Fração instantânea das vagas de espera ocupadas e média ponderada pelo tempo. Capacidade zero aparece como N/A. Ocupação do buffer e tempos dos ajudantes constam dos registros de agregação e cliente |
| MRT | Média do tempo entre a primeira chegada válida e a agregação efetiva ou o descarte definitivo. Inclui espera, recuperação e retentativas. Pendências ficam fora do MRT |

A janela científica encerra após a avaliação da última agregação. Em seguida o servidor recolhe, quando possível, os resultados das tarefas já despachadas para medir o custo pendente. Essas respostas não alteram versões, vazão, descarte ou MRT. As células vazias das métricas representam valores indefinidos, por exemplo MRT antes da primeira resolução.

## Referências

- [FedQS, artigo e código dos autores](https://github.com/bkjod/FedQS_)
- [Quickstart PyTorch e Message API do Flower](https://flower.ai/docs/framework/tutorial-series-get-started-with-flower-pytorch.html)
- FLOWER_N2, consultado localmente para o critério Recent, a recuperação proximal e as configurações dos estudos.



## Pergunta de pesquisa e estado da avaliação

Investigamos se recuperar atualizações obsoletas diminui o trabalho descartado e qual é o custo em comunicação, espera e aprendizagem. A A04 comparou quoruns 2 e 4 com 80 contribuições consumidas em cada condição. A A05 comparou descarte e recuperação com quorum 4, em três sementes emparelhadas. As campanhas definitivas de EC01 a EC03 ficam fora dessa avaliação.

| Campo | Configuração efetiva da A05 |
|---|---|
| Clientes e modelo | 20 clientes, CNN do Quickstart PyTorch |
| Dados | CIFAR-10 Non-IID, Dirichlet α = 0,5 |
| Treino | SGD, taxa 0,01, momentum zero, uma época local, lote 32 |
| Agregação | FedAvg convencional, quorum 4, 100 agregações |
| Adaptação histórica | Desabilitada |
| Heterogeneidade | 40% de clientes lentos, fator 4 |
| Recuperação | Dois ajudantes, duas vagas adicionais de espera, 20 passos por tentativa, até duas tentativas |
| Sementes e recursos | 202, 303 e 404, quatro CPUs lógicas Ray |

No descarte, todos os clientes ficam disponíveis ao treino normal e a ocupação da fila de recuperação é N/A. As duas políticas preservam os demais parâmetros experimentais.

### Resultados da A05

| Semente | Descarte, acurácia final (%) | Recuperação, acurácia final (%) | Variação do desperdício | Variação do MRT |
|---:|---:|---:|---:|---:|
| 202 | 35,20 | 36,23 | −17,40% | +1,93 s |
| 303 | 33,17 | 38,20 | −10,93% | +1,60 s |
| 404 | 30,46 | 32,51 | −10,54% | +2,10 s |

A comunicação cresceu de 12,33% a 13,69%. O tempo total cresceu em duas sementes e caiu em uma. Nenhuma execução atingiu 40%. Esses resultados são descritivos para o cenário comparativo. O comportamento da concorrência Ray afeta os tempos e a ordem das respostas. Três sementes e um particionamento experimental não sustentam equivalência estatística ou generalização para outros cenários. A similaridade paramétrica do Recent e a contribuição efetiva no FedAvg são evidências distintas de ganho preditivo.

[A04 e configuração efetiva](Auditorias/A04/Relatorio.md) · [A05 e resultados por semente](Auditorias/A05/Relatorio.md) · [Contrastes emparelhados](Auditorias/A05/Dados/Contrastes.csv)

## Estrutura e reprodução

- `pytorchexample/` contém clientes, servidor, CNN, dados, adaptação histórica, recuperação, métricas e gráficos.
- `run.py` executa um teste local. `EC01.py`, `EC02.py` e `EC03.py` são os pontos de entrada dos estudos de lentidão, ajudantes e fila.
- `reproduzir.py` executa uma configuração congelada de A04 ou A05. `Auditorias/` contém os relatórios, parâmetros, CSVs resumidos, figuras selecionadas e uma linha do tempo por auditoria.
- `tests/` verifica os componentes sem baixar dados ou executar a campanha científica. `pyproject.toml` fixa as versões diretas das dependências.

No CMD, após criar o ambiente virtual e instalar o projeto com `.venv\Scripts\python.exe -m pip install .`:

```cmd
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe reproduzir.py A05 R202 --listar
.venv\Scripts\python.exe reproduzir.py A05 R202
```

Use `D202`, `R202`, `D303`, `R303`, `D404` ou `R404` para A05 e `T01` a `T04` para A04. CPU, versão do Ray e características do sistema operacional podem afetar a ordem dos agregados. O primeiro treinamento precisa do CIFAR-10 via Hugging Face ou de um cache local. Os resultados reproduzidos são gravados em `Resultados/`, ignorado pelo Git. Os scripts EC01–EC03 mantêm seus parâmetros próprios. Para reproduzir a A05 use o JSON congelado.

## Trabalhos homônimos

- **FedQS de Li et al., NeurIPS 2025.** Estima a direção global, classifica clientes e adapta treino local e agregação. Esta implementação mantém o caminho histórico de adaptação local para reprodução, desabilitado na A05. [Artigo](https://papers.neurips.cc/paper_files/paper/2025/hash/7d3f1540bb7af35813578db81d03b0dd-Abstract-Conference.html)
- **FedQS de Zhou et al., Journal of Cloud Computing, 2026.** Investiga avaliação de obsolescência, escalonamento em fila, reprocessamento por ajudantes e ponderação adaptativa. É uma referência para posicionar a recuperação por ajudantes. O protocolo local usa o Recent e mantém a ponderação convencional do FedAvg no cenário validado. [Artigo](https://doi.org/10.1186/s13677-026-00977-4)
