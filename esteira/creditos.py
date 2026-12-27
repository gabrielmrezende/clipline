"""O crédito das fotos que estão no vídeo, escrito nos três textos do post.md.

As licenças CC BY pedem o autor onde a obra é usada, e quem copia o texto do painel publica sem passar pelo `agendar`.
Por isso o crédito entra logo depois da montagem, quando já se sabe qual foto ficou no vídeo. Só no texto que a esteira
escreveu: se a pessoa mudou o post.md, ele fica como está e a esteira avisa o que falta.
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path

from esteira import autoria, caminhos, config, idiomas
from esteira.cortar import TRABALHO
from esteira.fluxo_imagens import ler_creditos
from esteira.publicar.post import LIMITE_DESCRICAO, LIMITE_LEGENDA, ErroPost, Textos, gravar_textos, ler_post_completo
from esteira.wikimedia import tipo_de_licenca

ARQUIVO = "creditos-do-post.json"  # as linhas que a esteira pôs, para tirar as de uma foto que saiu do vídeo
POST = "post.md"
LIMITES = {"youtube_descricao": LIMITE_DESCRICAO, "instagram": LIMITE_LEGENDA, "tiktok": LIMITE_LEGENDA}
CAMPO_DA_REDE = {"youtube": "youtube_descricao", "instagram": "instagram", "tiktok": "tiktok"}
SEM_AUTOR = "desconhecido"


def _normalizar(texto: str) -> str:
    import unicodedata

    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def das_imagens(pasta_corte: Path, imagens: Iterable[dict]) -> list[tuple[str, dict]]:
    """(arquivo, procedência) de cada foto livre. Vale a gravada na montagem; o creditos.json pode já ser de outra."""
    creditos = ler_creditos(Path(pasta_corte) / TRABALHO)
    fotos = []
    for imagem in imagens:
        if imagem.get("tipo") != "foto":
            continue
        nome = Path(str(imagem.get("arquivo", ""))).name
        c = imagem.get("credito") if isinstance(imagem.get("credito"), dict) else creditos.get(nome)
        if isinstance(c, dict):  # sem procedência conhecida, o resumo da publicação pede para conferir o guia.md
            fotos.append((nome, c))
    return fotos


def _limpo(valor) -> str:
    """Sem quebra de linha nem o que uma rede entenderia como hashtag, menção ou erro (< e > no YouTube)."""
    return " ".join(re.sub(r"[<>#@]", " ", str(valor or "")).split())


def _autor(credito: dict) -> str:
    autor = _limpo(credito.get("autor"))
    return "" if autor.lower() == SEM_AUTOR else autor


def _pagina(credito: dict) -> str:
    return "".join(str(credito.get("pagina") or "").split()).replace("#", "%23").replace("<", "%3C").replace(">", "%3E")


def linha(credito: dict, com_link: bool = True) -> str:
    """"Foto: Ana Souza, CC BY 4.0, https://commons...". Sem autor conhecido, o link vai sempre."""
    idioma, autor = config.atual().transcricao_idioma, _autor(credito)
    partes = [autor or idiomas.texto_fixo(idioma, "autor_desconhecido"), _limpo(credito.get("licenca"))]
    partes += [_pagina(credito)] if com_link or not autor else []
    return f"{idiomas.texto_fixo(idioma, 'foto')}: {', '.join(p for p in partes if p)}"


def sem_creditos(texto: str) -> str:
    """O texto sem as linhas de crédito de foto: o nome do autor e o "4.0" da licença não são fala de ninguém."""
    rotulos = tuple(f"{fixos['foto']}: " for fixos in idiomas.TEXTOS_FIXOS.values())
    return "\n".join(l for l in texto.split("\n")
                     if not (l.startswith(rotulos) and any(tipo_de_licenca(p) for p in l.split(", ")[1:])))


def faltando_credito_das_fotos(pasta_corte: Path, imagens: list[dict], textos: Textos, redes: Iterable[str]) -> list[str]:
    """Cada foto livre que está no vídeo precisa de crédito (o autor ou o link) em cada texto publicado."""
    problemas = []
    for nome, c in das_imagens(pasta_corte, imagens):
        autor = str(c.get("autor") or "").strip()
        marcas = [m for m in ("" if autor.lower() == SEM_AUTOR else autor, _autor(c), str(c.get("pagina") or ""), _pagina(c)) if m]
        for rede in redes if marcas else ():
            texto = _normalizar(getattr(textos, CAMPO_DA_REDE[rede]))
            if not any(_normalizar(m) in texto for m in marcas):
                problemas.append(f"{rede}: falta o crédito da foto {nome} ({autor or c.get('pagina')})")
    return problemas


def _ja_creditada(texto: str, credito: dict) -> bool:
    if _pagina(credito) and _pagina(credito) in texto:
        return True
    autor, licenca = _autor(credito), _limpo(credito.get("licenca"))
    return bool(autor and licenca) and licenca in texto and re.search(rf"(?<!\w){re.escape(autor)}(?!\w)", texto) is not None


def _com_creditos(texto: str, creditos: Sequence[dict], antigas: set[str], limite: int) -> tuple[str, list[str]] | None:
    """(o texto com um parágrafo de créditos no fim, as linhas postas); None: não cabe no limite da rede."""
    if antigas & set(texto.split("\n")):
        texto = re.sub(r"\n{3,}", "\n\n", "\n".join(l for l in texto.split("\n") if l not in antigas)).strip()
    faltam = [c for c in creditos if not _ja_creditada(texto, c)]
    if not faltam or not texto:
        return texto, []
    for com_link in (True, False):
        linhas = list(dict.fromkeys(linha(c, com_link) for c in faltam))
        novo = f"{texto}\n\n" + "\n".join(linhas)
        if len(novo) <= limite:
            return novo, linhas
    return None


def _gravadas(pasta_corte: Path) -> set[str]:
    try:
        linhas = json.loads((Path(pasta_corte) / TRABALHO / ARQUIVO).read_text("utf-8"))["linhas"]
        return {l for l in linhas if isinstance(l, str)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def para_colar(pasta_corte: Path, imagens: list[dict], textos: Textos) -> list[str]:
    """Um aviso por foto sem crédito, com as redes em que falta e a linha pronta para copiar."""
    avisos = []
    for imagem in imagens:
        faltam = [f.partition(":")[0] for f in faltando_credito_das_fotos(pasta_corte, [imagem], textos, CAMPO_DA_REDE)]
        if faltam:
            avisos.append(f"falta o crédito de uma foto ({', '.join(faltam)}): {linha(das_imagens(pasta_corte, [imagem])[0][1])}")
    return list(dict.fromkeys(avisos))


def atualizar(pasta_corte: Path, numero: int, imagens: list[dict], base: Path) -> list[str]:
    """Deixa no post.md o crédito das fotos em `imagens` (as que estão no vídeo), e só delas. Devolve os avisos."""
    pasta_corte = Path(pasta_corte)
    arquivo, creditos, antigas = pasta_corte / POST, [c for _, c in das_imagens(pasta_corte, imagens)], _gravadas(pasta_corte)
    if not arquivo.is_file() or not (creditos or antigas):
        return []
    try:
        lido = ler_post_completo(arquivo)
        if autoria.agendado(pasta_corte, numero):
            return [f"{a} (o corte está agendado e não mudei o texto)" for a in para_colar(pasta_corte, imagens, lido.textos)]
        if not autoria.e_nosso(pasta_corte, POST):
            return [f"{a} (você mudou o texto e deixei como está)" for a in para_colar(pasta_corte, imagens, lido.textos)]
        novos, postas, avisos = {}, set(antigas), []
        for rede, campo in CAMPO_DA_REDE.items():
            feito = _com_creditos(getattr(lido.textos, campo), creditos, antigas, LIMITES[campo])
            if feito is None:
                avisos.append(f"{rede}: o crédito das fotos não coube em {LIMITES[campo]} caracteres. Encurte o texto e inclua")
                continue
            novos[campo] = feito[0]
            postas.update(feito[1])
        textos = replace(lido.textos, **novos)
        if textos == lido.textos:
            return avisos
        guardar = caminhos.garantir_escrita(pasta_corte / TRABALHO / ARQUIVO, base_extra=base)
        caminhos.gravar_atomico(guardar, json.dumps({"versao": 1, "linhas": sorted(postas)}, ensure_ascii=False, indent=2) + "\n",
                                newline="\n")
        with autoria.mantendo(pasta_corte, POST, base):
            gravar_textos(arquivo, textos, base=base, versao=lido.versao)
        return avisos
    except (ErroPost, OSError, UnicodeDecodeError, caminhos.EscritaProibida) as erro:
        return [f"não pus o crédito das fotos no post.md: {erro}"] if creditos else []
