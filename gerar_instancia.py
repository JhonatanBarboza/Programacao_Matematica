"""Gera uma instância sintética no formato de instancias/exemplo.json.

A instância é construída a partir de uma solução viável de referência ("solução
plantada"): cerca de 60% das salas-dia do catálogo são preenchidas até a ocupação
pedida com atividades compatíveis, e as demais ficam vazias, como alternativas.
O custo da solução plantada é um limite superior para o ótimo.

Uso:  python gerar_instancia.py --n 150 --ocupacao 0.95 --semente 1 --saida instancias/x.json
      [--m M] [--kappa K] [--fracao-plantada F]

Sem --m, o número de salas-dia é escolhido (com a mesma semente) para que o
número de atividades fique o mais perto possível de --n.
"""

import argparse
import json
import random
import sys
from pathlib import Path

from instancia import carregar, grupos_identicos, pares_x, verificar_viabilidade

# Mesmos tipos e mesma compatibilidade do exemplo do relatório.
COMPATIBILIDADE = {
    "palestra": ["auditório"],
    "workshop": ["auditório", "sala de aula"],
    "roda de conversa": ["sala de aula"],
    "minicurso": ["sala de aula", "laboratório"],
}
# Durações (min, múltiplos de 5) e composição aproximada das atividades.
DURACAO = {"palestra": (30, 90), "workshop": (60, 120), "roda de conversa": (30, 60), "minicurso": (120, 240)}
COMPOSICAO = {"palestra": 0.25, "workshop": 0.20, "roda de conversa": 0.15, "minicurso": 0.40}
# Folga máxima deixada no fim do preenchimento de uma sala-dia plantada, como fração da janela.
FOLGA = 0.05
# Mistura dos tipos de sala no catálogo, janelas possíveis e tamanho das classes de salas idênticas.
TIPOS_SALA = {"auditório": 0.25, "sala de aula": 0.40, "laboratório": 0.35}
JANELAS = {480: 0.6, 240: 0.4}
TAMANHO_CLASSE = (3, 6)


def gerar_catalogo(rng, m, kappa):
    """Salas-dia agrupadas em classes idênticas (tipo, janela, custo fixo, custo por minuto)."""
    salas, restantes = [], m
    contagem = dict.fromkeys(TIPOS_SALA, 0)
    while restantes > 0:
        tamanho = min(rng.randint(*TAMANHO_CLASSE), restantes)
        if 0 < restantes - tamanho < TAMANHO_CLASSE[0]:
            tamanho = restantes  # evita sobrar uma classe com menos de 3 salas-dia
        # Favorece os tipos de sala mais abaixo da mistura desejada.
        pesos = [max(fracao * (m - restantes + tamanho) - contagem[t], 0) + 0.01 for t, fracao in TIPOS_SALA.items()]
        tipo = rng.choices(list(TIPOS_SALA), weights=pesos)[0]
        contagem[tipo] += tamanho
        janela = rng.choices(list(JANELAS), weights=list(JANELAS.values()))[0]
        custo_fixo = round(kappa * janela * (1 + rng.uniform(-0.10, 0.10)))
        custo_minuto = rng.randint(1, 3)
        salas += [{"tipo": tipo, "janela": janela, "custo_fixo": custo_fixo, "custo_minuto": custo_minuto}] * tamanho
        restantes -= tamanho
    return [dict(s) for s in salas]


def plantar(rng, salas, ocupacao, fracao):
    """Escolhe as salas-dia plantadas (a mesma fração de cada tipo de sala) e as preenche.

    Devolve a lista de atividades e a alocação plantada (índice da atividade -> índice da sala-dia, base 0).
    """
    plantadas = []
    for tipo in TIPOS_SALA:
        do_tipo = [j for j, s in enumerate(salas) if s["tipo"] == tipo]
        plantadas += rng.sample(do_tipo, round(fracao * len(do_tipo)))
    plantadas.sort()

    atividades, alocacao = [], []
    contagem = dict.fromkeys(COMPOSICAO, 0)
    for j in plantadas:
        sala = salas[j]
        alvo = int(ocupacao * sala["janela"])
        folga = FOLGA * sala["janela"]
        compativeis = [t for t, permitidas in COMPATIBILIDADE.items() if sala["tipo"] in permitidas]
        menor = min(DURACAO[t][0] for t in compativeis)
        usado = 0
        while True:
            livre = alvo - usado
            if livre < menor:
                break
            # Durações possíveis de cada tipo: as que deixam a sala-dia quase cheia
            # (folga até FOLGA da janela) ou com espaço para outra atividade.
            opcoes = {}
            for t in compativeis:
                minimo, maximo = DURACAO[t]
                boas = [dur for dur in range(minimo, min(maximo, livre) + 1, 5) if livre - dur <= folga or livre - dur >= menor]
                if boas:
                    opcoes[t] = boas
            if not opcoes:
                break
            # Favorece os tipos mais abaixo da composição desejada.
            total = sum(contagem.values()) + 1
            tipos = list(opcoes)
            pesos = [max(COMPOSICAO[t] - contagem[t] / total, 0) + 0.01 for t in tipos]
            tipo = rng.choices(tipos, weights=pesos)[0]
            duracao = rng.choice(opcoes[tipo])
            atividades.append({"tipo": tipo, "duracao": duracao})
            alocacao.append(j)
            contagem[tipo] += 1
            usado += duracao
    return atividades, alocacao, plantadas


def gerar(m, ocupacao, semente, kappa, fracao):
    rng = random.Random(semente)
    salas = gerar_catalogo(rng, m, kappa)
    atividades, alocacao, plantadas = plantar(rng, salas, ocupacao, fracao)
    # Embaralha as atividades para que a ordem do arquivo não revele a solução plantada.
    ordem = list(range(len(atividades)))
    rng.shuffle(ordem)
    atividades = [atividades[i] for i in ordem]
    alocacao = [alocacao[i] for i in ordem]
    return {"compatibilidade": COMPATIBILIDADE, "atividades": atividades, "salas_dia": salas}, alocacao, plantadas


def verificar_plantada(dados, alocacao):
    """Confere a solução plantada pelo cálculo direto e devolve seu custo e a ocupação de cada sala-dia usada."""
    salas, atividades = dados["salas_dia"], dados["atividades"]
    uso = {}
    for a, j in zip(atividades, alocacao):
        assert salas[j]["tipo"] in COMPATIBILIDADE[a["tipo"]], "atividade plantada em sala incompatível"
        uso[j] = uso.get(j, 0) + a["duracao"]
    for j, minutos in uso.items():
        assert minutos <= salas[j]["janela"], "sala-dia plantada acima da janela"
    assert len(alocacao) == len(atividades)  # cada atividade em exatamente uma sala-dia
    custo = sum(salas[j]["custo_fixo"] for j in uso) + sum(
        salas[j]["custo_minuto"] * a["duracao"] for a, j in zip(atividades, alocacao)
    )
    return custo, uso


def main():
    ap = argparse.ArgumentParser(description="Gera uma instância sintética com solução plantada.")
    ap.add_argument("--n", type=int, required=True, help="número alvo de atividades")
    ap.add_argument("--m", type=int, default=None, help="número de salas-dia (padrão: escolhido para chegar perto de --n)")
    ap.add_argument("--ocupacao", type=float, default=0.95, help="ocupação das salas-dia plantadas (padrão: 0.95)")
    ap.add_argument("--semente", type=int, default=1, help="semente do gerador (padrão: 1)")
    ap.add_argument("--kappa", type=float, default=2.0, help="custo fixo por minuto de janela (padrão: 2.0)")
    ap.add_argument("--fracao-plantada", type=float, default=0.6, help="fração de salas-dia plantadas (padrão: 0.6)")
    ap.add_argument("--saida", required=True, help="arquivo JSON de saída")
    args = ap.parse_args()

    if args.m is None:
        # Mesma semente para todo m: escolhe o m cujo número de atividades fica mais perto do alvo.
        distancias = {}
        for m in range(TAMANHO_CLASSE[0], 10 * args.n):
            n = len(gerar(m, args.ocupacao, args.semente, args.kappa, args.fracao_plantada)[0]["atividades"])
            distancias[m] = abs(n - args.n)
            if n > 1.2 * args.n:
                break
        args.m = min(distancias, key=distancias.get)
    dados, alocacao, plantadas = gerar(args.m, args.ocupacao, args.semente, args.kappa, args.fracao_plantada)
    custo_plantado, uso = verificar_plantada(dados, alocacao)

    Path(args.saida).parent.mkdir(parents=True, exist_ok=True)
    with open(args.saida, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)

    inst = carregar(args.saida)
    problemas = verificar_viabilidade(inst)
    I, J, d, T = inst["I"], inst["J"], inst["d"], inst["T"]
    elegiveis = pares_x(inst, preprocessamento=True)
    grupos = grupos_identicos(inst)
    minutos_plantados = sum(uso.values())
    janela_plantada = sum(dados["salas_dia"][j]["janela"] for j in uso)

    print(f"Arquivo: {args.saida}")
    print(f"Parâmetros: n alvo={args.n}, m={args.m}, ocupacao={args.ocupacao}, semente={args.semente}, "
          f"kappa={args.kappa}, fracao-plantada={args.fracao_plantada}")
    print(f"n (atividades): {len(I)}")
    print(f"m (salas-dia): {len(J)}")
    for tipo in COMPOSICAO:
        qtd = sum(1 for i in I if inst["k"][i] == tipo)
        print(f"  atividades '{tipo}': {qtd} ({100 * qtd / len(I):.1f}%)")
    for tipo in TIPOS_SALA:
        qtd = sum(1 for j in J if inst["l"][j] == tipo)
        print(f"  salas-dia '{tipo}': {qtd}")
    print(f"Duração total das atividades: {sum(d.values())} min")
    print(f"Capacidade total das salas-dia: {sum(T.values())} min "
          f"(razão duração/capacidade: {sum(d.values()) / sum(T.values()):.3f})")
    print(f"Pares elegíveis (e_ij = 1 e d_i <= T_j): {len(elegiveis)} de {len(I) * len(J)}")
    print(f"Variáveis: x = {len(elegiveis)} (com pré-processamento; {len(I) * len(J)} sem), y = {len(J)}")
    print(f"Classes de salas-dia idênticas: {len(grupos)}, tamanhos {sorted(len(g) for g in grupos)}")
    print(f"Solução plantada: {len(uso)} salas-dia usadas, {minutos_plantados} de {janela_plantada} min "
          f"(ocupação {100 * minutos_plantados / janela_plantada:.1f}%, mínima "
          f"{100 * min(uso[j] / dados['salas_dia'][j]['janela'] for j in uso):.1f}%), "
          f"custo {custo_plantado} (verificada pelo cálculo direto)")
    if problemas:
        print("verificar_viabilidade: FALHOU")
        for problema in problemas:
            print(f"  - {problema}")
        return 1
    print("verificar_viabilidade: condições satisfeitas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
