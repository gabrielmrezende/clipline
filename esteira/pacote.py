"""`clipline pacote`: os cortes de um episódio prontos para postar à mão, sem conta de desenvolvedor em rede nenhuma.

Uma pasta por corte, com o vídeo, a capa e um arquivo de texto por rede, já no limite dela: é abrir no celular, copiar e
colar. Nada é publicado, e a pasta pode ser apagada: é feita de novo dos mesmos arquivos."""

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from esteira import caminhos, capa
from esteira.cortar import ler_aprovados, pasta_do_corte
from esteira.episodio import slug
from esteira.publicar.post import ErroPost, Textos, conferir_textos, ler_post

PASTA = "para-postar"
MARCA = ".clipline-pacote"  # só uma pasta com isto é refeita: o que a pessoa criou não é tocado
REDES = {"youtube", "instagram", "tiktok"}


@dataclass
class Feito:
    numero: int
    titulo: str
    pasta: Path | None = None
    avisos: list[str] = field(default_factory=list)


def _por_link(origem: Path, destino: Path) -> None:
    """O mesmo arquivo com outro nome, sem ocupar o disco duas vezes; copia quando o disco não permite."""
    destino.unlink(missing_ok=True)
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def _textos(pasta: Path, textos: Textos) -> None:
    for nome, conteudo in (("youtube-titulo.txt", textos.youtube_titulo), ("youtube-descricao.txt", textos.youtube_descricao),
                           ("instagram.txt", textos.instagram), ("tiktok.txt", textos.tiktok)):
        caminhos.gravar_atomico(pasta / nome, conteudo.strip() + "\n", newline="\n")


def _um(origem: Path, destino: Path, feito: Feito) -> None:
    video = capa.video_do_corte(origem)
    if video is None:
        feito.avisos.append("ainda não tem vídeo")
        return
    if destino.exists() and not (destino / MARCA).is_file():
        feito.avisos.append(f"a pasta {destino.name} não foi criada por este comando e ficou como está")
        return
    destino.mkdir(parents=True, exist_ok=True)
    (destino / MARCA).write_text("Pasta feita pelo clipline pacote. Pode apagar.\n", "utf-8")
    _por_link(video, destino / "video.mp4")
    escolhida, aviso = capa.para_publicar(origem, video)
    if aviso:
        feito.avisos.append(aviso)
    imagem = escolhida.arquivo if escolhida else capa.melhor_imagem(origem) if not aviso else None
    if imagem and imagem.is_file():
        shutil.copy2(imagem, destino / f"capa{imagem.suffix.lower()}")
    try:
        textos = ler_post(origem / "post.md")
        _textos(destino, textos)
        feito.avisos += conferir_textos(textos, None, REDES)
    except (ErroPost, OSError, UnicodeDecodeError) as erro:
        feito.avisos.append(f"sem os textos: {erro}")
    for srt in sorted((origem / "legendas").glob("*.srt")):
        shutil.copy2(srt, destino / f"legenda-{srt.name}")
    feito.pasta = destino


def montar(pasta: Path, numeros: set[int] | None = None) -> list[Feito]:
    pasta = Path(pasta)
    raiz = caminhos.garantir_escrita(pasta / PASTA, base_extra=pasta)
    feitos = []
    for corte in ler_aprovados(pasta):
        if numeros is not None and corte.numero not in numeros:
            continue
        feito = Feito(corte.numero, corte.titulo)
        destino = caminhos.garantir_escrita(raiz / f"{corte.numero:02d}-{slug(corte.titulo)[:50].strip('-')}", base_extra=pasta)
        _um(pasta_do_corte(pasta, corte), destino, feito)
        feitos.append(feito)
    return feitos


def do_terminal(args) -> int:
    pasta = caminhos.garantir_escrita(Path(args.pasta))
    feitos = montar(pasta, {args.numero} if args.numero else None)
    prontos = [f for f in feitos if f.pasta]
    if args.json:
        print(json.dumps({"pasta": str(pasta / PASTA), "cortes": [
            {"numero": f.numero, "titulo": f.titulo, "pasta": str(f.pasta) if f.pasta else None, "avisos": f.avisos} for f in feitos]},
            ensure_ascii=False, indent=2))
        return 0 if prontos else 1
    for f in feitos:
        print(f"Corte {f.numero}: {f.pasta.name if f.pasta else 'ficou de fora'}")
        for aviso in f.avisos:
            print(f"  aviso: {aviso}")
    print(f"{len(prontos)} de {len(feitos)} cortes em {pasta / PASTA}. Nada foi publicado." if feitos else "Este episódio ainda não tem cortes.")
    return 0 if prontos else 1
