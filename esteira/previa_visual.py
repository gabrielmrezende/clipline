"""Como a abertura do corte fica em cada aparência, num quadro parado, antes de montar o vídeo de novo.

Quem desenha são as funções da montagem: o enquadramento do corte, o mesmo .ass no mesmo libass e o mesmo cartão do
gancho, no lugar em que ele cabe. Não é uma imitação: é o quadro que a montagem daria. O instante fica nos primeiros
segundos, quando o gancho e a legenda estão juntos na tela, no meio de uma palavra.

Tudo fica em `trabalho/aparencia/` e some quando o corte muda. Nada aqui mexe no corte.
"""

import hashlib
import json
import shutil
import tempfile
import threading
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from esteira import ajustes, caminhos, conferencia_visual as na_tela, config, fala, gancho, legenda_animada, mudar_visual, rostos
from esteira.aparencia import ESTILOS, Visual, resolver
from esteira.cortar import TRABALHO, pasta_do_corte
from esteira.dividida import intervalos_na_saida
from esteira.midia import ErroMidia, executar_ffmpeg, sondar
from esteira.modelos import Corte, Cue
from esteira.montar import _legenda_com_a_fala, _planos_do_corte
from esteira.pedidos_visuais import juntar
from esteira.planos import Plano, dividir_em_segmentos
from esteira.receita import NOME_ARQUIVO, Receita, duracao_principal, ler_receita
from esteira.quadro import Fonte
from esteira.render import _filtro_do_plano, escrever_legenda, gancho_do_corte, rostos_ou_livre
from esteira.tela import Tela, do_visual

PASTA = "aparencia"
VERSAO = 2  # muda quando o desenho muda: as amostras guardadas deixam de valer
TAMANHO = (540, 960)  # da amostra de um corte em pé; as dos outros têm a mesma área
INSTANTE = 1.6  # segundos: o gancho já parou e ainda não saiu
JANELA = (0.4, gancho.DURACAO - gancho.SAIDA)
PALAVRA_PARADA = 0.25  # numa palavra mais curta, o destaque mal chega e já sai
SEM_VIDEO = "#2B2E34"
AJUSTES = ("legenda-maior", "legenda-menor", "legenda-mais-alta", "legenda-mais-baixa")
GUARDADAS = 32
TEMPO_LIMITE = 60
_TRAVA_DA_CENA = threading.Lock()
_AO_MESMO_TEMPO = threading.Semaphore(2)


@dataclass(frozen=True)
class Cena:
    """O fundo das amostras de um corte, igual em todos os estilos."""

    quadro: Path
    instante: float
    rostos: list | None  # onde o cartão não pode ficar; None: não há como saber, e ele não entra
    dividida: bool


def _ler(pasta: Path, corte: Corte) -> tuple[Path, Receita, Path]:
    trabalho = pasta_do_corte(pasta, corte) / TRABALHO
    video = Path(json.loads((pasta / "episodio.json").read_text("utf-8"))["video"]) if (pasta / "episodio.json").is_file() else Path()
    receita = ler_receita(trabalho)
    return trabalho, replace(receita, planos=_planos_do_corte(trabalho.parent, receita)), video


def _marca(trabalho: Path, receita: Receita, video: Path) -> str:
    """Muda quando a montagem ou o vídeo do episódio muda, e quando o modelo de rosto chega: com ele o gancho ganha lugar."""
    dados = [VERSAO, (trabalho / NOME_ARQUIVO).read_bytes(), repr(receita.planos), str(video),
             video.stat().st_mtime_ns if video.is_file() else 0, (rostos.MODELOS / rostos.MODELO_DETECTOR).is_file()]
    return hashlib.sha1(repr(dados).encode("utf-8")).hexdigest()[:12]


def instante(legenda: Sequence[Cue], duracao: float) -> float:
    """No meio de uma palavra comprida da abertura: entre duas, o destaque está andando e parece defeito."""
    palavras = [(a, b) for c in legenda for a, b in c.palavras or ()] or [(c.inicio, c.fim) for c in legenda]
    meios = [(a + b) / 2 for a, b in palavras if b - a >= PALAVRA_PARADA] or [(a + b) / 2 for a, b in palavras]
    na_abertura = [t for t in meios if JANELA[0] <= t <= JANELA[1]]
    return min(na_abertura or meios, key=lambda t: abs(t - INSTANTE), default=min(INSTANTE, duracao / 2))


# --- o fundo -----------------------------------------------------------------------------------------------------


def _segmento(segmentos: Sequence[tuple[float, float, Plano]], t: float) -> tuple[float, Plano]:
    """O tempo no episódio e o enquadramento do segundo `t` do corte."""
    passado = 0.0
    for de, ate, plano in segmentos:
        if t < passado + ate - de:
            return de + t - passado, plano
        passado += ate - de
    return segmentos[-1][1] - 0.1, segmentos[-1][2]


def _quadro_limpo(video: Path, segmentos: Sequence[tuple[float, float, Plano]], t: float, destino: Path, tela: Tela) -> Path:
    """O quadro do corte sem legenda, gancho nem foto, no enquadramento da montagem."""
    no_episodio, plano = _segmento(segmentos, t)
    medidas = sondar(video)
    filtro = _filtro_do_plano("0:v", "v", plano, medidas.largura, medidas.altura, no_episodio, no_episodio + 0.2, tela=tela)
    executar_ffmpeg(["-y", "-ss", f"{max(0.0, no_episodio):.3f}", "-i", str(video), "-an", "-filter_complex", filtro, "-map", "[v]",
                     "-frames:v", "1", "-q:v", "2", str(destino)], timeout=TEMPO_LIMITE)
    if not destino.is_file():
        raise ErroMidia("o vídeo não tem quadro neste instante")
    return destino


def _reduzido(quadro: Path, destino: Path, tela: Tela) -> Path:
    from PIL import Image

    with Image.open(quadro) as aberta:
        aberta.convert("RGB").resize((tela.largura // 2, tela.altura // 2), Image.BICUBIC).save(destino)
    return destino


def _preparar_cena(receita: Receita, video: Path, quadro: Path) -> Cena:
    from PIL import Image

    segmentos, tela = dividir_em_segmentos(receita.faixas, receita.planos), do_visual(receita.visual)
    duracao = duracao_principal(receita)
    t = instante(receita.legenda, duracao)
    dividida = any(a < gancho.DURACAO for a, _ in intervalos_na_saida(segmentos, tela))
    achados: list | None = []
    try:
        _quadro_limpo(video, segmentos, t, quadro, tela)
        with tempfile.TemporaryDirectory(prefix="aparencia-") as pasta:
            outros = [_quadro_limpo(video, segmentos, i, Path(pasta) / f"{k}.jpg", tela)
                      for k, i in enumerate(gancho.INSTANTES) if i < duracao]
            # Do tamanho em que a montagem procura: num quadro maior, o detector não vê um rosto que toma meia tela.
            menores = [_reduzido(q, Path(pasta) / f"menor-{k}.png", tela) for k, q in enumerate([quadro, *outros])]
            achados = rostos_ou_livre(gancho.rostos_nos_quadros(menores, **({} if tela.em_pe else {"tela": tela})), dividida or not tela.em_pe)
    except (ErroMidia, OSError):  # sem o vídeo do episódio, a amostra mostra a letra e as cores num fundo liso
        Image.new("RGB", tela.tamanho, SEM_VIDEO).save(quadro, quality=92)
    return Cena(quadro, t, achados, dividida)


def _cena(trabalho: Path, receita: Receita, video: Path, base: Path) -> tuple[str, Cena]:
    marca = _marca(trabalho, receita, video)
    guarda = caminhos.garantir_escrita(trabalho / PASTA, base_extra=base)
    quadro, dados = guarda / f"{marca}-cena.jpg", guarda / f"{marca}-cena.json"
    with _TRAVA_DA_CENA:
        try:
            lidos = json.loads(dados.read_text("utf-8"))
            if quadro.is_file():
                return marca, Cena(quadro, lidos["instante"], lidos["rostos"], lidos["dividida"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        guarda.mkdir(parents=True, exist_ok=True)
        _apagar(v for v in guarda.iterdir() if not v.name.startswith(marca))
        cena = _preparar_cena(receita, video, quadro)
        caminhos.gravar_atomico(dados, json.dumps(
            {"instante": cena.instante, "rostos": cena.rostos, "dividida": cena.dividida}))
        return marca, cena


# --- a amostra ---------------------------------------------------------------------------------------------------


def _botoes(estilo: str, atual: Visual, pedidos: Sequence[str]) -> list[str]:
    """O estilo em uso não vira pedido: as chaves que o canal escreveu no clipline.toml continuam valendo nele."""
    return [*([] if estilo == atual.estilo else [f"estilo-{estilo}"]), *pedidos]


def _pedido(receita: Receita, botoes: Sequence[str]) -> tuple[dict, Visual]:
    pedido = juntar(receita.visual, mudar_visual.dos_botoes(botoes, receita.visual))
    return pedido, resolver(config.atual(), pedido)


def _chave(marca: str, visual: Visual, texto: str) -> str:
    dados = json.dumps([asdict(visual), texto, fala.idioma()], sort_keys=True, ensure_ascii=False)
    return f"{marca}-{hashlib.sha1(dados.encode('utf-8')).hexdigest()[:12]}"


@fala.no_idioma_do_episodio
def opcoes(pasta: Path, corte: Corte, pedidos: Sequence[str], base: Path) -> dict:
    """Os estilos com os ajustes pedidos, para a tela: o que está em uso, o que ainda dá para mudar e a chave da
    amostra de cada um."""
    trabalho, receita, video = _ler(Path(pasta), corte)
    marca, cena = _cena(trabalho, receita, video, base)
    atual = resolver(config.atual(), receita.visual)
    estilos = []
    for nome in ESTILOS:
        botoes = _botoes(nome, atual, pedidos)
        pedido, visual = _pedido(receita, botoes)
        texto = gancho_do_corte(replace(receita, visual=pedido), visual)
        estilos.append({
            "nome": nome, "chave": _chave(marca, visual, texto), "igual": visual == atual, "gancho": bool(texto),
            "cabe": not texto or _cartao(receita, visual, texto, cena, None) is not None,
            "pode": [b for b in AJUSTES if _pedido(receita, [*botoes, b])[1] != visual],
        })
    return {"em_uso": atual.estilo, **atual.tela.medidas, "gancho": str(receita.visual.get("gancho_texto") or receita.gancho or ""),
            "tem_video": video.is_file(), "estilos": estilos}


def _telas(pasta: Path, corte: Corte, receita: Receita, pedido: dict, video: Path) -> list[Cue]:
    """As telas que a montagem escreveria, com as correções que a pessoa já fez."""
    try:
        telas = mudar_visual.legenda_nova(pasta, corte, receita, pedido, video, ajustes._nomes())
    except (OSError, ValueError, KeyError, TypeError):
        telas = receita.legenda
    return _legenda_com_a_fala(pasta, replace(receita, legenda=telas, visual=pedido))


@fala.no_idioma_do_episodio
def desenhar(pasta: Path, corte: Corte, estilo: str, pedidos: Sequence[str], base: Path) -> Path:
    """A amostra de um estilo com os ajustes, em JPEG."""
    pasta = Path(pasta)
    trabalho, receita, video = _ler(pasta, corte)
    marca, cena = _cena(trabalho, receita, video, base)
    pedido, visual = _pedido(receita, _botoes(estilo, resolver(config.atual(), receita.visual), pedidos))
    texto = gancho_do_corte(replace(receita, visual=pedido), visual)
    destino = cena.quadro.with_name(f"{_chave(marca, visual, texto)}.jpg")
    if destino.is_file():
        return destino
    with _AO_MESMO_TEMPO, tempfile.TemporaryDirectory(prefix="aparencia-") as provisoria:
        receita = replace(receita, legenda=_telas(pasta, corte, receita, pedido, video), visual=pedido)
        fonte = Fonte(*_tamanho(video), visual.tela)
        _compor(receita, visual, texto, cena, Path(provisoria), destino, fonte, trabalho.parent)
    _limpar(destino.parent)
    return destino


def _cartao(receita: Receita, visual: Visual, texto: str, cena: Cena, destino: Path | None) -> gancho.Cartao | None:
    """O cartão do gancho no lugar em que ele cabe; None: não há lugar. Sem `destino`, só responde se há."""
    if not texto or cena.rostos is None:
        return None
    with tempfile.TemporaryDirectory(prefix="aparencia-") as pasta:
        return gancho.preparar(texto, visual, fala.idioma(), cena.rostos, cena.dividida, duracao_principal(receita),
                               destino or Path(pasta) / "gancho.png")


def _tamanho(video: Path) -> tuple[int, int]:
    try:
        medidas = sondar(video)
    except (ErroMidia, OSError):  # sem o vídeo do episódio, a amostra sai no fundo liso
        return 1920, 1080
    return medidas.largura, medidas.altura


def _compor(
    receita: Receita, visual: Visual, texto: str, cena: Cena, provisoria: Path, destino: Path, fonte: Fonte, pasta: Path,
) -> None:
    from PIL import Image

    segmentos = dividir_em_segmentos(receita.faixas, receita.planos)
    divididos = intervalos_na_saida(segmentos, visual.tela)
    arranjo = na_tela.como_foi_montado(receita, visual, fala.idioma(), [], divididos, segmentos, lambda: fonte, pasta)
    escrever_legenda(arranjo, visual, divididos, provisoria / "legenda.ass")
    for fonte in legenda_animada.arquivos_de_fonte(visual):
        shutil.copy(fonte, provisoria / fonte.name)
    executar_ffmpeg(["-y", "-loop", "1", "-framerate", "30", "-i", str(cena.quadro.resolve()), "-vf",
                     f"format=rgb24,setpts=PTS+{cena.instante:.3f}/TB,ass=legenda.ass:fontsdir=.", "-frames:v", "1", "legendado.png"],
                    provisoria, timeout=TEMPO_LIMITE)
    with Image.open(provisoria / "legendado.png") as aberta:
        imagem = aberta.convert("RGBA")
    cartao = _cartao(receita, visual, texto, cena, provisoria / "gancho.png")
    if cartao:
        with Image.open(cartao.arquivo) as aberta:
            imagem.alpha_composite(aberta.convert("RGBA"), (cartao.x, cartao.y))
    provisorio = destino.with_name(f"{destino.stem}-{threading.get_ident()}.tmp")
    imagem.convert("RGB").resize(visual.tela.reduzida(TAMANHO[0]), Image.LANCZOS).save(provisorio, "JPEG", quality=90)
    try:
        provisorio.replace(destino)
    except PermissionError:  # no Windows, a mesma amostra já pronta e aberta por outro pedido
        provisorio.unlink(missing_ok=True)
        if not destino.is_file():
            raise


def _limpar(guarda: Path) -> None:
    amostras = [a for a in guarda.glob("*.jpg") if not a.name.endswith("-cena.jpg")]
    _apagar(sorted(amostras, key=lambda a: a.stat().st_mtime, reverse=True)[GUARDADAS:])


def _apagar(arquivos: Iterable[Path]) -> None:
    for arquivo in list(arquivos):
        try:
            arquivo.unlink(missing_ok=True)
        except PermissionError:  # aberto por outro pedido: sai na próxima vez
            pass
