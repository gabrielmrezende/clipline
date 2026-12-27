"""A edição do Estúdio para abrir em outro editor: a linha do tempo em OpenTimelineIO (`linha.otio`) e a legenda em `.srt`.

O formato é o JSON aberto do OpenTimelineIO, escrito aqui sem biblioteca. Vai o que ele sabe dizer: cada pedaço, de que
arquivo e de que segundo saiu, em que trilha, a velocidade e o motivo. Letreiro, cor, movimento e transição são
desenhados pelo Clipline e não têm equivalente: quem precisa deles usa o `video.mp4`."""

import json
from pathlib import Path

from esteira import caminhos
from esteira.estudio import proposta
from esteira.estudio.linha import Linha, Som, Texto, Trilha, Visual
from esteira.estudio.projeto import Projeto
from esteira.legenda import escrever_srt
from esteira.modelos import Cue

ARQUIVO, LEGENDA = "linha.otio", "legenda.srt"


def _tempo(quadros: float, fps: int) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps), "value": float(quadros)}


def _faixa(inicio: float, duracao: float, fps: int) -> dict:
    return {"OTIO_SCHEMA": "TimeRange.1", "start_time": _tempo(inicio, fps), "duration": _tempo(duracao, fps)}


def _item(item: Visual | Som, duracao: int, linha: Linha, pasta: Path, nome: str) -> dict:
    referencia = {"OTIO_SCHEMA": "MissingReference.1", "name": "", "available_range": None, "metadata": {}}
    if item.arquivo:
        referencia = {"OTIO_SCHEMA": "ExternalReference.1", "target_url": (pasta / item.arquivo).resolve().as_uri(), "available_range": None,
                      "metadata": {}}
    efeitos = []
    if item.velocidade != 1.0:
        efeitos.append({"OTIO_SCHEMA": "LinearTimeWarp.1", "name": "", "effect_name": "LinearTimeWarp", "time_scalar": item.velocidade, "metadata": {}})
    meu = {"id": item.id, "motivo": item.motivo, "quem": item.quem}
    if isinstance(item, Som):
        meu["volume_db"] = item.volume_db
    return {
        "OTIO_SCHEMA": "Clip.1", "name": nome, "source_range": _faixa(round(item.entrada_us * linha.fps / 1_000_000), duracao, linha.fps),
        "media_reference": referencia, "effects": efeitos, "markers": [], "metadata": {"clipline": meu}}


def _vao(duracao: int, fps: int) -> dict:
    return {"OTIO_SCHEMA": "Gap.1", "name": "", "source_range": _faixa(0, duracao, fps), "effects": [], "markers": [], "metadata": {}}


def _trilha(trilha: Trilha, linha: Linha, pasta: Path, nomes: dict[str, str]) -> dict:
    filhos, onde = [], 0
    itens = sorted(trilha.itens, key=lambda i: i.inicio)
    for k, item in enumerate(itens):
        # Numa transição os dois se cruzam por alguns quadros; numa trilha do OTIO, não podem. Vale o começo do seguinte.
        fim = min(item.fim, itens[k + 1].inicio, linha.duracao) if k + 1 < len(itens) else min(item.fim, linha.duracao)
        if fim <= item.inicio:
            continue
        if item.inicio > onde:
            filhos.append(_vao(item.inicio - onde, linha.fps))
        filhos.append(_item(item, fim - item.inicio, linha, pasta, nomes.get(item.arquivo) or item.id))
        onde = fim
    return {"OTIO_SCHEMA": "Track.1", "name": trilha.nome or trilha.id, "kind": "Audio" if trilha.tipo == "som" else "Video", "children": filhos,
            "source_range": None, "effects": [], "markers": [], "metadata": {"clipline": {"papel": trilha.papel}}}


def como_otio(linha: Linha, pasta: Path, nome: str, nomes: dict[str, str]) -> dict:
    trilhas = [_trilha(t, linha, pasta, nomes) for t in linha.trilhas if t.tipo != "texto"]
    # O som do próprio vídeo vira uma trilha de som, com os mesmos pedaços.
    for t in linha.trilhas:
        com_som = tuple(i for i in t.itens if isinstance(i, Visual) and i.arquivo and i.volume_db is not None)
        if com_som:
            trilhas.append(_trilha(Trilha(f"som-de-{t.id}", "som", "voz", com_som), linha, pasta, nomes))
    return {
        "OTIO_SCHEMA": "Timeline.1", "name": nome, "global_start_time": None,
        "metadata": {"clipline": {"skill": linha.skill, "preset": linha.preset, "largura": linha.largura, "altura": linha.altura}},
        "tracks": {"OTIO_SCHEMA": "Stack.1", "name": "tracks", "children": trilhas, "source_range": None, "effects": [], "markers": [], "metadata": {}}}


def legenda(linha: Linha) -> list[Cue]:
    cues = [Cue(i.inicio / linha.fps, i.fim / linha.fps, [i.texto or " ".join(p.texto for p in i.palavras)])
            for t in linha.trilhas if t.papel == "legenda" for i in t.itens if isinstance(i, Texto)]
    return sorted((c for c in cues if c.linhas[0].strip()), key=lambda c: c.inicio)


def exportar(p: Projeto) -> list[Path]:
    """Grava os dois arquivos na pasta do projeto. O caminho de cada mídia é o deste computador."""
    linha, _ = proposta.atual(p)
    destino = caminhos.garantir_escrita(p.pasta / ARQUIVO, base_extra=p.pasta)
    dados = como_otio(linha, p.pasta, p.nome or p.id, {m.arquivo: m.nome for m in p.materiais})
    caminhos.gravar_atomico(destino, json.dumps(dados, ensure_ascii=False, indent=2) + "\n", newline="\n")
    feitos = [destino]
    if cues := legenda(linha):
        srt = caminhos.garantir_escrita(p.pasta / LEGENDA, base_extra=p.pasta)
        escrever_srt(cues, srt)
        feitos.append(srt)
    return feitos
