"""A cópia inteira de um corte antes de a esteira mexer nele sozinha, para voltar atrás se não ficou melhor.

Vai para `trabalho/antes-do-conserto/`: o vídeo, a receita, os planos, a legenda, o post, os relatórios, as imagens e a
entrada do corte no aprovados.json. Enquanto a pasta existe, há um conserto em andamento. Ela só ganha esse nome quando
está completa e o perde antes de ser apagada: uma queda de energia em qualquer ponto deixa ou a cópia inteira ou nenhuma,
e quem abre o episódio depois (`fazer`, Refazer ou o painel) volta à versão de antes.
"""

import json
import os
import shutil
import sys
import time
from pathlib import Path

from esteira.caminhos import garantir_escrita, gravar_atomico
from esteira.cortar import CORTE_MP4, IMAGENS_SUGERIDAS, TRABALHO

PASTA = "antes-do-conserto"
MANIFESTO = "versao.json"
APROVADOS = "aprovados.json"
LUGARES = (".", TRABALHO, IMAGENS_SUGERIDAS)  # só os arquivos soltos de cada um; as capas e candidatas não mudam
ESPERA, TENTATIVAS = 0.25, 20  # até 5 s com o vídeo aberto num player
VIDEO_PRESO = "o vídeo de antes não pôde voltar porque está aberto em outro programa. Feche o vídeo e rode de novo"


def _copiar(origem: Path, destino: Path) -> None:
    """Troca de uma vez: uma queda no meio não deixa um arquivo pela metade."""
    temporario = destino.with_name(destino.name + ".tmp")
    shutil.copy2(origem, temporario)
    os.replace(temporario, destino)


def _outro_nome(origem: Path, destino: Path) -> None:
    """O mesmo arquivo em outro lugar, sem ocupar o disco duas vezes; onde não há como, uma cópia. A montagem apaga o
    corte.mp4 e grava outro, então o guardado não muda junto."""
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def _trocar_video(origem: Path, destino: Path) -> None:
    for tentativa in range(TENTATIVAS + 1):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if tentativa == TENTATIVAS:
                raise
            time.sleep(ESPERA)


def _marca(arquivo: Path) -> list[int] | None:
    try:
        dados = arquivo.stat()
    except OSError:
        return None
    return [dados.st_size, dados.st_mtime_ns]


def _arquivos(raiz: Path) -> list[str]:
    return [f"{lugar}/{a.name}" for lugar in LUGARES if (raiz / lugar).is_dir()
            for a in sorted((raiz / lugar).iterdir()) if a.is_file() and a.suffix != ".tmp"]


def _entrada(destino: Path, numero: int) -> dict | None:
    try:
        dados = json.loads((destino.parent / APROVADOS).read_text("utf-8"))
        return next((c for c in dados["cortes"] if c.get("numero") == numero), None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _apagar(pasta: Path) -> None:
    """Primeiro perde o nome: uma cópia pela metade não pode parecer inteira."""
    if not pasta.exists():
        return
    saindo = pasta.with_name(f"{PASTA}.apagar")
    if pasta != saindo:
        shutil.rmtree(saindo, ignore_errors=True)
        try:
            os.replace(pasta, saindo)
        except PermissionError:  # algo lá dentro está aberto: sem o manifesto, ela também não vale mais
            (pasta / MANIFESTO).unlink(missing_ok=True)
            shutil.rmtree(pasta, ignore_errors=True)
            return
    shutil.rmtree(saindo, ignore_errors=True)


def guardada(destino: Path) -> bool:
    """Há uma versão de antes esperando para voltar?"""
    return (Path(destino) / TRABALHO / PASTA / MANIFESTO).is_file()


def guardar(destino: Path, numero: int) -> None:
    destino = Path(destino)
    pasta = garantir_escrita(destino / TRABALHO / PASTA, base_extra=destino.parent)
    temporaria = pasta.with_name(f"{PASTA}.tmp")
    shutil.rmtree(temporaria, ignore_errors=True)
    for lugar in LUGARES:
        (temporaria / lugar).mkdir(parents=True, exist_ok=True)
    arquivos = _arquivos(destino)
    for nome in arquivos:
        (_outro_nome if nome.endswith(".mp4") else shutil.copy2)(destino / nome, temporaria / nome)
    dados = {"numero": numero, "arquivos": arquivos, "video": _marca(destino / CORTE_MP4), "aprovado": _entrada(destino, numero)}
    (temporaria / MANIFESTO).write_text(json.dumps(dados, ensure_ascii=False), "utf-8")
    _apagar(pasta)
    os.replace(temporaria, pasta)


def voltar(destino: Path) -> None:
    """Devolve tudo ao que era. Pode ser repetido depois de uma queda. PermissionError: o vídeo está aberto num player; a
    versão nova fica inteira, e a de antes continua guardada para a próxima vez."""
    destino = Path(destino)
    pasta = garantir_escrita(destino / TRABALHO / PASTA, base_extra=destino.parent)
    dados = json.loads((pasta / MANIFESTO).read_text("utf-8"))
    video = destino / CORTE_MP4
    if dados["video"] and _marca(video) != dados["video"]:  # o vídeo primeiro: é o único que outro programa segura
        temporario = video.with_name(CORTE_MP4 + ".tmp")
        temporario.unlink(missing_ok=True)
        _outro_nome(pasta / CORTE_MP4, temporario)
        try:
            _trocar_video(temporario, video)
        except PermissionError:
            temporario.unlink(missing_ok=True)
            raise PermissionError(VIDEO_PRESO) from None
    guardados = set(dados["arquivos"])
    for nome in _arquivos(destino):
        if nome not in guardados:
            (destino / nome).unlink(missing_ok=True)
    for nome in dados["arquivos"]:
        if nome == f"./{CORTE_MP4}":
            continue
        (destino / nome).parent.mkdir(exist_ok=True)
        _copiar(pasta / nome, destino / nome)
    _devolver_a_entrada(destino, dados["numero"], dados["aprovado"])
    _apagar(pasta)


def _devolver_a_entrada(destino: Path, numero: int, antes: dict | None) -> None:
    """Só a deste corte: a dos outros pode ter mudado enquanto isso."""
    if antes is None or _entrada(destino, numero) == antes:
        return
    arquivo = garantir_escrita(destino.parent / APROVADOS, base_extra=destino.parent)
    dados = json.loads(arquivo.read_text("utf-8"))
    dados["cortes"] = [antes if c.get("numero") == numero else c for c in dados["cortes"]]
    gravar_atomico(arquivo, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")


def descartar(destino: Path) -> None:
    """A versão nova ficou: a de antes sai."""
    _apagar(garantir_escrita(Path(destino) / TRABALHO / PASTA, base_extra=Path(destino).parent))


def recuperar(episodio: Path) -> list[str]:
    """Desfaz os consertos que uma queda deixou no meio. Chame com a trava do episódio. Devolve as pastas dos cortes."""
    from esteira.conferencia import ARQUIVO as CONFERENCIA

    voltaram = []
    for resto in (f"{PASTA}.tmp", f"{PASTA}.apagar"):
        for pasta in Path(episodio).glob(f"*/{TRABALHO}/{resto}"):
            shutil.rmtree(pasta, ignore_errors=True)
    for manifesto in sorted(Path(episodio).glob(f"*/{TRABALHO}/{PASTA}/{MANIFESTO}")):
        destino = manifesto.parents[2]
        try:
            voltar(destino)
            (destino / TRABALHO / CONFERENCIA).unlink(missing_ok=True)  # para o conserto interrompido ser tentado de novo
            voltaram.append(destino.name)
        except Exception as erro:
            print(f"Não consegui desfazer o conserto interrompido em {destino.name}: {erro}", file=sys.stderr)
    return voltaram


def recuperar_todos(cortes: Path) -> list[str]:
    """O mesmo, em todos os episódios que não estão sendo feitos agora. Devolve "<episódio>/<corte>"."""
    from esteira.fazer import IDADE_DA_TRAVA, TRAVA
    from esteira.publicar.fila import Ocupado, trava

    voltaram = []
    for episodio in sorted({p.parents[3] for p in Path(cortes).glob(f"*/*/{TRABALHO}/{PASTA}/{MANIFESTO}")}):
        try:
            with trava(garantir_escrita(episodio / TRAVA, base_extra=cortes), IDADE_DA_TRAVA):
                voltaram += [f"{episodio.name}/{nome}" for nome in recuperar(episodio)]
        except Ocupado:
            continue
    return voltaram
