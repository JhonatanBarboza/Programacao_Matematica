"""Resolve uma instância com Gurobi e SCIP e compara os resultados.

Uso:  python main.py [caminho.json] [--sem-preprocessamento] [--sem-desigualdades]
                     [--sem-simetria] [--limite-tempo SEGUNDOS]

Sem caminho, usa instancias/exemplo.json (exemplo ilustrativo do relatório).
"""

import argparse
import sys
from pathlib import Path

import modelo_gurobi
import modelo_scip
from instancia import ErroInstancia, carregar, verificar_viabilidade

EXEMPLO = Path(__file__).resolve().parent / "instancias" / "exemplo.json"
TOLERANCIA = 1e-6


def validar(inst, res):
    """Confere a solução sem usar o solver. Devolve a lista de erros encontrados."""
    I, d, T, c, r, e = (inst[chave] for chave in ("I", "d", "T", "c", "r", "e"))
    erros = []

    # Cada atividade em exatamente uma sala-dia.
    for i in I:
        vezes = sum(atividades.count(i) for atividades in res["alocacao"].values())
        if vezes != 1:
            erros.append(f"atividade {i} alocada {vezes} vezes")

    for j, atividades in res["alocacao"].items():
        # Capacidade da janela.
        uso = sum(d[i] for i in atividades)
        if uso > T[j]:
            erros.append(f"sala-dia {j}: {uso} min usados para uma janela de {T[j]} min")
        # Elegibilidade.
        for i in atividades:
            if e[i, j] != 1:
                erros.append(f"atividade {i} em sala-dia {j} de tipo incompatível")
        # y_j coerente com o uso: sala-dia com atividades precisa estar aberta.
        if atividades and j not in res["abertas"]:
            erros.append(f"sala-dia {j} recebe atividades, mas y_j = 0")

    # Custo recalculado do zero: custo fixo das abertas + custo por minuto usado.
    custo = sum(c[j] for j in res["abertas"]) + sum(
        r[j] * d[i] for j, atividades in res["alocacao"].items() for i in atividades
    )
    if abs(custo - res["objetivo"]) > TOLERANCIA:
        erros.append(f"custo recalculado ({custo}) diferente do objetivo do solver ({res['objetivo']})")
    return erros


def numero(valor, formato):
    return "-" if valor is None else format(valor, formato)


def imprimir_lado_a_lado(inst, resultados):
    linhas = [
        ("Solver", [res["solver"] for res in resultados]),
        ("Variáveis x / y", [f"{numero(res['n_x'], 'd')} / {numero(res['n_y'], 'd')}" for res in resultados]),
        ("Status", [res["status"] for res in resultados]),
        ("Função objetivo", [numero(res["objetivo"], ".2f") for res in resultados]),
        ("Melhor limitante", [numero(res["limitante"], ".2f") for res in resultados]),
        ("Gap de otimalidade (%)", [numero(None if res["gap"] is None else 100 * res["gap"], ".4f") for res in resultados]),
        ("Tempo de processamento (s)", [numero(res["tempo"], ".4f") for res in resultados]),
        ("Salas-dia abertas", [str(res["abertas"]) if res["objetivo"] is not None else "-" for res in resultados]),
    ]
    # Atividades de cada sala-dia.
    for j in inst["J"]:
        celulas = []
        for res in resultados:
            if res["objetivo"] is None:
                celulas.append("-")
            elif j in res["abertas"] or j in res["alocacao"]:
                celulas.append(str(res["alocacao"].get(j, [])))
            else:
                celulas.append("fechada")
        linhas.append((f"Sala-dia {j} ({inst['l'][j]})", celulas))

    largura_rotulo = max(len(rotulo) for rotulo, _ in linhas) + 2
    largura = max(len(v) for _, valores in linhas for v in valores) + 2
    for rotulo, valores in linhas:
        print(f"{rotulo:<{largura_rotulo}}" + "".join(f"{v:<{largura}}" for v in valores).rstrip())


def main():
    ap = argparse.ArgumentParser(description="Resolve uma instância com Gurobi e SCIP.")
    ap.add_argument("caminho", nargs="?", default=EXEMPLO, help="arquivo JSON da instância (padrão: instancias/exemplo.json)")
    ap.add_argument("--sem-preprocessamento", action="store_true", help="cria x_ij para todos os pares")
    ap.add_argument("--sem-desigualdades", action="store_true", help="não inclui x_ij <= y_j")
    ap.add_argument("--sem-simetria", action="store_true", help="não inclui a quebra de simetria")
    ap.add_argument("--limite-tempo", type=float, default=None, help="limite de tempo por solver, em segundos")
    args = ap.parse_args()

    try:
        inst = carregar(args.caminho)
    except ErroInstancia as erro:
        print(f"Erro na instância: {erro}")
        return 2

    reforcos = {
        "preprocessamento": not args.sem_preprocessamento,
        "desigualdades": not args.sem_desigualdades,
        "simetria": not args.sem_simetria,
    }
    print(f"Instância: {args.caminho} ({len(inst['I'])} atividades, {len(inst['J'])} salas-dia)")
    print(
        "Reforços: "
        + ", ".join(f"{nome} [{'ligado' if ligado else 'desligado'}]" for nome, ligado in reforcos.items())
        + f". Limite de tempo: {'sem limite' if args.limite_tempo is None else f'{args.limite_tempo} s'}"
    )

    # Condições de viabilidade da Seção 2.5: se falharem, não há o que resolver.
    problemas = verificar_viabilidade(inst)
    if problemas:
        print("Instância inviável: uma condição necessária de viabilidade falhou. Os solvers não foram executados.")
        for problema in problemas:
            print(f"  - {problema}")
        return 1
    print("Condições de viabilidade: satisfeitas (são necessárias, mas não suficientes).\n")

    resultados = [
        modelo.resolver(inst, limite_tempo=args.limite_tempo, **reforcos) for modelo in (modelo_gurobi, modelo_scip)
    ]
    imprimir_lado_a_lado(inst, resultados)
    for res in resultados:
        if res.get("mensagem"):
            print(f"Mensagem do {res['solver']}: {res['mensagem']}")

    # Validação independente de cada solução.
    print()
    tudo_certo = True
    for res in resultados:
        if res["objetivo"] is None:
            print(f"Validação {res['solver']}: sem solução para validar (status: {res['status']})")
            continue
        erros = validar(inst, res)
        tudo_certo = tudo_certo and not erros
        print(f"Validação {res['solver']}: " + ("ok" if not erros else "FALHOU: " + "; ".join(erros)))

    # Comparação entre os solvers: dois ótimos têm de ter o mesmo valor.
    otimos = [res for res in resultados if res["status"] == "ótima"]
    if len(otimos) == 2:
        diferenca = abs(otimos[0]["objetivo"] - otimos[1]["objetivo"])
        if diferenca <= TOLERANCIA:
            print(f"Comparação: os dois solvers encontraram o mesmo valor ótimo ({otimos[0]['objetivo']:.2f}).")
        else:
            tudo_certo = False
            print(
                f"Comparação: DIVERGÊNCIA entre os valores ótimos: {otimos[0]['solver']} = {otimos[0]['objetivo']} "
                f"e {otimos[1]['solver']} = {otimos[1]['objetivo']}."
            )
    else:
        print("Comparação: não feita, pois nem os dois solvers terminaram com status ótimo.")
    return 0 if tudo_certo else 1


if __name__ == "__main__":
    sys.exit(main())
