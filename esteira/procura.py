"""A procura das fotos de cada momento de um corte.

Um serviço ocupado nunca derruba o corte: os momentos são procurados em rodadas, o que esbarrou num serviço ocupado
volta para o fim da fila, e o que não der dentro do prazo fica `pendente`, para a próxima vez que o `fazer` rodar.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from esteira import wikimedia
from esteira.pedidos import Momento
from esteira.servicos import Ocupado, Servicos
from esteira.wikimedia import Candidata, Consulta

Baixar = Callable[[str, Path], None]


@dataclass
class Achado:
    candidatas: list[Candidata] = field(default_factory=list)
    miniaturas: list[Path | None] = field(default_factory=list)  # paralela a candidatas
    ocupados: list[Ocupado] = field(default_factory=list)  # quem não respondeu: a procura ficou incompleta
    motivo: str = ""  # por que não há candidata, quando todos responderam

    @property
    def pendente(self) -> str:
        """Por que a procura fica para depois; vazio se já dá para decidir com o que veio."""
        return str(self.ocupados[0]) if self.ocupados and not self.candidatas else ""


def baixar_miniaturas(candidatas: list[Candidata], baixar: Baixar, pasta: Path, prefixo: str) -> Achado:
    """Só ficam as candidatas com miniatura: quem escolhe olha a imagem, não o título."""
    achado = Achado()
    for i, c in enumerate(candidatas, 1):
        caminho = Path(pasta) / f"{prefixo}-{i}.jpg"
        try:
            baixar(c.miniatura, caminho)
        except Ocupado as erro:
            achado.ocupados.append(erro)
        except Exception:  # fronteira de um item: a miniatura que falha não tira as outras
            continue
        else:
            achado.candidatas.append(c)
            achado.miniaturas.append(caminho)
    if candidatas and not achado.candidatas and not achado.ocupados:
        achado.ocupados.append(Ocupado("o servidor de fotos", "não entregou as miniaturas"))
    return achado


def procurar_pelo_texto(m: Momento, prefixo: str, consultar: Consulta, baixar: Baixar, pasta: Path) -> Achado:
    """A busca simples: o termo do momento no Wikimedia Commons, na ordem em que ele responde."""
    try:
        candidatas = wikimedia.buscar_candidatas(m.busca, consultar)
    except Ocupado as erro:
        return Achado(ocupados=[erro])
    except (OSError, ValueError) as erro:  # sem resposta não dá para dizer que a foto não existe
        return Achado(ocupados=[Ocupado("o Wikimedia", f"não respondeu direito ({erro})")])
    return baixar_miniaturas(candidatas, baixar, pasta, prefixo) if candidatas else Achado(motivo="nenhuma foto livre encontrada")


def em_rodadas(posicoes: list[int], procurar: Callable[[int], Achado], servicos: Servicos | None) -> dict[int, Achado]:
    """Procura cada momento; os que ficaram pendentes voltam quando a porta que os barrou abrir, se couber no prazo."""
    achados: dict[int, Achado] = {}
    faltam = list(posicoes)
    while faltam:
        achados.update({p: procurar(p) for p in faltam})
        faltam = [p for p in faltam if achados[p].pendente]
        portas = {o.porta for p in faltam for o in achados[p].ocupados if o.porta}
        if servicos is None or not portas or not servicos.esperar(portas):
            break
    return achados
