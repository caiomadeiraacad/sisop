# -*- coding: utf-8 -*-
"""
Escalonadores de requisições de disco.
"""


# ------------------------------------------------------------------ auxiliares
def _mais_proxima(fila, cabeca, indices):
    """Entre os `indices` da fila, o de menor distância até a cabeça.
    Empate: o menor índice (chegou antes). Devolve None se `indices` estiver vazio."""
    melhor = None
    for i in indices:
        d = abs(fila[i].cilindro - cabeca)
        if melhor is None or d < melhor[0]:   # '<' estrito: no empate fica o primeiro da fila
            melhor = (d, i)
    return None if melhor is None else melhor[1]


def _a_frente(fila, cabeca, direcao):
    """Índices das requisições à frente do braço na direção dada.
    O mesmo cilindro da cabeça conta como 'à frente' (regra comum)."""
    return [i for i, r in enumerate(fila) if (r.cilindro - cabeca) * direcao >= 0]


def _direcao_do_movimento(origem, destino, atual):
    if destino > origem:
        return +1
    if destino < origem:
        return -1
    return atual


class Escalonador:
    nome = "?"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        raise NotImplementedError


class FCFS(Escalonador):
    """First-Come, First-Served: atende na ordem de chegada. FORNECIDO."""
    nome = "FCFS"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        return 0, direcao, []


# ---------------------------------------------------------------- núcleo (N2)
class SSTF(Escalonador):
    """
    Shortest Seek Time First: escolhe a requisição de menor distância até a cabeça.
    A direção devolvida é a do movimento feito (+1 se o alvo está acima, -1 se abaixo;
    mantém a direção atual se o alvo está no mesmo cilindro).
    """
    nome = "SSTF"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        i = _mais_proxima(fila, cabeca, range(len(fila)))
        return i, _direcao_do_movimento(cabeca, fila[i].cilindro, direcao), []


class SCAN(Escalonador):
    """
    SCAN (elevador): atende, na direção atual, a requisição mais próxima. Se não houver
    nenhuma à frente, o braço vai até a BORDA do disco (cilindro 0 ou max_cilindro, conforme a
    direção), inverte e atende a mais próxima na nova direção. A ida até a borda entra em
    `passar_por`.
    """
    nome = "SCAN"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        frente = _a_frente(fila, cabeca, direcao)
        if frente:
            return _mais_proxima(fila, cabeca, frente), direcao, []
        # nada à frente: vai até a borda, inverte e atende a mais próxima na volta
        borda = max_cilindro if direcao > 0 else 0
        nova = -direcao
        passar = [borda] if borda != cabeca else []
        return _mais_proxima(fila, borda, _a_frente(fila, borda, nova)), nova, passar


# ------------------------------------------------------------------ módulo M2
class CSCAN(Escalonador):
    """
    C-SCAN: atende apenas subindo (direção +1). Sem requisições à frente, o braço vai até
    max_cilindro, volta ao cilindro 0 (o retorno CONTA como deslocamento) e continua subindo.
    """
    nome = "C-SCAN"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        frente = _a_frente(fila, cabeca, +1)
        if frente:
            return _mais_proxima(fila, cabeca, frente), +1, []
        # sobe até o fim, volta ao 0 (conta deslocamento) e continua subindo
        passar = ([max_cilindro] if cabeca != max_cilindro else []) + [0]
        return _mais_proxima(fila, 0, range(len(fila))), +1, passar


class LOOK(Escalonador):
    """LOOK: como o SCAN, mas inverte na última requisição da direção, sem ir até a borda."""
    nome = "LOOK"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        frente = _a_frente(fila, cabeca, direcao)
        if frente:
            return _mais_proxima(fila, cabeca, frente), direcao, []
        # inverte na última requisição, sem ir até a borda
        nova = -direcao
        return _mais_proxima(fila, cabeca, _a_frente(fila, cabeca, nova)), nova, []


class CLOOK(Escalonador):
    """
    C-LOOK: atende apenas subindo; sem requisições à frente, o braço salta direto para a
    requisição de MENOR cilindro (o salto conta como deslocamento) e continua subindo.
    """
    nome = "C-LOOK"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        frente = _a_frente(fila, cabeca, +1)
        if frente:
            return _mais_proxima(fila, cabeca, frente), +1, []
        # salta direto para a de menor cilindro (o salto conta como deslocamento)
        return _mais_proxima(fila, 0, range(len(fila))), +1, []


class Deadline(Escalonador):
    """
    DEADLINE (inspirado no mq-deadline do Linux): cada requisição tem um prazo
    (req.prazo = chegada + PRAZO_LEITURA_MS ou PRAZO_ESCRITA_MS). Se alguma requisição da
    fila já venceu o prazo (agora >= req.prazo), atende a de prazo mais antigo (empate: a que
    está antes na fila), mantendo a direção. Caso contrário, comporta-se como o SSTF.
    Objetivo: manter o bom desempenho médio do SSTF sem deixar requisições distantes
    esperando indefinidamente (inanição).
    """
    nome = "DEADLINE"

    def escolher(self, fila, cabeca, direcao, agora, max_cilindro):
        vencidas = [i for i, r in enumerate(fila) if agora >= r.prazo]
        if vencidas:
            # prazo mais antigo; empate -> a que está antes na fila
            i = min(vencidas, key=lambda k: (fila[k].prazo, k))
            return i, direcao, []
        return SSTF.escolher(self, fila, cabeca, direcao, agora, max_cilindro)


ESCALONADORES = {c.nome: c for c in (FCFS, SSTF, SCAN, CSCAN, LOOK, CLOOK, Deadline)}


def criar_escalonador(nome):
    try:
        return ESCALONADORES[nome]()
    except KeyError:
        raise ValueError("escalonador desconhecido: %s (opções: %s)" % (nome, ", ".join(ESCALONADORES)))


# ------------------------------------------------------------------ utilitário
def percorrer(escalonador, cilindros, cabeca, direcao=+1, max_cilindro=199):
    """
    Atende uma fila estática (todas as requisições chegam juntas) e devolve
    (ordem_dos_cilindros_atendidos, deslocamento_total). Útil para conferir os exemplos
    do livro, por exemplo: fila 98,183,37,122,14,124,65,67, cabeça em 53, disco 0..199.
    """
    from simes.es.requisicao import Requisicao
    from simes import parametros as P
    fila = [Requisicao(i, 0.0, "P1", "L", c * P.BLOCOS_POR_CILINDRO) for i, c in enumerate(cilindros)]
    ordem, total = [], 0
    while fila:
        i, direcao, passar = escalonador.escolher(fila, cabeca, direcao, 0.0, max_cilindro)
        for c in passar:
            total += abs(c - cabeca)
            cabeca = c
        r = fila.pop(i)
        total += abs(r.cilindro - cabeca)
        cabeca = r.cilindro
        ordem.append(r.cilindro)
    return ordem, total