"""Modelo das Seções 2.4 e 2.5 do relatório resolvido com o Gurobi (gurobipy)."""

import gurobipy as gp
from gurobipy import GRB

from instancia import grupos_identicos, pares_x


def resolver(
    inst, preprocessamento=True, desigualdades=True, simetria=True, limite_tempo=None, threads=None, semente=None
):
    """Constrói e resolve o modelo; devolve um dicionário com os resultados."""
    I, J, d, T, c, r, e = (inst[chave] for chave in ("I", "J", "d", "T", "c", "r", "e"))
    versao = gp.gurobi.version()
    resultado = {
        "solver": f"Gurobi {versao[0]}.{versao[1]}",
        "status": "não resolvido",
        "threads": "padrão" if threads is None else str(threads),
        "n_x": None,
        "n_y": None,
        "objetivo": None,
        "limitante": None,
        "gap": None,
        "tempo": None,
        "nos": None,
        "abertas": [],
        "alocacao": {},
    }
    try:
        m = gp.Model("alocacao_de_atividades")
        m.Params.OutputFlag = 0  # sem o log do solver
        m.Params.MIPGap = 0  # mesma tolerância do SCIP: só para com a otimalidade provada
        if limite_tempo is not None:
            m.Params.TimeLimit = limite_tempo
        if threads is not None:
            m.Params.Threads = threads
        if semente is not None:
            m.Params.Seed = semente

        # Variáveis: y_j = 1 se a sala-dia j é aberta; x_ij = 1 se a atividade i
        # ocorre na sala-dia j. O pré-processamento deixa de criar os x_ij que
        # só poderiam valer 0.
        pares = pares_x(inst, preprocessamento)
        y = m.addVars(J, vtype=GRB.BINARY, name="y")
        x = m.addVars(pares, vtype=GRB.BINARY, name="x")

        # Função objetivo: custo fixo das salas-dia abertas + custo por minuto usado.
        m.setObjective(
            gp.quicksum(c[j] * y[j] for j in J) + gp.quicksum(r[j] * d[i] * x[i, j] for i, j in pares),
            GRB.MINIMIZE,
        )

        # Atribuição: cada atividade ocorre em exatamente uma sala-dia.
        for i in I:
            m.addConstr(gp.quicksum(x[i, j] for j in J if (i, j) in x) == 1, name=f"atribuicao_{i}")

        # Capacidade: a duração total cabe na janela, e só se a sala-dia estiver aberta.
        for j in J:
            m.addConstr(
                gp.quicksum(d[i] * x[i, j] for i in I if (i, j) in x) <= T[j] * y[j], name=f"capacidade_{j}"
            )

        # Elegibilidade: x_ij <= e_ij.
        for i, j in pares:
            m.addConstr(x[i, j] <= e[i, j], name=f"elegibilidade_{i}_{j}")

        # Reforço: desigualdades válidas x_ij <= y_j.
        if desigualdades:
            for i, j in pares:
                m.addConstr(x[i, j] <= y[j], name=f"desigualdade_{i}_{j}")

        # Reforço: quebra de simetria y_j >= y_{j+1} dentro de cada grupo de salas-dia idênticas.
        if simetria:
            for grupo in grupos_identicos(inst):
                for j1, j2 in zip(grupo, grupo[1:]):
                    m.addConstr(y[j1] >= y[j2], name=f"simetria_{j1}_{j2}")

        resultado["n_x"], resultado["n_y"] = len(x), len(y)
        m.optimize()
        resultado["tempo"] = m.Runtime
        resultado["nos"] = m.NodeCount

        tem_solucao = m.SolCount > 0
        if m.Status == GRB.OPTIMAL:
            resultado["status"] = "ótima"
        elif m.Status in (GRB.INFEASIBLE, GRB.INF_OR_UNBD):
            # O objetivo é limitado inferiormente (custos >= 0), então
            # INF_OR_UNBD só pode significar infactível.
            resultado["status"] = "infactível"
        elif m.Status == GRB.TIME_LIMIT:
            resultado["status"] = "limite de tempo (com solução)" if tem_solucao else "limite de tempo (sem solução)"
        else:
            resultado["status"] = f"código {m.Status}"

        # Sem limitante se o problema é infactível ou se o solver ainda não calculou um.
        if resultado["status"] != "infactível" and abs(m.ObjBound) < GRB.INFINITY:
            resultado["limitante"] = m.ObjBound
        if tem_solucao:
            resultado["objetivo"] = m.ObjVal
            resultado["gap"] = m.MIPGap  # |limitante - objetivo| / |objetivo|
            resultado["abertas"] = [j for j in J if y[j].X > 0.5]
            # Atividades de cada sala-dia que recebeu alguma.
            for i, j in pares:
                if x[i, j].X > 0.5:
                    resultado["alocacao"].setdefault(j, []).append(i)
    except gp.GurobiError as erro:
        # Por exemplo, modelo maior do que a licença restrita permite.
        resultado["status"] = "erro do Gurobi"
        resultado["mensagem"] = str(erro)
    return resultado
