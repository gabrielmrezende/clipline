"""Os textos das redes contra a fala do corte: nada entre aspas que ninguém disse, nada de isca, no idioma do canal.

Os limites de cada rede ficam em `publicar/post.py`. Aqui fica o que só a fala responde. O mesmo código confere o texto
do `fazer`, o do painel, o do MCP e o que alguém escreveu à mão (`esteira validar`).
"""

import json
import re
from collections.abc import Collection
from dataclasses import asdict
from pathlib import Path

from esteira import config, idiomas
from esteira.citacoes import citacoes_falsas, fichas, onde
from esteira.creditos import para_colar, sem_creditos
from esteira.fala import idioma as idioma_do_episodio
from esteira.imagens_no_video import no_corte
from esteira.musica import sem_credito
from esteira.publicar.post import ErroPost, Textos, hashtags, ler_post

# Números de quem publica todo dia, não limites oficiais: as redes cortam o texto em pontos diferentes em cada tela.
TITULO_QUE_APARECE = 70
LINHA_QUE_APARECE = 125
HASHTAGS_DO_TIKTOK = 5  # o limite que o app mostra hoje; sem página oficial que o confirme, só avisa
HASHTAGS_VAZIAS = frozenset({"fyp", "fy", "foryou", "foryoupage", "parati", "paratodos", "viral", "viralizou", "viralvideo", "trending",
                             "explore", "explorar", "xyzbca"})
PALAVRAS_PARA_SABER_O_IDIOMA = 3


def fala_da_legenda(srt: str) -> str:
    """Só o que é dito no legenda.srt, sem os números e os tempos."""
    blocos = re.split(r"\n\s*\n", srt.replace("\r\n", "\n").strip())
    return " ".join(linha for bloco in blocos for linha in bloco.split("\n")[2:])


def _outro_idioma(texto: str, idioma: str) -> str | None:
    """O idioma em que o texto parece estar, quando não é o do canal."""
    if idioma not in idiomas.PALAVRAS_COMUNS:
        return None
    palavras = re.findall(r"[^\W\d_]+", re.sub(r"#\w+", " ", texto).casefold())
    contas = {i: sum(p in comuns for p in palavras) for i, comuns in idiomas.PALAVRAS_COMUNS.items()}
    maior = max(contas, key=lambda i: contas[i])
    return maior if contas[maior] >= PALAVRAS_PARA_SABER_O_IDIOMA and contas[maior] > 2 * contas[idioma] else None


def _numeros(texto: str) -> set[str]:
    return {re.sub(r"\D", "", n) for n in re.findall(r"\d+(?:[.,]\d+)*", re.sub(r"#\w+", " ", texto))}


def _sem_credito(texto: str, credito: str) -> str:
    return sem_creditos(sem_credito(texto, credito))


def _primeira_linha(texto: str) -> str:
    return next((linha.strip() for linha in texto.splitlines() if linha.strip()), "")


def problemas_com_a_fala(campos: dict[str, str], fala: str, idioma: str | None = None, credito: str = "") -> list[str]:
    """O que precisa ser reescrito. `campos`: os textos pelo nome (os de `Textos`); vazio não é conferido."""
    idioma = idioma or idioma_do_episodio()
    ditas, problemas = fichas(fala), []
    for campo, texto in campos.items():
        texto = _sem_credito(texto, credito)
        problemas += [f"{campo}: {p}" for p in citacoes_falsas(texto, fala, idioma)]
        escritas = fichas(texto)
        problemas += [f"{campo}: “{isca}” promete o que o corte não diz; escreva o assunto" for isca in idiomas.ISCAS.get(idioma, ())
                      if onde(fichas(isca), escritas) and not onde(fichas(isca), ditas)]
        outro = _outro_idioma(texto, idioma)
        if outro:
            problemas.append(f"{campo}: parece estar em {idiomas.nome(outro)}; o canal fala {idiomas.nome(idioma)}")
    return problemas


def _numeros_do_episodio(pasta_corte: Path) -> set[str]:
    """O número do episódio e os que estão no nome do programa: o texto pode citar, e ninguém os fala."""
    try:
        dados = json.loads((Path(pasta_corte).parent / "episodio.json").read_text("utf-8"))
        return _numeros(f"{dados.get('numero') or ''} {dados.get('quadro') or ''}")
    except (OSError, ValueError, AttributeError):
        return set()


def avisos_com_a_fala(
    campos: dict[str, str], fala: str, idioma: str | None = None, credito: str = "", sabidos: Collection[str] = (),
) -> list[str]:
    """O que vale uma olhada, mas não impede nada. `sabidos`: números que não são da fala e mesmo assim são certos."""
    idioma = idioma or idioma_do_episodio()
    por_extenso = idiomas.NUMEROS.get(idioma, {})
    ditos = _numeros(fala) | {str(por_extenso[p]) for p in re.findall(r"\w+", fala.casefold()) if p in por_extenso}
    ditos |= set(sabidos)
    avisos = []
    for campo, texto in campos.items():
        texto = _sem_credito(texto, credito)
        primeira = _primeira_linha(texto)
        if campo == "youtube_titulo" and len(texto) > TITULO_QUE_APARECE:
            avisos.append(f"{campo}: tem {len(texto)} caracteres, e a rede pode mostrar só o começo; tente até {TITULO_QUE_APARECE}")
        if campo in ("instagram", "tiktok") and len(primeira) > LINHA_QUE_APARECE:
            avisos.append(f"{campo}: a primeira linha passa de {LINHA_QUE_APARECE} caracteres; o resto fica atrás do \"mais\"")
        if any(primeira.casefold().startswith(vazia) for vazia in idiomas.ABERTURAS_VAZIAS.get(idioma, ())):
            avisos.append(f"{campo}: a primeira linha não diz o assunto; comece por ele")
        usadas = hashtags(texto)
        vazias = [h for h in usadas if h[1:].casefold() in HASHTAGS_VAZIAS]
        if vazias:
            avisos.append(f"{campo}: hashtag que não diz o assunto ({', '.join(vazias)})")
        if campo == "tiktok" and len(usadas) > HASHTAGS_DO_TIKTOK:
            avisos.append(f"{campo}: {len(usadas)} hashtags; o app do TikTok hoje aceita até {HASHTAGS_DO_TIKTOK}")
        avisos += [f"{campo}: o número {n} não está na fala do corte; confira" for n in sorted(_numeros(texto) - ditos)]
    return avisos


def conferir_post_do_corte(pasta_corte: Path, credito: str = "", textos: Textos | None = None) -> tuple[list[str], list[str]]:
    """(problemas, avisos) do post.md, ou de `textos`, contra a legenda e as fotos do corte. Sem post ou sem legenda, nada."""
    try:
        fala = fala_da_legenda((Path(pasta_corte) / "trabalho" / "legenda.srt").read_text("utf-8"))
        textos = textos or ler_post(Path(pasta_corte) / "post.md")
    except (OSError, UnicodeDecodeError, ErroPost):
        return [], []
    campos = asdict(textos)
    avisos = avisos_com_a_fala(campos, fala, credito=credito, sabidos=_numeros_do_episodio(pasta_corte))
    avisos += para_colar(pasta_corte, no_corte(pasta_corte), textos)
    return problemas_com_a_fala(campos, fala, credito=credito), avisos
