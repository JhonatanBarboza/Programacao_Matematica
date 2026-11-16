"""Resolve uma instância com Gurobi e SCIP e compara os resultados.

Uso:  python main.py [caminho.json] [--sem-preprocessamento] [--sem-desigualdades]
                     [--sem-simetria] [--limite-tempo SEGUNDOS] [--threads N] [--semente S]

Sem caminho, usa instancias/exemplo.json (exemplo ilustrativo do relatório).
"""

import argparse
import sys
import time
from pathlib import Path

import modelo_gurobi
import modelo_scip
import bfd
from instancia import ErroInstancia, carregar, verificar_viabilidade

EXEMPLO = Path(__file__).resolve().parent / "instancias" / "exemplo.json"
TOLERANCIA = 1e-6


def numero(valor, formato):
    return "-" if valor is None else format(valor, formato)


def imprimir_lado_a_lado(inst, resultados):
    linhas = [
        ("Solver", [res["solver"] for res in resultados]),
        ("Variáveis x / y", [f"{numero(res['n_x'], 'd')} / {numero(res['n_y'], 'd')}" for res in resultados]),
        ("Threads", [res["threads"] for res in resultados]),
        ("Status", [res["status"] for res in resultados]),
        ("Função objetivo", [numero(res["objetivo"], ".2f") for res in resultados]),
        ("Melhor limitante", [numero(res["limitante"], ".2f") for res in resultados]),
        ("Gap de otimalidade (%)", [numero(None if res["gap"] is None else 100 * res["gap"], ".4f") for res in resultados]),
        ("Nós explorados", [numero(res["nos"], ".0f") for res in resultados]),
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
    ap.add_argument("--threads", type=int, default=None, help="threads do Gurobi (o SCIP usa uma thread)")
    ap.add_argument("--semente", type=int, default=None, help="semente aleatória dos dois solvers")
    ap.add_argument("--bfd-completo", action="store_true",
                    help="BFD testa também a ordem 'restrita' (menos salas-dia elegíveis primeiro)")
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
        + f". Threads: {'padrão' if args.threads is None else args.threads}"
        + f". Semente: {'padrão' if args.semente is None else args.semente}"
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
        modelo.resolver(inst, limite_tempo=args.limite_tempo, threads=args.threads, semente=args.semente, **reforcos)
        for modelo in (modelo_gurobi, modelo_scip)
    ]

    imprimir_lado_a_lado(inst, resultados)
    for res in resultados:
        if res.get("mensagem"):
            print(f"Mensagem do {res['solver']}: {res['mensagem']}")

    print()
    # Comparação entre os solvers: dois ótimos têm de ter o mesmo valor.
    otimos = [res for res in resultados if res["status"] == "ótima"]
    if len(otimos) == 2:
        diferenca = abs(otimos[0]["objetivo"] - otimos[1]["objetivo"])
        if diferenca <= TOLERANCIA:
            print(f"Comparação: os dois solvers encontraram o mesmo valor ótimo ({otimos[0]['objetivo']:.2f}).")
        else:
            print(
                f"Comparação: DIVERGÊNCIA entre os valores ótimos: {otimos[0]['solver']} = {otimos[0]['objetivo']} "
                f"e {otimos[1]['solver']} = {otimos[1]['objetivo']}."
            )
            return 1
    else:
        print("Comparação: não feita, pois nem os dois solvers terminaram com status ótimo.")

    print()
    ordens = ("duracao", "restrita") if args.bfd_completo else ("duracao",)
    t0 = time.perf_counter()
    try:
        x, custo = bfd.solver_multi(inst, ordens=ordens)
    except bfd.SemSolucaoBFD as erro:
        print(f"BFD: não encontrou solução viável ({erro}).")
    else:
        tempo = time.perf_counter() - t0
        bfd.print_solucao(inst, x, custo, tempo=tempo)
        if otimos:
            ref = otimos[0]["objetivo"]
            print(f"\nGap do BFD em relação ao ótimo ({ref:.2f}): {100 * (custo - ref) / ref:.2f}%")
        else:
            print("\nGap do BFD: não calculado, pois nenhum solver terminou com status ótimo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
