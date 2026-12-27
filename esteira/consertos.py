"""O laço de conferir e consertar: no máximo duas rodadas por corte, só com o que a esteira sabe fazer sem julgar.

    remontar  monta de novo (tela preta, formato errado, vídeo cortado)
    voz       nivela a voz deste corte no volume alvo
    volume    abaixa a música que cobre a fala
    trecho    encaixa o começo e o fim na frase inteira
    quadro    nos planos em que quem fala ficou fora da tela, um rosto saiu cortado, borrado ou debaixo da legenda, ou o
              recorte correu demais, volta à faixa, em cima da pessoa certa

Todo conserto é uma tentativa: o corte de antes fica guardado inteiro (`versao_anterior.py`), os dois relatórios são
comparados (`comparar`) e o melhor fica. No empate, fica o de antes. O que sobra aparece nos avisos do corte, com o que a
pessoa pode pedir em Refazer.
"""

from collections.abc import Callable, Collection
from dataclasses import replace
from pathlib import Path

from esteira import autoria, conferir_quadro, config, fala, versao_anterior
from esteira.conferencia import (
    AVISO, CALADO_MAXIMO, FALHA, PASSO_DE_QUEM_FALA, PULADO, QUEM_FALA_NA_TELA, Relatorio, _fonte_do_episodio, ler_relatorio,
    marca_do_video,
)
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
PISCADA = 0.5  # s; quem fala fora da tela por menos que isso não vale um plano novo


def proxima_acao(relatorio: Relatorio, feitas: list[str]) -> str:
    """A ação da primeira falha que ainda não foi tentada. Um aviso não vale uma montagem nova."""
    return next((i.acao for i in relatorio.de(FALHA) if i.acao and i.acao not in feitas), "")


def consertar_quadros(planos: list[Plano], ruins: dict[float, str], quem: QuemOnde, fonte: Fonte, topo: int) -> list[Plano]:
    """`ruins`: {começo do plano: a pessoa que ele tem de mostrar}."""
    return [de_volta_a_faixa(p, ruins[p.inicio], quem, fonte, topo) if p.inicio in ruins else p for p in planos]


def _tempo_de_fala(plano: Plano, quem: QuemOnde) -> dict[str, float]:
    """{pessoa: segundos de fala dentro do plano}, só de quem a câmera do episódio mostra. "": fala sem dono."""
    falas: dict[str, float] = {}
    for f in quem.falas:
        if f.pessoa is None:
            falas[""] = falas.get("", 0.0) + max(0.0, min(f.fim, plano.fim) - max(f.inicio, plano.inicio))
        elif f.pessoa in quem.lugares:
            falas[f.pessoa] = falas.get(f.pessoa, 0.0) + max(0.0, min(f.fim, plano.fim) - max(f.inicio, plano.inicio))
    return falas


def _pessoa_do_plano(plano: Plano, quem: QuemOnde) -> str:
    """Quem o plano tem de mostrar: quem mais fala nele. Se a maior parte da fala não tem dono, quem ele já enquadrava,
    ou quem se sabe que falou, ou o maior rosto."""
    falas = _tempo_de_fala(plano, quem)
    sem_dono = falas.pop("", 0.0)
    falou = max(falas, key=falas.get, default="") if any(falas.values()) else ""
    if falou and falas[falou] >= sem_dono:
        return falou
    enquadrado = next((r.pessoa for r in rostos_do_plano(plano) if r.pessoa in quem.lugares), "") or falou
    alturas = {p: max((v[4] for v in vistos if plano.inicio <= v[0] < plano.fim), default=0.0) for p, vistos in quem.lugares.items()}
    return enquadrado or max(alturas, key=alturas.get, default="")


def planos_ruins(planos: list[Plano], medidas: dict, quem: QuemOnde) -> dict[float, str]:
    """{começo do plano: pessoa}, do que a conferência anotou. A pessoa é sempre a que mais fala no plano: o instante em
    que outra falou fora da tela não leva o plano para ela."""
    com_defeito = {inicio for _, inicio, _, _ in medidas.get("defeitos_do_quadro", [])}
    fora: dict[tuple[float, str], float] = {}
    for _, inicio, pessoa, _ in medidas.get("quem_fala", []):
        fora[inicio, pessoa] = fora.get((inicio, pessoa), 0.0) + PASSO_DE_QUEM_FALA
    ruins = {}
    for p in planos:
        pessoa = _pessoa_do_plano(p, quem)
        sumida = fora.get((p.inicio, pessoa), 0.0)
        tolerado = min(CALADO_MAXIMO, (1 - QUEM_FALA_NA_TELA) * _tempo_de_fala(p, quem).get(pessoa, 0.0))
        some_demais = sumida > max(PISCADA, tolerado)
        if p.inicio in com_defeito or some_demais:
            ruins[p.inicio] = pessoa
    return ruins


class NadaAMudar(ValueError):
    """O conserto não tem o que fazer neste corte: não é erro, e não vale uma montagem."""


# --- qual das duas versões é melhor -------------------------------------------------------------------------------


# O que estraga o corte: não há como publicar assim. As outras falhas (legenda no rosto, crédito, gancho) pesam menos.
ESTRAGAM = {"formato", "imagem", "som", "pontas", "quem-fala", "rosto", "sem-legenda", "olhar"}
SOM = frozenset({"som", "palavras", "duvidas"})  # o que um conserto só de imagem não muda (e o Whisper ouve diferente)
UM_SEGUNDO = 1.0
MESMO_TAMANHO = 0.05  # rosto até 5% maior ou menor é o mesmo


def _segundos_sem_mostrar(relatorio: Relatorio) -> float:
    """Quanto tempo quem fala ficou fora da tela ou algum rosto do plano saiu cortado."""
    cortados = [d for d in relatorio.medidas.get("defeitos_do_quadro", []) if d[0] == conferir_quadro.CORTADO]
    return len(relatorio.medidas.get("quem_fala", [])) * PASSO_DE_QUEM_FALA + len(cortados) * conferir_quadro.PASSO


def comparar(antes: Relatorio, depois: Relatorio, sem: Collection[str] = ()) -> tuple[bool, str]:
    """(a versão nova é melhor?, o que decidiu). Vale o primeiro critério em que as duas diferem:

    1. menos falhas que estragam o corte (`ESTRAGAM`);
    2. menos falhas das outras;
    3. menos segundos sem mostrar direito quem fala;
    4. menos avisos;
    5. o rosto de quem fala maior na tela.

    Igual em tudo, a de antes fica. O que uma das duas não mediu, e o que está em `sem`, não conta em nenhuma."""
    fora = set(sem) | {i.chave for r in (antes, depois) for i in r.de(PULADO)}

    def conta(r: Relatorio, estado: str, graves: bool | None = None) -> int:
        return sum(1 for i in r.de(estado) if i.chave not in fora and (graves is None or (i.chave in ESTRAGAM) is graves))

    def piorou() -> str:
        tinha = {(i.chave, i.estado) for i in antes.itens}
        novas = [i for estado in (FALHA, AVISO) for i in depois.de(estado)
                 if i.chave not in fora and (i.chave, i.estado) not in tinha]
        return novas[0].mensagem if novas else "mais problemas do que antes"

    for a, d in ((conta(antes, FALHA, True), conta(depois, FALHA, True)), (conta(antes, FALHA, False), conta(depois, FALHA, False))):
        if a != d:
            return (True, "menos falhas") if d < a else (False, piorou())
    a, d = _segundos_sem_mostrar(antes), _segundos_sem_mostrar(depois)
    if abs(a - d) > UM_SEGUNDO:
        return (True, "quem fala aparece mais") if d < a else (False, "quem fala aparece menos")
    a, d = conta(antes, AVISO), conta(depois, AVISO)
    if a != d:
        return (True, "menos avisos") if d < a else (False, piorou())
    a, d = (float(r.medidas.get("rosto_de_quem_fala") or 0.0) for r in (antes, depois))
    if a and d and abs(a - d) > MESMO_TAMANHO * a:
        return (True, "o rosto de quem fala ficou maior") if d > a else (False, "o rosto de quem fala ficou menor")
    return False, "não mudou o problema"


def tentar(r, corte: Corte, antes: Relatorio, mudar: Callable[[], list[str]], sem: Collection[str] = ()) -> tuple[Relatorio, bool]:
    """Roda `mudar` (que monta o corte de novo e devolve os alertas da montagem), confere e fica com a melhor versão.
    Devolve o relatório da que ficou e se foi a nova. Se algo quebra no caminho, o corte volta e o erro sobe."""
    destino = r.destino(corte)
    if versao_anterior.guardada(destino):  # a melhor versão ainda espera o vídeo fechar: outra cópia passaria por cima dela
        raise ErroMidia(versao_anterior.VIDEO_PRESO)
    video = destino / CORTE_MP4
    marca = marca_do_video(video)
    versao_anterior.guardar(destino, corte.numero)
    try:
        alertas = mudar()
        if marca_do_video(video) == marca:
            versao_anterior.voltar(destino)
            return antes, False
        autoria.registrar(destino, *autoria.VIGIADOS, CORTE_MP4, base=r.pasta)
        depois = r.deps.conferir(r.pasta, corte.numero)
    except Exception:
        versao_anterior.voltar(destino)
        raise
    melhor, motivo = comparar(antes, depois, sem)
    da_pessoa = autoria.por_que_nao_refazer(destino, corte.numero) is not None  # ela mexeu enquanto a conferência rodava
    if not melhor and not da_pessoa:
        try:
            versao_anterior.voltar(destino)
            r.andamento.dizer(f"O conserto do corte {corte.numero} não ficou melhor ({motivo}): voltei ao que era")
            return antes, False
        except PermissionError as preso:
            r.andamento.corte(corte, "fazendo", [f"o conserto não melhorou o corte, mas {preso}"])
    else:
        versao_anterior.descartar(destino)
    r.trocar_alertas(corte, alertas)
    return depois, True


# --- os consertos -------------------------------------------------------------------------------------------------


def _refazer_quadros(r, corte: Corte, relatorio: Relatorio) -> None:
    destino = r.destino(corte)
    trabalho = destino / TRABALHO
    quem = ler_falas(destino, corte)
    if quem is None:
        raise ValueError("falta o falas.json: rode planos --forcar")
    if not autoria.e_nosso(destino, f"{TRABALHO}/enquadramento.json"):
        raise ValueError("o enquadramento foi mudado por você, e a esteira não mexe nele")
    planos, receita = ler_planos(trabalho), ler_receita(trabalho)
    novos = consertar_quadros(planos, planos_ruins(planos, relatorio.medidas, quem), quem, _fonte_do_episodio(r.pasta),
                              resolver(config.atual(), receita.visual).altura)
    if novos == planos:
        raise NadaAMudar("quem mais fala em cada plano já está na tela")
    gravar_planos(trabalho, novos)
    gravar_receita(trabalho, replace(receita, planos=novos))


@fala.no_idioma_do_episodio
def _consertar(pasta: Path, r, corte: Corte, acao: str, relatorio: Relatorio) -> list[str]:
    """Muda o que a ação manda e monta de novo. Devolve os alertas da montagem."""
    from esteira.ajustes import Ajuste, _aplicar
    from esteira.fazer import _alertas, _exigir_montagem

    trabalho = r.destino(corte) / TRABALHO
    receita = ler_receita(trabalho)
    if acao == "volume" and receita.musica:
        volume = max(VOLUME_MINIMO, receita.musica.volume_db - PASSO_DO_VOLUME)
        return _aplicar(r, corte, Ajuste(volume_db=volume), r.deps.pasta_musicas, lambda _: None)
    if acao == "trecho":
        return _aplicar(r, corte, Ajuste(inicio=corte.inicio, fim=corte.fim), r.deps.pasta_musicas, lambda _: None)
    if acao == "quadro":
        _refazer_quadros(r, corte, relatorio)
        receita = ler_receita(trabalho)
    if acao == "voz" or any(i.acao == "voz" for i in relatorio.itens):  # já que vai montar, nivela a voz junto
        gravar_receita(trabalho, replace(receita, lufs=config.atual().voz_lufs))
    resultado = r.deps.remontar(r.pasta, corte.numero)
    _exigir_montagem(resultado)
    return _alertas(resultado)


def conferir_e_consertar(r, corte: Corte, rodadas: int = RODADAS) -> Relatorio:
    """`r`: a Rodada do `fazer`. Um conserto que falha, ou que não melhora, deixa o corte como estava."""
    relatorio = ler_relatorio(r.destino(corte))
    if relatorio is not None:
        return relatorio  # este mesmo vídeo já foi conferido (e consertado até onde deu)
    relatorio = r.deps.conferir(r.pasta, corte.numero)
    feitas: list[str] = []
    while len(feitas) < rodadas and (acao := proxima_acao(relatorio, feitas)):
        feitas.append(acao)
        r.andamento.passo("conferir", f"consertando o corte {corte.numero}, rodada {len(feitas)} de {rodadas}")
        nivelou = any(i.acao == "voz" for i in relatorio.itens)
        try:
            relatorio, _ = tentar(r, corte, relatorio, lambda: _consertar(r.pasta, r, corte, acao, relatorio),
                                  SOM if acao == "quadro" and not nivelou else ())
        except NadaAMudar:
            continue
        except (ErroMidia, OSError, ValueError, KeyError, TypeError, RuntimeError) as erro:
            r.andamento.corte(corte, "fazendo", [f"não deu para consertar sozinho: {erro}"])
        corte = next(c for c in r.cortes_aprovados() if c.numero == corte.numero)
    return relatorio
