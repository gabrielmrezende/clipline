"""Muda a aparência de um corte pronto: grava o `visual` no montagem.json e, quando o estilo novo divide ou escreve a
legenda de outro jeito, gera as telas de novo, com as correções que a pessoa já fez."""

from collections.abc import Sequence
from pathlib import Path

from esteira import caminhos, config, nomes as nomes_certos
from esteira.aparencia import Visual, conferir_do_corte, resolver
from esteira.cartao import GANCHO_MAXIMO
from esteira.cortar import TRABALHO, _com_enfase, ler_aprovados, pasta_do_corte
from esteira.legenda import escrever_srt
from esteira.modelos import Corte, Cue
from esteira.painel.troca_trecho import (
    correcoes_da_legenda,
    cues_da_receita,
    cues_geradas,
    palavras_da_receita,
    reaplicar_correcoes,
)
from esteira.pedidos_visuais import do_botao, juntar
from esteira.receita import NOME_ARQUIVO, Receita, gravar_receita, ler_receita, visual_guardado
from esteira.tela import FORMATOS
from esteira.transcrever import ler_palavras


def visual_do_corte(pasta: Path, numero: int) -> Visual:
    corte = next((c for c in ler_aprovados(pasta) if c.numero == numero), None)
    guardado = visual_guardado(pasta_do_corte(pasta, corte) / TRABALHO) if corte else {}
    return resolver(config.atual(), guardado)


def descrever(visual: Visual, gancho: str) -> list[str]:
    """O estado da aparência, em linhas para o agente ler."""
    linhas = [f"Aparência: estilo {visual.estilo}, legenda {visual.legenda}, tamanho {visual.tamanho}%, altura {visual.altura} px do topo "
              f"(de {visual.tela.altura}; número menor sobe a legenda)"]
    if not visual.tela.em_pe:
        linhas.append(f"Formato do vídeo: {visual.tela.nome}, {visual.tela.largura}x{visual.tela.altura}")
    if visual.gancho and gancho:
        return [*linhas, f"Gancho escrito na tela no começo: \"{gancho}\""]
    return [*linhas, "Gancho escrito na tela: " + ("ligado, mas sem texto" if visual.gancho else "desligado")]


def dos_botoes(botoes: Sequence[str], guardado: dict) -> dict:
    """O que uma sequência de botões muda no `visual` guardado, cada um a partir do que o anterior deixou."""
    mudancas: dict = {}
    for botao in botoes:
        mudancas |= do_botao(botao, resolver(config.atual(), juntar(guardado, mudancas)))
    return mudancas


def problemas(dados) -> list[str]:
    """Os problemas de um pedido de aparência, antes de saber de qual corte. A altura da legenda depende do formato: sem ele no
    pedido, passa a que serve em algum, e `problemas_no_corte` e `mudar` conferem com o do corte."""
    if not isinstance(dados, dict):
        return ["visual precisa ser um objeto"]
    achados = min((conferir_do_corte({**tela.no_visual, **dados}) for tela in FORMATOS.values()), key=len)
    texto = dados.get("gancho_texto")
    if isinstance(texto, str) and not 0 < len(" ".join(texto.split())) <= GANCHO_MAXIMO:
        achados.append(f"visual.gancho_texto vai de 1 a {GANCHO_MAXIMO} caracteres")
    return achados


def problemas_no_corte(pasta: Path, numero: int, mudancas: dict) -> list[str]:
    """Os problemas do pedido já somado à aparência que o corte tem."""
    corte = next((c for c in ler_aprovados(pasta) if c.numero == numero), None)
    return conferir_do_corte(juntar(visual_guardado(pasta_do_corte(pasta, corte) / TRABALHO), mudancas)) if corte and mudancas else []


def _telas_novas(pasta: Path, corte: Corte, receita: Receita, visual: dict, video: Path, nomes: list[str]) -> list[Cue] | None:
    """As telas no estilo novo. None: a pessoa mexeu na legenda de um jeito que não dá para repetir nas telas novas."""
    palavras = palavras_da_receita(pasta, corte, receita, ler_palavras(pasta), nomes)
    trabalho = pasta_do_corte(pasta, corte) / TRABALHO
    geradas = nomes_certos.reaplicar(trabalho, cues_da_receita(palavras, corte, receita, nomes))
    if any(c.destaque for c in receita.legenda) and not resolver(config.atual(), receita.visual).enfase:
        return None  # palavras marcadas à mão
    if len(geradas) != len(receita.legenda):
        return None
    novas = cues_geradas(palavras, corte.inicio, corte.fim, receita.faixas, nomes, visual)
    novas = nomes_certos.reaplicar(trabalho, novas)
    novas, perdidas = reaplicar_correcoes(novas, correcoes_da_legenda(receita.legenda, geradas))
    trecho = [p for p in palavras if p.fim > corte.inicio and p.inicio < corte.fim]
    return None if perdidas else _com_enfase(novas, trecho, receita.faixas, video, visual)


def _divide_diferente(velho: Visual, novo: Visual) -> bool:
    """A letra nova muda o que cabe em cada tela: o texto guardado (o que se revisa) precisa mudar junto."""
    return any(getattr(velho, campo) != getattr(novo, campo) for campo in ("legenda", "tamanho", "quebra", "frase", "enfase", "tela"))


def legenda_nova(pasta: Path, corte: Corte, receita: Receita, visual: dict, video: Path, nomes: list[str]) -> list[Cue]:
    """As telas do corte com a aparência `visual`: as mesmas, ou divididas de novo quando o estilo pede."""
    if not _divide_diferente(resolver(config.atual(), receita.visual), resolver(config.atual(), visual)):
        return receita.legenda
    return _telas_novas(pasta, corte, receita, visual, video, nomes) or receita.legenda


def mudar(pasta: Path, corte: Corte, mudancas: dict, video: Path, nomes: list[str]) -> dict[Path, bytes]:
    """Grava a aparência nova. Devolve os arquivos como estavam, para `desfazer` se a montagem falhar."""
    trabalho = caminhos.garantir_escrita(pasta_do_corte(pasta, corte) / TRABALHO, base_extra=pasta)
    antes = {a: a.read_bytes() for a in (trabalho / NOME_ARQUIVO, trabalho / "legenda.srt") if a.is_file()}
    receita = ler_receita(trabalho)
    visual = juntar(receita.visual, mudancas)
    if achados := conferir_do_corte(visual):  # a altura vale para uma tela, e só aqui se sabe qual é a do corte
        raise ValueError("; ".join(achados))
    velho, novo = resolver(config.atual(), receita.visual), resolver(config.atual(), visual)
    if velho == novo and receita.visual.get("gancho_texto") == visual.get("gancho_texto"):
        raise ValueError("o corte já está assim")
    telas = legenda_nova(pasta, corte, receita, visual, video, nomes)
    if telas is not receita.legenda:
        receita.legenda = telas
        escrever_srt(telas, trabalho / "legenda.srt")
    receita.visual = visual
    gravar_receita(trabalho, receita)
    return antes


def desfazer(antes: dict[Path, bytes]) -> None:
    for arquivo, conteudo in antes.items():
        caminhos.gravar_atomico(arquivo, conteudo.decode("utf-8"), newline="")
