"""Foto ou vídeo de licença livre para a frase que não tem imagem da pessoa: busca na internet, guarda no projeto e leva o
crédito para a descrição. Só com o ajuste ligado e com a autorização do dono do canal ou o clique dele no painel.

A busca é de coisa e de lugar, nunca de gente: uma imagem errada de alguém é pior do que um cartão com as palavras."""

import hashlib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path

from esteira import caminhos, config
from esteira.estudio import quadros
from esteira.estudio.analise import Analise, analisar
from esteira.estudio.montagens import Contexto, Visto
from esteira.estudio.projeto import Material

PASTA, PASTA_DOS_VIDEOS = "fotos-livres", "videos-livres"
BUSCA_MAXIMA = 50
NO_MAXIMO = 8  # por vídeo: cada uma é um pedido a um serviço gratuito
LADO_MINIMO = 900
PARA_COMPARAR = 12  # quantas miniaturas são olhadas quando o modelo de imagem parecida já está no computador


def pedida(c: Contexto) -> bool:
    return bool(c.ajustes.get("fotos_livres")) or pede_video(c)


def pede_video(c: Contexto) -> bool:
    return bool(c.ajustes.get("videos_livres"))


def _pelo_painel() -> bool:
    from esteira.fazer import PEDIDO_DO_PAINEL

    return bool(os.environ.get(PEDIDO_DO_PAINEL))


def liberada() -> bool:
    return config.atual().auto_fotos_livres or _pelo_painel()


def video_liberado() -> bool:
    return config.atual().auto_videos_livres or _pelo_painel()


def conferir_busca(texto: object) -> list[str]:
    if not isinstance(texto, str) or not 3 <= len(texto.strip()) <= BUSCA_MAXIMA or len(texto.split()) > 5:
        return [f"a busca precisa ter de 1 a 5 palavras, até {BUSCA_MAXIMA} letras"]
    if re.search(r"[^\w\s'’.-]", texto):
        return ["a busca aceita só palavras"]
    return []


def _ficha(c: Contexto, pasta: str, busca: str) -> tuple[Path, dict | None]:
    """(onde a escolha fica guardada, a escolha). A mesma busca dá sempre a mesma imagem: refazer a proposta não muda o vídeo."""
    dentro = caminhos.garantir_escrita(c.projeto.pasta / pasta, base_extra=c.projeto.pasta)
    ficha = dentro / f"{hashlib.sha256(busca.casefold().encode('utf-8')).hexdigest()[:12]}.json"
    if ficha.is_file():
        guardada = json.loads(ficha.read_text("utf-8"))
        if (c.projeto.pasta / guardada["arquivo"]).is_file():
            return ficha, guardada
    return ficha, None


def _guardar(ficha: Path, dados: dict) -> dict:
    caminhos.gravar_atomico(ficha, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return dados


def _pela_imagem(busca: str, achados: list) -> list:
    """Põe na frente o que mostra mesmo o que a busca diz. Só quando o modelo do comando `parecidas` já foi baixado."""
    from esteira import parecidas, rede

    if len(achados) < 2 or not parecidas.pronto():
        return achados
    try:
        import cv2
        import numpy as np

        vistas = []
        for achado in achados[:PARA_COMPARAR]:
            if not achado.miniatura.startswith("https://"):
                continue
            with rede.abrir_uma_vez(achado.miniatura, 15.0) as resposta:
                imagem = cv2.imdecode(np.frombuffer(resposta.read(), np.uint8), cv2.IMREAD_COLOR)
            if imagem is not None:
                vistas.append((achado, imagem))
        if not vistas:
            return achados
        ordem = [vistas[i][0] for i in parecidas.em_ordem(busca, [i for _, i in vistas])]
    except (OSError, ValueError, ImportError):  # a ordem da busca continua valendo
        return achados
    return [*ordem, *(a for a in achados if a not in ordem)]


def _achar(c: Contexto, busca: str) -> dict | None:
    """{"arquivo", "titulo", "autor", "licenca", "pagina"} da foto, do projeto ou da internet. None: nada serve."""
    from esteira import rede, wikimedia

    ficha, guardada = _ficha(c, PASTA, busca)
    if guardada:
        return guardada
    em_pe = c.orientacao == "em pé"
    boas = [x for x in wikimedia.buscar_candidatas(busca) if min(x.largura, x.altura) >= LADO_MINIMO]
    boas.sort(key=lambda x: (not x.destaque, (x.altura > x.largura) != em_pe))
    for foto in _pela_imagem(busca, boas):
        url = wikimedia.url_final(foto.titulo)
        if not url:
            continue
        ficha.parent.mkdir(exist_ok=True)
        destino = ficha.with_suffix(".png" if url.lower().split("?")[0].endswith(".png") else ".jpg")
        rede.baixar_url(url, destino)
        return _guardar(ficha, {"arquivo": f"{PASTA}/{destino.name}", "titulo": foto.titulo, "autor": foto.autor, "licenca": foto.licenca,
                                "pagina": foto.pagina})
    return None


def _achar_video(c: Contexto, busca: str) -> dict | None:
    from esteira import videos_livres

    ficha, guardada = _ficha(c, PASTA_DOS_VIDEOS, busca)
    if guardada:
        return guardada
    for video in _pela_imagem(busca, videos_livres.buscar(busca, c.orientacao == "em pé"))[:3]:
        ficha.parent.mkdir(exist_ok=True)
        destino = ficha.with_suffix(".mp4" if ".mp4" in video.url.lower() else ".webm")
        videos_livres.baixar(video, destino)
        try:
            medidas = quadros.medir(destino)
        except Exception:  # arquivo que não abre aqui: tenta o próximo
            destino.unlink(missing_ok=True)
            continue
        if not medidas.largura or medidas.parada:
            destino.unlink(missing_ok=True)
            continue
        return _guardar(ficha, {"arquivo": f"{PASTA_DOS_VIDEOS}/{destino.name}", "titulo": video.titulo, "autor": video.autor,
                                "licenca": video.licenca, "pagina": video.pagina, "credito": video.credito})
    return None


def _buscar(c: Contexto, busca: str) -> tuple[Visto, str] | None:
    """(o que entra no vídeo, o crédito). O vídeo primeiro, quando foi pedido; depois a foto."""
    if pede_video(c) and video_liberado():
        try:
            if achado := _achar_video(c, busca):
                arquivo = achado["arquivo"]
                analise = analisar(c.projeto.pasta, arquivo, ("cenas", "rostos"))
                return Visto(Material("imagens", arquivo, achado["titulo"], "video"), quadros.medir(c.projeto.pasta / arquivo), analise), achado["credito"]
        except Exception as erro:  # a internet pode falhar de muitos jeitos: sobra a foto, ou o cartão
            c.avisos.append(f"A busca de vídeos livres falhou em {busca!r}: {str(erro)[:120]}")
    if c.ajustes.get("fotos_livres") and liberada():
        try:
            if achada := _achar(c, busca):
                nome = Path(achada["titulo"].removeprefix("File:")).stem
                visto = Visto(Material("imagens", achada["arquivo"], nome, "imagem"), quadros.medir(c.projeto.pasta / achada["arquivo"]), Analise())
                return visto, f"Foto: {nome}, de {achada['autor']}, {achada['licenca']}, via Wikimedia Commons ({achada['pagina']})"
        except Exception as erro:  # idem: o vídeo sai sem a foto
            c.avisos.append(f"A busca de fotos livres falhou em {busca!r}: {str(erro)[:120]}")
    return None


def _presas(c: Contexto) -> list[str]:
    """As linhas do [automatico] que faltam para o que foi pedido."""
    faltam = []
    if pede_video(c) and not video_liberado():
        faltam.append("videos_livres = true")
    if c.ajustes.get("fotos_livres") and not liberada():
        faltam.append("fotos_livres = true")
    return faltam


def trazer(c: Contexto, plano: dict, cartao: Callable[[int], str]) -> dict:
    """O plano com cada `tela` "busca" trocada pela imagem achada ou, sem ela, por um cartão com as palavras da frase."""
    if not any(x["tela"] == "busca" for x in plano["cenas"]):
        return plano
    quantas = len(c.do_papel("imagens"))
    postas: dict[str, int] = {}
    tentadas: set[str] = set()
    cenas, sem_foto, faltam = [], [], _presas(c)
    for n, cena in enumerate(plano["cenas"]):
        if cena["tela"] != "busca":
            cenas.append(cena)
            continue
        busca = " ".join(str(cena.get("busca")).split())
        if busca not in tentadas and len(tentadas) < NO_MAXIMO:
            tentadas.add(busca)
            if achado := _buscar(c, busca):
                visto, credito = achado
                c.materiais = (*c.materiais, visto)
                quantas += 1
                postas[busca] = quantas
                c.creditos.append(credito)
        if busca in postas:
            cenas.append({**cena, "tela": "imagem", "imagem": postas[busca], "texto": ""})
        else:
            sem_foto.append(busca)
            cenas.append({**cena, "tela": "cartao", "imagem": 0, "texto": cartao(n)})
    if faltam:
        c.avisos.append(f"Nem toda imagem livre foi baixada: peça o vídeo pelo painel ou escreva {' e '.join(faltam)} em [automatico], "
                        "no clipline.toml. Onde faltou, há cartões com as palavras.")
    elif sem_foto:
        c.avisos.append("Sem imagem livre que servisse para: " + ", ".join(dict.fromkeys(sem_foto)) + ". Ficou o cartão com as palavras.")
    if postas:
        c.avisos.append("Confira as imagens buscadas na internet antes de exportar: " + ", ".join(postas) + ". O crédito delas vai em creditos.txt.")
    return {**plano, "cenas": cenas}
