# Parecer científico A06B

**Aprovada com ressalvas para preparar a A07.** Momentum normal **0,9** para ambas as políticas. A acurácia melhorou na cauda e nos tetos comuns dos dois braços, sem aumento do desperdício absoluto. Observe separadamente a direção da loss e da efetividade da recuperação.

Mantenha taxa 0,01, momentum da recuperação 0,0, quorum 4 e avaliação a cada dez agregações. A configuração recomendada deve ser validada nas demais sementes. O conjunto de teste é descritivo e não há série de validação agregada para avaliar generalização. A escolha é provisória e não implica equivalência, causalidade estrita ou superioridade geral.

- **A05-D → T01.** Avaliação -206.12 s; janela +16.46%; vazão de agregadas -14.13%; obsolescência -0.48 p.p.; descarte -0.48 p.p.; fila N/A p.p.; acurácia -5.83 p.p.
- **A05-R → T02.** Avaliação -234.69 s; janela -1.61%; vazão de agregadas +1.63%; obsolescência -6.00 p.p.; descarte -0.71 p.p.; fila +7.05 p.p.; acurácia -5.21 p.p.

- **T01 → T03.** Acurácia final +12.99 p.p.; média das três últimas +16.40 p.p.; loss +0.20; passos -0.73%; maior queda amostrada +1.16 p.p.; recuperadas efetivas +0.00.
- **T02 → T04.** Acurácia final +17.27 p.p.; média das três últimas +17.19 p.p.; loss -0.10; passos +0.63%; maior queda amostrada +1.45 p.p.; recuperadas efetivas +0.00.

- **T01 → T02.** Desperdício -15.40%; acurácia +1.65 p.p.; comunicação +6.86%; MRT +2.04 s; janela -40.72 s.
- **T03 → T04.** Desperdício -12.91%; acurácia +5.93 p.p.; comunicação +8.25%; MRT +1.70 s; janela -19.05 s.

Os gráficos preservam os pontos observados e mantêm métricas operacionais em todas as versões. Custo adicional de recuperação aparece em trabalho dedicado, comunicação e MRT, conforme os contrastes. Uma execução por condição não permite separar a ordem das respostas do efeito dos parâmetros. A A07 não foi iniciada.
