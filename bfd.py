def solver(inst, regra="tempo"):
    I, J, d, T, c, r, e = (inst[chave] for chave in ("I", "J", "d", "T", "c", "r", "e"))

    # Ordenando as atividades em ordem decrescente de duração
    ordem = sorted(I, key=lambda i: d[i], reverse=True)

    # Inicializando o dicionário de tempo alocado para cada sala
    carga = {j: 0 for j in J}

    # Criando o set de salas abertas
    abertas = set()

    # Inicializando o dicionário de alocação da atividade i na sala j
    x = {(i, j): 0 for i in I for j in J}

    for i in ordem:
        candidatas = [j for j in abertas
                      if e[i, j] == 1 and carga[j] + d[i] <= T[j]]

        # Cenário em que a duração da atividade não ultrapassa o tempo disponível da sala
        if candidatas:
            j = min(candidatas, key=lambda j: T[j] - carga[j] - d[i])

        # Cenário em que torna-se necessário a abertura de uma nova sala
        else:
            novas = [j for j in J
                     if j not in abertas and e[i, j] == 1 and d[i] <= T[j]]
            
            # Cenário otimista
            if regra == "tempo":
                chave = lambda j: c[j] / T[j] + r[j]

            # Cenário pessimista
            elif regra == "absoluto":
                chave = lambda j: c[j] + r[j] * d[i]
            else:
                raise ValueError(f"Regra desconhecida: {regra}")

            # Extraindo o elemento de menor custo e adicionando na lista das sala abertas
            j = min(novas, key=chave)
            abertas.add(j)

        # Atualizando a carga da sala e o dicionário de alocação
        carga[j] += d[i]
        x[i, j] = 1

    custo = sum(c[j] for j in abertas) + sum(r[j] * carga[j] for j in J)
    return x, custo

def solver_multi(inst):
    return min((solver(inst, regra) for regra in ("tempo", "absoluto")),
               key=lambda sol: sol[1])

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
        ("Variáveis x / y", [f"{len(I) * len(J)} / {len(J)}"] * len(solucoes)),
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

        

                
        

        
