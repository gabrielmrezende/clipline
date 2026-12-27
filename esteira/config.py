"""Configuração do canal: `clipline.toml` na raiz do repositório (ao lado de pyproject.toml).

Tudo o que é decisão editorial ou identidade do canal, e não lógica, mora aqui. Sem o arquivo, valem padrões neutros:
nenhuma arroba, logo ou encerramento. Modelo comentado em `clipline.exemplo.toml`.

As pastas ([pastas]) e os arquivos de identidade ([identidade]) são lidos por `caminhos.py`, que este módulo importa.

Os nomes dos serviços no Gerenciador de Credenciais só mudam por `[credenciais] prefixo`, pensado para um canal novo
(o `clipline init` preenche): trocar o prefixo de um canal que já guardou chaves e contas esconde todas elas, que
continuam lá com o nome antigo até alguém conectar de novo.
"""

import re
import tomllib
from dataclasses import dataclass, field, fields
from functools import lru_cache
from pathlib import Path

from esteira.caminhos import AUTOMACAO, ErroPastas, resolver

ARQUIVO = AUTOMACAO / "clipline.toml"
ESTILOS_LEGENDA = ("fixa", "palavra")
QUADROS = ("faixa", "cheio")
DISPOSICOES = ("cheia", "dividida")
LICENCAS_WIKIMEDIA = ("cc0", "dominio-publico", "cc-by", "cc-by-sa")  # todas aceitas por padrão, como sempre


class ErroConfig(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    # Identidade
    canal: str = "Meu canal"
    arroba: str = ""
    perfil_tiktok: str = ""  # "": tirado da arroba
    cor: str = "#1E50DC"  # a cor da marca, no "SIGA" por cima do encerramento
    # Cortes
    duracao_minima: float = 60.0
    duracao_maxima: float = 120.0
    # Legenda: "fixa" (bloco branco, como sempre) ou "palavra" (a palavra falada acende na cor de destaque)
    legenda_estilo: str = "fixa"
    legenda_cor_destaque: str = "&H0000E5FF"  # ASS, &HAABBGGRR: amarelo
    legenda_altura: int = 1530  # onde a legenda começa, em pixels do topo (de 1920)
    # Áudio: normalizar a voz para o mesmo volume percebido em todos os cortes
    normalizar_voz: bool = False
    voz_lufs: float = -14.0
    # YouTube
    youtube_categoria: str = "22"
    limite_shorts: float = 180.0
    # Canal (clipline init): prefixo dos serviços no Gerenciador de Credenciais (ver docs/configuracao.md)
    credenciais_prefixo: str = "clipline"
    # IA da Anthropic (revisão visual e classificador de pessoa real). Desligada sem chave; a revisão só com --confirmar.
    ia_classificador: bool = False
    ia_modelo_classificador: str = "claude-haiku-5-5"
    ia_modelo_revisao: str = "claude-sonnet-5-5"
    # Enquadramento: o recorte acompanha o rosto dentro do plano; diálogo rápido sai em tela dividida
    enquadramento_suave: bool = False
    enquadramento_tela_dividida: bool = False
    enquadramento_achar_quem_fala: bool = False  # pela boca e pela voz; no quadro cheio, vale sempre
    imagens_disposicao: str = "cheia"  # "cheia" (cobre a tela, como sempre) ou "dividida" (em cima, com quem fala embaixo)
    enquadramento_quadro: str = "faixa"  # "faixa" (1080x1036 sobre o desfoque, como sempre) ou "cheio" (a tela inteira)
    extras: dict = field(default_factory=dict, compare=False)
    # Entrada e idiomas (docs/entrada-e-idiomas.md)
    transcricao_idioma: str = "pt"  # código do Whisper; também escolhe as listas de esteira/idiomas.py
    imagens_licencas: tuple = LICENCAS_WIKIMEDIA  # licenças aceitas na busca de fotos do Wikimedia
    # Automático ([automatico], docs/automatico.md): o que o dono autoriza de uma vez para o `clipline fazer`.
    # Tudo desligado sem a seção: nada é baixado nem gasto sem um clique.
    auto_canais: tuple = ()  # IDs do YouTube (UC...) de onde o `fazer` baixa sem perguntar
    auto_fotos_livres: bool = False  # baixar sem pausa as fotos do Wikimedia com licença aceita
    auto_imagens_ia: bool = False  # gerar imagem de IA sem aprovar cada prompt, dentro do teto
    auto_teto_ia_usd: float = 0.0  # gasto máximo com imagem de IA por episódio, em dólares
    auto_quadro: str = "Episódio"  # nome do quadro quando o pedido não diz
    auto_motor: str = ""  # "claude", "codex", "sessao" ou "" (o que houver)
    auto_modelo: str = ""  # modelo do motor; "" = o padrão dele

    @property
    def acha_quem_fala(self) -> bool:
        """O enquadramento procura quem fala pela boca e pela voz (e a conferência pode consertar quando ele erra)."""
        return self.enquadramento_achar_quem_fala or self.enquadramento_quadro == "cheio"


_TIPOS = {f.name: f.type for f in fields(Config) if f.name != "extras"}
# [seção] chave do clipline.toml -> campo da Config. No topo do arquivo, vale o próprio nome do campo.
SECOES = {
    ("canal", "nome"): "canal", ("canal", "arroba"): "arroba", ("canal", "perfil_tiktok"): "perfil_tiktok",
    ("canal", "cor"): "cor",
    ("duracao", "minima"): "duracao_minima", ("duracao", "maxima"): "duracao_maxima",
    ("legenda", "estilo"): "legenda_estilo", ("legenda", "cor_destaque"): "legenda_cor_destaque",
    ("legenda", "altura"): "legenda_altura",
    ("voz", "normalizar"): "normalizar_voz", ("voz", "lufs"): "voz_lufs",
    ("youtube", "categoria"): "youtube_categoria", ("youtube", "limite_shorts"): "limite_shorts",
    ("credenciais", "prefixo"): "credenciais_prefixo",
    ("enquadramento", "suave"): "enquadramento_suave",
    ("enquadramento", "tela_dividida"): "enquadramento_tela_dividida",
    ("enquadramento", "achar_quem_fala"): "enquadramento_achar_quem_fala",
    ("enquadramento", "quadro"): "enquadramento_quadro",
}
SECOES.update({("transcricao", "idioma"): "transcricao_idioma", ("imagens", "licencas"): "imagens_licencas"})
SECOES[("imagens", "disposicao")] = "imagens_disposicao"
SECOES.update({
    ("automatico", chave): f"auto_{chave}"
    for chave in ("canais", "fotos_livres", "imagens_ia", "teto_ia_usd", "quadro", "motor", "modelo")
})
MOTORES = ("claude", "codex", "sessao")
SECOES_DE_CAMINHOS = ("pastas", "identidade")  # lidas e conferidas por caminhos.py, fora da Config
SECOES.update({
    ("ia", "classificador"): "ia_classificador", ("ia", "modelo_classificador"): "ia_modelo_classificador",
    ("ia", "modelo_revisao"): "ia_modelo_revisao",
})


def _converter(nome: str, valor, tipo):
    if tipo in ("float", float) and isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return float(valor)
    if tipo in ("bool", bool) and isinstance(valor, bool):
        return valor
    if tipo in ("int", int) and isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    if tipo in ("str", str) and isinstance(valor, str):
        return valor
    if tipo in ("tuple", tuple) and isinstance(valor, list) and all(isinstance(v, str) for v in valor):
        return tuple(valor)
    raise ErroConfig(f"clipline.toml: {nome} com tipo errado ({type(valor).__name__})")


def ler(caminho: Path = ARQUIVO) -> Config:
    caminho = Path(caminho)
    if not caminho.exists():
        return Config()
    try:
        dados = tomllib.loads(caminho.read_text("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as erro:
        raise ErroConfig(f"clipline.toml ilegível: {erro}") from None
    try:
        resolver(dados, {})
    except ErroPastas as erro:
        raise ErroConfig(str(erro)) from None
    planos = {}
    for secao, valores in dados.items():
        if secao in SECOES_DE_CAMINHOS:
            continue
        if isinstance(valores, dict):
            for chave, valor in valores.items():
                planos[SECOES.get((secao, chave), f"{secao}.{chave}")] = valor
        else:
            planos[secao] = valores
    conhecidos = {k: _converter(k, v, _TIPOS[k]) for k, v in planos.items() if k in _TIPOS}
    config = Config(**conhecidos, extras={k: v for k, v in planos.items() if k not in _TIPOS})
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", config.cor):
        raise ErroConfig('clipline.toml: [canal] cor precisa ser uma cor como "#1E50DC"')
    if config.legenda_estilo not in ESTILOS_LEGENDA:
        raise ErroConfig(f"clipline.toml: legenda_estilo deve ser um destes: {', '.join(ESTILOS_LEGENDA)}")
    if config.enquadramento_quadro not in QUADROS:
        raise ErroConfig(f"clipline.toml: [enquadramento] quadro deve ser um destes: {', '.join(QUADROS)}")
    if config.imagens_disposicao not in DISPOSICOES:
        raise ErroConfig(f"clipline.toml: [imagens] disposicao deve ser um destes: {', '.join(DISPOSICOES)}")
    if not 200 <= config.legenda_altura <= 1700:
        raise ErroConfig("clipline.toml: [legenda] altura vai de 200 a 1700 (pixels do topo; duas linhas ocupam 180)")
    if not 0 < config.duracao_minima < config.duracao_maxima:
        raise ErroConfig("clipline.toml: duracao_minima precisa ser positiva e menor que duracao_maxima")
    _validar_entrada_e_idiomas(config)
    _validar_automatico(config)
    if not config.credenciais_prefixo.strip():
        raise ErroConfig("clipline.toml: [credenciais] prefixo não pode ser vazio")
    return config


def _validar_entrada_e_idiomas(config: Config) -> None:
    if not re.fullmatch(r"[a-z]{2,3}", config.transcricao_idioma):
        raise ErroConfig('clipline.toml: [transcricao] idioma deve ser um código do Whisper, como "pt", "en" ou "es"')
    if not config.imagens_licencas or any(nome not in LICENCAS_WIKIMEDIA for nome in config.imagens_licencas):
        validas = ", ".join(LICENCAS_WIKIMEDIA)
        raise ErroConfig(f"clipline.toml: [imagens] licencas deve listar uma ou mais destas: {validas}")


def _validar_automatico(config: Config) -> None:
    """Autorização mal escrita para tudo: uma chave desconhecida em [automatico] é quase sempre erro de digitação."""
    desconhecidas = sorted(k for k in config.extras if k.startswith("automatico."))
    if desconhecidas:
        raise ErroConfig(f"clipline.toml: chave desconhecida em [automatico]: {desconhecidas[0].split('.', 1)[1]}")
    for canal in config.auto_canais:
        if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", canal):
            raise ErroConfig(f"clipline.toml: [automatico] canais: {canal!r} não é um ID de canal do YouTube. Use o "
                             "ID (começa com UC e tem 24 caracteres), não o nome nem a arroba: nome qualquer um copia")
    if config.auto_teto_ia_usd < 0:
        raise ErroConfig("clipline.toml: [automatico] teto_ia_usd não pode ser negativo")
    if config.auto_imagens_ia and config.auto_teto_ia_usd <= 0:
        raise ErroConfig("clipline.toml: [automatico] imagens_ia = true precisa de teto_ia_usd maior que zero")
    if config.auto_imagens_ia and not config.ia_classificador:
        raise ErroConfig("clipline.toml: [automatico] imagens_ia = true precisa de [ia] classificador = true: sem "
                         "ninguém lendo cada prompt, a segunda trava de pessoa real tem de estar ligada")
    if config.auto_motor and config.auto_motor not in MOTORES:
        raise ErroConfig(f"clipline.toml: [automatico] motor deve ser um destes: {', '.join(MOTORES)}")
    if not config.auto_quadro.strip():
        raise ErroConfig("clipline.toml: [automatico] quadro não pode ser vazio")


@lru_cache(maxsize=1)
def atual() -> Config:
    """A configuração do canal, lida uma vez por processo."""
    return ler()


def servico_de_credenciais(sufixo: str = "") -> str:
    """Nome do serviço no Gerenciador de Credenciais: o prefixo do canal, com "-sufixo" quando houver.

    Sem `[credenciais] prefixo`: clipline, clipline-imagens e clipline-painel.
    """
    prefixo = atual().credenciais_prefixo.strip()
    return f"{prefixo}-{sufixo}" if sufixo else prefixo
