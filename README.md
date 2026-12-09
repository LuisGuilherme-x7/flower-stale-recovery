# Reprocessamento de Stale Updates em Aprendizado Federado Semissíncrono: Uma Avaliação de Desempenho

Quando uma atualização local chega depois de o modelo global avançar, ela pode se tornar obsoleta. Este projeto avalia o descarte e o reprocessamento por clientes ajudantes. O objetivo é medir os efeitos sobre aprendizagem, desperdício computacional, descarte, vazão e tempo de resposta.

## Arquitetura e recuperação

```mermaid
flowchart LR
    G["Servidor e modelo versionado"] --> C["Clientes · SGD local"]
    C --> V{"Atualização elegível?"}
    V -->|Sim| B["Buffer e quorum"]
    V -->|Obsoleta| F["Descarte ou recuperação"]
    F --> H["Ajudante · atendimento direto ou fila FIFO"]
    H --> R{"Critério Recent"}
    R -->|Aceita| B
    R -->|Rejeitada| D["Retentativa ou descarte"]
    B --> A["FedAvg ponderado por amostras"]
    A --> G
```

O servidor agrega quando há um grupo elegível. A obsolescência é a diferença entre a versão global atual e a de origem. Ajudantes são clientes rápidos e usam a própria partição para executar SGD proximal ancorado no modelo global recebido. Uma fila sem vagas permite atendimento imediato quando há ajudante livre. O critério Recent exige que o candidato tenha menor distância cosseno que a atualização original, ambas em relação à mesma versão global, e que sua distância não exceda a média das contribuições Recent elegíveis. O candidato é revalidado antes do FedAvg. Aprovação, agregação, descarte e pendência têm registros separados.

A base é o Quickstart PyTorch do Flower. A adaptação local inspirada em FedQS está disponível e desabilitada no protocolo principal. A recuperação proximal e o Recent têm como referência a implementação FLOWER_N2. Os resultados descrevem a avaliação desta implementação.

## Configuração experimental principal

| Parâmetro | Valor |
|---|---|
| Dados e modelo | Fashion-MNIST, CNN de 44.426 parâmetros, dez classes. CIFAR-10 também disponível |
| Distribuição | Non-IID Dirichlet 0,5. IID disponível. Divisão local aproximada de 80% treino e 20% validação |
| Orçamento | 20 clientes, 50 agregações, quorum 4, uma época local, lote 32 |
| SGD | Taxa 0,01, momentum normal 0,9 e de recuperação 0,0 |
| Recuperação | 20 passos por tentativa, até duas tentativas |
| Avaliação global | Teste público na versão inicial, a cada dez agregações e na última versão |

| Estudo | Parâmetro investigado |
|---|---|
| EC01 | Percentual de clientes lentos, com descarte e recuperação |
| EC02 | Quantidade de ajudantes |
| EC03 | Capacidade da fila |
| EC04 | Avaliação complementar do funcionamento da arquitetura, com rastreio de decisões Recent e comparação opcional com descarte pareado |

São medidos acurácia, perda, passos normais e de recuperação, desperdício, comunicação, obsolescência, vazão, descarte, utilização e espera na fila, MRT, participação e recuperações efetivamente agregadas. O desperdício confirmado é separado de pendências e drenagem. O MRT mede o tempo da chegada original à resolução entre atualizações resolvidas. Resultados de uma única semente são preliminares. A semente fixa partições e inicialização, enquanto tempos e ordem de chegada dependem do escalonamento.

## Instalação e execução

Ambiente validado no Windows com Python **3.12.10**, Flower **1.43.0**, Flower Datasets **0.6.1**, PyTorch **2.10.0**, Torchvision **0.25.0** e Ray **2.55.1**. O ambiente medido contém wheels PyTorch e Torchvision `+cu128` e executa a simulação em CPU.

```cmd
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

No VS Code, selecione `.venv\Scripts\python.exe`, abra um dos quatro scripts e aperte Play. Para iniciar uma campanha, defina `ONLY_PLOT = False`. `REUSE_VALID_RESULTS` controla o reaproveitamento de execuções equivalentes e `RESUME_INTERRUPTED` permite retomar uma campanha incompleta. Uma primeira campanha pode precisar obter o dataset público do Hugging Face.

Para regenerar figuras, use `ONLY_PLOT = True` e aponte `RESULTS_TO_PLOT` para a pasta com o `config.json`, usando barras `/`. No EC01, `RESULTS_TO_PLOT = None` seleciona a campanha local válida mais recente. Na cópia publicada, os caminhos estão no índice de `Evidencias/A07/`.

## Estrutura

- `pytorchexample/` reúne clientes, servidor, CNN, recuperação, métricas e linhas do tempo.
- `EC01.py` a `EC04.py`, `estudos_a07.py` e `graficos_*.py` implementam os estudos, a orquestração e a exportação.
- `Auditorias/` guarda avaliações anteriores. `Resultados_A07/<dataset>/<estudo>/` recebe novas campanhas locais. `Evidencias/A07/`, na cópia publicada, reúne as campanhas selecionadas, sua proveniência e os registros para reproduzir as figuras.
- `tests/` contém testes da configuração, FedAvg, Recent, conservação e infraestrutura gráfica.

## Referências técnicas

- [FedQS, artigo e código](https://github.com/bkjod/FedQS_)
- [Quickstart PyTorch do Flower](https://flower.ai/docs/framework/tutorial-series-get-started-with-flower-pytorch.html)
- [Fashion-MNIST](https://huggingface.co/datasets/zalando-datasets/fashion_mnist) e [CIFAR-10](https://huggingface.co/datasets/uoft-cs/cifar10)
