"""Configuração do canal: `clipline.toml` na raiz do repositório (ao lado de pyproject.toml).

Tudo o que é decisão editorial ou identidade do canal, e não lógica, mora aqui. Sem o arquivo, valem padrões neutros:
nenhuma arroba, logo ou encerramento. Modelo comentado em `clipline.exemplo.toml`.

As pastas ([pastas]) e os arquivos de identidade ([identidade]) são lidos por `caminhos.py`, que este módulo importa.

Os nomes dos serviços no Gerenciador de Credenciais só mudam por `[credenciais] prefixo`, pensado para um canal novo
(o `clipline init` preenche): trocar o prefixo de um canal que já guardou chaves e contas esconde todas elas, que
continuam lá com o nome antigo até alguém conectar de novo.
"""

import ipaddress
import re
import tomllib
from dataclasses import dataclass, field, fields
from datetime import datetime, tzinfo
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from esteira import aparencia
from esteira import fuso as fusos
from esteira.caminhos import AUTOMACAO, ErroPastas, resolver
from esteira.tela import FORMATOS

ARQUIVO = AUTOMACAO / "clipline.toml"
ESTILOS_LEGENDA = aparencia.LEGENDAS
QUADROS = ("faixa", "cheio")
DISPOSICOES = ("cheia", "dividida")
BUSCAS, RECORTES = ("simples", "conferida"), ("inteira", "assunto")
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
    fuso: str = fusos.PADRAO  # nome da base IANA; as datas de publicação valem neste horário
    # Cortes
    duracao_minima: float = 60.0
    duracao_maxima: float = 120.0
    # Aparência (aparencia.py): um conjunto pronto; "" = a de sempre. As chaves de [legenda] e [gancho] valem mais.
    visual_estilo: str = ""
    video_formato: str = "9:16"  # o tamanho dos cortes novos: um de tela.FORMATOS
    # Legenda: "fixa" (bloco branco, como sempre), "palavra" (a palavra falada acende na cor de destaque) ou uma das
    # novas (aparencia.LEGENDAS_NOVAS)
    legenda_estilo: str = "fixa"
    legenda_cor_destaque: str = "&H0000E5FF"  # ASS, &HAABBGGRR: amarelo
    legenda_altura: int = 1530  # onde a legenda começa, em pixels do topo (de 1920)
    legenda_tamanho: int = 100  # por cento do tamanho do estilo
    legenda_enfase: bool = False  # destacar a palavra dita com mais força, no máximo uma a cada 8 s
    legenda_sobre_imagens: bool = False  # a legenda continua por cima das fotos; sem a chave, some como sempre
    legenda_quebra: str = ""  # "simples" (como sempre) ou "equilibrada"; "" = equilibrada só nos estilos novos
    # O vídeo que já vem com legenda na imagem: "cobrir" (desfoca a de antes e escreve a nova), "desviar" ou "original"
    legenda_queimada: str = "cobrir"
    # Gancho escrito na tela nos primeiros segundos (cartao.py)
    gancho_ligado: bool = False
    gancho_cartao: str = "papel"
    legenda_segunda_escuta: bool = True  # ouve cada corte de novo e pergunta ao agente onde as escutas não combinam
    legenda_corrigir_nomes: bool = False  # troca o nome próprio que a transcrição errou, se outra fonte confirmar
    legenda_palavrao: str = ""  # "legenda": sai com asteriscos; "som": a voz também cala naquele instante (palavrao.py)
    legenda_emoji: bool = False  # um desenho acima da legenda quando a fala cita uma coisa concreta (emojis.py)
    # Áudio: normalizar a voz para o mesmo volume percebido em todos os cortes
    normalizar_voz: bool = False
    voz_lufs: float = -14.0
    voz_juntar_lados: bool = False  # voz num canal só vai para os dois lados (microfones.py)
    voz_por_pessoa: bool = False  # quem fala mais baixo sobe até o volume de quem fala mais alto (volume.py)
    voz_limpar_ruido: bool = False  # rua, ar-condicionado e chiado baixam quando atrapalham a fala (ruido.py)
    voz_tirar_musica: bool = False  # a gravação já veio com música: fica só a voz (separar.py)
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
    enquadramento_aproximacao: str = "leve"  # a troca de zoom na câmera parada: "leve" (12%, como sempre) ou "forte" (25%)
    musica_na_batida: bool = False  # a música entra adiantada o bastante para a batida cair na primeira imagem do corte
    musica_efeitos: bool = False  # um sopro curto quando a imagem entra, feito aqui (estudio/sons.py)
    extras: dict = field(default_factory=dict, compare=False)
    escritas: frozenset = field(default=frozenset(), compare=False)  # campos que o clipline.toml traz escritos
    # Entrada e idiomas (docs/entrada-e-idiomas.md)
    transcricao_idioma: str = "auto"  # ou um código do Whisper; também escolhe as listas de esteira/idiomas.py (ver fala.py)
    transcricao_sons: bool = False  # ouve risada, aplauso e grito, e conta a quem escolhe os cortes (eventos.py)
    imagens_licencas: tuple = LICENCAS_WIKIMEDIA  # licenças aceitas na busca de fotos do Wikimedia
    # "simples": um termo no Wikimedia, como sempre. "conferida": confirma quem é a pessoa e usa várias fontes
    imagens_busca: str = "simples"
    # "inteira": foto deitada inteira sobre ela mesma desfocada, como sempre. "assunto": corta em volta do assunto
    imagens_recorte: str = "inteira"
    imagens_entrada: str = "corte"  # como a imagem de tela cheia aparece: "corte" (seco, como sempre), "suave" ou "desliza"
    # Automático ([automatico], docs/automatico.md): o que o dono autoriza de uma vez para o `clipline fazer`.
    # Tudo desligado sem a seção: nada é baixado nem gasto sem um clique.
    auto_canais: tuple = ()  # IDs do YouTube (UC...) de onde o `fazer` baixa sem perguntar
    auto_fotos_livres: bool = False  # baixar sem pausa as fotos do Wikimedia com licença aceita
    auto_videos_livres: bool = False  # o mesmo, para vídeo de apoio (Wikimedia e, com a chave do dono, Pexels)
    auto_imagens_ia: bool = False  # gerar imagem de IA sem aprovar cada prompt, dentro do teto
    auto_teto_ia_usd: float = 0.0  # gasto máximo com imagem de IA por episódio, em dólares
    auto_olhar: bool = True  # o agente vê cada corte pronto, tira a imagem que não combina e aponta o que está errado
    auto_recomecos: bool = False  # tirar sozinho o começo de frase que a pessoa repete ("eu acho que, eu acho que...")
    auto_quadro: str = "Episódio"  # nome do quadro quando o pedido não diz
    auto_motor: str = ""  # "claude", "codex", "sessao" ou "" (o que houver)
    auto_modelo: str = ""  # modelo do motor; "" = o padrão dele
    # Vigia ([vigia], docs/vigiar.md): só age depois de `clipline vigiar --ligar`, e só nos canais de [automatico] canais
    vigia_por_dia: int = 1  # episódios por dia: cada um gasta do limite da assinatura do Claude ou do ChatGPT
    vigia_minimo_minutos: int = 10  # vídeo mais curto que isto não é episódio
    # Aviso no celular pelo ntfy ([aviso]). O tópico vale como senha: fora do repr, para não sair num log ou num erro
    aviso_ntfy: str = field(default="", repr=False)  # "" = desligado
    aviso_servidor: str = "https://ntfy.sh"
    aviso_mostrar_nome: bool = False  # True: o nome do episódio vai na mensagem

    @property
    def acha_quem_fala(self) -> bool:
        """O enquadramento procura quem fala pela boca e pela voz (e a conferência pode consertar quando ele erra)."""
        return self.enquadramento_achar_quem_fala or self.enquadramento_quadro == "cheio"


_TIPOS = {f.name: f.type for f in fields(Config) if f.name not in ("extras", "escritas")}
# [seção] chave do clipline.toml -> campo da Config. No topo do arquivo, vale o próprio nome do campo.
SECOES = {
    ("canal", "nome"): "canal", ("canal", "arroba"): "arroba", ("canal", "perfil_tiktok"): "perfil_tiktok",
    ("canal", "cor"): "cor", ("canal", "fuso"): "fuso",
    ("duracao", "minima"): "duracao_minima", ("duracao", "maxima"): "duracao_maxima",
    ("legenda", "estilo"): "legenda_estilo", ("legenda", "cor_destaque"): "legenda_cor_destaque",
    ("legenda", "altura"): "legenda_altura", ("legenda", "tamanho"): "legenda_tamanho",
    ("legenda", "enfase"): "legenda_enfase", ("legenda", "quebra"): "legenda_quebra",
    ("legenda", "sobre_imagens"): "legenda_sobre_imagens", ("legenda", "corrigir_nomes"): "legenda_corrigir_nomes",
    ("legenda", "queimada"): "legenda_queimada", ("legenda", "palavrao"): "legenda_palavrao",
    ("legenda", "emoji"): "legenda_emoji", ("voz", "tirar_musica"): "voz_tirar_musica",
    ("legenda", "segunda_escuta"): "legenda_segunda_escuta",
    ("visual", "estilo"): "visual_estilo", ("video", "formato"): "video_formato", ("gancho", "ligado"): "gancho_ligado", ("gancho", "cartao"): "gancho_cartao",
    ("voz", "normalizar"): "normalizar_voz", ("voz", "lufs"): "voz_lufs",
    ("voz", "por_pessoa"): "voz_por_pessoa", ("voz", "juntar_lados"): "voz_juntar_lados",
    ("voz", "limpar_ruido"): "voz_limpar_ruido",
    ("youtube", "categoria"): "youtube_categoria", ("youtube", "limite_shorts"): "limite_shorts",
    ("credenciais", "prefixo"): "credenciais_prefixo",
    ("enquadramento", "suave"): "enquadramento_suave",
    ("enquadramento", "tela_dividida"): "enquadramento_tela_dividida",
    ("enquadramento", "achar_quem_fala"): "enquadramento_achar_quem_fala",
    ("enquadramento", "quadro"): "enquadramento_quadro",
    ("enquadramento", "aproximacao"): "enquadramento_aproximacao", ("musica", "na_batida"): "musica_na_batida",
    ("musica", "efeitos"): "musica_efeitos",
    ("imagens", "entrada"): "imagens_entrada",
}
SECOES.update({("transcricao", "idioma"): "transcricao_idioma", ("transcricao", "sons"): "transcricao_sons",
                ("imagens", "licencas"): "imagens_licencas"})
SECOES.update({("imagens", "disposicao"): "imagens_disposicao", ("imagens", "busca"): "imagens_busca", ("imagens", "recorte"): "imagens_recorte"})
SECOES.update({
    ("automatico", chave): f"auto_{chave}"
    for chave in ("canais", "fotos_livres", "videos_livres", "imagens_ia", "teto_ia_usd", "olhar", "recomecos", "quadro", "motor", "modelo")
})
SECOES.update({("vigia", chave): f"vigia_{chave}" for chave in ("por_dia", "minimo_minutos")})
SECOES.update({("aviso", chave): f"aviso_{chave}" for chave in ("ntfy", "servidor", "mostrar_nome")})
SECOES_CONFERIDAS = ("automatico", "vigia", "aviso")  # chave desconhecida nelas é erro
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
    config = Config(**conhecidos, extras={k: v for k, v in planos.items() if k not in _TIPOS},
                    escritas=frozenset(conhecidos))
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", config.cor):
        raise ErroConfig('clipline.toml: [canal] cor precisa ser uma cor como "#1E50DC"')
    if problema := fusos.conferir(config.fuso):
        raise ErroConfig(f"clipline.toml: [canal] fuso: {problema}")
    if config.legenda_estilo not in ESTILOS_LEGENDA:
        raise ErroConfig(f"clipline.toml: legenda_estilo deve ser um destes: {', '.join(ESTILOS_LEGENDA)}")
    if config.enquadramento_quadro not in QUADROS:
        raise ErroConfig(f"clipline.toml: [enquadramento] quadro deve ser um destes: {', '.join(QUADROS)}")
    if config.imagens_disposicao not in DISPOSICOES:
        raise ErroConfig(f"clipline.toml: [imagens] disposicao deve ser um destes: {', '.join(DISPOSICOES)}")
    if not 200 <= config.legenda_altura <= 1700:
        raise ErroConfig("clipline.toml: [legenda] altura vai de 200 a 1700 (pixels do topo; duas linhas ocupam 180)")
    _validar_aparencia(config)
    if not 0 < config.duracao_minima < config.duracao_maxima:
        raise ErroConfig("clipline.toml: duracao_minima precisa ser positiva e menor que duracao_maxima")
    _validar_entrada_e_idiomas(config)
    _validar_automatico(config)
    _validar_vigia(config)
    _validar_aviso(config)
    if not config.credenciais_prefixo.strip():
        raise ErroConfig("clipline.toml: [credenciais] prefixo não pode ser vazio")
    return config


def _validar_aparencia(config: Config) -> None:
    def um_destes(secao: str, valor: str, validos) -> None:
        if valor and valor not in validos:
            raise ErroConfig(f"clipline.toml: {secao} deve ser um destes: {', '.join(validos)}")

    um_destes("[visual] estilo", config.visual_estilo, aparencia.ESTILOS)
    um_destes("[video] formato", config.video_formato or "?", FORMATOS)
    um_destes("[legenda] quebra", config.legenda_quebra, aparencia.QUEBRAS)
    um_destes("[legenda] queimada", config.legenda_queimada or "?", aparencia.QUEIMADAS)
    um_destes("[legenda] palavrao", config.legenda_palavrao, ("legenda", "som"))
    um_destes("[imagens] entrada", config.imagens_entrada or "?", ("corte", "suave", "desliza"))
    um_destes("[enquadramento] aproximacao", config.enquadramento_aproximacao or "?", ("leve", "forte"))
    um_destes("[gancho] cartao", config.gancho_cartao or "?", aparencia.CARTOES)
    if not aparencia.TAMANHO_MINIMO <= config.legenda_tamanho <= aparencia.TAMANHO_MAXIMO:
        raise ErroConfig(f"clipline.toml: [legenda] tamanho vai de {aparencia.TAMANHO_MINIMO} a "
                         f"{aparencia.TAMANHO_MAXIMO} (por cento)")


def _validar_entrada_e_idiomas(config: Config) -> None:
    if not re.fullmatch(r"auto|[a-z]{2,3}", config.transcricao_idioma):
        raise ErroConfig('clipline.toml: [transcricao] idioma deve ser um código do Whisper, como "pt", "en" ou "es"')
    if not config.imagens_licencas or any(nome not in LICENCAS_WIKIMEDIA for nome in config.imagens_licencas):
        validas = ", ".join(LICENCAS_WIKIMEDIA)
        raise ErroConfig(f"clipline.toml: [imagens] licencas deve listar uma ou mais destas: {validas}")
    das_imagens = (("busca", config.imagens_busca, BUSCAS), ("recorte", config.imagens_recorte, RECORTES))
    for chave, valor, validos in das_imagens:
        if valor not in validos:
            raise ErroConfig(f"clipline.toml: [imagens] {chave} deve ser um destes: {', '.join(validos)}")


def _validar_automatico(config: Config) -> None:
    """Autorização mal escrita para tudo: uma chave desconhecida em [automatico] é quase sempre erro de digitação."""
    for secao, _, chave in sorted(k.partition(".") for k in config.extras):
        if secao in SECOES_CONFERIDAS:
            raise ErroConfig(f"clipline.toml: chave desconhecida em [{secao}]: {chave}")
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


def _validar_vigia(config: Config) -> None:
    if not 1 <= config.vigia_por_dia <= 24:
        raise ErroConfig("clipline.toml: [vigia] por_dia vai de 1 a 24. Para a vigia parar: clipline vigiar --desligar")
    if not 1 <= config.vigia_minimo_minutos <= 600:
        raise ErroConfig("clipline.toml: [vigia] minimo_minutos vai de 1 a 600")


def _validar_aviso(config: Config) -> None:
    if config.aviso_ntfy and not re.fullmatch(r"[-_A-Za-z0-9]{1,64}", config.aviso_ntfy):  # a frase não mostra o que leu
        raise ErroConfig("clipline.toml: [aviso] ntfy aceita só letras sem acento, números, - e _, até 64. É o nome do "
                         "tópico, sem o endereço. Para receber um nome pronto: clipline aviso")
    erro = ErroConfig("clipline.toml: [aviso] servidor é um endereço como https://ntfy.exemplo.com, sem usuário, senha "
                      "nem caminho. Com http, só um computador da sua rede")
    try:
        partes = urlsplit(config.aviso_servidor)
        _ = partes.port  # porta fora da faixa levanta ValueError
    except ValueError:
        raise erro from None
    limpo = not (partes.username or partes.password or partes.query or partes.fragment) and partes.path in ("", "/")
    if not partes.hostname or not limpo or not (
            partes.scheme == "https" or partes.scheme == "http" and _da_rede_de_casa(partes.hostname)):
        raise erro


def _da_rede_de_casa(nome: str) -> bool:
    try:
        endereco = ipaddress.ip_address(nome)
    except ValueError:
        return nome == "localhost" or nome.endswith((".local", ".lan", ".home.arpa")) or "." not in nome
    return endereco.is_private or endereco.is_loopback


@lru_cache(maxsize=1)
def atual() -> Config:
    """A configuração do canal, lida uma vez por processo."""
    return ler()


def zona_do_canal() -> tzinfo:
    """O fuso das datas de publicação. ErroFuso se faltar a base de fusos (no Windows, o pacote tzdata)."""
    return fusos.zona(atual().fuso)


def agora_do_canal() -> datetime:
    return datetime.now(zona_do_canal())


def cidade_do_canal() -> str:
    """O fuso com nome de gente, para resumos e rótulos: "Brasília", "Nova York"."""
    return fusos.cidade(atual().fuso)


def servico_de_credenciais(sufixo: str = "") -> str:
    """Nome do serviço no Gerenciador de Credenciais: o prefixo do canal, com "-sufixo" quando houver.

    Sem `[credenciais] prefixo`: clipline, clipline-imagens e clipline-painel.
    """
    prefixo = atual().credenciais_prefixo.strip()
    return f"{prefixo}-{sufixo}" if sufixo else prefixo
