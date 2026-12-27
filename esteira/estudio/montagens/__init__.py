"""Como cada tipo de vídeo é montado. Uma montagem recebe o material medido e os ajustes, e devolve a timeline.

Cada módulo desta pasta tem quatro funções, e nada mais é preciso para uma montagem nova:

- `perguntar(c) -> str`: o que o agente precisa decidir, com o formato da resposta. Vazio: não precisa de agente.
- `conferir(plano, c) -> list[str]`: o que está errado na resposta dele. A resposta só vale com a lista vazia.
- `sem_agente(c) -> dict`: o mesmo plano, por regras simples, para quem não tem agente.
- `montar(c, plano) -> Linha`: o plano vira timeline. É sempre a mesma para a mesma entrada.

Uma quinta é opcional: `imagens(c) -> list[Path]`, as folhas de imagem que vão junto com a pergunta, gravadas na pasta do
projeto, para quando o agente precisa ver o material para decidir.
"""

import importlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import ModuleType

from esteira.estudio.analise import Analise
from esteira.estudio.linha import FORMATOS, Linha
from esteira.estudio.projeto import Material, Projeto
from esteira.estudio.quadros import Medidas
from esteira.estudio.registro import Skill


@dataclass(frozen=True)
class Visto:
    """Um arquivo da pessoa, já medido."""

    material: Material
    medidas: Medidas | None = None  # None: é texto
    analise: Analise = Analise()
    texto: str = ""

    @property
    def arquivo(self) -> str:
        return self.material.arquivo

    @property
    def duracao(self) -> float:
        return self.medidas.duracao if self.medidas else 0.0

    @property
    def video(self) -> bool:
        return self.material.tipo == "video"


@dataclass
class Contexto:
    projeto: Projeto
    skill: Skill
    ajustes: Mapping[str, object]
    materiais: tuple[Visto, ...]
    fps: int = 30
    idioma: str = "pt"
    avisos: list[str] = field(default_factory=list)  # o que a pessoa precisa saber sobre a proposta
    creditos: list[str] = field(default_factory=list)  # música e fotos: vão para a descrição

    @property
    def tamanho(self) -> tuple[int, int]:
        return FORMATOS[self.projeto.formato]

    @property
    def orientacao(self) -> str:
        largura, altura = self.tamanho
        return "em pé" if largura < altura * 0.9 else "deitado" if largura > altura * 1.1 else "quadrado"

    def do_papel(self, papel: str) -> list[Visto]:
        return [m for m in self.materiais if m.material.papel == papel]

    def q(self, segundos: float) -> int:
        return round(segundos * self.fps)

    def __getitem__(self, ajuste: str):
        return self.ajustes[ajuste]

    def linha(self, trilhas, duracao: int, fundo: str = "") -> Linha:
        from esteira.estudio.montagens import extras

        trilhas = extras.aplicar(self, trilhas)
        largura, altura = self.tamanho
        return Linha(
            largura=largura, altura=altura, fps=self.fps, duracao=duracao, fundo=fundo or Linha.fundo,
            fonte=str(self.ajustes.get("fonte") or ""),
            trilhas=tuple(trilhas), skill=self.skill.id, preset=self.projeto.preset,
            notas=tuple(dict.fromkeys([*self.avisos, *self.creditos])))


def achar(nome: str) -> ModuleType:
    if not re.fullmatch(r"[a-z_]{2,30}", nome):
        raise ValueError(f"montagem desconhecida: {nome}")
    try:
        return importlib.import_module(f"{__name__}.{nome}")
    except ModuleNotFoundError as erro:
        if erro.name != f"{__name__}.{nome}":
            raise
        raise ValueError(f"montagem desconhecida: {nome}") from None
