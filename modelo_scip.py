"""Modelo das Seções 2.4 e 2.5 do relatório resolvido com o SCIP (pyscipopt)."""

from pyscipopt import Model, quicksum

from instancia import grupos_identicos, pares_x


def resolver(
    inst, preprocessamento=True, desigualdades=True, simetria=True, limite_tempo=None, threads=None, semente=None
):
    """Constrói e resolve o modelo; devolve um dicionário com os resultados.

    O SCIP resolve sempre em uma thread, então `threads` é ignorado e só
    aparece na saída; `semente` desloca as sementes aleatórias do SCIP.
    """
    I, J, d, T, c, r, e = (inst[chave] for chave in ("I", "J", "d", "T", "c", "r", "e"))

    m = Model("alocacao_de_atividades")
    m.hideOutput()  # sem o log do solver
    if limite_tempo is not None:
        m.setParam("limits/time", limite_tempo)
    if semente is not None:
        m.setParam("randomization/randomseedshift", semente)

    # Variáveis: y_j = 1 se a sala-dia j é aberta; x_ij = 1 se a atividade i
    # ocorre na sala-dia j. O pré-processamento deixa de criar os x_ij que
    # só poderiam valer 0.
    pares = pares_x(inst, preprocessamento)
    y = {j: m.addVar(vtype="B", name=f"y_{j}") for j in J}
    x = {(i, j): m.addVar(vtype="B", name=f"x_{i}_{j}") for i, j in pares}

    # Função objetivo: custo fixo das salas-dia abertas + custo por minuto usado.
    m.setObjective(
        quicksum(c[j] * y[j] for j in J) + quicksum(r[j] * d[i] * x[i, j] for i, j in pares),
        "minimize",
    )

    # Atribuição: cada atividade ocorre em exatamente uma sala-dia.
    for i in I:
        m.addCons(quicksum(x[i, j] for j in J if (i, j) in x) == 1, name=f"atribuicao_{i}")

    # Capacidade: a duração total cabe na janela, e só se a sala-dia estiver aberta.
    for j in J:
        m.addCons(quicksum(d[i] * x[i, j] for i in I if (i, j) in x) <= T[j] * y[j], name=f"capacidade_{j}")

    # Elegibilidade: x_ij <= e_ij.
    for i, j in pares:
        m.addCons(x[i, j] <= e[i, j], name=f"elegibilidade_{i}_{j}")

    # Reforço: desigualdades válidas x_ij <= y_j.
    if desigualdades:
        for i, j in pares:
            m.addCons(x[i, j] <= y[j], name=f"desigualdade_{i}_{j}")

    # Reforço: quebra de simetria y_j >= y_{j+1} dentro de cada grupo de salas-dia idênticas.
    if simetria:
        for grupo in grupos_identicos(inst):
            for j1, j2 in zip(grupo, grupo[1:]):
                m.addCons(y[j1] >= y[j2], name=f"simetria_{j1}_{j2}")

    m.optimize()

    status = m.getStatus()
    tem_solucao = m.getNSols() > 0
    resultado = {
        "solver": f"SCIP {m.version()}",
        "status": status,
        "n_x": len(x),
        "n_y": len(y),
        "objetivo": None,
        "limitante": None,
        "gap": None,
        "tempo": m.getSolvingTime(),
        "nos": m.getNNodes(),
        "threads": "1 (o SCIP roda em uma thread)",
        "abertas": [],
        "alocacao": {},
    }
    if status == "optimal":
        resultado["status"] = "ótima"
    elif status in ("infeasible", "inforunbd"):
        # O objetivo é limitado inferiormente (custos >= 0), então
        # "inforunbd" só pode significar infactível.
        resultado["status"] = "infactível"
    elif status == "timelimit":
        resultado["status"] = "limite de tempo (com solução)" if tem_solucao else "limite de tempo (sem solução)"

    # Sem limitante se o problema é infactível ou se o solver ainda não calculou um.
    if resultado["status"] != "infactível" and not m.isInfinity(abs(m.getDualbound())):
        resultado["limitante"] = m.getDualbound()
    if tem_solucao:
        sol = m.getBestSol()
        resultado["objetivo"] = m.getSolObjVal(sol)
        # |objetivo - limitante| / min(|objetivo|, |limitante|); infinito enquanto o limitante é nulo.
        resultado["gap"] = None if m.isInfinity(m.getGap()) else m.getGap()
        resultado["abertas"] = [j for j in J if m.getSolVal(sol, y[j]) > 0.5]
        # Atividades de cada sala-dia que recebeu alguma.
        for i, j in pares:
            if m.getSolVal(sol, x[i, j]) > 0.5:
                resultado["alocacao"].setdefault(j, []).append(i)
    return resultado
