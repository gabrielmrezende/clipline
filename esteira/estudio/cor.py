"""Os tratamentos de cor do Estúdio. Cada um é uma conta sobre a imagem; para o vídeo, a mesma conta vira uma tabela
(`.cube`) que o ffmpeg aplica, então foto e vídeo saem com a mesma cor."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

LADO_DA_TABELA = 33
_LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


@dataclass(frozen=True)
class Tratamento:
    nome: str
    descricao: str
    contraste: float = 0.0
    saturacao: float = 1.0
    sombras: tuple[float, float, float] = (0.0, 0.0, 0.0)  # cor somada às partes escuras (vermelho, verde, azul)
    luzes: tuple[float, float, float] = (0.0, 0.0, 0.0)  # e às claras
    preto: float = 0.0  # o preto sobe até aqui: o ar de filme antigo
    claro: float = 0.0
    vinheta: float = 0.0
    grao: float = 0.0


TRATAMENTOS = {t.nome: t for t in (
    Tratamento("natural", "um pouco mais de contraste e cor", 0.10, 1.06),
    Tratamento("cinema", "sombras azuladas e pele quente", 0.20, 0.96, (-0.030, 0.004, 0.034), (0.040, 0.012, -0.034), 0.012,
               vinheta=0.22, grao=0.012),
    Tratamento("quente", "luz de fim de tarde", 0.10, 1.05, (0.012, 0.0, -0.010), (0.050, 0.018, -0.040), vinheta=0.12),
    Tratamento("frio", "luz fria e limpa", 0.12, 0.92, (-0.014, 0.0, 0.030), (-0.022, 0.004, 0.030), vinheta=0.12),
    Tratamento("vibrante", "cores fortes, para produto e viagem", 0.13, 1.45),
    Tratamento("claro", "fundo limpo e luminoso", 0.04, 1.03, claro=0.08),
    Tratamento("filme", "desbotado, com o preto lavado", -0.04, 0.80, (0.010, 0.006, 0.020), (0.030, 0.018, -0.020), 0.055,
               vinheta=0.18, grao=0.028),
    Tratamento("noite", "escuro e azul, para suspense", 0.22, 0.70, (-0.020, -0.004, 0.044), (-0.020, 0.0, 0.020), claro=-0.10,
               vinheta=0.34, grao=0.016),
    Tratamento("preto_e_branco", "sem cor, com contraste", 0.24, 0.0, vinheta=0.20, grao=0.020),
)}


def _realce(rgb: np.ndarray, saturacao: float) -> np.ndarray:
    """Quanto afastar cada cor do cinza. Acima de 1, a cor que já é forte ganha pouco, e o tom de pele quase nada:
    o rosto de ninguém fica vermelho porque o produto precisava de cor."""
    if saturacao <= 1:
        return np.float32(saturacao)
    maior, menor = rgb.max(axis=-1), rgb.min(axis=-1)
    faixa = np.maximum(maior - menor, 1e-4)
    vermelho, verde, azul = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    matiz = np.where(vermelho >= maior, 60 * (verde - azul) / faixa, 180.0)  # só importa entre o vermelho e o amarelo
    pele = np.clip(1 - np.abs(matiz - 20) / 28, 0, 1)
    ganho = (saturacao - 1) * (1 - 0.7 * faixa / np.maximum(maior, 1e-4)) * (1 - 0.85 * np.minimum(1, pele * 1.6))
    return (1 + ganho)[..., None].astype(np.float32)


def tratar(rgb: np.ndarray, nome: str, forca: float = 1.0) -> np.ndarray:
    """`rgb` de 0 a 1 (float32). Força 0 devolve a imagem igual."""
    if not nome or forca <= 0:
        return rgb
    t = TRATAMENTOS[nome]
    luma = (rgb @ _LUMA)[..., None]
    cor = luma + (rgb - luma) * _realce(rgb, t.saturacao)
    if t.contraste:
        curva = cor * cor * (3 - 2 * cor)  # a curva em S segura as pontas: nada estoura
        # O contraste é da luz, e não de cada canal: em cada canal, ele também empurraria a cor da pele.
        forca_da_curva = np.float32(t.contraste * 2.2)
        por_canal = np.where((cor > 0) & (cor < 1), curva, cor) - cor
        da_luz = luma * luma * (3 - 2 * luma) - luma
        cor = cor + (0.35 * por_canal + 0.65 * da_luz) * forca_da_curva
    escuro, claro = (1 - luma) ** 2, luma ** 1.5
    cor = cor + escuro * np.float32(t.sombras) + claro * np.float32(t.luzes)
    if t.claro:
        cor = cor + t.claro * (4 * luma * (1 - luma)) + (t.claro * 0.4 if t.claro > 0 else 0)
    if t.preto:
        cor = t.preto + cor * (1 - t.preto)
    return np.clip(rgb + (cor - rgb) * forca, 0, 1).astype(np.float32)


def tabela(nome: str, forca: float = 1.0) -> str:
    """O texto do arquivo .cube, com o vermelho variando mais rápido, como o formato pede."""
    eixo = np.linspace(0, 1, LADO_DA_TABELA, dtype=np.float32)
    azul, verde, vermelho = np.meshgrid(eixo, eixo, eixo, indexing="ij")
    cores = tratar(np.stack([vermelho, verde, azul], axis=-1).reshape(-1, 3), nome, forca)
    return f"LUT_3D_SIZE {LADO_DA_TABELA}\n" + "\n".join("%.5f %.5f %.5f" % tuple(c) for c in cores) + "\n"


def arquivo_da_tabela(nome: str, forca: float, pasta: Path) -> str:
    """Grava a tabela em `pasta` (uma vez) e devolve só o nome: o ffmpeg roda dentro dela, e o caminho do Windows, com
    dois-pontos, não precisa entrar no filtro."""
    arquivo = Path(pasta) / f"cor-{nome}-{round(forca * 100):03d}.cube"
    if not arquivo.is_file():
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        provisorio = arquivo.with_suffix(f".{id(arquivo)}.tmp")
        provisorio.write_text(tabela(nome, forca), "ascii")
        provisorio.replace(arquivo)
    return arquivo.name


def vinheta(largura: int, altura: int, forca: float) -> np.ndarray:
    """Máscara de 0 a 255 que escurece os cantos, para multiplicar pela imagem."""
    y, x = np.ogrid[-1:1:altura * 1j, -1:1:largura * 1j]
    distancia = np.clip((x * x + y * y) / 2, 0, 1)
    return np.round(255 * (1 - forca * distancia ** 1.2)).astype(np.uint8)
