"""O que sai de um projeto: a prévia leve, as versões para comparar e o vídeo final, conferido no arquivo pronto."""

import json
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from esteira import caminhos
from esteira.estudio import copia, preferencias, projeto as projetos, proposta, registro, renderizar
from esteira.estudio.linha import Linha, Visual, impressao
from esteira.midia import ErroMidia, binario, ler_faixas, saida_ffmpeg
from esteira.parecidas import VIDEOS

RELATORIO = "video.json"
CAPA = "capa.jpg"
CREDITOS = "creditos.txt"
COPIA = "video-menor.mp4"  # a que cabe num limite de tamanho
PARADA = 2.5  # segundos de imagem igual, num vídeo que devia andar
VERSOES = "versoes"
DIGITAL_DA_PREVIA = ".previa"  # de que edição é a prévia
MAXIMO_DE_VERSOES = 3
VOLUME_DESVIO = 1.5  # LUFS de diferença que já se ouve
PICO_MAXIMO = -0.9  # dBTP
Avisar = Callable[[str, float], None]


@dataclass(frozen=True)
class Achado:
    nivel: str  # "erro" ou "aviso"
    mensagem: str
    segundo: float | None = None  # onde, no vídeo pronto; None quando vale para ele todo


@dataclass(frozen=True)
class Entrega:
    arquivo: Path
    segundos: float
    lufs: float | None
    achados: tuple[Achado, ...] = ()
    montados: int = 0
    guardados: int = 0
    tempo: float = 0.0
    copia: Path | None = None

    @property
    def certo(self) -> bool:
        return not any(a.nivel == "erro" for a in self.achados)


def _nada(etapa: str, quanto: float) -> None:
    pass


def _montar(p: projetos.Projeto, linha: Linha, nome: str, qualidade, avisar: Avisar, parar) -> renderizar.Resultado:
    saida = caminhos.garantir_escrita(p.pasta / nome, base_extra=p.pasta)
    saida.parent.mkdir(parents=True, exist_ok=True)
    return renderizar.montar(linha, p.pasta, saida, qualidade, avisar, parar, p.idioma or "pt")


def previa(p: projetos.Projeto, avisar: Avisar = _nada, parar: Callable[[], bool] = lambda: False) -> Entrega:
    linha, _ = proposta.atual(p)
    r = _montar(p, linha, projetos.PREVIA, renderizar.PREVIA, avisar, parar)
    caminhos.gravar_atomico(caminhos.garantir_escrita(p.pasta / DIGITAL_DA_PREVIA, base_extra=p.pasta), impressao(linha) + "\n", newline="\n")
    return Entrega(r.arquivo, r.segundos, r.volume.lufs, (), r.montados, r.guardados, r.tempo)


def previa_em_dia(p: projetos.Projeto, linha: Linha) -> bool:
    try:
        return (p.pasta / DIGITAL_DA_PREVIA).read_text("utf-8").strip() == impressao(linha)
    except OSError:
        return False


def conferir(arquivo: Path, linha: Linha) -> list[Achado]:
    """Abre o vídeo pronto e mede: tamanho, duração, som, volume, tela preta e imagem parada. É o arquivo que fala, e não o pedido."""
    achados, linha = [], linha.como_aparece()
    try:
        dados = ler_faixas(arquivo)
    except ErroMidia as erro:
        return [Achado("erro", f"o vídeo pronto não abre: {str(erro)[-160:]}")]
    imagem = next((f for f in dados.get("streams", []) if f.get("codec_type") == "video"), None)
    audio = next((f for f in dados.get("streams", []) if f.get("codec_type") == "audio"), None)
    if imagem is None:
        return [Achado("erro", "o vídeo pronto não tem imagem")]
    if (imagem.get("width"), imagem.get("height")) != (linha.largura, linha.altura):
        achados.append(Achado("erro", f"o vídeo saiu em {imagem.get('width')}×{imagem.get('height')}, e o pedido é {linha.largura}×{linha.altura}"))
    um_quadro = 1 / linha.fps
    dura = float(imagem.get("duration") or 0)
    if abs(dura - linha.segundos) > um_quadro * 1.5:
        achados.append(Achado("erro", f"o vídeo tem {dura:.2f} s, e a edição tem {linha.segundos:.2f} s"))
    if any(True for _ in linha.itens("som")) or any(getattr(i, "volume_db", None) is not None for _, i in linha.itens("visual")):
        if audio is None:
            achados.append(Achado("erro", "o vídeo saiu sem som"))
        else:
            if abs(float(audio.get("duration") or dura) - dura) > 0.1:
                achados.append(Achado("erro", "o som e a imagem terminam em momentos diferentes"))
            achados += _volume(arquivo, linha)
    achados += _telas_pretas(arquivo, linha)
    achados += _paradas(arquivo, linha)
    return achados


def _volume(arquivo: Path, linha: Linha) -> list[Achado]:
    texto = saida_ffmpeg(["-i", str(arquivo), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"])
    resumo = texto[texto.rfind("Summary:"):]
    alto, pico = re.search(r"I:\s+(-?[\d.]+) LUFS", resumo), re.search(r"Peak:\s+(-?[\d.]+) dBFS", resumo)
    saida = []
    if not alto or float(alto[1]) < -50:
        return [Achado("aviso", "o som do vídeo está quase mudo")]
    if abs(float(alto[1]) - linha.lufs) > VOLUME_DESVIO:
        saida.append(Achado("aviso", f"o volume ficou em {float(alto[1]):.1f} LUFS; o esperado é {linha.lufs:.0f}"))
    if pico and float(pico[1]) > PICO_MAXIMO:
        saida.append(Achado("aviso", f"o pico do som é {float(pico[1]):.1f} dB: pode distorcer em caixa pequena"))
    return saida


def _telas_pretas(arquivo: Path, linha: Linha) -> list[Achado]:
    processo = subprocess.run(
        [binario("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(arquivo), "-an", "-vf", "scale=160:-2,blackdetect=d=0.4:pic_th=0.99:pix_th=0.04",
         "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    trechos = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", processo.stderr)]
    if _escura(linha.fundo):
        # Letras sobre fundo preto são escolha. Imagem que devia aparecer, ou nada na edição, é buraco.
        textos = [(i.inicio / linha.fps, i.fim / linha.fps) for _, i in linha.itens("texto")]
        imagens = [(i.inicio / linha.fps, i.fim / linha.fps) for _, i in linha.itens("visual") if not (i.cor_lisa and _escura(i.cor_lisa))]

        def tem(faixas, meio: float) -> bool:
            return any(de <= meio < ate for de, ate in faixas)

        trechos = [(a, b) for a, b in trechos if tem(imagens, (a + b) / 2) or not tem(textos, (a + b) / 2)]
    return [Achado("aviso", f"a tela fica preta de {a:.1f} a {b:.1f} s", a) for a, b in trechos[:5]]


def _paradas(arquivo: Path, linha: Linha) -> list[Achado]:
    """Um vídeo que congela no meio: gravação com defeito, ou trecho que acabou antes da hora. Foto e cor lisa param mesmo."""
    videos = [(i.inicio / linha.fps, i.fim / linha.fps) for t, i in linha.itens("visual")
              if t.papel == "principal" and isinstance(i, Visual) and Path(i.arquivo).suffix.lower() in VIDEOS]
    if not videos:
        return []
    texto = saida_ffmpeg(["-i", str(arquivo), "-an", "-vf", f"scale=320:-2,freezedetect=n=0.0008:d={PARADA}", "-f", "null", "-"])
    comecos = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", texto)]
    fins = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", texto)] + [linha.segundos]
    return [Achado("aviso", f"a imagem fica parada de {a:.1f} a {b:.1f} s", a) for a, b in zip(comecos, fins)
            if any(de <= (a + b) / 2 < ate for de, ate in videos)][:5]


def _escura(cor: str) -> bool:
    return max(int(cor[k:k + 2], 16) for k in (1, 3, 5)) < 40


def capa(p: projetos.Projeto, linha: Linha, segundo: float = 1.0) -> Path:
    """Um quadro do próprio vídeo, com o título já na tela."""
    import cv2

    numero = min(linha.duracao - 1, round(segundo * linha.fps))
    arquivo = caminhos.garantir_escrita(p.pasta / CAPA, base_extra=p.pasta)
    certo, dados = cv2.imencode(".jpg", renderizar.desenhar(linha, p.pasta, numero, idioma=p.idioma or "pt"), [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not certo:
        raise ErroMidia("não consegui gravar a capa")
    arquivo.write_bytes(dados.tobytes())
    return arquivo


class _Relogio:
    """Quanto cada etapa levou: vai para o relatório, e mostra onde o tempo foi gasto."""

    def __init__(self, avisar: Avisar) -> None:
        self._avisar, self._etapa, self._desde = avisar, "preparar", time.monotonic()
        self._somas: dict[str, float] = {}

    def avisar(self, etapa: str, quanto: float) -> None:
        if etapa != self._etapa:
            self._fechar(etapa)
        self._avisar(etapa, quanto)

    def _fechar(self, proxima: str) -> None:
        agora = time.monotonic()
        self._somas[self._etapa] = self._somas.get(self._etapa, 0.0) + agora - self._desde
        self._etapa, self._desde = proxima, agora

    def tempos(self) -> dict[str, float]:
        self._fechar(self._etapa)
        return {etapa: round(s, 2) for etapa, s in self._somas.items() if s >= 0.05}


def exportar(p: projetos.Projeto, avisar: Avisar = _nada, parar: Callable[[], bool] = lambda: False, onde: Path | None = None,
             qualidade: str = "normal", ate_mb: float = 0) -> Entrega:
    """O vídeo final. Só depois de conferido ele conta como pronto. `ate_mb`: faz também uma cópia que cabe nesse tamanho.
    Nada é publicado."""
    relogio = _Relogio(avisar)
    avisar = relogio.avisar
    linha, _ = proposta.atual(p)
    if ruins := [x for x in proposta.problemas(linha, p.pasta) if x.nivel == "erro"]:
        raise projetos.ErroProjeto("a edição tem um problema: " + "; ".join(str(x) for x in ruins[:3]))
    r = _montar(p, linha, projetos.FINAL, renderizar.QUALIDADES[qualidade], avisar, parar)
    avisar("conferir", 0.0)
    achados = conferir(r.arquivo, linha)
    capa(p, linha)
    menor = caminhos.garantir_escrita(p.pasta / COPIA, base_extra=p.pasta)
    menor.unlink(missing_ok=True)  # a de uma edição anterior enganaria
    feita = None
    if ate_mb:
        avisar("copia", 0.0)
        try:
            feita = copia.fazer(r.arquivo, menor, ate_mb, r.segundos, min(linha.largura, linha.altura), parar)
        except ErroMidia as erro:
            achados.append(Achado("aviso", str(erro)))
    creditos = proposta.ler_plano(p).get("creditos") or []
    arquivo_dos_creditos = caminhos.garantir_escrita(p.pasta / CREDITOS, base_extra=p.pasta)
    if creditos:
        caminhos.gravar_atomico(arquivo_dos_creditos, "\n".join(creditos) + "\n", newline="\n")
    else:
        arquivo_dos_creditos.unlink(missing_ok=True)
    entrega = Entrega(r.arquivo, r.segundos, r.volume.lufs, tuple(achados), r.montados, r.guardados, r.tempo, feita)
    relatorio = {
        "feito": datetime.now().astimezone().isoformat(timespec="seconds"), "skill": p.skill, "preset": p.preset, "formato": p.formato,
        "largura": linha.largura, "altura": linha.altura, "fps": linha.fps, "segundos": round(r.segundos, 3), "lufs": r.volume.lufs,
        "pico": r.volume.pico, "certo": entrega.certo, "achados": [asdict(a) for a in achados], "creditos": creditos,
        "qualidade": qualidade, "montagem_s": round(r.tempo, 1), "pedacos": {"montados": r.montados, "aproveitados": r.guardados},
        "bytes": r.arquivo.stat().st_size, "edicao": impressao(linha),
        "copia": {"arquivo": COPIA, "bytes": feita.stat().st_size, "ate_mb": ate_mb} if feita else None,
        "tempos": relogio.tempos()}
    caminhos.gravar_atomico(caminhos.garantir_escrita(p.pasta / RELATORIO, base_extra=p.pasta),
                            json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n", newline="\n")
    if entrega.certo:
        preferencias.lembrar(p, onde)
    avisar("conferir", 1.0)
    return entrega


def pronto(p: projetos.Projeto) -> dict | None:
    """O relatório do vídeo final. `atual` é falso quando a edição mudou depois de exportar."""
    try:
        dados = json.loads((p.pasta / RELATORIO).read_text("utf-8"))
        linha, _ = proposta.atual(p)
    except (OSError, ValueError):
        return None
    if not (p.pasta / projetos.FINAL).is_file():
        return None
    return dados | {"atual": dados.get("edicao") == impressao(linha)}


# --- versões --------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Versao:
    preset: str
    nome: dict
    muda: str  # o que esta versão tem de diferente, dito para a pessoa
    arquivo: Path
    segundos: float


def versoes(
    p: projetos.Projeto, presets: tuple[str, ...] = (), quantas: int = MAXIMO_DE_VERSOES, avisar: Avisar = _nada,
    parar: Callable[[], bool] = lambda: False,
) -> list[Versao]:
    """Até três prévias do mesmo plano, cada uma num preset. O que muda é só o preset: dá para comparar o estilo."""
    skill = registro.achar(p.skill)
    outros = [x.id for x in skill.presets if x.id != p.preset]
    escolhidos = list(dict.fromkeys(presets or [p.preset, *outros]))[:min(quantas, MAXIMO_DE_VERSOES)]
    if len(escolhidos) < 2:
        raise projetos.ErroProjeto("para comparar, escolha dois ou três presets")
    saida = []
    for n, preset in enumerate(escolhidos):
        escolhido = skill.preset(preset)
        # O ajuste que a pessoa fez à mão vale em todas; só o preset muda.
        linha = proposta.com_o_mesmo_plano(projetos.com(p, preset=preset), parar=parar)
        r = _montar(p, linha, f"{VERSOES}/{preset}.mp4", renderizar.PREVIA,
                    lambda etapa, quanto, n=n: avisar(f"versão {n + 1} de {len(escolhidos)}", quanto), parar)
        saida.append(Versao(preset, dict(escolhido.nome), escolhido.descricao["pt"], r.arquivo, r.segundos))
    return saida
