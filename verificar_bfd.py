"""Verificação independente da heurística bfd.py.

Uso: python verificar_bfd.py
Gera resultados/bfd.csv e usa resultados/cache_otimos.json (ótimos do SCIP) como cache.
"""

import copy
import csv
import json
import random
import statistics
import tempfile
from pathlib import Path
import time
import traceback

import bfd
import modelo_scip
from instancia import carregar, verificar_viabilidade

RAIZ = Path(__file__).resolve().parent
CACHE = RAIZ / "resultados" / "cache_otimos.json"
CSV = RAIZ / "resultados" / "bfd.csv"
OTIMO = {"instancias/exemplo.json": 3365, "instancias/teste_grande.json": 41164}
EPS = 1e-6


# --------------------------------------------------------------------------- #
# 1. Validador independente (não usa nada de bfd.py)
# --------------------------------------------------------------------------- #
def validar(inst, x, custo_informado=None):
    """Devolve (lista_de_erros, custo_recalculado)."""
    I, J, d, T, c, r, e = (inst[k] for k in ("I", "J", "d", "T", "c", "r", "e"))
    erros = []
    carga = {j: 0 for j in J}
    for i in I:
        alocadas = [j for j in J if x.get((i, j), 0) == 1]
        outros = [v for (ii, jj), v in x.items() if ii == i and v not in (0, 1)]
        if len(alocadas) != 1 or outros:
            erros.append(f"(a) atividade {i} em {len(alocadas)} salas-dia")
        for j in alocadas:
            if e[i, j] != 1:
                erros.append(f"(b) atividade {i} em sala-dia {j} inelegível")
            carga[j] += d[i]
    for j in J:
        if carga[j] > T[j] + EPS:
            erros.append(f"(c) sala-dia {j}: carga {carga[j]} > janela {T[j]}")
    custo = sum(c[j] for j in J if carga[j] > 0) + sum(r[j] * carga[j] for j in J)
    if custo_informado is not None and abs(custo - custo_informado) > EPS:
        erros.append(f"(d) custo informado {custo_informado} != recalculado {custo}")
    return erros, custo


def n_abertas(inst, x):
    return len({j for (i, j), v in x.items() if v == 1})


def tentar(f, inst, *a):
    """Roda f; devolve ((x, custo), None) ou (None, exceção)."""
    try:
        return f(inst, *a), None
    except Exception as ex:  # noqa: BLE001
        return None, ex


# --------------------------------------------------------------------------- #
# 2. Cache de ótimos (SCIP) e configurações do BFD
# --------------------------------------------------------------------------- #
_cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}


def otimo_scip(inst, chave, limite=20):
    """Ótimo do SCIP com cache em JSON chaveado por 'semente:tamanho'. Devolve (status, objetivo)."""
    if chave not in _cache:
        res = modelo_scip.resolver(inst, limite_tempo=limite)
        _cache[chave] = [res["status"], res.get("objetivo")]
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(_cache, ensure_ascii=False, indent=0))
    return tuple(_cache[chave])


CONFIGS = {
    "duracao x tempo": lambda inst: bfd.solver(inst, "tempo", "duracao"),
    "duracao x absoluto": lambda inst: bfd.solver(inst, "absoluto", "duracao"),
    "duracao x multi": lambda inst: bfd.solver_multi(inst),
    "restrita x tempo": lambda inst: bfd.solver(inst, "tempo", "restrita"),
    "restrita x absoluto": lambda inst: bfd.solver(inst, "absoluto", "restrita"),
    "completo": lambda inst: bfd.solver_multi(inst, ordens=("duracao", "restrita")),
}
BASE = "duracao x multi"  # BFD puro (comportamento padrão)


def medir(f, inst, reps):
    """Média e desvio padrão amostral (ms) de `reps` execuções, cada uma cronometrada."""
    tempos = []
    for _ in range(reps):
        t0 = time.perf_counter()
        try:
            f(inst)
        except bfd.SemSolucaoBFD:
            pass
        tempos.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(tempos), (statistics.stdev(tempos) if reps > 1 else 0.0)


def avaliar(nome, inst, otimo, reps, linhas, violacoes):
    for cfg, f in CONFIGS.items():
        sol, ex = tentar(f, inst)
        linha = dict(instancia=nome, configuracao=cfg, status="ok", custo="", **{"ótimo_ref": otimo if otimo is not None else ""},
                     gap_pct="", salas_abertas="", tempo_ms="", tempo_dp_ms="")
        if ex is not None:
            if not isinstance(ex, bfd.SemSolucaoBFD):
                violacoes.append((nome, cfg, f"exceção inesperada {type(ex).__name__}: {ex}"))
            linha["status"] = "sem_solucao"
        else:
            x, custo = sol
            erros, _ = validar(inst, x, custo)
            if erros:
                violacoes.append((nome, cfg, erros[:2]))
            linha["custo"] = custo
            linha["salas_abertas"] = n_abertas(inst, x)
            if otimo is not None:
                if custo < otimo - EPS:
                    violacoes.append((nome, cfg, f"custo {custo} < ótimo {otimo}"))
                linha["gap_pct"] = round((custo - otimo) / otimo * 100, 4)
        media, dp = medir(f, inst, reps)
        linha["tempo_ms"], linha["tempo_dp_ms"] = round(media, 4), round(dp, 4)
        linhas.append(linha)


# --------------------------------------------------------------------------- #
# 3. Instâncias aleatórias
# --------------------------------------------------------------------------- #
COMPAT = {
    "palestra": ["auditório"],
    "workshop": ["auditório", "sala de aula"],
    "roda": ["sala de aula"],
    "minicurso": ["sala de aula", "laboratório"],
}
DUR = {"palestra": (30, 90), "workshop": (60, 120), "roda": (30, 60), "minicurso": (120, 240)}


def gerar(seed, n):
    rng = random.Random(seed)
    m = rng.randint(max(3, n // 3), max(4, n))
    tipos_sala = ["auditório", "sala de aula", "laboratório"]
    salas = []
    for j in range(m):
        tipo = tipos_sala[j % 3] if j < 3 else rng.choice(tipos_sala)
        T = rng.choice([240, 360, 480])
        salas.append((tipo, T, round(2 * T * (1 + rng.uniform(-0.1, 0.1))), rng.choice([0, 1, 1, 2, 3])))
    ativ = []
    for _ in range(n):
        t = rng.choice(list(COMPAT))
        lo, hi = DUR[t]
        ativ.append((t, rng.randrange(lo, hi + 1, 5)))
    I = list(range(1, n + 1))
    J = list(range(1, m + 1))
    inst = {
        "I": I, "J": J,
        "d": {i: ativ[i - 1][1] for i in I},
        "T": {j: salas[j - 1][1] for j in J},
        "c": {j: salas[j - 1][2] for j in J},
        "r": {j: salas[j - 1][3] for j in J},
        "k": {i: ativ[i - 1][0] for i in I},
        "l": {j: salas[j - 1][0] for j in J},
        "compatibilidade": COMPAT,
    }
    inst["e"] = {(i, j): int(inst["l"][j] in COMPAT[inst["k"][i]]) for i in I for j in J}
    return inst


def tarefa3(n_inst=400):
    print("=" * 78)
    print("Avaliação: exemplo, teste_grande e aleatórias (n entre 5 e 30)")
    print("=" * 78)
    linhas, violacoes = [], []
    for caminho, otimo in OTIMO.items():
        inst = carregar(caminho)
        avaliar(caminho.split("/")[-1].replace(".json", ""), inst, otimo, 30, linhas, violacoes)

    rng = random.Random(12345)
    geradas, descartadas, scip_nao_otimo = 0, 0, 0
    seed = 0
    while geradas < n_inst:
        seed += 1
        n = rng.randint(5, 30)
        inst = gerar(seed, n)
        if verificar_viabilidade(inst):
            descartadas += 1
            continue
        geradas += 1
        status, otimo = otimo_scip(inst, f"{seed}:{n}")
        if status != "ótima":
            scip_nao_otimo += 1
            otimo = None
        avaliar(f"rand_s{seed}_n{n}", inst, otimo, 20, linhas, violacoes)

    CSV.parent.mkdir(exist_ok=True)
    with open(CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    print(f"{geradas} aleatórias ({descartadas} descartadas pela Seção 2.5; SCIP sem ótimo em {scip_nao_otimo}). "
          f"CSV: {CSV} ({len(linhas)} linhas)")
    print(f"Violações de (a)/(b)/(c)/custo/cota/exceção inesperada: {len(violacoes)} {violacoes[:5]}\n")

    # Instâncias do relatório.
    print(f"{'instância':<13}{'configuração':<22}{'status':<13}{'custo':>8}{'salas':>6}{'tempo ms':>10}{'dp ms':>8}{'gap %':>8}")
    for l in linhas:
        if l["instancia"] in ("exemplo", "teste_grande"):
            print(f"{l['instancia']:<13}{l['configuracao']:<22}{l['status']:<13}{l['custo']:>8}{l['salas_abertas']:>6}"
                  f"{l['tempo_ms']:>10}{l['tempo_dp_ms']:>8}{l['gap_pct']:>8}")

    # Resumo por configuração (todas as instâncias do CSV).
    print("\nResumo por configuração (todas as instâncias, incl. exemplo e teste_grande)")
    print(f"{'configuração':<22}{'falhas':>7}{'gap médio %':>13}{'gap máx %':>11}{'ótimos':>8}{'com ref':>9}{'tempo médio ms':>16}")
    for cfg in CONFIGS:
        ls = [l for l in linhas if l["configuracao"] == cfg]
        falhas = sum(l["status"] == "sem_solucao" for l in ls)
        gaps = [l["gap_pct"] for l in ls if l["gap_pct"] != ""]
        otm = sum(g <= 1e-9 for g in gaps)
        tm = sum(l["tempo_ms"] for l in ls) / len(ls)
        print(f"{cfg:<22}{falhas:>7}{sum(gaps)/len(gaps):>13.2f}{max(gaps):>11.2f}{otm:>8}{len(gaps):>9}{tm:>16.4f}")

    # Comparação pareada com o BFD puro.
    print(f"\nComparação pareada com o BFD puro ('{BASE}'), por instância")
    base = {l["instancia"]: l for l in linhas if l["configuracao"] == BASE}
    print(f"{'configuração':<22}{'mais falhas':>12}{'menos falhas':>13}{'custo pior':>11}{'custo melhor':>13}{'igual':>7}")
    for cfg in CONFIGS:
        if cfg == BASE:
            continue
        mf = lf = pior = melhor = igual = 0
        for l in (l for l in linhas if l["configuracao"] == cfg):
            b = base[l["instancia"]]
            if l["status"] != "ok" and b["status"] == "ok":
                mf += 1
            elif l["status"] == "ok" and b["status"] != "ok":
                lf += 1
            elif l["status"] == "ok":
                if l["custo"] > b["custo"] + EPS:
                    pior += 1
                elif l["custo"] < b["custo"] - EPS:
                    melhor += 1
                else:
                    igual += 1
        print(f"{cfg:<22}{mf:>12}{lf:>13}{pior:>11}{melhor:>13}{igual:>7}")
    print()


# --------------------------------------------------------------------------- #
# Escalabilidade (sem solver; cota inferior simples)
# --------------------------------------------------------------------------- #
def cota_inferior(inst):
    """LB = Σ_i d_i · min{r_j : j elegível para i} + D · min_j (c_j / T_j), com D = Σ d_i.

    Validade: para qualquer conjunto aberto S, Σ_{j∈S} c_j = Σ (c_j/T_j)·T_j >= min(c/T) · Σ_{S} T_j >= min(c/T) · D,
    pois a capacidade aberta tem de cobrir a demanda total.
    """
    I, J, d, T, c, r, e = (inst[k] for k in ("I", "J", "d", "T", "c", "r", "e"))
    variavel = sum(d[i] * min(r[j] for j in J if e[i, j] == 1 and d[i] <= T[j]) for i in I)
    fixo = sum(d.values()) * min(c[j] / T[j] for j in J)
    return variavel + fixo


def escalabilidade():
    import gerar_instancia as gi
    print("=" * 78)
    print("Escalabilidade — BFD completo (ocupação 0.95, semente 2)")
    print("=" * 78)
    print(f"{'n alvo':>7}{'n':>6}{'m':>6}{'custo':>10}{'cota inf.':>11}{'custo/cota':>12}{'salas':>7}{'tempo (ms)':>12}")
    for alvo in (100, 200, 500, 1000, 2000):
        # n(m) é aproximadamente linear: estima m e refina localmente.
        n0 = len(gi.gerar(60, 0.95, 2, 2.0, 0.6)[0]["atividades"])
        m0 = max(3, round(60 * alvo / n0))
        melhor = min(range(max(3, m0 - 8), m0 + 9),
                     key=lambda m: abs(len(gi.gerar(m, 0.95, 2, 2.0, 0.6)[0]["atividades"]) - alvo))
        dados = gi.gerar(melhor, 0.95, 2, 2.0, 0.6)[0]
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "inst.json"
            caminho.write_text(json.dumps(dados, ensure_ascii=False))
            inst = carregar(str(caminho))
        reps = 20 if alvo <= 500 else 3
        sol, ex = tentar(CONFIGS["completo"], inst)
        if ex is not None:
            print(f"{alvo:>7}{len(inst['I']):>6}{len(inst['J']):>6}  sem solução: {ex}")
            continue
        x, custo = sol
        erros, _ = validar(inst, x, custo)
        lb = cota_inferior(inst)
        t, _ = medir(CONFIGS["completo"], inst, reps)
        print(f"{alvo:>7}{len(inst['I']):>6}{len(inst['J']):>6}{custo:>10.0f}{lb:>11.0f}{custo/lb:>12.3f}"
              f"{n_abertas(inst, x):>7}{t:>12.2f}  {'válida' if not erros else erros}")
    print()


# --------------------------------------------------------------------------- #
# 4. Casos de borda
# --------------------------------------------------------------------------- #
def montar(ativ, salas, compat=None):
    """ativ: [(tipo, dur)], salas: [(tipo, T, c, r)]."""
    compat = compat or COMPAT
    I = list(range(1, len(ativ) + 1))
    J = list(range(1, len(salas) + 1))
    inst = {"I": I, "J": J,
            "d": {i: ativ[i - 1][1] for i in I}, "k": {i: ativ[i - 1][0] for i in I},
            "T": {j: salas[j - 1][1] for j in J}, "l": {j: salas[j - 1][0] for j in J},
            "c": {j: salas[j - 1][2] for j in J}, "r": {j: salas[j - 1][3] for j in J},
            "compatibilidade": compat}
    inst["e"] = {(i, j): int(inst["l"][j] in compat[inst["k"][i]]) for i in I for j in J}
    return inst


def relatar(titulo, inst, esperado=None):
    print(f"--- {titulo}")
    print(f"    viabilidade 2.5: {verificar_viabilidade(inst) or 'ok'}")
    for regra in ("tempo", "absoluto"):
        sol, ex = tentar(bfd.solver, inst, regra)
        if ex:
            print(f"    [{regra}] EXCEÇÃO {type(ex).__name__}: {ex}")
        else:
            x, custo = sol
            erros, recalc = validar(inst, x, custo)
            alocs = {i: j for (i, j), v in x.items() if v == 1}
            print(f"    [{regra}] custo={custo} aloc={alocs} validação={'OK' if not erros else erros}")
    st, ot = otimo_scip(inst, "borda:" + repr(sorted(inst["d"].items())) + repr(sorted(inst["T"].items())) + repr(sorted(inst["c"].items())) + repr(sorted(inst["r"].items())) + repr(sorted(inst["e"].items())))
    print(f"    SCIP: {st} {ot}")


def tarefa4():
    print("=" * 78)
    print("TAREFA 4 — casos de borda")
    print("=" * 78)

    # (a) atividade que só cabe em uma sala-dia específica (sala 3: única com T grande;
    # uma sala-dia 1 mais barata, elegível e já aberta por outra atividade).
    inst = montar([("minicurso", 200), ("minicurso", 100), ("roda", 30)],
                  [("sala de aula", 120, 100, 1), ("sala de aula", 120, 100, 1), ("laboratório", 240, 900, 1)])
    relatar("(a) minicurso 200 só cabe na sala-dia 3 (lab, T=240)", inst)

    # (b) viável pela Seção 2.5, mas BFD falha por indivisibilidade/ordem
    print("--- (b) procurando instância viável (2.5) em que o BFD levanta exceção")
    achado = None
    for seed in range(1, 20000):
        rng = random.Random(seed)
        n = rng.randint(3, 6)
        ativ = [("roda", rng.randrange(30, 61, 5)) for _ in range(n)]
        ativ += [("workshop", rng.randrange(60, 121, 5)) for _ in range(rng.randint(0, 2))]
        salas = [(rng.choice(["auditório", "sala de aula"]), rng.choice([60, 90, 120, 150]),
                  rng.randint(50, 300), rng.randint(0, 3)) for _ in range(rng.randint(2, 3))]
        inst = montar(ativ, salas)
        if verificar_viabilidade(inst):
            continue
        sol, ex = tentar(bfd.solver_multi, inst)
        if ex:
            st, ot = otimo_scip(inst, f"borda_b:{seed}")
            if st == "ótima":     # existe solução viável, mas o BFD não a encontra
                achado = (seed, inst, ex, ot)
                break
    if achado:
        seed, inst, ex, ot = achado
        print(f"    seed={seed}: atividades={[(inst['k'][i], inst['d'][i]) for i in inst['I']]}")
        print(f"    salas={[(inst['l'][j], inst['T'][j], inst['c'][j], inst['r'][j]) for j in inst['J']]}")
        print(f"    BFD puro -> {type(ex).__name__}: {ex}   | SCIP: ótimo viável = {ot}")
        s2, ex2 = tentar(CONFIGS["completo"], inst)
        print(f"    BFD completo -> {'SemSolucaoBFD' if ex2 else f'custo {s2[1]}'}")
    else:
        print("    nenhuma instância encontrada")
    # Instância fabricada à mão: indivisibilidade pura (salas T=10, itens 6,6,... não)
    # sala T=10 x2, itens 4,4,4,4,... exemplo clássico: 3 itens de 7 em 2 salas de 10 é inviável de verdade;
    # aqui: itens 5,5,4,3,3 com salas 10 e 10 -> viável (5+5 | 4+3+3) e BFD acha. Mostramos:
    inst = montar([("roda", 55), ("roda", 55), ("roda", 40), ("roda", 30), ("roda", 30)],
                  [("sala de aula", 110, 100, 1), ("sala de aula", 110, 100, 1)])
    relatar("(b2) sanidade de empacotamento: 55,55,40,30,30 em 2 salas de 110", inst)

    # (c) empates
    inst = montar([("roda", 50), ("roda", 40), ("roda", 30), ("roda", 30)],
                  [("sala de aula", 90, 100, 1)] * 4)
    print("--- (c) empates: 4 salas-dia idênticas")
    r1 = bfd.solver(copy.deepcopy(inst), "tempo")
    r2 = bfd.solver(copy.deepcopy(inst), "tempo")
    print(f"    2 execuções idênticas? {r1 == r2}; aloc={ {i: j for (i, j), v in r1[0].items() if v} }")
    # mesma instância com salas embaralhadas na lista de iteração de 'abertas' (índices altos primeiro)
    inst2 = copy.deepcopy(inst)
    inst2["J"] = list(reversed(inst2["J"]))
    r3 = bfd.solver(inst2, "tempo")
    print(f"    com J invertida: aloc={ {i: j for (i, j), v in r3[0].items() if v} } "
          f"(mesmo custo? {r3[1] == r1[1]}; mesma alocação? {r3[0] == r1[0]})")
    # empate de folga residual entre duas salas abertas com índices diferentes
    inst3 = montar([("roda", 60), ("roda", 60), ("roda", 30)],
                   [("sala de aula", 100, 100, 1), ("sala de aula", 100, 100, 1)])
    r4 = bfd.solver(inst3, "tempo")
    print(f"    folga empatada: aloc={ {i: j for (i, j), v in r4[0].items() if v} } custo={r4[1]}")
    # ordem de iteração do set com ids grandes
    inst4 = montar([("roda", 60), ("roda", 60), ("roda", 30)],
                   [("sala de aula", 100, 100, 1)] * 2 + [("laboratório", 10, 1, 1)] * 20 +
                   [("sala de aula", 100, 100, 1)])
    sol = bfd.solver(inst4, "tempo")
    print(f"    set 'abertas': alocação {{i: j}} = { {i: j for (i, j), v in sol[0].items() if v} }")

    # (d) duração exatamente igual à janela
    inst = montar([("roda", 60), ("roda", 30)], [("sala de aula", 60, 100, 1), ("sala de aula", 90, 120, 1)])
    relatar("(d) atividade de 60 min em janela de 60 min", inst)

    # (e) r_j = 0 em alguma sala
    inst = montar([("roda", 60), ("roda", 60), ("roda", 30)],
                  [("sala de aula", 120, 100, 0), ("sala de aula", 120, 100, 3)])
    relatar("(e) r_1 = 0", inst)
    inst = montar([("roda", 60)], [("sala de aula", 120, 100, 0)])
    relatar("(e2) única sala com r=0", inst)
    print()


if __name__ == "__main__":
    tarefa3()
    tarefa4()
    escalabilidade()
