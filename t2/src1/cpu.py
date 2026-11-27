# -*- coding: utf-8 -*-
"""
Custo de CPU de uma requisição de E/S, conforme o modo de conclusão.
"""
from simes import parametros as P

MODOS = ("polling", "interrupcao", "dma")


def custo_cpu(modo, n_blocos, duracao_ms):
    """Devolve o tempo de CPU (ms) gasto com uma requisição de n_blocos que o dispositivo
    levou duracao_ms para atender."""
    if modo == "polling":
        # espera ocupada: a CPU fica presa durante todo o atendimento
        return duracao_ms
    if modo == "interrupcao":
        # uma interrupção + uma cópia por bloco; enquanto o disco trabalha, a CPU está livre
        return n_blocos * (P.CUSTO_INTERRUPCAO_MS + P.CUSTO_COPIA_MS_POR_BLOCO)
    if modo == "dma":
        # custo fixo: programar a controladora + uma única interrupção no fim
        return P.CUSTO_PROGRAMAR_DMA_MS + P.CUSTO_INTERRUPCAO_MS
    raise ValueError("modo desconhecido: %s" % modo)
