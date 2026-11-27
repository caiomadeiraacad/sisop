# -*- coding: utf-8 -*-
"""
Sistema de arquivos simulado (camada 3).
"""
import math
from collections import Counter

from simes import parametros as P
from simes.arquivos.estruturas import FCB, EntradaGlobal, EntradaProcesso, ErroSA

MAX_LINKS_SIMBOLICOS = 8


class SistemaArquivos:

    def __init__(self, camada, alocador, bloqueio="consultivo"):
        self.camada = camada
        self.alocador = alocador
        self.bloqueio = bloqueio            # 'consultivo' ou 'mandatorio' (M5)
        self.fcbs = {}
        self._proximo_id = 0
        self.agora_ms = 0.0                 # atualizado pelo simulador antes de cada operação
        self.tabela_global = {}             # fcb_id -> EntradaGlobal
        self.tabelas_processo = {}          # processo -> {handle: EntradaProcesso}
        self.usuarios = {}                  # processo -> nome do usuário (M5); padrão: 'root'
        self.contadores = Counter()         # indicadores extras dos módulos (vão para o CSV)
        self.raiz = self._novo_fcb("/", "diretorio", None)
        self.alocador.alocar(self.raiz, 1)  # a raiz já existe ao "formatar": sem custo

    # ================================================================ FORNECIDO
    def _novo_fcb(self, nome, tipo, pai, processo=None):
        """Cria um FCB (dono = usuário do processo) e o registra em self.fcbs. Não aloca blocos."""
        fcb = FCB(self._proximo_id, nome, tipo, pai, self.agora_ms, self.usuario_de(processo))
        self.fcbs[fcb.id] = fcb
        self._proximo_id += 1
        return fcb

    def usuario_de(self, processo):
        return self.usuarios.get(processo, "root")

    def _ler(self, blocos):
        self.camada.ler(blocos)

    def _escrever(self, blocos):
        self.camada.escrever(blocos)

    def _aplicar(self, extras):
        """Executa a lista de acessos extras devolvida pelo alocador."""
        for tipo, bloco in extras:
            if tipo == "L":
                self._ler([bloco])
            else:
                self._escrever([bloco])

    def _bloco_do_diretorio(self, diretorio):
        """Bloco físico onde está o conteúdo do diretório (já executa os extras do alocador)."""
        bloco, extras = self.alocador.bloco_fisico(diretorio, 0)
        self._aplicar(extras)
        return bloco

    def _ler_diretorio(self, diretorio):
        self._ler([self._bloco_do_diretorio(diretorio)])

    def _gravar_diretorio(self, diretorio):
        self._escrever([self._bloco_do_diretorio(diretorio)])

    def _blocos_do_intervalo(self, fcb, inicio, fim):
        """Blocos físicos que contêm os bytes [inicio, fim) do arquivo (executa os extras)."""
        if fim <= inicio:
            return []
        primeiro = inicio // P.TAMANHO_BLOCO
        ultimo = (fim - 1) // P.TAMANHO_BLOCO
        blocos = []
        for i in range(primeiro, ultimo + 1):
            bloco, extras = self.alocador.bloco_fisico(fcb, i)
            self._aplicar(extras)
            blocos.append(bloco)
        return blocos

    @staticmethod
    def _blocos_necessarios(tamanho):
        return int(math.ceil(tamanho / float(P.TAMANHO_BLOCO)))

    @staticmethod
    def _dividir(caminho):
        if not caminho.startswith("/"):
            raise ErroSA("EINVAL", "o caminho deve ser absoluto: %s" % caminho)
        return [p for p in caminho.split("/") if p]

    def _entrada(self, processo, handle):
        try:
            return self.tabelas_processo[processo][handle]
        except KeyError:
            raise ErroSA("EBADF", "%s não tem o handle %s" % (processo, handle))

    def _liberar_arquivo(self, fcb):
        self.alocador.liberar(fcb)
        del self.fcbs[fcb.id]

    def _verificar_permissao(self, processo, fcb, modo):
        """Gancho do M5. No núcleo, tudo é permitido."""
        return None

    def _verificar_trava(self, processo, fcb):
        """Gancho do M5. No núcleo, travas não existem."""
        return None

    # ============================================ auxiliares do núcleo (escritos pelo grupo)
    # Todo acesso às estruturas de estruturas.py passa por aqui. Se algum nome de atributo
    # for diferente no estruturas.py de vocês, só estas funções precisam mudar.
    # FCB.entradas guarda nome -> ID do FCB; FCB.pai e as entradas das tabelas guardam IDs.
    def _buscar(self, diretorio, nome):
        """FCB da entrada `nome` no diretório, ou None."""
        fcb_id = diretorio.entradas.get(nome)
        return None if fcb_id is None else self.fcbs[fcb_id]

    @staticmethod
    def _adicionar(diretorio, nome, fcb):
        diretorio.entradas[nome] = fcb.id

    @staticmethod
    def _remover(diretorio, nome):
        del diretorio.entradas[nome]

    def _fcb_da_entrada(self, entrada):
        return self.fcbs[entrada.fcb_id]

    def _resolver_pai(self, caminho):
        """Para operações que criam/removem entradas: lê os diretórios do caminho até o
        pai (inclusive) e devolve (pai, nome). Mesmo custo que resolver(caminho)."""
        partes = self._dividir(caminho)
        if not partes:
            raise ErroSA("EINVAL", "operação inválida sobre a raiz")
        pai = self.resolver("/" + "/".join(partes[:-1]))
        if pai.tipo != "diretorio":
            raise ErroSA("ENOTDIR", "%s não é diretório" % pai.nome)
        self._ler_diretorio(pai)                       # lê o próprio pai (inclusive)
        return pai, partes[-1]

    def _alocar(self, fcb, n):
        extras = self.alocador.alocar(fcb, n)
        if extras:                                     # alocadores como FAT/indexada geram acessos
            self._aplicar(extras)

    # ============================================================ TODO — núcleo (N3)
    def resolver(self, caminho, seguir_simbolico=True):
        """Devolve o FCB do caminho absoluto, lendo os diretórios do caminho (ver regras).
        Erros: ENOENT, ENOTDIR. Com o M4: segue links simbólicos (inclusive no meio do
        caminho; o último componente só se seguir_simbolico=True); ELOOP depois de
        MAX_LINKS_SIMBOLICOS links."""
        atual = self.raiz
        for nome in self._dividir(caminho):            # "/" -> lista vazia -> raiz, 0 leituras
            if atual.tipo != "diretorio":
                raise ErroSA("ENOTDIR", "%s não é diretório" % atual.nome)
            self._ler_diretorio(atual)                 # 1 leitura por diretório atravessado
            filho = self._buscar(atual, nome)
            if filho is None:
                raise ErroSA("ENOENT", caminho)
            atual = filho
        return atual

    def mkdir(self, processo, caminho):
        pai, nome = self._resolver_pai(caminho)
        if self._buscar(pai, nome) is not None:
            raise ErroSA("EEXIST", caminho)
        novo = self._novo_fcb(nome, "diretorio", pai.id, processo)
        self._alocar(novo, 1)                          # 1 bloco para o novo diretório
        self._adicionar(pai, nome, novo)
        self._gravar_diretorio(novo)                   # 1 escrita: bloco do novo diretório
        self._gravar_diretorio(pai)                    # 1 escrita: bloco do pai
        return novo

    def create(self, processo, caminho, tamanho):
        if tamanho < 0:
            raise ErroSA("EINVAL", "tamanho negativo")
        pai, nome = self._resolver_pai(caminho)
        if self._buscar(pai, nome) is not None:
            raise ErroSA("EEXIST", caminho)
        fcb = self._novo_fcb(nome, "arquivo", pai.id, processo)
        self._alocar(fcb, self._blocos_necessarios(tamanho))   # conteúdo não é gravado
        fcb.tamanho = tamanho
        self._adicionar(pai, nome, fcb)
        self._gravar_diretorio(pai)                    # 1 escrita: bloco do pai
        return fcb

    def open(self, processo, caminho, modo, handle):
        if modo not in ("r", "w", "rw", "a"):
            raise ErroSA("EINVAL", "modo inválido: %s" % modo)
        fcb = self.resolver(caminho)                   # só leituras
        if fcb.tipo == "diretorio":
            raise ErroSA("EISDIR", caminho)
        self._verificar_permissao(processo, fcb, modo) # gancho do M5
        tabela = self.tabelas_processo.setdefault(processo, {})
        if handle in tabela:
            raise ErroSA("EINVAL", "%s já usa o handle %s" % (processo, handle))
        # tabela global: uma entrada por arquivo, contador soma as aberturas
        if fcb.id not in self.tabela_global:
            self.tabela_global[fcb.id] = EntradaGlobal(fcb.id)
        self.tabela_global[fcb.id].contador += 1
        # tabela do processo: uma entrada por abertura, com posição e modo
        tabela[handle] = EntradaProcesso(fcb.id, modo)
        return handle

    def read(self, processo, handle, n):
        e = self._entrada(processo, handle)
        if "r" not in e.modo:
            raise ErroSA("EBADF", "handle %s não foi aberto para leitura" % handle)
        fcb = self._fcb_da_entrada(e)
        self._verificar_trava(processo, fcb)           # gancho do M5
        inicio = e.posicao
        fim = min(inicio + max(n, 0), fcb.tamanho)     # não lê além do fim do arquivo
        if fim <= inicio:
            return 0
        self._ler(self._blocos_do_intervalo(fcb, inicio, fim))
        e.posicao = fim
        return fim - inicio

    def write(self, processo, handle, n):
        e = self._entrada(processo, handle)
        if "w" not in e.modo and e.modo != "a":
            raise ErroSA("EBADF", "handle %s não foi aberto para escrita" % handle)
        fcb = self._fcb_da_entrada(e)
        self._verificar_trava(processo, fcb)           # gancho do M5
        if e.modo == "a":
            e.posicao = fcb.tamanho                    # acréscimo: sempre no fim
        if n <= 0:
            return 0
        inicio, fim = e.posicao, e.posicao + n
        faltam = self._blocos_necessarios(fim) - self._blocos_necessarios(fcb.tamanho)
        if faltam > 0:
            extras = self.alocador.estender(fcb, faltam)
            if extras:
                self._aplicar(extras)
        self._escrever(self._blocos_do_intervalo(fcb, inicio, fim))
        e.posicao = fim
        fcb.tamanho = max(fcb.tamanho, fim)
        fcb.modificado_ms = self.agora_ms
        fcb.sujo = True                                # metadado só vai ao disco no close
        return n

    def seek(self, processo, handle, posicao):
        e = self._entrada(processo, handle)
        if posicao < 0:
            raise ErroSA("EINVAL", "posição negativa")
        e.posicao = posicao                            # nenhum acesso ao disco
        return posicao

    def close(self, processo, handle):
        e = self._entrada(processo, handle)
        fcb = self._fcb_da_entrada(e)
        if fcb.sujo:
            self._gravar_diretorio(self.fcbs[fcb.pai])  # 1 escrita: atualiza o FCB no pai
            fcb.sujo = False
        del self.tabelas_processo[processo][handle]
        if not self.tabelas_processo[processo]:
            del self.tabelas_processo[processo]
        g = self.tabela_global[fcb.id]
        g.contador -= 1
        if g.contador == 0:
            del self.tabela_global[fcb.id]
            if fcb.links == 0:                         # foi removido enquanto aberto
                self._liberar_arquivo(fcb)

    def unlink(self, processo, caminho):
        pai, nome = self._resolver_pai(caminho)
        fcb = self._buscar(pai, nome)
        if fcb is None:
            raise ErroSA("ENOENT", caminho)
        if fcb.tipo == "diretorio":
            raise ErroSA("EISDIR", caminho)
        self._remover(pai, nome)
        fcb.links -= 1
        self._gravar_diretorio(pai)                    # 1 escrita: bloco do pai
        if fcb.links == 0 and fcb.id not in self.tabela_global:
            self._liberar_arquivo(fcb)                 # ninguém tem aberto: libera já

    # ======================================================== TODO — módulo M4
    def link(self, processo, existente, novo):
        """Hard link: lê os diretórios até `existente` (como resolver) e até o pai de `novo`;
        cria a entrada; links += 1; grava o bloco do pai de `novo` (1 escrita).
        Hard link para diretório: ErroSA('EPERM')."""
        raise NotImplementedError("TODO (M4): link")

    def symlink(self, processo, alvo, caminho):
        """Link simbólico: lê os diretórios até o pai de `caminho`; cria um FCB do tipo
        'simbolico' com fcb.alvo = alvo (sem blocos de dados); grava o bloco do pai (1 escrita).
        O alvo não precisa existir."""
        raise NotImplementedError("TODO (M4): symlink")

    def percorrer(self, processo, caminho):
        """Percorre a árvore a partir de `caminho` (como um `find`), lendo cada diretório
        visitado (1 leitura) e seguindo links simbólicos para diretórios. Não pode entrar em
        laço: ao chegar de novo a um diretório já visitado nesta travessia, conte
        self.contadores['ciclos_detectados'] e não desça. Contem também
        'percorrer_diretorios', 'percorrer_arquivos' e 'links_pendentes' (links simbólicos
        cujo alvo não existe; contem também os encontrados pelo open)."""
        raise NotImplementedError("TODO (M4): percorrer")

    # ======================================================== TODO — módulo M5
    # Regras do M5 (implementem também os ganchos _verificar_permissao e _verificar_trava,
    # sobrescrevendo-os aqui ou numa subclasse):
    #
    # _verificar_permissao(processo, fcb, modo) — chamado no open. Permissão exigida:
    #   'r' para o modo 'r'; 'w' para 'w' e 'a'; 'r' e 'w' para 'rw'.
    #   - usuário root: sempre permitido (conte 1 em contadores['verificacoes']);
    #   - se a ACL do arquivo tem uma entrada para o usuário, vale a PRIMEIRA entrada dele
    #     (some em 'verificacoes' a posição da entrada na lista, começando em 1);
    #   - senão, valem os bits: os do dono, se o usuário for o dono; senão, os de "outros"
    #     (grupos não são simulados). Some len(acl) + 1 em 'verificacoes';
    #   - negado: some 1 em contadores['negados'] e lance ErroSA('EACCES').
    #
    # _verificar_trava(processo, fcb) — chamado no read e no write. Se outro processo
    #   detém a trava do arquivo:
    #   - bloqueio 'consultivo': a operação segue; some 1 em 'violacoes_consultivo';
    #   - bloqueio 'mandatorio': some 1 em 'bloqueados_mandatorio' e lance ErroSA('EBUSY').
    # O close libera a trava se o processo que fecha for o dono dela.
    def usuario(self, processo, nome):
        """Associa o processo a um usuário (nenhum acesso ao disco)."""
        raise NotImplementedError("TODO (M5): usuario")

    def chmod(self, processo, caminho, permissoes):
        """Lê os diretórios até o arquivo; só o dono ou root (senão EPERM); grava o bloco do
        pai (1 escrita). permissoes em octal, como texto (ex.: '640')."""
        raise NotImplementedError("TODO (M5): chmod")

    def setacl(self, processo, caminho, usuario, permissoes):
        """Como o chmod, mas acrescenta (ou substitui) a entrada (usuario, 'rwx') na ACL."""
        raise NotImplementedError("TODO (M5): setacl")

    def lock(self, processo, handle):
        """Trava exclusiva do arquivo inteiro. Se outro processo detém a trava: EBUSY
        (conte 'travas_negadas'); senão conte 'travas_concedidas'."""
        raise NotImplementedError("TODO (M5): lock")

    def unlock(self, processo, handle):
        raise NotImplementedError("TODO (M5): unlock")