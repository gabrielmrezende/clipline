import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from esteira.aparencia import conferir_do_corte
from esteira.legenda import _chave
from esteira.modelos import Cue
from esteira.planos import Plano, plano_em_dict
from esteira.caminhos import gravar_atomico

NOME_ARQUIVO = "montagem.json"
TOLERANCIA = 0.05
VOLUME_MINIMO = -30.0
VOLUME_MAXIMO = -18.0
VOLUME_PADRAO = -26.0


@dataclass(frozen=True)
class ImagemNoVideo:
    """Uma imagem sobreposta ao corte.mp4, nos tempos de tela (linha do tempo do corte)."""

    inicio: float
    fim: float
    arquivo: str  # relativo à pasta do corte: "imagens-sugeridas/<nome>"
    tipo: str = ""
    momento: str = ""  # chave do momento (MMSS-nome, pelo tempo proposto)
    modificado_ns: int = 0  # st_mtime_ns do arquivo na hora da escolha
    credito: dict | None = None  # foto: autor, licença, página e título da foto que entrou no vídeo
    disposicao: str = ""  # "": a imagem cobre a tela; "dividida": fica em cima, com quem fala embaixo
    original: str = ""  # a foto como foi baixada, relativa à pasta do corte: a parte de cima é cortada dela
    onde: list[float] | None = None  # a caixa do que precisa aparecer na foto (x0, y0, x1, y1), de 0 a 1
    pedido: list[float] | None = None  # início e fim antes de encaixar nas telas da legenda; None: são os mesmos


@dataclass
class Musica:
    arquivo: str
    volume_db: float = VOLUME_PADRAO
    titulo: str = ""
    credito: str = ""


@dataclass
class Receita:
    faixas: list[tuple[float, float]]
    planos: list[Plano]
    legenda: list[Cue]
    musica: Musica | None = None
    encerramento: bool = True
    versao: int = 1
    lufs: float | None = None  # volume alvo da voz só deste corte; None: vale o [voz] do clipline.toml
    visual: dict = field(default_factory=dict)  # a aparência só deste corte (aparencia.CAMPOS_DO_CORTE)
    gancho: str = ""  # o texto do cartão dos primeiros segundos, vindo do aprovados.json


def duracao_principal(receita: Receita) -> float:
    return sum(fim - inicio for inicio, fim in receita.faixas)


def gravar_receita(pasta: Path, receita: Receita) -> None:
    dados = asdict(receita)
    dados["planos"] = [plano_em_dict(p) for p in receita.planos]  # sem trajeto/divisao vazios: o arquivo de sempre
    if receita.lufs is None:
        del dados["lufs"]  # sem o ajuste do corte, o arquivo de sempre
    for campo in ("visual", "gancho"):
        if not dados[campo]:
            del dados[campo]
    for cue in dados["legenda"]:
        for campo in ("originais", "vozes", "medida"):
            if cue[campo] is None:
                del cue[campo]
    texto = json.dumps(dados, ensure_ascii=False, indent=2)
    gravar_atomico(Path(pasta) / NOME_ARQUIVO, texto)


def ler_receita(pasta: Path) -> Receita:
    dados = json.loads((Path(pasta) / NOME_ARQUIVO).read_text("utf-8"))
    musica = dados.get("musica")
    return Receita(
        faixas=[tuple(f) for f in dados["faixas"]],
        planos=[Plano(**p) for p in dados["planos"]],
        legenda=[Cue(**c) for c in dados["legenda"]],
        musica=Musica(**musica) if musica else None,
        encerramento=dados.get("encerramento", True),
        versao=dados.get("versao", 1),
        lufs=dados.get("lufs"),
        visual=dados.get("visual") or {},
        gancho=dados.get("gancho") or "",
    )


def visual_guardado(pasta: Path) -> dict:
    """A aparência pedida para o corte, que sobrevive a um novo `preparar`."""
    try:
        visual = json.loads((Path(pasta) / NOME_ARQUIVO).read_text("utf-8")).get("visual")
    except (OSError, ValueError, AttributeError):
        return {}
    return visual if isinstance(visual, dict) else {}


def validar_receita(receita: Receita, pasta: Path) -> list[str]:
    problemas: list[str] = conferir_do_corte(receita.visual)
    duracao = duracao_principal(receita)
    if receita.musica:
        if not Path(receita.musica.arquivo).exists():
            problemas.append("música não encontrada")
        if not VOLUME_MINIMO <= receita.musica.volume_db <= VOLUME_MAXIMO:
            problemas.append("volume da música fora de -30 a -18 dB")
    for n, cue in enumerate(receita.legenda, 1):
        if cue.fim > duracao + TOLERANCIA:
            problemas.append(f"tela {n} passa do fim do corte")
        if cue.destaque is None:
            continue
        palavras = {_chave(p) for linha in cue.linhas for p in linha.split()}
        if _chave(cue.destaque) not in palavras:
            problemas.append(f"destaque '{cue.destaque}' não está na tela {n}")
    return problemas
