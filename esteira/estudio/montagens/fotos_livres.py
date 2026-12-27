"""Foto de licença livre para a frase que não tem imagem da pessoa: busca no Wikimedia Commons, guarda no projeto e leva o
crédito para a descrição. Só com o ajuste ligado e com a autorização do dono do canal ou o clique dele no painel.

A busca é de coisa e de lugar, nunca de gente: uma foto errada de alguém é pior do que um cartão com as palavras."""

import hashlib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path

from esteira import caminhos, config
from esteira.estudio import quadros
from esteira.estudio.montagens import Contexto, Visto
from esteira.estudio.projeto import Material

PASTA = "fotos-livres"
BUSCA_MAXIMA = 50
NO_MAXIMO = 8  # por vídeo: cada uma é um pedido a um serviço gratuito
LADO_MINIMO = 900


def pedida(c: Contexto) -> bool:
    return bool(c.ajustes.get("fotos_livres"))


def liberada() -> bool:
    from esteira.fazer import PEDIDO_DO_PAINEL

    return config.atual().auto_fotos_livres or bool(os.environ.get(PEDIDO_DO_PAINEL))


def conferir_busca(texto: object) -> list[str]:
    if not isinstance(texto, str) or not 3 <= len(texto.strip()) <= BUSCA_MAXIMA or len(texto.split()) > 5:
        return [f"a busca precisa ter de 1 a 5 palavras, até {BUSCA_MAXIMA} letras"]
    if re.search(r"[^\w\s'’.-]", texto):
        return ["a busca aceita só palavras"]
    return []


def _achar(c: Contexto, busca: str) -> dict | None:
    """{"arquivo", "titulo", "autor", "licenca", "pagina"} da foto, do projeto ou da internet. None: nada serve."""
    from esteira import rede, wikimedia

    pasta = caminhos.garantir_escrita(c.projeto.pasta / PASTA, base_extra=c.projeto.pasta)
    ficha = pasta / f"{hashlib.sha256(busca.casefold().encode('utf-8')).hexdigest()[:12]}.json"
    if ficha.is_file():  # a mesma busca dá sempre a mesma foto: refazer a proposta não muda o vídeo
        guardada = json.loads(ficha.read_text("utf-8"))
        if (c.projeto.pasta / guardada["arquivo"]).is_file():
            return guardada
    em_pe = c.orientacao == "em pé"
    boas = [x for x in wikimedia.buscar_candidatas(busca) if min(x.largura, x.altura) >= LADO_MINIMO]
    boas.sort(key=lambda x: (not x.destaque, (x.altura > x.largura) != em_pe))
    for foto in boas:
        url = wikimedia.url_final(foto.titulo)
        if not url:
            continue
        pasta.mkdir(exist_ok=True)
        destino = ficha.with_suffix(".png" if url.lower().split("?")[0].endswith(".png") else ".jpg")
        rede.baixar_url(url, destino)
        dados = {"arquivo": f"{PASTA}/{destino.name}", "titulo": foto.titulo, "autor": foto.autor, "licenca": foto.licenca, "pagina": foto.pagina}
        caminhos.gravar_atomico(ficha, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
        return dados
    return None


def trazer(c: Contexto, plano: dict, cartao: Callable[[int], str]) -> dict:
    """O plano com cada `tela` "busca" trocada pela foto achada ou, sem ela, por um cartão com as palavras da frase."""
    if not any(x["tela"] == "busca" for x in plano["cenas"]):
        return plano
    quantas = len(c.do_papel("imagens"))
    postas: dict[str, int] = {}
    cenas, sem_foto, pode = [], [], liberada()
    for n, cena in enumerate(plano["cenas"]):
        if cena["tela"] != "busca":
            cenas.append(cena)
            continue
        busca = " ".join(str(cena.get("busca")).split())
        if busca not in postas and pode and len(postas) < NO_MAXIMO:
            try:
                achada = _achar(c, busca)
                medidas = quadros.medir(c.projeto.pasta / achada["arquivo"]) if achada else None
            except Exception as erro:  # a internet pode falhar de muitos jeitos, e o vídeo sai sem a foto
                achada = medidas = None
                c.avisos.append(f"A busca de fotos livres falhou em {busca!r}: {str(erro)[:120]}")
            if achada and medidas:
                nome = Path(achada["titulo"].removeprefix("File:")).stem
                c.materiais = (*c.materiais, Visto(Material("imagens", achada["arquivo"], nome, "imagem"), medidas))
                quantas += 1
                postas[busca] = quantas
                c.creditos.append(f"Foto: {nome}, de {achada['autor']}, {achada['licenca']}, via Wikimedia Commons ({achada['pagina']})")
        if busca in postas:
            cenas.append({**cena, "tela": "imagem", "imagem": postas[busca], "texto": ""})
        else:
            sem_foto.append(busca)
            cenas.append({**cena, "tela": "cartao", "imagem": 0, "texto": cartao(n)})
    if not pode:
        c.avisos.append("As fotos livres não foram baixadas: peça o vídeo pelo painel ou escreva fotos_livres = true em [automatico], "
                        "no clipline.toml. No lugar delas há cartões com as palavras.")
    elif sem_foto:
        c.avisos.append("Sem foto livre que servisse para: " + ", ".join(dict.fromkeys(sem_foto)) + ". Ficou o cartão com as palavras.")
    if postas:
        c.avisos.append("Confira as fotos buscadas na internet antes de exportar: " + ", ".join(postas) + ". O crédito delas vai em creditos.txt.")
    return {**plano, "cenas": cenas}
