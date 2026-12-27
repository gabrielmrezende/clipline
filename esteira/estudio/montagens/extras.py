"""O que vale para qualquer Skill com fala e entra depois da montagem: a legenda longe do texto que já está na
imagem, o emoji acima dela e a voz sem a música de fundo."""

import shutil
from collections.abc import Sequence
from dataclasses import replace

from esteira import emojis
from esteira.estudio.linha import Caixa, Som, Texto, Trilha, Visual
from esteira.estudio.montagens.desvio import desviar
from esteira.midia import ErroMidia
from esteira.vozes import ErroVozes

PASTA_DOS_EMOJIS = "emojis"
PASTA_DO_SOM = "som-separado"
LADO = 0.14  # do menor lado da tela


def aplicar(c, trilhas: Sequence[Trilha]) -> list[Trilha]:
    trilhas = [t for t in trilhas if t is not None and t.itens]
    if c.ajustes.get("desvia_de_texto"):
        trilhas = desviar(c, trilhas)  # antes do emoji, que segue a altura da legenda
    if c.ajustes.get("tirar_musica"):
        trilhas = _sem_a_musica(c, trilhas)
    if c.ajustes.get("emoji"):
        trilhas = [*trilhas, *_com_emoji(c, trilhas)]
    return trilhas


def _com_emoji(c, trilhas: Sequence[Trilha]) -> list[Trilha]:
    telas = [i for t in trilhas if t.tipo == "texto" and t.papel == "legenda" for i in t.itens if isinstance(i, Texto)]
    telas.sort(key=lambda i: i.inicio)
    por_inicio = {i.inicio / c.fps: i for i in telas}
    achados = emojis.escolher([(i.inicio / c.fps, i.fim / c.fps, i.texto.split()) for i in telas], c.idioma)
    if not achados:
        return []
    pasta = c.projeto.pasta / PASTA_DOS_EMOJIS
    pasta.mkdir(exist_ok=True)
    largura, altura = c.tamanho
    lado = LADO * min(largura, altura)
    w, h = lado / largura, lado / altura
    itens = []
    for n, e in enumerate(achados):
        if not (destino := pasta / e.arquivo.name).is_file():
            shutil.copyfile(e.arquivo, destino)
        tela = por_inicio[e.inicio]
        # O texto fica no meio da caixa: o desenho entra um pouco nela, para não ficar solto lá em cima.
        y = max(0.02, tela.caixa.y + tela.caixa.h * 0.12 - h)
        itens.append(Visual(
            f"emoji-{n:02d}", tela.inicio, tela.duracao, arquivo=f"{PASTA_DOS_EMOJIS}/{e.arquivo.name}", encaixe="caber",
            caixa=Caixa(round(tela.caixa.x + (tela.caixa.w - w) / 2, 4), round(y, 4), round(w, 4), round(h, 4)),
            motivo=f"a fala diz \"{e.palavra.strip('.,;:!?')}\""))
    return [Trilha("emojis", "visual", "enfeite", tuple(itens))]


def _sem_a_musica(c, trilhas: Sequence[Trilha]) -> list[Trilha]:
    """O som de cada gravação vira uma trilha só com a voz, no mesmo tempo da imagem. Se não der, fica o som original."""
    from esteira import separar

    usados = {i.arquivo for t in trilhas for i in t.itens if isinstance(i, Visual) and i.arquivo and i.volume_db is not None}
    limpos: dict[str, str] = {}
    for arquivo in sorted(usados):
        try:
            feito = separar.so_a_voz(c.projeto.pasta / arquivo, c.projeto.pasta / PASTA_DO_SOM)
        except (ErroVozes, ErroMidia) as erro:
            c.avisos.append(f"A música de fundo não foi tirada: {erro}")
            return list(trilhas)
        if feito:
            limpos[arquivo] = feito.relative_to(c.projeto.pasta).as_posix()
    if not limpos:
        if usados:
            c.avisos.append("Não achei música atrás da fala: o som ficou como veio.")
        return list(trilhas)
    saida = []
    for t in trilhas:
        itens, vozes = [], []
        for i in t.itens:
            if isinstance(i, Visual) and i.volume_db is not None and i.arquivo in limpos:
                vozes.append(Som(f"voz-{i.id}", i.inicio, i.duracao, arquivo=limpos[i.arquivo], entrada_us=i.entrada_us,
                                 velocidade=i.velocidade, volume_db=i.volume_db, motivo="a voz da gravação, sem a música de fundo"))
                i = replace(i, volume_db=None)
            itens.append(i)
        saida.append(replace(t, itens=tuple(itens)))
        if vozes:
            saida.append(Trilha(f"voz-{t.id}", "som", "voz", tuple(vozes)))
    c.avisos.append("A música que já vinha na gravação foi tirada. Ouça antes de exportar: a voz separada pode perder um pouco do brilho.")
    return saida


__all__ = ["aplicar"]
