"""O laço de conferir e consertar: no máximo duas rodadas por corte, só com o que a esteira sabe fazer sem julgar.

    remontar  monta de novo (tela preta, formato errado, vídeo cortado)
    voz       nivela a voz deste corte no volume alvo
    volume    abaixa a música que cobre a fala
    trecho    encaixa o começo e o fim na frase inteira
    quadro    nos planos em que quem fala ficou fora da tela, um rosto saiu cortado, borrado ou debaixo da legenda, ou o
              recorte correu demais, volta à faixa, em cima da pessoa certa

O que sobra aparece nos avisos do corte, com o que a pessoa pode pedir em Refazer.
"""

from dataclasses import replace

from esteira import autoria, config
from esteira.conferencia import FALHA, Relatorio, _fonte_do_episodio, ler_relatorio
from esteira.conferir_quadro import de_volta_a_faixa
from esteira.aparencia import resolver
from esteira.cortar import CORTE_MP4, TRABALHO
from esteira.leitura import QuemOnde, ler_falas
from esteira.midia import ErroMidia
from esteira.modelos import Corte
from esteira.planos import Plano, gravar_planos, ler_planos
from esteira.quadro import Fonte, rostos_do_plano
from esteira.receita import VOLUME_MINIMO, gravar_receita, ler_receita

RODADAS = 2
PASSO_DO_VOLUME = 4.0


def proxima_acao(relatorio: Relatorio, feitas: list[str]) -> str:
    """A ação da primeira falha que ainda não foi tentada. Um aviso não vale uma montagem nova."""
    return next((i.acao for i in relatorio.de(FALHA) if i.acao and i.acao not in feitas), "")


def consertar_quadros(planos: list[Plano], ruins: dict[float, str], quem: QuemOnde, fonte: Fonte, topo: int) -> list[Plano]:
    """`ruins`: {começo do plano: a pessoa que ele tem de mostrar}."""
    return [de_volta_a_faixa(p, ruins[p.inicio], quem, fonte, topo) if p.inicio in ruins else p for p in planos]


def _pessoa_do_plano(plano: Plano, quem: QuemOnde) -> str:
    """Quem o plano tem de mostrar: quem mais fala nele ou, sem voz, quem ele já enquadrava, ou o maior rosto."""
    falas: dict[str, float] = {}
    for f in quem.falas:
        if f.pessoa in quem.lugares:
            falas[f.pessoa] = falas.get(f.pessoa, 0.0) + max(0.0, min(f.fim, plano.fim) - max(f.inicio, plano.inicio))
    if falas and max(falas.values()) > 0:
        return max(falas, key=falas.get)
    enquadrado = next((r.pessoa for r in rostos_do_plano(plano) if r.pessoa in quem.lugares), "")
    alturas = {p: max((v[4] for v in vistos if plano.inicio <= v[0] < plano.fim), default=0.0) for p, vistos in quem.lugares.items()}
    return enquadrado or max(alturas, key=alturas.get, default="")


def planos_ruins(planos: list[Plano], medidas: dict, quem: QuemOnde) -> dict[float, str]:
    """{começo do plano: pessoa}, do que a conferência anotou. Quem fala fora da tela decide antes dos outros defeitos."""
    vezes: dict[float, list[str]] = {}
    for _, inicio, pessoa, _ in medidas.get("quem_fala", []):
        vezes.setdefault(inicio, []).append(pessoa)
    ruins = {inicio: max(set(pessoas), key=pessoas.count) for inicio, pessoas in vezes.items()}
    outros = {inicio for _, inicio, _, _ in medidas.get("defeitos_do_quadro", [])}
    return {p.inicio: _pessoa_do_plano(p, quem) for p in planos if p.inicio in outros} | ruins


def _refazer_quadros(r, corte: Corte, relatorio: Relatorio) -> None:
    destino = r.destino(corte)
    trabalho = destino / TRABALHO
    quem = ler_falas(destino, corte)
    if quem is None:
        raise ValueError("falta o falas.json: rode planos --forcar")
    if not autoria.e_nosso(destino, f"{TRABALHO}/enquadramento.json"):
        raise ValueError("o enquadramento foi mudado por você, e a esteira não mexe nele")
    planos, receita = ler_planos(trabalho), ler_receita(trabalho)
    planos = consertar_quadros(planos, planos_ruins(planos, relatorio.medidas, quem), quem, _fonte_do_episodio(r.pasta),
                               resolver(config.atual(), receita.visual).altura)
    gravar_planos(trabalho, planos)
    gravar_receita(trabalho, replace(receita, planos=planos))


def _consertar(r, corte: Corte, acao: str, relatorio: Relatorio) -> None:
    from esteira.ajustes import Ajuste, _aplicar
    from esteira.fazer import _exigir_montagem

    trabalho = r.destino(corte) / TRABALHO
    receita = ler_receita(trabalho)
    if acao == "volume" and receita.musica:
        volume = max(VOLUME_MINIMO, receita.musica.volume_db - PASSO_DO_VOLUME)
        _aplicar(r, corte, Ajuste(volume_db=volume), r.deps.pasta_musicas, lambda _: None)
        return
    if acao == "trecho":
        _aplicar(r, corte, Ajuste(inicio=corte.inicio, fim=corte.fim), r.deps.pasta_musicas, lambda _: None)
        return
    if acao == "quadro":
        _refazer_quadros(r, corte, relatorio)
        receita = ler_receita(trabalho)
    if acao == "voz" or any(i.acao == "voz" for i in relatorio.itens):  # já que vai montar, nivela a voz junto
        gravar_receita(trabalho, replace(receita, lufs=config.atual().voz_lufs))
    _exigir_montagem(r.deps.remontar(r.pasta, corte.numero))


def conferir_e_consertar(r, corte: Corte, rodadas: int = RODADAS) -> Relatorio:
    """`r`: a Rodada do `fazer`. Um conserto que falha deixa o corte como estava e entra nos avisos."""
    destino = r.destino(corte)
    relatorio = ler_relatorio(destino)
    if relatorio is not None:
        return relatorio  # este mesmo vídeo já foi conferido (e consertado até onde deu)
    relatorio = r.deps.conferir(r.pasta, corte.numero)
    feitas: list[str] = []
    while len(feitas) < rodadas and (acao := proxima_acao(relatorio, feitas)):
        feitas.append(acao)
        r.andamento.passo("conferir", f"consertando o corte {corte.numero}, rodada {len(feitas)} de {rodadas}")
        try:
            _consertar(r, corte, acao, relatorio)
        except (ErroMidia, OSError, ValueError, KeyError, TypeError, RuntimeError) as erro:
            r.andamento.corte(corte, "fazendo", [f"não deu para consertar sozinho: {erro}"])
            break
        autoria.registrar(destino, *autoria.VIGIADOS, CORTE_MP4, base=r.pasta)
        corte = next(c for c in r.cortes_aprovados() if c.numero == corte.numero)
        relatorio = r.deps.conferir(r.pasta, corte.numero)
    return relatorio
