# Programacao_Matematica

Projeto de Otimização da disciplina SME 0110 - Programação Matemática (ICMC-USP).

O trabalho aplica o Problema do Empacotamento (*Bin Packing*) à alocação de atividades de um evento acadêmico em salas. As atividades (palestras, workshops, rodas de conversa e minicursos) são os itens, e as salas-dia (auditório, sala de aula ou laboratório em um dia do evento) são as caixas. Cada sala-dia tem uma janela de funcionamento em minutos, um custo fixo de abertura e um custo por minuto de uso, e cada tipo de atividade só pode ocorrer em certos tipos de sala. O objetivo é alocar todas as atividades com custo total mínimo.

O modelo de programação inteira está descrito no relatório ([Docs/Relatório.pdf](Docs/Relatório.pdf)) e o enunciado do projeto está em [Docs/Descrição.pdf](Docs/Descrição.pdf).

## Estado atual

O código lê uma instância de um arquivo JSON e a resolve com dois solvers, Gurobi e SCIP. A única instância incluída é o exemplo ilustrativo do relatório (Seção 2.6: 10 atividades e 4 salas-dia), em `instancias/exemplo.json`, para a qual os dois solvers chegam ao custo ótimo de 3365.

O modelo segue as Seções 2.4 e 2.5 do relatório, com três reforços ligados por padrão: pré-processamento das variáveis, desigualdades válidas `x_ij <= y_j` e quebra de simetria entre salas-dia idênticas.

## Arquivos

- `instancia.py`: lê e valida o JSON da instância, calcula a elegibilidade entre atividades e salas-dia e verifica as condições necessárias de viabilidade.
- `modelo_gurobi.py`: modelo resolvido com o Gurobi (gurobipy).
- `modelo_scip.py`: modelo resolvido com o SCIP (pyscipopt).
- `main.py`: roda os dois solvers, mostra os resultados lado a lado, confere cada solução de forma independente e compara os valores ótimos.
- `instancias/exemplo.json`: exemplo ilustrativo do relatório.

## Como executar

Requer Python 3.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Sem argumentos, o `main.py` resolve `instancias/exemplo.json`. Para outra instância, passe o caminho do arquivo:

```bash
.venv/bin/python main.py caminho/da/instancia.json
```

Opções:

- `--sem-preprocessamento`: cria `x_ij` para todos os pares de atividade e sala-dia.
- `--sem-desigualdades`: não inclui as desigualdades `x_ij <= y_j`.
- `--sem-simetria`: não inclui a quebra de simetria.
- `--limite-tempo SEGUNDOS`: limite de tempo por solver (sem limite por padrão).

O `gurobipy` instalado pelo pip traz uma licença restrita (até 2000 variáveis e 2000 restrições), suficiente para o exemplo.

## Formato da instância

```json
{
  "compatibilidade": {"palestra": ["auditório"], "workshop": ["auditório", "sala de aula"]},
  "atividades": [{"tipo": "palestra", "duracao": 60}],
  "salas_dia": [{"tipo": "auditório", "janela": 480, "custo_fixo": 1000, "custo_minuto": 1}]
}
```

- `compatibilidade`: para cada tipo de atividade, os tipos de sala em que ela pode ocorrer. Os nomes dos tipos são livres.
- `atividades`: tipo e duração em minutos.
- `salas_dia`: tipo, janela de funcionamento em minutos, custo fixo de abertura (maior que zero) e custo por minuto de uso (não negativo).

As atividades e as salas-dia são numeradas a partir de 1, na ordem em que aparecem no arquivo.

## Grupo

- Beatriz Alves dos Santos
- Gabriel de Araujo Lima
- Jhonatan Barboza da Silva
- Kevin Ryoji Nakashima
- Luis Henrique Ponciano dos Santos
