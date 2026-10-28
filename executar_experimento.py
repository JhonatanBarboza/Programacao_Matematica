"""Experimento na instância grande: configuração padrão com 3 sementes, ablação dos reforços
e uma execução do Gurobi com o número de threads padrão.

Uso:  python executar_experimento.py [caminho.json] [--limite-tempo SEGUNDOS] [--saida CSV]

Cada execução grava uma linha no CSV (padrão: resultados/experimento.csv), logo ao terminar.
"""

import argparse
import csv
import sys
import time
from pathlib import Path

import modelo_gurobi
import modelo_scip
from instancia import ErroInstancia, carregar, verificar_viabilidade

RAIZ = Path(__file__).resolve().parent
PADRAO = {"preprocessamento": True, "desigualdades": True, "simetria": True}
COLUNAS = [
    "instancia", "solver", "reforcos", "threads", "semente", "status", "objetivo", "limitante",
    "gap", "gap_comum", "nos", "tempo", "salas_abertas",
]


def execucoes():
    """Lista de (modelo, reforços, threads, semente), na ordem em que são rodadas."""
    lista = []
    # Configuração padrão: todos os reforços, 3 sementes, 1 thread.
    for semente in (1, 2, 3):
        for modelo in (modelo_gurobi, modelo_scip):
            lista.append((modelo, PADRAO, 1, semente))
    # Ablação, semente 1: um reforço desligado de cada vez e todos desligados.
    for desligados in (["preprocessamento"], ["desigualdades"], ["simetria"], list(PADRAO)):
        reforcos = {nome: nome not in desligados for nome in PADRAO}
        for modelo in (modelo_gurobi, modelo_scip):
            lista.append((modelo, reforcos, 1, 1))
    # Gurobi com o número de threads padrão.
    lista.append((modelo_gurobi, PADRAO, None, 1))
    return lista


def descrever(reforcos):
    ativos = [nome for nome, ligado in reforcos.items() if ligado]
    return "+".join(ativos) if ativos else "nenhum"


def main():
    ap = argparse.ArgumentParser(description="Roda o experimento na instância grande.")
    ap.add_argument("caminho", nargs="?", default=RAIZ / "instancias" / "teste_grande.json")
    ap.add_argument("--limite-tempo", type=float, default=300, help="limite por execução, em segundos (padrão: 300)")
    ap.add_argument("--saida", default=RAIZ / "resultados" / "experimento.csv")
    args = ap.parse_args()

    try:
        inst = carregar(args.caminho)
    except ErroInstancia as erro:
        print(f"Erro na instância: {erro}")
        return 2
    if verificar_viabilidade(inst):
        print("Instância inviável pelas condições necessárias; experimento não executado.")
        return 1

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    nome = Path(args.caminho).name
    lista = execucoes()
    print(f"Instância: {args.caminho} ({len(inst['I'])} atividades, {len(inst['J'])} salas-dia)")
    print(f"{len(lista)} execuções, limite de {args.limite_tempo} s cada; resultados em {saida}", flush=True)

    with open(saida, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(COLUNAS)
        for numero, (modelo, reforcos, threads, semente) in enumerate(lista, start=1):
            inicio = time.strftime("%H:%M:%S")
            res = modelo.resolver(inst, limite_tempo=args.limite_tempo, threads=threads, semente=semente, **reforcos)
            # Gap com a mesma definição nos dois solvers: (objetivo - limitante) / objetivo.
            gap_comum = None
            if res["objetivo"] is not None and res["limitante"] is not None and res["objetivo"] != 0:
                gap_comum = (res["objetivo"] - res["limitante"]) / abs(res["objetivo"])
            linha = [
                nome, res["solver"], descrever(reforcos), "padrão" if threads is None else threads, semente,
                res["status"], res["objetivo"], res["limitante"], res["gap"], gap_comum, res["nos"],
                res["tempo"], len(res["abertas"]) if res["objetivo"] is not None else None,
            ]
            escritor.writerow(linha)
            arquivo.flush()
            print(
                f"[{numero}/{len(lista)}] início {inicio} | {res['solver']} | {descrever(reforcos)} | "
                f"threads {linha[3]} | semente {semente} | {res['status']} | objetivo {res['objetivo']} | "
                f"limitante {res['limitante']} | gap {res['gap']} | nós {res['nos']} | tempo {res['tempo']} s",
                flush=True,
            )
            if res.get("mensagem"):
                print(f"  mensagem: {res['mensagem']}", flush=True)
    print("Experimento concluído.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
