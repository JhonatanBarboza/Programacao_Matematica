"""Leitura e validação da instância (arquivo JSON) e apoio comum aos dois solvers.

Formato do arquivo:
  "compatibilidade": {tipo de atividade: [tipos de sala permitidos]}
  "atividades":      [{"tipo", "duracao"}]                       (duração em minutos)
  "salas_dia":       [{"tipo", "janela", "custo_fixo", "custo_minuto"}]

Os índices i e j são as posições nas listas, começando em 1 como no relatório.
"""

import json
from itertools import combinations


class ErroInstancia(ValueError):
    """Arquivo de instância ausente, ilegível ou fora do formato."""


def _numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def carregar(caminho):
    """Lê o JSON, valida o formato e devolve os parâmetros na notação do relatório.

    Devolve um dicionário com I, J, d, T, c, r, k (tipo de cada atividade),
    l (tipo de cada sala-dia) e e (elegibilidade e_ij), todos indexados a partir de 1.
    """
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except FileNotFoundError:
        raise ErroInstancia(f"arquivo não encontrado: {caminho}") from None
    except json.JSONDecodeError as erro:
        raise ErroInstancia(f"JSON inválido (linha {erro.lineno}, coluna {erro.colno}): {erro.msg}") from None

    if not isinstance(dados, dict):
        raise ErroInstancia("o arquivo deve conter um objeto com 'compatibilidade', 'atividades' e 'salas_dia'")

    erros = []

    # Compatibilidade: tipo de atividade -> lista de tipos de sala.
    compatibilidade = dados.get("compatibilidade")
    if not isinstance(compatibilidade, dict):
        erros.append("campo 'compatibilidade' ausente ou não é um dicionário")
        compatibilidade = {}
    for tipo, salas in compatibilidade.items():
        if not isinstance(salas, list) or not all(isinstance(s, str) for s in salas):
            erros.append(f"compatibilidade de '{tipo}' deve ser uma lista de tipos de sala")

    # Atividades.
    atividades = dados.get("atividades")
    if not isinstance(atividades, list) or not atividades:
        erros.append("campo 'atividades' ausente ou não é uma lista não vazia")
        atividades = []
    for i, a in enumerate(atividades, start=1):
        if not isinstance(a, dict):
            erros.append(f"atividade {i}: deve ser um objeto com 'tipo' e 'duracao'")
            continue
        for campo in ("tipo", "duracao"):
            if campo not in a:
                erros.append(f"atividade {i}: campo '{campo}' ausente")
        if "tipo" in a:
            if not isinstance(a["tipo"], str):
                erros.append(f"atividade {i}: 'tipo' deve ser um texto")
            elif a["tipo"] not in compatibilidade:
                erros.append(f"atividade {i}: tipo '{a['tipo']}' não aparece em 'compatibilidade'")
        if "duracao" in a and (not _numero(a["duracao"]) or a["duracao"] <= 0):
            erros.append(f"atividade {i}: 'duracao' deve ser um número positivo (recebido: {a['duracao']!r})")

    # Salas-dia.
    salas_dia = dados.get("salas_dia")
    if not isinstance(salas_dia, list) or not salas_dia:
        erros.append("campo 'salas_dia' ausente ou não é uma lista não vazia")
        salas_dia = []
    for j, s in enumerate(salas_dia, start=1):
        if not isinstance(s, dict):
            erros.append(f"sala-dia {j}: deve ser um objeto com 'tipo', 'janela', 'custo_fixo' e 'custo_minuto'")
            continue
        for campo in ("tipo", "janela", "custo_fixo", "custo_minuto"):
            if campo not in s:
                erros.append(f"sala-dia {j}: campo '{campo}' ausente")
        if "tipo" in s and not isinstance(s["tipo"], str):
            erros.append(f"sala-dia {j}: 'tipo' deve ser um texto")
        if "janela" in s and (not _numero(s["janela"]) or s["janela"] <= 0):
            erros.append(f"sala-dia {j}: 'janela' deve ser um número positivo (recebido: {s['janela']!r})")
        if "custo_fixo" in s and (not _numero(s["custo_fixo"]) or s["custo_fixo"] <= 0):
            erros.append(f"sala-dia {j}: 'custo_fixo' deve ser maior que zero (recebido: {s['custo_fixo']!r})")
        if "custo_minuto" in s and (not _numero(s["custo_minuto"]) or s["custo_minuto"] < 0):
            erros.append(f"sala-dia {j}: 'custo_minuto' não pode ser negativo (recebido: {s['custo_minuto']!r})")

    if erros:
        raise ErroInstancia("instância fora do formato:\n  - " + "\n  - ".join(erros))

    # Parâmetros na notação do relatório.
    I = list(range(1, len(atividades) + 1))
    J = list(range(1, len(salas_dia) + 1))
    k = {i: atividades[i - 1]["tipo"] for i in I}
    l = {j: salas_dia[j - 1]["tipo"] for j in J}
    return {
        "I": I,
        "J": J,
        "d": {i: atividades[i - 1]["duracao"] for i in I},
        "T": {j: salas_dia[j - 1]["janela"] for j in J},
        "c": {j: salas_dia[j - 1]["custo_fixo"] for j in J},
        "r": {j: salas_dia[j - 1]["custo_minuto"] for j in J},
        "k": k,
        "l": l,
        # e_ij = 1 se o tipo da sala-dia j é permitido para o tipo da atividade i.
        "e": {(i, j): int(l[j] in compatibilidade[k[i]]) for i in I for j in J},
        "compatibilidade": compatibilidade,
    }


def verificar_viabilidade(inst):
    """Condições necessárias (não suficientes) da Seção 2.5 do relatório.

    Devolve a lista de problemas encontrados; lista vazia se as duas condições valem.
    """
    I, J, d, T, k, l, e = (inst[chave] for chave in ("I", "J", "d", "T", "k", "l", "e"))
    problemas = []

    # 1) Cada atividade cabe em ao menos uma sala-dia compatível.
    for i in I:
        if not any(e[i, j] == 1 and d[i] <= T[j] for j in J):
            problemas.append(f"a atividade {i} ({k[i]}, {d[i]} min) não cabe em nenhuma sala-dia compatível")

    # 2) Para todo subconjunto S não vazio dos tipos de atividade presentes, a
    #    duração total das atividades de S não supera a janela total das
    #    salas-dia compatíveis com pelo menos um tipo de S.
    tipos = sorted(set(k.values()))
    demanda = {tipo: sum(d[i] for i in I if k[i] == tipo) for tipo in tipos}
    for tamanho in range(1, len(tipos) + 1):
        for S in combinations(tipos, tamanho):
            compativeis = [j for j in J if any(l[j] in inst["compatibilidade"][tipo] for tipo in S)]
            total_d = sum(demanda[tipo] for tipo in S)
            total_T = sum(T[j] for j in compativeis)
            if total_d > total_T:
                problemas.append(
                    f"capacidade insuficiente para S = {{{', '.join(S)}}}: as atividades somam {total_d} min "
                    f"e as salas-dia compatíveis somam {total_T} min"
                )
    return problemas


def pares_x(inst, preprocessamento):
    """Pares (i, j) para os quais a variável x_ij é criada.

    Com pré-processamento, ficam de fora os pares com d_i > T_j ou e_ij = 0,
    em que x_ij só poderia valer 0. Sem ele, todos os pares são criados.
    """
    return [
        (i, j)
        for i in inst["I"]
        for j in inst["J"]
        if not preprocessamento or (inst["e"][i, j] == 1 and inst["d"][i] <= inst["T"][j])
    ]


def grupos_identicos(inst):
    """Grupos de salas-dia idênticas: mesmo tipo e mesmos T_j, c_j e r_j."""
    grupos = {}
    for j in inst["J"]:
        chave = (inst["l"][j], inst["T"][j], inst["c"][j], inst["r"][j])
        grupos.setdefault(chave, []).append(j)
    return [grupo for grupo in grupos.values() if len(grupo) > 1]
