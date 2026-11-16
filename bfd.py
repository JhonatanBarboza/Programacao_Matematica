from itertools import product

from instancia import pares_x

REGRAS = ("tempo", "absoluto")
ORDENS = ("duracao", "restrita")


class SemSolucaoBFD(Exception):
    """O BFD não conseguiu alocar todas as atividades (indivisibilidade)."""


def solver(inst, regra="tempo", ordem="duracao"):
    """Best-Fit Decreasing com abertura de sala-dia por regra de custo.

    regra: "tempo" (c/T + r) ou "absoluto" (c + r*d_i), usada ao abrir uma sala-dia.
    ordem: "duracao" (maior duração primeiro) ou "restrita" (menos salas-dia
           elegíveis primeiro; desempate por maior duração e depois por índice).
    Levanta SemSolucaoBFD se alguma atividade não couber em nenhuma sala-dia.
    """
    I, J, d, T, c, r, e = (inst[chave] for chave in ("I", "J", "d", "T", "c", "r", "e"))

    if regra == "tempo":
        chave_nova = lambda j, i: (c[j] / T[j] + r[j], j)
    elif regra == "absoluto":
        chave_nova = lambda j, i: (c[j] + r[j] * d[i], j)
    else:
        raise ValueError(f"Regra desconhecida: {regra}")

    if ordem == "duracao":
        ordenacao = sorted(I, key=lambda i: (-d[i], i))
    elif ordem == "restrita":
        n_elegiveis = {i: sum(1 for j in J if e[i, j] == 1 and d[i] <= T[j]) for i in I}
        ordenacao = sorted(I, key=lambda i: (n_elegiveis[i], -d[i], i))
    else:
        raise ValueError(f"Ordem desconhecida: {ordem}")

    carga = {j: 0 for j in J}
    abertas = []  # na ordem de abertura
    x = {(i, j): 0 for i in I for j in J}

    for i in ordenacao:
        candidatas = [j for j in sorted(abertas)
                      if e[i, j] == 1 and carga[j] + d[i] <= T[j]]

        if candidatas:
            # Menor folga residual; desempate por menor r_j e depois por índice.
            j = min(candidatas, key=lambda j: (T[j] - carga[j] - d[i], r[j], j))
        else:
            novas = [j for j in sorted(J)
                     if j not in abertas and e[i, j] == 1 and d[i] <= T[j]]
            if not novas:
                raise SemSolucaoBFD(f"atividade {i} ({d[i]} min) não coube em nenhuma sala-dia")
            j = min(novas, key=lambda j: chave_nova(j, i))
            abertas.append(j)

        carga[j] += d[i]
        x[i, j] = 1

    custo = sum(c[j] for j in abertas) + sum(r[j] * carga[j] for j in J)
    return x, custo


def solver_multi(inst, ordens=("duracao",), regras=REGRAS):
    """Melhor solução entre todas as combinações (ordem, regra) que tiveram sucesso.

    Levanta SemSolucaoBFD se todas as combinações falharem.
    """
    solucoes = []
    for ordem, regra in product(ordens, regras):
        try:
            solucoes.append(solver(inst, regra, ordem))
        except SemSolucaoBFD:
            pass
    if not solucoes:
        raise SemSolucaoBFD("nenhuma combinação de ordem e regra conseguiu alocar todas as atividades")
    return min(solucoes, key=lambda sol: sol[1])


def print_solucao(inst, x, custo, metodo="BFD", tempo=None):
    """Imprime uma única solução no formato tabular."""
    print_comparacao(inst, [{"metodo": metodo, "x": x, "custo": custo, "tempo": tempo}])


def print_comparacao(inst, solucoes):
    """
    solucoes: lista de dicts com chaves
        metodo (str), x (dict), custo (float), tempo (float ou None)
    Cada solução vira uma coluna.
    """
    I, J = inst["I"], inst["J"]
    tipo = inst.get("tipo", {})  # opcional: {j: "auditório", ...}

    def atividades(s, j):
        return [i for i in I if s["x"][i, j] == 1]

    abertas = [[j for j in J if atividades(s, j)] for s in solucoes]

    linhas = [
        ("Método", [s["metodo"] for s in solucoes]),
        ("Variáveis x / y", [f"{len(pares_x(inst, True))} / {len(J)}"] * len(solucoes)),
        ("Status", ["heurística"] * len(solucoes)),
        ("Função objetivo", [f"{s['custo']:.2f}" for s in solucoes]),
        ("Tempo de processamento (s)",
         [f"{s['tempo']:.4f}" if s.get("tempo") is not None else "—" for s in solucoes]),
        ("Salas-dia abertas", [str(a) for a in abertas]),
    ]

    for j in J:
        rotulo = f"Sala-dia {j}" + (f" ({tipo[j]})" if j in tipo else "")
        valores = []
        for s in solucoes:
            ats = atividades(s, j)
            valores.append(str(ats) if ats else "fechada")
        linhas.append((rotulo, valores))

    w0 = max(len(l[0]) for l in linhas) + 2
    w = max(len(v) for _, vals in linhas for v in vals) + 3

    for rotulo, valores in linhas:
        print(f"{rotulo:<{w0}}" + "".join(f"{v:<{w}}" for v in valores))
