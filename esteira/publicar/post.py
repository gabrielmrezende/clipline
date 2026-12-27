import contextlib
import hashlib
import os
import re
import urllib.parse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from esteira.caminhos import garantir_escrita
from esteira.musica import creditada, versoes
from esteira.receita import Musica

LIMITE_TITULO = 100
LIMITE_DESCRICAO = 5000
LIMITE_LEGENDA = 2200
# Por publicação. Instagram: https://help.instagram.com/351460621611097 ("up to 5 tags on a post", lida em 27/12/2026; a
# referência da API ainda fala em 30, e vale o menor). YouTube: https://support.google.com/youtube/answer/6390658 (acima
# de 60, ignora todas). O TikTok não tem página oficial com número: lá é só aviso, em `textos.py`.
LIMITE_HASHTAGS = {"instagram": 5, "youtube": 60}
OBRIGATORIAS = ("YouTube", "Instagram", "TikTok")
AVISO_IA = "Algumas imagens utilizadas neste vídeo foram geradas por Inteligência Artificial (IA)."


class ErroPost(Exception):
    pass


@dataclass
class Textos:
    youtube_titulo: str
    youtube_descricao: str
    instagram: str
    tiktok: str


def _secoes(texto: str) -> dict[str, str]:
    secoes: dict[str, list[str]] = {}
    atual = None
    for linha in texto.splitlines():
        if linha.startswith("## "):
            atual = linha[3:].strip()
            secoes[atual] = []
        elif atual is not None:
            secoes[atual].append(linha)
    return {nome: "\n".join(linhas).strip() for nome, linhas in secoes.items()}


def _youtube(corpo: str) -> tuple[str, str]:
    titulo = re.search(r"^Título:(.*)$", corpo, re.M)
    descricao = re.search(r"^Descrição:\s*$", corpo, re.M)
    if not titulo or not descricao:
        raise ErroPost("post.md: a seção ## YouTube precisa de 'Título:' e 'Descrição:'")
    return titulo.group(1).strip(), corpo[descricao.end():].strip()


def interpretar_post(texto: str) -> Textos:
    """Os campos de um post.md já lido, pelas mesmas regras de ler_post."""
    secoes = _secoes(texto)
    for nome in OBRIGATORIAS:
        if nome not in secoes:
            raise ErroPost(f"post.md sem a seção ## {nome}")
    titulo, descricao = _youtube(secoes["YouTube"])
    return Textos(titulo, descricao, secoes["Instagram"], secoes["TikTok"])


def ler_post(caminho: Path) -> Textos:
    caminho = Path(caminho)
    if not caminho.exists():
        raise ErroPost(f"post.md não encontrado: {caminho}")
    return interpretar_post(caminho.read_text("utf-8"))


# --- campos opcionais do YouTube: tags, playlist e miniatura ------------------------------------------------
# Ficam na seção ## YouTube, antes de 'Descrição:' (o que vem depois dela é a descrição). Sem eles, o post.md
# continua valendo como sempre; o painel não os edita e o gravar_textos não mexe nessas linhas.

LIMITE_TAGS = 500  # caracteres, contando vírgulas e as aspas que o YouTube põe em tag com espaço
TIPOS_MINIATURA = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
LIMITE_MINIATURA = 50 * 1024 * 1024  # o máximo do thumbnails.set


@dataclass(frozen=True)
class ExtrasYouTube:
    tags: tuple[str, ...] = ()
    playlist: str = ""
    miniatura: Path | None = None  # caminho resolvido a partir da pasta do post.md

    def __bool__(self) -> bool:
        return bool(self.tags or self.playlist or self.miniatura)


def _campo_antes_da_descricao(corpo: str, nome: str) -> str:
    descricao = re.search(r"^Descrição:\s*$", corpo, re.M)
    cabecalho = corpo[:descricao.start()] if descricao else corpo
    achado = re.search(rf"^{nome}:(.*)$", cabecalho, re.M)
    return achado.group(1).strip() if achado else ""


def _id_da_playlist(valor: str) -> str:
    """Aceita o ID (PL...) ou o link da playlist (...?list=PL...)."""
    if "list=" in valor:
        return urllib.parse.parse_qs(urllib.parse.urlsplit(valor).query).get("list", [""])[0].strip()
    return valor


def interpretar_extras_youtube(texto: str) -> tuple[tuple[str, ...], str, str]:
    """(tags, playlist, miniatura como escrita) da seção ## YouTube; vazios quando não há."""
    corpo = _secoes(texto).get("YouTube", "")
    tags = tuple(dict.fromkeys(t.strip() for t in _campo_antes_da_descricao(corpo, "Tags").split(",") if t.strip()))
    playlist = _id_da_playlist(_campo_antes_da_descricao(corpo, "Playlist"))
    return tags, playlist, _campo_antes_da_descricao(corpo, "Miniatura")


def ler_extras_youtube(caminho: Path) -> ExtrasYouTube:
    caminho = Path(caminho)
    if not caminho.exists():
        raise ErroPost(f"post.md não encontrado: {caminho}")
    tags, playlist, miniatura = interpretar_extras_youtube(caminho.read_text("utf-8"))
    return ExtrasYouTube(tags, playlist, (caminho.parent / miniatura).resolve() if miniatura else None)


def tamanho_das_tags(tags: tuple[str, ...]) -> int:
    """Como o YouTube conta: vírgulas entre as tags e aspas em volta das que têm espaço."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(len(tags) - 1, 0)


def conferir_extras_youtube(extras: ExtrasYouTube, pasta_corte: Path) -> list[str]:
    problemas = []
    if tamanho_das_tags(extras.tags) > LIMITE_TAGS:
        problemas.append(f"youtube: tags com mais de {LIMITE_TAGS} caracteres")
    if any(re.search(r"[<>]", t) for t in extras.tags):
        problemas.append("youtube: tag com < ou >")
    if extras.playlist and not re.fullmatch(r"[A-Za-z0-9_-]+", extras.playlist):
        problemas.append("youtube: playlist inválida; use o ID (PL...) ou o link da playlist")
    miniatura = extras.miniatura
    if miniatura is not None:
        if not miniatura.is_relative_to(Path(pasta_corte).resolve()):
            problemas.append("youtube: a miniatura precisa estar na pasta do corte")
        elif miniatura.suffix.lower() not in TIPOS_MINIATURA:
            problemas.append("youtube: a miniatura precisa ser .jpg ou .png")
        elif not miniatura.is_file():
            problemas.append(f"youtube: miniatura não encontrada: {miniatura.name}")
        elif miniatura.stat().st_size > LIMITE_MINIATURA:
            problemas.append("youtube: miniatura com mais de 50 MB")
    return problemas


def tem_quebra_de_linha(texto: str) -> bool:
    """Qualquer quebra que str.splitlines() reconhece (a mesma regra do leitor)."""
    return texto.splitlines(keepends=True) != texto.splitlines()


def _sem_forma(texto: str) -> str:
    """Minúsculas e cada sequência de espaços ou quebras de linha virando um espaço."""
    return re.sub(r"\s+", " ", texto).strip().lower()


def faltando_aviso_ia(textos: Textos, redes: set[str]) -> list[str]:
    """As redes cujo texto não traz o aviso de IA do canal (no YouTube, a descrição)."""
    aviso = _sem_forma(AVISO_IA)
    corpos = (("youtube", textos.youtube_descricao), ("instagram", textos.instagram), ("tiktok", textos.tiktok))
    return [f"{rede}: falta o aviso de IA" for rede, texto in corpos if rede in redes and aviso not in _sem_forma(texto)]


def hashtags(texto: str) -> list[str]:
    return re.findall(r"#\w+", texto)


def conferir_textos(textos: Textos, credito: str | None, redes: set[str]) -> list[str]:
    problemas: list[str] = []
    if "youtube" in redes:
        if not textos.youtube_titulo:
            problemas.append("youtube: título vazio")
        elif len(textos.youtube_titulo) > LIMITE_TITULO:
            problemas.append("youtube: título com mais de 100 caracteres")
        if len(textos.youtube_descricao) > LIMITE_DESCRICAO:
            problemas.append("youtube: descrição com mais de 5000 caracteres")
        if re.search(r"[<>]", textos.youtube_titulo + textos.youtube_descricao):
            problemas.append("youtube: descrição com < ou >")
        if len(hashtags(textos.youtube_titulo + "\n" + textos.youtube_descricao)) > LIMITE_HASHTAGS["youtube"]:
            problemas.append(f"youtube: mais de {LIMITE_HASHTAGS['youtube']} hashtags (o YouTube ignoraria todas)")
        if credito and not creditada(textos.youtube_descricao, credito):
            problemas.append("youtube: falta o crédito da música")
    for rede, texto in (("instagram", textos.instagram), ("tiktok", textos.tiktok)):
        if rede not in redes:
            continue
        if not texto:
            problemas.append(f"{rede}: texto vazio")
        if len(texto) > LIMITE_LEGENDA:
            problemas.append(f"{rede}: texto com mais de 2200 caracteres")
        if rede == "instagram" and len(hashtags(texto)) > LIMITE_HASHTAGS["instagram"]:
            problemas.append(f"instagram: mais de {LIMITE_HASHTAGS['instagram']} hashtags")
        if credito and not creditada(texto, credito):
            problemas.append(f"{rede}: falta o crédito da música")
    return problemas


def versao_dos_bytes(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def versao_post(caminho: Path) -> str:
    return versao_dos_bytes(Path(caminho).read_bytes())


def somente_leitura_do_texto(texto: str) -> dict[str, str]:
    return {n: c for n, c in _secoes(texto).items() if n not in OBRIGATORIAS}


def secoes_somente_leitura(caminho: Path) -> dict[str, str]:
    return somente_leitura_do_texto(Path(caminho).read_text("utf-8"))


@dataclass
class PostLido:
    textos: Textos
    somente_leitura: dict[str, str]
    versao: str


def ler_post_completo(caminho: Path) -> PostLido:
    """Campos, seções só de leitura e versão tirados dos mesmos bytes (uma leitura só)."""
    dados = Path(caminho).read_bytes()
    texto = dados.decode("utf-8")
    return PostLido(interpretar_post(texto), somente_leitura_do_texto(texto), versao_dos_bytes(dados))


class ConflitoPost(ErroPost):
    def __init__(self, versao_atual: str):
        self.versao_atual = versao_atual
        super().__init__("O post.md mudou desde que você abriu.")


def _linhas(texto: str) -> list[list[str]]:
    """Divide como o leitor (splitlines), guardando o fim de cada linha: [conteúdo, fim]."""
    linhas = []
    for peca in texto.splitlines(keepends=True):
        conteudo = peca.splitlines()[0]
        linhas.append([conteudo, peca[len(conteudo):]])
    return linhas


def _fim_predominante(linhas: list[list[str]]) -> str:
    contagem = Counter(fim for _, fim in linhas if fim)
    return contagem.most_common(1)[0][0] if contagem else "\n"


def _repetidas(texto: str) -> list[str]:
    nomes = [linha[3:].strip() for linha in texto.splitlines() if linha.startswith("## ")]
    return [nome for nome in OBRIGATORIAS if nomes.count(nome) > 1]


def _normalizar(texto: str) -> str:
    """O texto de várias linhas como o leitor o devolveria."""
    return "\n".join(texto.splitlines()).strip()


def _limites_secao(linhas: list[list[str]], nome: str) -> tuple[int, int]:
    """Faixa [inicio, fim) do corpo da seção, sem a linha do cabeçalho."""
    inicio = None
    for i, (conteudo, _) in enumerate(linhas):
        if conteudo.startswith("## "):
            if inicio is not None:
                return inicio, i
            if conteudo[3:].strip() == nome:
                inicio = i + 1
    if inicio is None:
        raise ErroPost(f"post.md sem a seção ## {nome}")
    return inicio, len(linhas)


def _trocar_faixa(linhas: list[list[str]], inicio: int, fim: int, novo: str, fim_linha: str) -> None:
    """Troca só da primeira à última linha não vazia de [inicio, fim)."""
    cheias = [i for i in range(inicio, fim) if linhas[i][0].strip()]
    novas = [[texto, fim_linha] for texto in novo.splitlines()]
    if cheias:
        if novas:  # a última herda o fim que a separava do resto do arquivo
            novas[-1][1] = linhas[cheias[-1]][1]
        linhas[cheias[0]:cheias[-1] + 1] = novas
        return
    if novas and inicio == len(linhas) and not linhas[inicio - 1][1]:
        linhas[inicio - 1][1] = fim_linha  # o arquivo acabava no cabeçalho, sem quebra
        novas[-1][1] = ""
    linhas[inicio:inicio] = novas


def _conferir_antes_de_gravar(
    texto: str, pedido: Textos, somente_leitura: dict[str, str], livres: tuple[str, ...] = ()
) -> None:
    """Relê em memória o que vai para o disco: tem de voltar igual, sem mexer no resto.

    As seções em livres podem mudar (trocar_credito reescreve a seção Música).
    """
    try:
        relido = interpretar_post(texto)
    except ErroPost:
        relido = None
    antes = {nome: corpo for nome, corpo in somente_leitura.items() if nome not in livres}
    depois = {nome: corpo for nome, corpo in somente_leitura_do_texto(texto).items() if nome not in livres}
    if relido != pedido or depois != antes or _repetidas(texto):
        raise ErroPost(
            "post.md não gravado: o texto não seria lido de volta igual. "
            "Confira quebras de linha e linhas começando com '## '."
        )


def _gravar_atomico(caminho: Path, dados: bytes) -> None:
    temporario = caminho.with_name(caminho.name + ".tmp")
    try:
        temporario.write_bytes(dados)
        os.replace(temporario, caminho)
    finally:
        with contextlib.suppress(OSError):
            temporario.unlink(missing_ok=True)


def gravar_textos(
    caminho: Path, textos: Textos, base: Path | None = None, versao: str | None = None
) -> str:
    """Troca só os quatro campos; o resto do arquivo fica igual byte a byte.

    Com versao, confere a versão nos mesmos bytes que edita e levanta ConflitoPost se mudou.
    """
    caminho = Path(caminho)
    garantir_escrita(caminho, base_extra=base)
    original = caminho.read_bytes()
    if versao is not None:
        atual_no_disco = versao_dos_bytes(original)
        if atual_no_disco != versao:
            raise ConflitoPost(atual_no_disco)
    bruto = original.decode("utf-8")
    atual = interpretar_post(bruto)
    repetidas = _repetidas(bruto)
    if repetidas:
        raise ErroPost(f"post.md com a seção ## {repetidas[0]} repetida")
    pedido = Textos(
        textos.youtube_titulo.strip(),
        _normalizar(textos.youtube_descricao),
        _normalizar(textos.instagram),
        _normalizar(textos.tiktok),
    )
    linhas = _linhas(bruto)
    fim_linha = _fim_predominante(linhas)

    if pedido.youtube_titulo != atual.youtube_titulo:
        ini, fim = _limites_secao(linhas, "YouTube")
        for i in range(ini, fim):
            if linhas[i][0].startswith("Título:"):
                linhas[i][0] = f"Título: {pedido.youtube_titulo}"
                break
    if pedido.youtube_descricao != atual.youtube_descricao:
        ini, fim = _limites_secao(linhas, "YouTube")
        for i in range(ini, fim):
            if re.fullmatch(r"Descrição:\s*", linhas[i][0]):
                _trocar_faixa(linhas, i + 1, fim, pedido.youtube_descricao, fim_linha)
                break
    for nome, novo, velho in (
        ("Instagram", pedido.instagram, atual.instagram),
        ("TikTok", pedido.tiktok, atual.tiktok),
    ):
        if novo != velho:
            ini, fim = _limites_secao(linhas, nome)
            _trocar_faixa(linhas, ini, fim, novo, fim_linha)

    texto = "".join(conteudo + fim for conteudo, fim in linhas)
    _conferir_antes_de_gravar(texto, pedido, somente_leitura_do_texto(bruto))
    dados = texto.encode("utf-8")
    _gravar_atomico(caminho, dados)
    return versao_dos_bytes(dados)


def _linhas_do_campo(linhas: list[list[str]], nome: str) -> tuple[int, int]:
    """Faixa [inicio, fim) de um campo: a descrição do YouTube ou o corpo inteiro da seção."""
    inicio, fim = _limites_secao(linhas, nome)
    if nome != "YouTube":
        return inicio, fim
    for i in range(inicio, fim):
        if re.fullmatch(r"Descrição:\s*", linhas[i][0]):
            return i + 1, fim
    return fim, fim


def _trocar_nas_linhas(linhas: list[list[str]], inicio: int, fim: int, velho: str, novo: str) -> bool:
    """Troca velho por novo dentro de cada linha de [inicio, fim); True se achou alguma."""
    achou = False
    for i in range(inicio, fim):
        if velho in linhas[i][0]:
            linhas[i][0] = linhas[i][0].replace(velho, novo)
            achou = True
    return achou


def _primeira_linha(linhas: list[list[str]], inicio: int, fim: int, prefixo: str) -> int | None:
    return next((i for i in range(inicio, fim) if linhas[i][0].startswith(prefixo)), None)


def _trocar_secao_musica(linhas: list[list[str]], antiga: Musica | None, nova: Musica) -> bool:
    """Troca as linhas 'Crédito:' e 'Faixa:' da seção Música; False se faltou a seção ou uma linha."""
    try:
        inicio, fim = _limites_secao(linhas, "Música")
    except ErroPost:
        return False
    completa = True
    credito = _primeira_linha(linhas, inicio, fim, "Crédito:")
    if credito is None:
        completa = False
    else:
        linhas[credito][0] = f"Crédito: {nova.credito}"
    if antiga is not None and antiga.titulo:  # sem título antigo não há o que trocar na linha Faixa:
        faixa = _primeira_linha(linhas, inicio, fim, "Faixa:")
        valor = "" if faixa is None else linhas[faixa][0].removeprefix("Faixa:")
        if faixa is not None and antiga.titulo in valor:  # só no valor: a linha segue começando com Faixa:
            linhas[faixa][0] = "Faixa:" + valor.replace(antiga.titulo, nova.titulo)
        else:
            completa = False
    return completa


def trocar_credito(caminho: Path, antiga: Musica | None, nova: Musica, base: Path | None = None) -> list[str]:
    """Troca o crédito da música nos textos e as linhas da seção Música; o resto fica igual byte a byte.

    Devolve avisos do que não achou para trocar. Mesma faixa (só o volume mudou): nem lê o arquivo.
    Nada para trocar: não grava. A seção Música fica fora da releitura, então o crédito e o título
    novos não podem ter quebra de linha (criariam linhas, ou seções, que ninguém conferiu).
    """
    if antiga is not None and antiga.arquivo == nova.arquivo:
        return []
    caminho = Path(caminho)
    garantir_escrita(caminho, base_extra=base)
    if tem_quebra_de_linha(nova.credito) or tem_quebra_de_linha(nova.titulo):
        raise ErroPost(
            "post.md não gravado: o crédito e o título da música nova não podem ter quebra de linha."
        )
    bruto = caminho.read_bytes().decode("utf-8")
    atual = interpretar_post(bruto)
    repetidas = _repetidas(bruto)
    if repetidas:
        raise ErroPost(f"post.md com a seção ## {repetidas[0]} repetida")
    linhas = _linhas(bruto)
    velhos = versoes(antiga.credito) if antiga is not None else []
    avisos: list[str] = []
    esperados: list[str] = []
    for rede, nome, campo in (
        ("youtube", "YouTube", atual.youtube_descricao),
        ("instagram", "Instagram", atual.instagram),
        ("tiktok", "TikTok", atual.tiktok),
    ):
        inicio, fim = _linhas_do_campo(linhas, nome)
        velho = next((v for v in velhos if v in campo), "")
        novo = nova.credito.rstrip(".") if velho + "." in campo else nova.credito  # o ponto final do texto continua um só
        if velho and _trocar_nas_linhas(linhas, inicio, fim, velho, novo):
            esperados.append(_normalizar(campo.replace(velho, novo)))
        else:
            esperados.append(campo)
            avisos.append(f"{rede}: crédito antigo não encontrado; confira o crédito")
    if not _trocar_secao_musica(linhas, antiga, nova):
        avisos.append("seção Música não atualizada")

    texto = "".join(conteudo + fim for conteudo, fim in linhas)
    if texto == bruto:
        return avisos
    esperado = Textos(atual.youtube_titulo, *esperados)
    _conferir_antes_de_gravar(texto, esperado, somente_leitura_do_texto(bruto), livres=("Música",))
    _gravar_atomico(caminho, texto.encode("utf-8"))
    return avisos


def _tirar_das_linhas(linhas: list[list[str]], inicio: int, fim: int, credito: str) -> bool:
    """Tira o crédito de [inicio, fim) e a linha em branco que o separava. True se havia algum."""
    com_credito = [i for i in range(inicio, fim) if credito in linhas[i][0]]
    for i in reversed(com_credito):
        linhas[i][0] = re.sub(re.escape(credito) + r"\.?\s*", "", linhas[i][0]).rstrip()
        if not linhas[i][0]:
            vizinha_vazia = i > inicio and not linhas[i - 1][0].strip()
            del linhas[i - 1 if vizinha_vazia else i:i + 1]
    return bool(com_credito)


def tirar_credito(caminho: Path, musica: Musica, base: Path | None = None) -> bool:
    """O corte ficou sem esta música: tira o crédito dos textos e a seção Música passa a dizer "Sem música.".

    O resto fica igual byte a byte. False: não havia crédito nem seção para mudar, e nada foi gravado."""
    caminho = Path(caminho)
    garantir_escrita(caminho, base_extra=base)
    bruto = caminho.read_bytes().decode("utf-8")
    atual = interpretar_post(bruto)
    repetidas = _repetidas(bruto)
    if repetidas:
        raise ErroPost(f"post.md com a seção ## {repetidas[0]} repetida")
    linhas = _linhas(bruto)
    creditos = versoes(musica.credito)
    for credito in creditos:
        for nome in OBRIGATORIAS:
            _tirar_das_linhas(linhas, *_linhas_do_campo(linhas, nome), credito)
    with contextlib.suppress(ErroPost):  # sem a seção Música não há o que mudar nela
        _trocar_faixa(linhas, *_limites_secao(linhas, "Música"), "Sem música.", _fim_predominante(linhas))
    texto = "".join(conteudo + fim for conteudo, fim in linhas)
    if texto == bruto:
        return False
    relido = interpretar_post(texto)
    if relido.youtube_titulo != atual.youtube_titulo or any(
            credito in campo for credito in creditos for campo in (relido.youtube_descricao, relido.instagram, relido.tiktok)):
        raise ErroPost("post.md não gravado: o crédito da música não saiu por inteiro. Tire à mão")
    _conferir_antes_de_gravar(texto, relido, somente_leitura_do_texto(bruto), livres=("Música",))
    _gravar_atomico(caminho, texto.encode("utf-8"))
    return True
