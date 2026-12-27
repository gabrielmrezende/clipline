import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from esteira import audiograma, config, fala, foto_em_cima, gancho, legenda_animada, lugar_da_legenda, palavrao
from esteira.aparencia import Visual, resolver
from esteira.caminhos import FONTES
from esteira.enquadrar import TrechoVoz
from esteira.dividida import intervalos_na_saida, legenda_no_meio, partir_legenda
from esteira.legenda import escrever_ass, ocultar_durante
from esteira.microfones import juntar_lados
from esteira.midia import ErroMidia, executar_ffmpeg, pico_de_audio, quadro_parado, saida_ffmpeg, sondar, versao_ffmpeg
from esteira.modelos import Cue
from esteira.planos import (
    PROPORCAO_PAINEL,
    Plano,
    dividir_em_segmentos,
    paineis,
    recorte_no_tempo,
    troca_de_camera_na_folga,
)
from esteira.quadro import Fonte
from esteira.quadro_filtros import desfocar, filtro_do_quadro, so_no_quadro
from esteira.receita import ImagemNoVideo, Musica, Receita, duracao_principal
from esteira.tela import VERTICAL, Tela
from esteira.volume import filtro_do_acerto, filtro_por_pessoa, ganho_que_falta, nivelar

ZOOM_IMAGEM = 1.08
ENTRADA_SUAVE = 0.2  # segundos da imagem aparecendo e sumindo, com [imagens] entrada = "suave"
DESLIZE = 0.3  # e subindo até o lugar, com "desliza"
TRANSICAO_ENCERRAMENTO = 0.5
FADE_MUSICA_ENTRADA = 0.5
FADE_MUSICA_SAIDA = 1.5
LIMIAR_PICO = -0.5
PICO_SEM_LOUDNORM = 0.84  # -1,5 dB, o mesmo teto do loudnorm
Y_FAIXA = 442
ALTURA_FAIXA = 1036
FOLGA_BUSCA = 1.0
ENCODERS = [
    ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
    ["-c:v", "libx264", "-preset", "medium", "-crf", "18"],
]
QUADROS = 30  # por segundo, constantes no corte inteiro
TAXA_DO_SOM = 44100
SOM_COMUM = ["-c:a", "aac", "-b:a", "192k", "-ar", str(TAXA_DO_SOM), "-ac", "2"]
SAIDA_COMUM = ["-r", str(QUADROS), "-pix_fmt", "yuv420p", *SOM_COMUM]
FADE_EMENDA = 0.008  # onde o tempo pula, o som desce e sobe em 8 ms: sem isso, estala
FADE_FINAL = 0.05  # o corte acaba com o som descendo, sem estalo, e a última palavra não perde volume
FOLGA_DO_TRECHO = 0.1  # quadros e som a mais de cada lado, para sobrar o que aparar
FILTRO_DA_LEGENDA = "[{entrada}]ass=.legenda_tmp/legenda.ass:fontsdir=.legenda_tmp[vass]"
ALTURA_PAINEL = 960  # cada metade da tela dividida (1080x960)
LIMITE_DO_FILTRO = 20000  # caracteres; acima disso o filtro vai num arquivo (a linha de comando do Windows aceita 32767)


def filtro_9x16(entrada: str, saida: str, corte: tuple[int, int, int | str, int | str]) -> str:
    """`corte` é (w, h, x, y); x e y podem ser expressões do ffmpeg (acompanhamento suave)."""
    w, h, x, y = corte
    return (
        f"[{entrada}]crop={w}:{h}:{x}:{y},split=2[{saida}a][{saida}b];"
        f"[{saida}a]scale=-2:1920,crop=1080:1920,gblur=sigma=40[{saida}f];"
        f"[{saida}b]scale=1080:{ALTURA_FAIXA}[{saida}c];"
        f"[{saida}f][{saida}c]overlay=0:{Y_FAIXA},fps=30,setsar=1,format=yuv420p[{saida}]"
    )


def filtro_dividido(
    entrada: str, saida: str, cima: tuple[int, int, int | str, int | str], baixo: tuple[int, int, int | str, int | str]
) -> str:
    """Tela dividida: duas metades de 1080x960 empilhadas, cada uma com o seu recorte."""
    metades = []
    for nome, (w, h, x, y) in (("c", cima), ("b", baixo)):
        metades.append(f"[{saida}{nome}]crop={w}:{h}:{x}:{y},scale=1080:{ALTURA_PAINEL},setsar=1[{saida}{nome}2]")
    return (
        f"[{entrada}]split=2[{saida}c][{saida}b];" + ";".join(metades) + ";"
        f"[{saida}c2][{saida}b2]vstack=inputs=2,fps=30,setsar=1,format=yuv420p[{saida}]"
    )


def _filtro_do_plano(
    entrada: str, saida: str, plano: Plano, largura: int, altura: int, de: float, ate: float, tela: Tela = VERTICAL,
) -> str:
    if so_no_quadro(plano, largura, altura, tela):
        legenda = resolver(config.atual(), tela.no_visual).altura
        return filtro_do_quadro(entrada, saida, plano, largura, altura, de, ate, legenda, tela)
    if plano.divisao:
        cima, baixo = (recorte_no_tempo(p, largura, altura, de, ate, PROPORCAO_PAINEL) for p in paineis(plano))
        return filtro_dividido(entrada, saida, cima, baixo)
    return filtro_9x16(entrada, saida, recorte_no_tempo(plano, largura, altura, de, ate))


def opcao_filtro_em_arquivo(versao: str) -> str:
    """`-/filter_complex` (ffmpeg 7 em diante) ou `-filter_complex_script` (antes do 7; o 9 já não tem).
    Versão sem número (compilação do git) conta pela data: o 7.0 saiu em abril de 2024."""
    numero = re.search(r"version n?(\d+)\.", versao)
    if numero:
        return "-/filter_complex" if int(numero.group(1)) >= 7 else "-filter_complex_script"
    data = re.search(r"version (\d{4})-(\d{2})", versao)
    if data and (int(data.group(1)), int(data.group(2))) < (2024, 4):
        return "-filter_complex_script"
    return "-/filter_complex"


def quadros_dos_segmentos(segmentos: Sequence[tuple[float, float, Plano | None]]) -> list[int]:
    """Quantos quadros cada segmento ocupa, contados no acumulado: o arredondamento de um não se soma ao do outro, e
    imagem e som ficam a no máximo meio quadro do tempo exato, que é o da legenda."""
    quadros, usados, tempo = [], 0, 0.0
    for de, ate, _ in segmentos:
        tempo += ate - de
        quadros.append(round(tempo * QUADROS) - usados)
        usados += quadros[-1]
    return quadros


def _falas_seguidas(segmentos: Sequence[tuple[float, float, Plano | None]]) -> list[tuple[float, float, int]]:
    """(de, ate, quadros) de cada trecho sem pulo no tempo. Trocar de enquadramento no meio da fala não corta o som."""
    falas: list[tuple[float, float, int]] = []
    for (de, ate, _), n in zip(segmentos, quadros_dos_segmentos(segmentos)):
        if falas and abs(de - falas[-1][1]) < 0.001:
            falas[-1] = (falas[-1][0], ate, falas[-1][2] + n)
        else:
            falas.append((de, ate, n))
    return [fala for fala in falas if fala[2] > 0]


def _filtro_das_falas(
    segmentos: Sequence[tuple[float, float, Plano | None]], deslocamento: float, saida: str, lados: str = "",
    som: str = "0:a", fade_final: float = FADE_EMENDA,
) -> list[str]:
    """O som dos segmentos emendado em [saida], com o tamanho exato dos quadros e sem estalo onde o tempo pula.
    `lados`: o filtro de microfones.py, quando a voz está num lado só. `som`: de que entrada ele vem."""
    partes: list[str] = []
    rotulos = ""
    falas = _falas_seguidas(segmentos)
    for i, (de, ate, n) in enumerate(falas):
        amostras = n * TAXA_DO_SOM // QUADROS
        fade = min(fade_final, amostras / TAXA_DO_SOM / 2) if i == len(falas) - 1 else FADE_EMENDA
        partes.append(
            f"[{som}]atrim=start={de - deslocamento:.3f}:end={ate - deslocamento + FOLGA_DO_TRECHO:.3f},"
            f"asetpts=PTS-STARTPTS,aresample={TAXA_DO_SOM},aformat=channel_layouts=stereo,"
            f"{lados}{',' if lados else ''}apad=whole_len={amostras},atrim=end_sample={amostras},afade=t=in:d={FADE_EMENDA},"
            f"afade=t=out:st={amostras / TAXA_DO_SOM - fade:.6f}:d={fade:g}[a{i}]"
        )
        rotulos += f"[a{i}]"
    partes.append(f"{rotulos}concat=n={len(partes)}:v=0:a=1[{saida}]")
    return partes


def _filtro_segmentos(
    segmentos: list[tuple[float, float, Plano]], largura: int, altura: int, deslocamento: float, lados: str = "",
    segurar: bool = False, congelar: float | None = None, som: str = "0:a", fade_final: float = FADE_EMENDA,
    tela: Tela = VERTICAL,
) -> list[str]:
    """Os segmentos emendados: a imagem em [vprin] e o som em [abruto], os dois com a mesma conta de quadros.
    `segurar`: o vídeo tem buracos sem quadro novo, e cada quadro fica na tela até o próximo.
    `congelar`: a câmera muda aqui, com a última palavra ainda no ar; a imagem para no quadro de antes, sem piscar."""
    partes: list[str] = []
    imagens = ""
    if segurar:
        copias = "".join(f"[q{i}]" for i, n in enumerate(quadros_dos_segmentos(segmentos)) if n)
        partes.append(f"[0:v]fps={QUADROS}:start_time=0,tpad=stop_mode=clone:stop=-1,split={copias.count('[')}{copias}")
    for i, ((de, ate, plano), n) in enumerate(zip(segmentos, quadros_dos_segmentos(segmentos))):
        if n == 0:  # menos de meio quadro
            continue
        a, b = de - deslocamento, ate - deslocamento
        ultimo = b + FOLGA_DO_TRECHO
        if congelar is not None and de < congelar <= ate and i == len(segmentos) - 1:
            ultimo = congelar - deslocamento - 0.5 / QUADROS
        partes.append(
            f"[{f'q{i}' if segurar else '0:v'}]trim=start={max(0.0, a - FOLGA_DO_TRECHO):.3f}:end={ultimo:.3f},setpts=PTS-{a:.3f}/TB,"
            f"fps={QUADROS}:start_time=0,tpad=stop_mode=clone:stop={n},trim=end_frame={n}[t{i}]"
        )
        partes.append(_filtro_do_plano(f"t{i}", f"v{i}", plano, largura, altura, de, ate, tela))
        imagens += f"[v{i}]"
    partes.append(f"{imagens}concat=n={imagens.count('[')}:v=1:a=0[vprin]")
    return partes + _filtro_das_falas(segmentos, deslocamento, "abruto", lados, som, fade_final)


def filtro_voz_normalizada(entrada: str, saida: str, lufs: float) -> str:
    """A voz no mesmo volume percebido em todos os cortes (EBU R128, uma passada), de volta a 44,1 kHz estéreo.

    O loudnorm trabalha a 192 kHz por dentro; o aresample devolve a taxa que o resto do filtro espera."""
    return (
        f"[{entrada}]loudnorm=I={lufs:g}:TP=-1.5:LRA=11,aresample=44100,"
        f"aformat=sample_fmts=fltp:channel_layouts=stereo[{saida}]"
    )


def _ganho_do_som(
    partes: Sequence[str], rotulo: str, entradas: Sequence[Sequence[str]], duracao: float, alvo: float, pasta: Path,
) -> float:
    """O que falta para o som do corte chegar no alvo, medido sem montar a imagem: leva um ou dois segundos por passada."""
    pasta.mkdir(exist_ok=True)

    def medir(ganho: float) -> float:
        grafo = ";".join([*partes, filtro_do_acerto(rotulo, "acertado", ganho),
                          f"[acertado]atrim=duration={duracao:.3f},ebur128=framelog=quiet[medido]"])
        (pasta / "som.txt").write_text(grafo, "utf-8")
        log = saida_ffmpeg([*(a for entrada in entradas for a in entrada), opcao_filtro_em_arquivo(versao_ffmpeg()),
                            str(pasta / "som.txt"), "-map", "[medido]", "-f", "null", "-"])
        volumes = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", log)
        if not volumes:
            raise ErroMidia("não consegui medir o volume do corte")
        return float(volumes[-1])

    return ganho_que_falta(medir, alvo)


def _encerramento_na_tela(cartao: int, tela: Tela, proporcao: float) -> str:
    """O vídeo de encerramento no tamanho do corte. O feito para outro formato entra inteiro sobre ele mesmo escuro: esticado
    ele sairia torto, e recortado perderia o que está escrito."""
    largura, altura = tela.tamanho
    if tela.em_pe or abs(proporcao / tela.proporcao - 1) < 0.02:
        return f"[{cartao}:v]scale={largura}:{altura},setsar=1,fps=30"
    return (
        f"[{cartao}:v]fps=30,split=2[fimfundo][fimfrente];"
        f"[fimfundo]{desfocar(largura, altura, 30)},colorchannelmixer=rr=0.6:gg=0.6:bb=0.6,setsar=1[fimatras];"
        f"[fimfrente]scale={largura}:{altura}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[fimnafrente];"
        "[fimatras][fimnafrente]overlay=(W-w)/2:(H-h)/2,setsar=1"
    )


def _filtro_cartao(
    cartao: int, logo: int | None, tem_audio: bool, duracao: float, tela: Tela = VERTICAL, proporcao: float = VERTICAL.proporcao,
) -> list[str]:
    partes: list[str] = []
    fim = _encerramento_na_tela(cartao, tela, proporcao)
    if logo is not None:
        partes.append(f"{fim}[base]")
        # A arte do canal pode ser 9:16: nas outras telas ela entra inteira, no meio.
        cabe = "" if tela.em_pe else f",scale={tela.largura}:{tela.altura}:force_original_aspect_ratio=decrease"
        partes.append(f"[{logo}:v]format=rgba{cabe},fade=t=in:st=0:d=0.4:alpha=1[logo]")
        partes.append(f"[base][logo]overlay={'0:0' if tela.em_pe else '(W-w)/2:(H-h)/2'}:shortest=1,format=yuv420p[vfim]")
    else:
        partes.append(f"{fim},format=yuv420p[vfim]")
    if tem_audio:
        partes.append(f"[{cartao}:a]aresample=44100,aformat=channel_layouts=stereo[afim]")
    else:
        partes.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={duracao:.3f}[afim]")
    return partes


def _filtro_imagem(
    entrada: int, saida: str, ordem: int, imagem: ImagemNoVideo, suave: bool = False, tela: Tela = VERTICAL,
) -> str:
    """Imagem do tamanho da tela (cobre a tela sem distorcer), com zoom lento: aproxima na posição par, afasta na ímpar.

    `out_range=tv`: o JPEG chega em faixa cheia; sem converter para a faixa do vídeo, o overlay desbota o corte inteiro."""
    tamanho = f"{tela.largura}:{tela.altura}"
    filtro = f"[{entrada}:v]scale={tamanho}:force_original_aspect_ratio=increase:out_range=tv,crop={tamanho}"
    if ZOOM_IMAGEM > 1:
        quadros = round((imagem.fim - imagem.inicio) * 30)
        passo = f"{ZOOM_IMAGEM - 1:.4f}*in/{max(quadros - 1, 1)}"
        z = f"(1+{passo})" if ordem % 2 == 0 else f"({ZOOM_IMAGEM}-{passo})"
        x0, y0, x1, y1 = f"W/2-W/2/{z}", f"H/2-H/2/{z}", f"W/2+W/2/{z}", f"H/2+H/2/{z}"
        filtro += (
            f",perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}':x3='{x1}':y3='{y1}'"
            ":interpolation=cubic:eval=frame"
        )
    if suave:
        some = max(0.0, imagem.fim - imagem.inicio - ENTRADA_SUAVE)
        filtro += (f",format=yuva420p,fade=t=in:st=0:d={ENTRADA_SUAVE}:alpha=1"
                   f",fade=t=out:st={some:.3f}:d={ENTRADA_SUAVE}:alpha=1")
    return filtro + f",setsar=1,format={'yuva420p' if suave else 'yuv420p'},setpts=PTS-STARTPTS+{imagem.inicio:.3f}/TB[{saida}]"


def _lugar_da_imagem(imagem: ImagemNoVideo, entrada: str) -> str:
    """A posição no `overlay`. "desliza": sobe da borda de baixo, freando, e fica."""
    if entrada != "desliza":
        return ""
    return f"y='H*pow(max(0,1-(t-{imagem.inicio:.3f})/{DESLIZE}),3)':"


def _comeco_da_musica(musica: Musica, imagens: Sequence[ImagemNoVideo], duracao: float) -> float:
    """Quanto da música pular para um tempo forte cair na primeira imagem do corte, com [musica] na_batida. 0: a música não
    tem batida clara ou o corte não tem imagem."""
    from esteira.estudio import ritmo  # o numpy só entra com a chave ligada

    alvo = next((i.inicio for i in imagens if 0 < i.inicio < duracao), None)
    if alvo is None:
        return 0.0
    try:
        fortes = ritmo.da_musica(Path(musica.arquivo)).fortes
    except (ErroMidia, OSError):
        return 0.0
    return next((round(f - alvo, 3) for f in fortes if f >= alvo), 0.0)


EFEITO_DB = -20.0  # baixo: marca a troca sem disputar com a voz
ENTRE_EFEITOS = 2.5  # segundos; mais perto que isso, o som vira cacoete


def _efeitos(entrada: int, rotulo: str, saida: str, imagens: Sequence[ImagemNoVideo], ataque: float) -> str:
    """O mesmo sopro em cada imagem que entra, com o ponto forte no quadro da troca."""
    quando: list[float] = []
    for i in imagens:
        if i.inicio > ataque and (not quando or i.inicio - quando[-1] >= ENTRE_EFEITOS):
            quando.append(i.inicio)
    if not quando:
        return f"[{rotulo}]anull[{saida}]"
    partes = [f"[{entrada}:a]aresample={TAXA_DO_SOM},aformat=channel_layouts=stereo,volume={EFEITO_DB}dB,asplit={len(quando)}"
              + "".join(f"[ef{n}]" for n in range(len(quando)))]
    partes += [f"[ef{n}]adelay={round((t - ataque) * 1000)}:all=1[efa{n}]" for n, t in enumerate(quando)]
    partes.append(f"[{rotulo}]" + "".join(f"[efa{n}]" for n in range(len(quando)))
                  + f"amix=inputs={len(quando) + 1}:duration=first:normalize=0[{saida}]")
    return ";".join(partes)


def _filtro_musica(entrada: int, musica: Musica, duracao: float, comeco: float = 0.0) -> list[str]:
    saida_fade = max(0.0, duracao - FADE_MUSICA_SAIDA)
    return [
        "[aprin]asplit=2[voz][controle]",
        f"[{entrada}:a]atrim={f'start={comeco:.3f}:' if comeco else ''}duration={duracao:.3f},asetpts=PTS-STARTPTS,aresample=44100,"
        f"aformat=channel_layouts=stereo,volume={musica.volume_db:.1f}dB,"
        f"afade=t=in:st=0:d={FADE_MUSICA_ENTRADA},afade=t=out:st={saida_fade:.3f}:d={FADE_MUSICA_SAIDA}[musica]",
        "[musica][controle]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=300[abafada]",
        "[voz][abafada]amix=inputs=2:duration=first:normalize=0[amix]",
    ]


def _codificar(
    args_entrada: list[str],
    saida: Path,
    duracao_esperada: float,
    cwd: Path | None = None,
    verificar: Callable[[Path], None] | None = None,
) -> None:
    temporario = saida.with_name(saida.stem + ".tmp.mp4")
    try:
        for indice, encoder in enumerate(ENCODERS):
            try:
                executar_ffmpeg(["-y", *args_entrada, *encoder, *SAIDA_COMUM, str(temporario)], cwd)
                break
            except ErroMidia:
                if indice == len(ENCODERS) - 1:
                    raise
        real = sondar(temporario).duracao
        if abs(real - duracao_esperada) > 0.5:
            raise ErroMidia(f"Duração inesperada em {saida.name}: {real:.1f}s, esperado {duracao_esperada:.1f}s")
        if verificar:
            verificar(temporario)
        temporario.replace(saida)
    finally:
        temporario.unlink(missing_ok=True)


def telas_do_corte(
    receita: Receita, visual: Visual, idioma: str, cobertos: Sequence[tuple[float, float]], divididos: list[tuple[float, float]],
) -> list[Cue]:
    """As telas de legenda como o corte as mostra. `cobertos`: os tempos das imagens que escondem a legenda no jeito de
    sempre."""
    legenda = legenda_animada.telas(receita.legenda, visual, idioma)
    if not visual.sobre_imagens:
        legenda = ocultar_durante(legenda, list(cobertos))
    return partir_legenda(legenda, divididos) if divididos else legenda


def escrever_legenda(
    arranjo: lugar_da_legenda.Arranjo, visual: Visual, divididos: list[tuple[float, float]], ass: Path,
    fotos: Sequence[tuple[float, float, Path]] = (),
) -> None:
    """O .ass do corte, no estilo de `visual`, com cada tela na altura dela e na emenda da tela dividida. `fotos`: as
    imagens que ficam por baixo da legenda, com o arquivo de cada uma."""
    if visual.nova:
        emendas = [(d[0], d[1], getattr(d, "y", ALTURA_PAINEL)) for d in divididos]
        legenda_animada.escrever(arranjo.telas, ass, visual, emendas, fotos, arranjo.alturas)
        return
    escrever_ass(arranjo.telas, ass, visual.legenda, visual.cor_ass, arranjo.alturas, visual.tamanho, visual.tela)
    if divididos:
        ass.write_text(legenda_no_meio(ass.read_text("utf-8"), divididos), "utf-8", newline="\n")


def gancho_do_corte(receita: Receita, visual: Visual) -> str:
    """O texto do cartão: o que a pessoa pediu para o corte ou o que a escolha dos trechos gravou."""
    if not visual.gancho:
        return ""
    return str(receita.visual.get("gancho_texto") or receita.gancho or "").strip()


def rostos_ou_livre(rostos: list | None, dividida: bool) -> list | None:
    """Sem o modelo de rosto (`rostos` None), o cartão só entra no quadro que deixa a faixa de cima livre."""
    if rostos is not None:
        return rostos
    tela_cheia = getattr(config.atual(), "enquadramento_quadro", "faixa") != "faixa"
    return None if dividida or tela_cheia else []


def _cartao_do_gancho(
    texto: str, visual: Visual, segmentos: list[tuple[float, float, Plano]], quadro: list[str], entrada: list[str],
    temporaria: Path, arranjo: lugar_da_legenda.Arranjo,
) -> gancho.Cartao | None:
    """O cartão desenhado e com lugar marcado, longe dos rostos, do que já vem escrito na imagem e da legenda que subiu
    (`arranjo`). Sem o modelo de rosto, só vale o quadro que deixa a faixa de cima livre."""
    duracao = sum(ate - de for de, ate, _ in segmentos)
    dividida = any(a < gancho.DURACAO for a, _ in intervalos_na_saida(segmentos, visual.tela))
    rostos = gancho.rostos_do_comeco(quadro, entrada, duracao, tela=visual.tela)
    rostos = rostos_ou_livre(rostos, dividida or not visual.tela.em_pe)
    if rostos is None:
        return None
    temporaria.mkdir(exist_ok=True)
    f = gancho.FOLGA_DO_TEXTO
    caixas = [t.caixa for t in arranjo.textos if t.inicio < gancho.DURACAO]
    caixas += lugar_da_legenda.fora_do_lugar(arranjo, visual, gancho.DURACAO)
    escritos = [(x0 - f, y0 - f, x1 + f, y1 + f) for x0, y0, x1, y1 in caixas]
    return gancho.preparar(
        texto, visual, fala.idioma(), [*rostos, *escritos], dividida, duracao, temporaria / "gancho.png")


def _sem_barulho(video: Path, inicio: float, fim: float, pasta: Path, lados: str) -> tuple[Path | None, str]:
    """(o som limpo, o que avisar). O corte sai mesmo quando a limpeza não dá certo, com o som original."""
    from esteira import ruido  # o modelo e o numpy só entram quando a chave está ligada
    from esteira.vozes import ErroVozes

    try:
        limpo = ruido.limpar(video, inicio, fim, pasta, lados)
    except (ErroVozes, ErroMidia) as erro:
        return None, f"barulho de fundo não foi medido: {erro}"
    return (limpo.arquivo if limpo else None), ""


def _sem_musica(video: Path, inicio: float, fim: float, pasta: Path, lados: str) -> tuple[Path | None, str]:
    """(só a voz, o que avisar), para o episódio que já veio com música por baixo."""
    from esteira import separar
    from esteira.vozes import ErroVozes

    try:
        return separar.so_a_voz(video, pasta, inicio, fim, lados), ""
    except (ErroVozes, ErroMidia) as erro:
        return None, f"a música que já vinha no vídeo não foi tirada: {erro}"


def _emojis(
    partes: list[str], entradas: list[list[str]], rotulo: str, arranjo: lugar_da_legenda.Arranjo, tela: Tela = VERTICAL,
) -> str:
    """Os desenhos por cima do vídeo legendado. Devolve o rótulo de saída."""
    from esteira import emojis

    telas = [(t.inicio, t.fim, " ".join(t.linhas).split()) for t in arranjo.telas]
    alturas = {t.inicio: y for t, y in zip(arranjo.telas, arranjo.alturas)}
    for n, e in enumerate(emojis.escolher(telas, fala.idioma())):
        entradas.append(["-loop", "1", "-framerate", str(QUADROS), "-t", f"{e.fim - e.inicio:.3f}", "-i", str(e.arquivo)])
        partes += emojis.filtros(len(entradas) - 1, rotulo, f"vemoji{n}", e, alturas[e.inicio], n, tela)
        rotulo = f"vemoji{n}"
    return rotulo


def renderizar_final(
    receita: Receita,
    video: Path,
    cartao: Path,
    pasta: Path,
    saida: Path,
    sobreposicao: Path | None = None,
    imagens: Sequence[ImagemNoVideo] = (),
    vozes: Sequence[TrechoVoz] = (),
) -> list[str]:
    """Monta o corte. `imagens` (arquivos relativos a `pasta`) cobrem o vídeo legendado nos seus tempos,
    e a legenda some nesses intervalos; as de disposição "dividida" ficam em cima, com quem fala e a legenda na tela.
    `vozes` (quem fala quando, no tempo do episódio) iguala o volume das pessoas."""
    video, saida = Path(video).resolve(), Path(saida).resolve()
    imagens = sorted(imagens, key=lambda i: i.inicio)
    cobre_palavrao = config.atual().legenda_palavrao
    calados = palavrao.instantes(receita.legenda, fala.idioma()) if cobre_palavrao == "som" else []
    if cobre_palavrao:  # só no vídeo: a receita e a transcrição continuam com a fala como ela é
        receita = replace(receita, legenda=palavrao.na_legenda(receita.legenda, fala.idioma()))
    origem = sondar(video)
    fim = sondar(cartao) if receita.encerramento else None
    faixas = receita.faixas
    deslocamento = max(0.0, faixas[0][0] - FOLGA_BUSCA)
    parado = quadro_parado(video, faixas[0][0], faixas[-1][1])
    if parado is not None:
        deslocamento = max(0.0, min(deslocamento, parado - 0.05))
    divididas = [i for i in imagens if foto_em_cima.e_dividida(i)]
    segmentos = dividir_em_segmentos(faixas, receita.planos)
    ajustes = config.atual()
    visual = resolver(ajustes, receita.visual)
    tela, fonte_na_tela = visual.tela, Fonte(origem.largura, origem.altura, visual.tela)
    segmentos = foto_em_cima.abrir_espaco(segmentos, divididas, fonte_na_tela)
    entradas = [
        ["-ss", f"{deslocamento:.3f}", "-t", f"{faixas[-1][1] - deslocamento + FOLGA_BUSCA:.3f}", "-i", str(video)]
    ]
    lados = juntar_lados(video, faixas) if ajustes.voz_juntar_lados and origem.tem_audio else ""
    alertas: list[str] = []
    limpo = None
    if ajustes.voz_tirar_musica and origem.tem_audio:
        limpo, alerta = _sem_musica(video, deslocamento, faixas[-1][1] + FOLGA_BUSCA, Path(pasta), lados)
        alertas += [alerta] if alerta else []
    if limpo is None and ajustes.voz_limpar_ruido and origem.tem_audio:
        limpo, alerta = _sem_barulho(video, deslocamento, faixas[-1][1] + FOLGA_BUSCA, Path(pasta), lados)
        alertas += [alerta] if alerta else []
    if limpo:
        entradas.append(["-i", str(limpo.resolve())])
    partes = _filtro_segmentos(
        segmentos, origem.largura, origem.altura, deslocamento, "" if limpo else lados, parado is not None,
        troca_de_camera_na_folga(video, faixas, receita.planos), "1:a" if limpo else "0:a", FADE_FINAL, tela)
    lufs = receita.lufs if receita.lufs is not None else ajustes.voz_lufs if ajustes.normalizar_voz else None
    curva = nivelar(video, faixas, vozes, lados)
    da_voz = len(partes)
    if curva:
        partes.append(filtro_por_pessoa("abruto", "anivelado", curva))
    voz = "anivelado" if curva else "abruto"
    if calados:
        partes.append(palavrao.filtro_do_silencio(voz, "acalado", calados))
        voz = "acalado"
    if lufs is not None:
        partes.append(filtro_voz_normalizada(voz, "aprin", lufs))
    elif curva or lados:  # quem subiu ou foi somado pode ter picos maiores: sem o loudnorm, o limitador segura
        partes.append(f"[{voz}]alimiter=limit={PICO_SEM_LOUDNORM}:level=disabled[aprin]")
    else:
        partes.append(f"[{voz}]anull[aprin]")
    # A medida do volume ouve a mesma voz da montagem: a limpa, quando o barulho foi baixado.
    voz_medida = entradas[1] if limpo else entradas[0]
    do_som = [*_filtro_das_falas(segmentos, deslocamento, "abruto", "" if limpo else lados, fade_final=FADE_FINAL), *partes[da_voz:]]

    entrada_do_quadro = [arg for entrada in entradas for arg in entrada]
    quadro = list(partes)  # só o vídeo enquadrado, sem legenda nem imagem: é onde o cartão do gancho procura os rostos
    temporaria = saida.parent / ".legenda_tmp"
    divididos = intervalos_na_saida(segmentos, tela)
    rotulo_video = audiograma.com_a_onda(
        partes, "vprin", segmentos, fonte_na_tela, resolver(ajustes, tela.no_visual).altura, visual.cor.replace("#", "0x"))
    titulo = audiograma.titulo_dos_planos(receita.planos)
    texto_do_gancho = "" if titulo else gancho_do_corte(receita, visual)  # o título já diz o mesmo, o corte todo
    if cobre_palavrao:
        texto_do_gancho = palavrao.no_texto(texto_do_gancho, fala.idioma())
    cobertos = [(i.inicio, i.fim) for i in imagens if not foto_em_cima.e_dividida(i)]
    arranjo = lugar_da_legenda.do_corte(
        telas_do_corte(receita, visual, fala.idioma(), cobertos, divididos), visual, video, segmentos,
        fonte_na_tela, divididos, cobertos, Path(pasta), bool(texto_do_gancho))
    if arranjo.coberturas:
        partes += lugar_da_legenda.filtro_da_cobertura(
            rotulo_video, "vcoberto", ".legenda_tmp/cobertura.ass", duracao_principal(receita), tela)
        rotulo_video = "vcoberto"
    if titulo:
        temporaria.mkdir(exist_ok=True)
        titulo = gancho_do_corte(receita, visual) or titulo
        entradas.append(["-i", str(audiograma.desenhar_titulo(titulo, temporaria / "titulo.png", tela))])
        partes.append(audiograma.filtro_do_titulo(len(entradas) - 1, rotulo_video, "vtitulo", tela))
        rotulo_video = "vtitulo"
    for ordem, imagem in enumerate(divididas):  # antes da legenda, que fica por cima da emenda
        temporaria.mkdir(exist_ok=True)
        foto = foto_em_cima.da_imagem(Path(pasta), imagem, temporaria / f"foto{ordem}.png", tela)
        entradas.append(["-loop", "1", "-framerate", "30", "-t", f"{imagem.fim - imagem.inicio + 0.1:.3f}", "-i", str(foto)])
        partes.append(foto_em_cima.filtro_da_foto(len(entradas) - 1, f"foto{ordem}", ordem, imagem, tela))
        partes.append(foto_em_cima.colar(rotulo_video, f"foto{ordem}", f"vf{ordem}", imagem))
        rotulo_video = f"vf{ordem}"
    if not visual.sobre_imagens:
        partes.append(FILTRO_DA_LEGENDA.format(entrada=rotulo_video))
        rotulo_video = "vass"
    cheias = [i for i in imagens if not foto_em_cima.e_dividida(i)]
    fotos: list[tuple[float, float, Path]] = []
    for ordem, imagem in enumerate(cheias):
        arquivo = (Path(pasta) / imagem.arquivo).resolve()
        if not tela.em_pe:  # o arquivo é 9:16, seja qual for o tamanho do corte
            temporaria.mkdir(exist_ok=True)
            arquivo = foto_em_cima.na_tela_toda(Path(pasta), imagem, temporaria / f"cheia{ordem}.png", tela, visual.altura).resolve()
        fotos.append((imagem.inicio, imagem.fim, arquivo))
        entradas.append(["-loop", "1", "-framerate", "30", "-t", f"{imagem.fim - imagem.inicio:.3f}", "-i", str(arquivo)])
        partes.append(_filtro_imagem(len(entradas) - 1, f"img{ordem}", ordem, imagem, ajustes.imagens_entrada == "suave", tela))
        partes.append(
            f"[{rotulo_video}][img{ordem}]overlay={_lugar_da_imagem(imagem, ajustes.imagens_entrada)}enable='between(t,{imagem.inicio:.3f},{imagem.fim:.3f})'"
            f":eof_action=pass[vi{ordem}]"
        )
        rotulo_video = f"vi{ordem}"
    if visual.sobre_imagens:
        partes.append(FILTRO_DA_LEGENDA.format(entrada=rotulo_video))
        rotulo_video = "vass"
    if ajustes.legenda_emoji:
        rotulo_video = _emojis(partes, entradas, rotulo_video, arranjo, tela)
    alertas += arranjo.alertas
    if texto_do_gancho:
        feito = _cartao_do_gancho(texto_do_gancho, visual, segmentos, quadro, entrada_do_quadro, temporaria, arranjo)
        if feito:
            entradas.append(["-loop", "1", "-framerate", "30", "-t", f"{feito.duracao:.3f}", "-i", str(feito.arquivo)])
            partes += gancho.filtros(len(entradas) - 1, rotulo_video, "vgancho", feito)
            rotulo_video = "vgancho"
        else:
            alertas.append(gancho.SEM_LUGAR)
    partes.append(f"[{rotulo_video}]null[vleg]")

    rotulo_audio = "aprin"
    if receita.musica:
        entradas.append(["-stream_loop", "-1", "-i", str(Path(receita.musica.arquivo).resolve())])
        comeco = _comeco_da_musica(receita.musica, imagens, duracao_principal(receita)) if ajustes.musica_na_batida else 0.0
        partes += _filtro_musica(len(entradas) - 1, receita.musica, duracao_principal(receita), comeco)
        do_som += _filtro_musica(1, receita.musica, duracao_principal(receita), comeco)
        rotulo_audio = "amix"
    else:
        alertas.append("sem música")

    esperado = duracao_principal(receita)
    if lufs is not None:
        entradas_do_som = [voz_medida, entradas[-1]] if receita.musica else [voz_medida]
        ganho = _ganho_do_som(do_som, rotulo_audio, entradas_do_som, esperado, lufs, temporaria)
        partes.append(filtro_do_acerto(rotulo_audio, "anoalvo", ganho))
        rotulo_audio = "anoalvo"
    if ajustes.musica_efeitos and imagens:  # depois da conta do volume: um sopro não pode baixar a voz do corte
        from esteira.estudio import sons

        entradas.append(["-i", str(sons.garantir("sopro", temporaria.resolve()))])
        partes.append(_efeitos(len(entradas) - 1, rotulo_audio, "acomefeito", imagens, sons.ATAQUE["sopro"]))
        rotulo_audio = "acomefeito"
    if fim is not None:
        entradas.append(["-i", str(Path(cartao).resolve())])
        indice_cartao = len(entradas) - 1
        indice_logo = None
        if sobreposicao is not None:
            entradas.append(["-loop", "1", "-framerate", "30", "-i", str(Path(sobreposicao).resolve())])
            indice_logo = len(entradas) - 1
        partes += _filtro_cartao(indice_cartao, indice_logo, fim.tem_audio, fim.duracao, tela, fim.largura / fim.altura)
        partes.append(
            f"[vleg]fps=30,settb=1/30,tpad=stop_mode=clone:stop_duration={TRANSICAO_ENCERRAMENTO}[vleg30];"
            "[vfim]fps=30,settb=1/30[vfim30]"
        )
        partes.append(
            f"[vleg30][vfim30]xfade=transition=fade:duration={TRANSICAO_ENCERRAMENTO}:offset={esperado:.3f}[vsaida]"
        )
        partes.append(f"[{rotulo_audio}]apad=pad_dur={TRANSICAO_ENCERRAMENTO}[apausa]")
        partes.append(f"[apausa][afim]acrossfade=d={TRANSICAO_ENCERRAMENTO}[asaida]")
        rotulo_video, rotulo_audio = "vsaida", "asaida"
        esperado += fim.duracao
    else:
        rotulo_video = "vleg"

    args = [arg for entrada in entradas for arg in entrada]
    grafo = ";".join(partes)
    em_arquivo = len(grafo) > LIMITE_DO_FILTRO
    if em_arquivo:
        args += [opcao_filtro_em_arquivo(versao_ffmpeg()), ".legenda_tmp/filtro.txt"]
    else:
        args += ["-filter_complex", grafo]
    args += ["-map", f"[{rotulo_video}]", "-map", f"[{rotulo_audio}]"]
    temporaria.mkdir(exist_ok=True)
    pico = 0.0

    def medir(arquivo: Path) -> None:
        nonlocal pico
        pico = pico_de_audio(arquivo, duracao_principal(receita))

    try:
        escrever_legenda(arranjo, visual, divididos, temporaria / "legenda.ass", fotos)
        lugar_da_legenda.escrever_mascara(arranjo.coberturas, temporaria / "cobertura.ass", tela)
        if em_arquivo:
            (temporaria / "filtro.txt").write_text(grafo, "utf-8")
        for fonte in legenda_animada.arquivos_de_fonte(visual):
            shutil.copy(fonte, temporaria / fonte.name)
        _codificar(args, saida, esperado, cwd=saida.parent, verificar=medir)
    finally:
        shutil.rmtree(temporaria, ignore_errors=True)

    if pico > LIMIAR_PICO:
        alertas.append(f"áudio perto de saturar: {pico:.1f} dB")
    return alertas


TEMPO_LIMITE_PREVIA = 60


def trechos_da_previa(
    faixas: list[tuple[float, float]], inicio: float, duracao: float
) -> list[tuple[float, float]]:
    total = sum(fim - de for de, fim in faixas)
    if inicio >= total:
        inicio = 0.0
    trechos: list[tuple[float, float]] = []
    passado = 0.0
    restante = duracao
    for de, ate in faixas:
        tamanho = ate - de
        if restante <= 0:
            break
        if inicio >= passado + tamanho:
            passado += tamanho
            continue
        pular = max(0.0, inicio - passado)
        usar = min(tamanho - pular, restante)
        trechos.append((de + pular, de + pular + usar))
        restante -= usar
        passado += tamanho
    return trechos


def gerar_previa(
    receita: Receita,
    video: Path,
    musica: Musica,
    inicio: float,
    saida: Path,
    duracao: float = 15.0,
    executar: Callable[..., None] = executar_ffmpeg,
    duracao_musica: float | None = None,
) -> Path:
    """Prévia só de áudio: a voz de `inicio` em diante com a música no mesmo ponto em que toca no corte.

    No corte, a música (em loop) começa no segundo 0; aqui ela começa no segundo `inicio` do corte
    (módulo `duracao_musica`, a duração da faixa, quando conhecida).
    """
    trechos = trechos_da_previa(receita.faixas, inicio, duracao)
    inicio_no_corte = inicio if inicio < sum(ate - de for de, ate in receita.faixas) else 0.0
    ponto_da_musica = inicio_no_corte % duracao_musica if duracao_musica else inicio_no_corte
    duracao_real = sum(ate - de for de, ate in trechos)
    deslocamento = max(0.0, trechos[0][0] - FOLGA_BUSCA)
    lados = juntar_lados(video, trechos) if config.atual().voz_juntar_lados else ""
    partes = _filtro_das_falas([(de, ate, None) for de, ate in trechos], deslocamento, "aprin", lados)
    partes += _filtro_musica(1, musica, duracao_real)
    args = [
        "-y",
        "-ss", f"{deslocamento:.3f}", "-t", f"{trechos[-1][1] - deslocamento + FOLGA_BUSCA:.3f}",
        "-i", str(Path(video).resolve()),
        "-stream_loop", "-1", "-ss", f"{ponto_da_musica:.3f}", "-i", str(Path(musica.arquivo).resolve()),
        "-filter_complex", ";".join(partes), "-map", "[amix]",
        "-vn", *SOM_COMUM, str(saida),
    ]
    executar(args, None, timeout=TEMPO_LIMITE_PREVIA)
    return saida
