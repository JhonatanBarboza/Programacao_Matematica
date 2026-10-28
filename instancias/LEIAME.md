# Instâncias

- `exemplo.json`: exemplo ilustrativo do relatório (Seção 2.6), com 10 atividades e 4 salas-dia.
- `teste_grande.json`: instância sintética usada para comparar o Gurobi e o SCIP, gerada por `gerar_instancia.py`.

## teste_grande.json

### Como foi gerada

```bash
.venv/bin/python gerar_instancia.py --n 100 --ocupacao 0.95 --semente 2 --saida instancias/teste_grande.json
```

Parâmetros do gerador (os não informados ficam no padrão):

| Parâmetro | Valor |
|---|---|
| `--n` (número alvo de atividades) | 100 |
| `--m` (número de salas-dia) | não informado: escolhido pelo gerador como o m mais perto de n = 100 com a mesma semente, que deu m = 42 |
| `--ocupacao` (ocupação das salas-dia plantadas) | 0.95 |
| `--semente` | 2 |
| `--kappa` (custo fixo por minuto de janela) | 2.0 |
| `--fracao-plantada` | 0.6 |

O gerador usa os mesmos tipos e a mesma compatibilidade do exemplo. O catálogo tem classes de 3 a 6 salas-dia idênticas, com mesmo tipo, mesma janela (480 ou 240 min), mesmo custo fixo `c_j = round(kappa · T_j · (1 + U(-0,10; 0,10)))` e mesmo custo por minuto `r_j ∈ {1, 2, 3}`. As atividades vêm de uma solução plantada: 60% das salas-dia de cada tipo são preenchidas com atividades compatíveis, com a ocupação chegando a `ocupacao` e a folga ficando em no máximo 5% da janela. As durações são múltiplos de 5 min (palestra de 30 a 90, workshop de 60 a 120, roda de conversa de 30 a 60, minicurso de 120 a 240), e a composição-alvo é de 25%, 20%, 15% e 40%, nessa ordem. As demais salas-dia ficam vazias, como alternativas. A ordem das atividades no arquivo é embaralhada.

### Estatísticas (saída do gerador)

| Item | Valor |
|---|---|
| n (atividades) | 100 |
| m (salas-dia) | 42 |
| Atividades por tipo | palestra 22 (22,0%), workshop 20 (20,0%), roda de conversa 15 (15,0%), minicurso 43 (43,0%) |
| Salas-dia por tipo | auditório 10, sala de aula 15, laboratório 17 |
| Duração total das atividades | 10285 min |
| Capacidade total das salas-dia | 18480 min (razão duração/capacidade: 0,557) |
| Pares elegíveis (e_ij = 1 e d_i ≤ T_j) | 2321 de 4200 |
| Variáveis | x = 2321 (com pré-processamento; 4200 sem), y = 42 |
| Classes de salas-dia idênticas | 10, de tamanhos 3, 3, 4, 4, 4, 4, 5, 5, 5, 5 |
| Solução plantada | 25 salas-dia usadas, 10285 de 11040 min (ocupação de 93,2%, mínima de 90,6%) |
| Custo da solução plantada (limite superior) | 45979, conferido pelo cálculo direto no gerador |
| `verificar_viabilidade()` | condições satisfeitas |

### Piloto e escolha

A instância foi escolhida entre 12 candidatas (n alvo de 100, 150 e 200; ocupação de 0,90 e 0,95; sementes 1 e 2 do gerador). Cada candidata foi resolvida pelos dois solvers com 1 thread, semente 1, limite de 120 s e todos os reforços ligados. O script do piloto e os arquivos das candidatas foram descartados do projeto depois da escolha; só os resultados foram mantidos, em `resultados/piloto/piloto.csv`, que é a origem da tabela abaixo. Cada candidata pode ser gerada de novo com `gerar_instancia.py` (por exemplo, `--n 150 --ocupacao 0.90 --semente 1` para `n150_o0.90_s1`). O gap é o informado por cada solver: o Gurobi divide por |objetivo| e o SCIP divide pelo menor entre |objetivo| e |limitante|.

| Candidata | n | m | x | Solver | Status | Objetivo | Limitante | Gap (%) | Nós | Tempo (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| n100_o0.90_s1 | 101 | 53 | 2958 | Gurobi 13.0 | ótima | 36244 | 36244.00 | 0.00 | 11806 | 28.1 |
| n100_o0.90_s1 | 101 | 53 | 2958 | SCIP 10.0 | limite de tempo (com solução) | 36349 | 36149.08 | 0.55 | 3733 | 120.0 |
| n100_o0.90_s2 | 100 | 52 | 2945 | Gurobi 13.0 | ótima | 44634 | 44634.00 | 0.00 | 5230 | 10.8 |
| n100_o0.90_s2 | 100 | 52 | 2945 | SCIP 10.0 | limite de tempo (com solução) | 46424 | 44454.62 | 4.43 | 5313 | 120.0 |
| n100_o0.95_s1 | 101 | 51 | 2754 | Gurobi 13.0 | ótima | 35633 | 35633.00 | 0.00 | 600 | 5.7 |
| n100_o0.95_s1 | 101 | 51 | 2754 | SCIP 10.0 | limite de tempo (com solução) | 36273 | 35623.00 | 1.82 | 2825 | 120.0 |
| **n100_o0.95_s2** | 100 | 42 | 2321 | Gurobi 13.0 | ótima | 41164 | 41164.00 | 0.00 | 2024 | 5.3 |
| **n100_o0.95_s2** | 100 | 42 | 2321 | SCIP 10.0 | limite de tempo (com solução) | 42340 | 41160.64 | 2.87 | 783 | 120.0 |
| n150_o0.90_s1 | 150 | 84 | 7070 | Gurobi 13.0 | ótima | 55325 | 55325.00 | 0.00 | 4567 | 116.2 |
| n150_o0.90_s1 | 150 | 84 | 7070 | SCIP 10.0 | limite de tempo (com solução) | 58327 | 55208.75 | 5.65 | 772 | 120.0 |
| n150_o0.90_s2 | 150 | 70 | 5756 | Gurobi 13.0 | limite de tempo (com solução) | 64380 | 63735.00 | 1.00 | 12001 | 120.0 |
| n150_o0.90_s2 | 150 | 70 | 5756 | SCIP 10.0 | limite de tempo (com solução) | 65366 | 63650.27 | 2.70 | 1103 | 120.0 |
| n150_o0.95_s1 | 150 | 78 | 6504 | Gurobi 13.0 | ótima | 53236 | 53236.00 | 0.00 | 587 | 11.8 |
| n150_o0.95_s1 | 150 | 78 | 6504 | SCIP 10.0 | limite de tempo (com solução) | 57965 | 53111.10 | 9.14 | 354 | 120.0 |
| n150_o0.95_s2 | 152 | 70 | 5734 | Gurobi 13.0 | limite de tempo (com solução) | 67691 | 67686.00 | 0.01 | 46270 | 120.0 |
| n150_o0.95_s2 | 152 | 70 | 5734 | SCIP 10.0 | limite de tempo (com solução) | 70067 | 67555.33 | 3.72 | 248 | 120.0 |
| n200_o0.90_s1 | 200 | 106 | 11655 | Gurobi 13.0 | limite de tempo (com solução) | 70938 | 70702.00 | 0.33 | 1229 | 120.0 |
| n200_o0.90_s1 | 200 | 106 | 11655 | SCIP 10.0 | limite de tempo (com solução) | 78193 | 70478.26 | 10.95 | 101 | 120.0 |
| n200_o0.90_s2 | 200 | 105 | 11501 | Gurobi 13.0 | limite de tempo (com solução) | 79673 | 79023.00 | 0.82 | 5109 | 120.0 |
| n200_o0.90_s2 | 200 | 105 | 11501 | SCIP 10.0 | limite de tempo (com solução) | 84626 | 78943.00 | 7.20 | 116 | 120.0 |
| n200_o0.95_s1 | 201 | 99 | 11166 | Gurobi 13.0 | limite de tempo (com solução) | 71065 | 71040.00 | 0.04 | 1210 | 120.0 |
| n200_o0.95_s1 | 201 | 99 | 11166 | SCIP 10.0 | limite de tempo (com solução) | 78313 | 70999.60 | 10.30 | 107 | 120.0 |
| n200_o0.95_s2 | 198 | 91 | 10157 | Gurobi 13.0 | limite de tempo (com solução) | 75359 | 74828.00 | 0.70 | 10202 | 120.0 |
| n200_o0.95_s2 | 198 | 91 | 10157 | SCIP 10.0 | limite de tempo (com solução) | 78824 | 74788.75 | 5.40 | 103 | 120.0 |

Critérios: (i) pelo menos um solver leva 10 s ou mais ou termina o limite com gap maior que zero; (ii) os dois solvers encontram ao menos uma solução viável; (iii) entre as que atendem, a menor. As 12 candidatas atendem (i) e (ii), porque o SCIP chegou ao limite de 120 s com gap positivo em todas e os dois solvers acharam solução em todas. A menor é `n100_o0.95_s2`, que tem o menor m (42) e o menor número de variáveis x (2321) entre as de n = 100. Nela, o Gurobi provou o ótimo em 5,3 s e o SCIP terminou o limite com gap de 2,87%, então a instância separa os dois solvers sem ser grande demais para a comparação.
