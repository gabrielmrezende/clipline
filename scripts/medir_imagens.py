"""Mede se as fotos encontradas são as certas, nos momentos de referência de tests/dados_imagens/momentos.json.

    python scripts/medir_imagens.py buscar --fluxo antes --pasta <pasta>    busca de verdade e monta as folhas
    python scripts/medir_imagens.py tabela --fluxo antes --pasta <pasta>    a conta, com os vereditos já dados

`antes` é a busca como era em 26/12/2026, congelada aqui: um termo, as 6 primeiras do Wikimedia. As respostas dos
serviços ficam em <pasta>/cache: rodar de novo pergunta só o que faltou. `--espera` diz por quantos segundos insistir
com um serviço ocupado; o que ficar sem resposta não entra na conta, e a tabela diz quantos faltam.

Quem diz se a foto está certa é uma pessoa (ou o agente) olhando as folhas. O veredito de cada foto fica em
tests/dados_imagens/vereditos.json, pelo título, e vale para qualquer fluxo: "certa", "aceitavel", "coisa-errada" ou
"pessoa-errada". Há momentos em que o certo é não ter imagem (`sem_foto_e_certo`). O que
entraria no vídeo fica em <pasta>/escolhas-<fluxo>.json ({"id": número ou null}).
"""

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from esteira import rede, wikimedia  # noqa: E402
from esteira.config import LICENCAS_WIKIMEDIA  # noqa: E402
from esteira.folhas import montar_folha  # noqa: E402
from esteira.pedidos import Momento  # noqa: E402
from esteira.procura import ProcuraConferida, detector_de_rostos  # noqa: E402
from esteira.servicos import Memoria, Ocupado, Prazo, Servicos  # noqa: E402

DADOS = RAIZ / "tests" / "dados_imagens"
RESULTADOS = ("certa", "aceitavel", "coisa-errada", "pessoa-errada", "sem e é certo", "faltou")


def ler_momentos(so: str = "") -> list[dict]:
    todos = json.loads((DADOS / "momentos.json").read_text("utf-8"))["momentos"]
    quais = set(so.split(",")) if so else set()
    return [m for m in todos if not quais or m["id"] in quais]


class Cache:
    """As respostas dos serviços, uma por arquivo, pelo endereço do pedido."""

    def __init__(self, pasta: Path) -> None:
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

    def _arquivo(self, chave: str, extensao: str) -> Path:
        return self.pasta / (hashlib.sha1(chave.encode("utf-8")).hexdigest()[:20] + extensao)

    def consulta(self, nome: str, consultar):
        def com_cache(params: dict) -> dict:
            arquivo = self._arquivo(nome + json.dumps(params, sort_keys=True, ensure_ascii=False), ".json")
            if arquivo.is_file():
                return json.loads(arquivo.read_text("utf-8"))["resposta"]
            resposta = consultar(params)
            registro = {"servico": nome, "params": params, "resposta": resposta}
            arquivo.write_text(json.dumps(registro, ensure_ascii=False), "utf-8")
            return resposta

        return com_cache

    def baixar(self, url: str, destino: Path) -> None:
        arquivo = self._arquivo(url, ".img")
        if not arquivo.is_file():
            rede.baixar_url(url, arquivo)
        Path(destino).write_bytes(arquivo.read_bytes())


def _miniaturas(cache: Cache, candidatas: list, pasta: Path, chave: str) -> list[Path | None]:
    pasta.mkdir(parents=True, exist_ok=True)
    saida: list[Path | None] = []
    for k, c in enumerate(candidatas, 1):
        caminho = pasta / f"{chave}-{k}.jpg"
        try:
            cache.baixar(c.miniatura, caminho)
            saida.append(caminho)
        except Exception as erro:  # uma miniatura que falha não para a medição
            print(f"  miniatura {k} falhou: {erro}")
            saida.append(None)
    return saida


def _candidatas_de_antes(busca: str, consultar) -> list:
    """A regra antiga, sem as correções de depois: nenhum filtro de tipo na busca, e "Attribution" recusada."""
    resposta = consultar(
        {
            "action": "query",
            "generator": "search",
            "gsrsearch": busca,
            "gsrnamespace": 6,
            "gsrlimit": 20,
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 500,
        }
    )
    paginas = sorted(resposta.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
    todas = (wikimedia.candidata_da_pagina(p, LICENCAS_WIKIMEDIA) for p in paginas)
    return [c for c in todas if c and c.licenca.lower() != "attribution"][:6]


def buscar_antes(m: dict, cache: Cache, pasta: Path, meus: Servicos) -> dict:
    candidatas = _candidatas_de_antes(m["antes"]["busca"], cache.consulta("commons", meus.commons))
    minis = _miniaturas(cache, candidatas, pasta / "miniaturas-antes", m["id"])
    montar_folha(f"{m['id']}: {m['antes']['busca']}", candidatas, minis, pasta / "folhas-antes" / f"{m['id']}.jpg")
    return {"candidatas": [asdict(c) for c in candidatas], "motivo": "" if candidatas else "nada encontrado"}


def buscar_conferida(m: dict, cache: Cache, pasta: Path, meus: Servicos) -> dict:
    """`[imagens] busca = "conferida"`, com o que o motor teria respondido no momento (campo `depois`)."""
    pedido = m["depois"]
    momento = Momento(
        0,
        4,
        m["fala"],
        "foto",
        m["id"],
        **{c: pedido[c] for c in ("quem", "o_que", "contexto", "buscas") if c in pedido},
    )
    meus.memoria = Memoria(cache.pasta / "servicos", validade=float("inf"))
    meus.baixar = cache.baixar
    procurar = ProcuraConferida(meus, LICENCAS_WIKIMEDIA, DETECTOR)
    minis = pasta / "miniaturas-conferida"
    minis.mkdir(parents=True, exist_ok=True)
    achado = procurar(momento, m["id"], minis)
    if achado.pendente:
        raise achado.ocupados[0]
    montar_folha(
        f"{m['id']}: {m['fala']}", achado.candidatas, achado.miniaturas, pasta / "folhas-conferida" / f"{m['id']}.jpg"
    )
    quem = achado.identidade
    return {
        "candidatas": [asdict(c) for c in achado.candidatas],
        "motivo": achado.motivo,
        "incompleta": [str(o) for o in achado.ocupados],
        "identidade": f"{quem.nome} ({quem.descricao})" if quem else "",
        "aviso": quem.aviso if quem else "",
    }


DETECTOR = detector_de_rostos()
FLUXOS = {"antes": buscar_antes, "conferida": buscar_conferida}


def buscar(fluxo: str, pasta: Path, so: str = "", espera: float = 60.0) -> int:
    """Procura cada momento sem resultado; devolve quantos ficaram sem resposta."""
    cache, arquivo = Cache(pasta / "cache"), pasta / f"resultado-{fluxo}.json"
    resultados = json.loads(arquivo.read_text("utf-8")) if arquivo.is_file() else {}
    faltam, meus = ler_momentos(so), Servicos(Prazo(espera))
    while faltam:
        ocupados: dict[str, Ocupado] = {}
        for m in faltam:
            try:
                resultados[m["id"]] = FLUXOS[fluxo](m, cache, pasta, meus)
            except Ocupado as erro:
                ocupados[m["id"]] = erro
                continue
            print(
                f"{m['id']}: {len(resultados[m['id']]['candidatas'])} candidatas {resultados[m['id']]['motivo']}",
                flush=True,
            )
            arquivo.write_text(json.dumps(resultados, ensure_ascii=False, indent=1), "utf-8")
        faltam = [m for m in faltam if m["id"] in ocupados]
        if not faltam or not meus.esperar({o.porta for o in ocupados.values()}):
            break
    for m in faltam:
        print(f"{m['id']}: sem resposta ({ocupados[m['id']]})")
    return len(faltam)


def contar(resultados: dict, escolhas: dict, vereditos: dict) -> tuple[dict, dict, list[str]]:
    """(o que entraria no vídeo, a primeira candidata, o que falta julgar): uma contagem por resultado."""
    final, primeira = dict.fromkeys(RESULTADOS, 0), dict.fromkeys(RESULTADOS, 0)
    faltam, sem_e_certo = [], {m["id"] for m in ler_momentos() if m.get("sem_foto_e_certo")}

    def julgar(momento: str, candidatas: list[dict], numero: int | None) -> str | None:
        if not numero or numero > len(candidatas):
            return "sem e é certo" if momento in sem_e_certo else "faltou"
        titulo = candidatas[numero - 1]["titulo"]
        veredito = vereditos.get(momento, {}).get(titulo)
        if veredito is None:
            faltam.append(f"{momento}: {titulo}")
        return veredito

    for momento, r in resultados.items():
        for conta, numero in ((final, escolhas.get(momento)), (primeira, 1)):
            veredito = julgar(momento, r["candidatas"], numero)
            if veredito:
                conta[veredito] += 1
    return final, primeira, sorted(set(faltam))


def tabela(fluxo: str, pasta: Path) -> int:
    resultados = json.loads((pasta / f"resultado-{fluxo}.json").read_text("utf-8"))
    escolhas = json.loads((pasta / f"escolhas-{fluxo}.json").read_text("utf-8"))
    vereditos = json.loads((DADOS / "vereditos.json").read_text("utf-8"))
    final, primeira, faltam = contar(resultados, escolhas, vereditos)
    print(f"{'':24}" + "".join(f"{r:>16}" for r in RESULTADOS))
    for nome, conta in (("no vídeo", final), ("a primeira da busca", primeira)):
        print(f"{nome:24}" + "".join(f"{conta[r]:>16}" for r in RESULTADOS))
    julgados = sum(final.values())
    boas = final["certa"] + final["aceitavel"] + final["sem e é certo"]
    print(
        f"certas ou aceitáveis, contando o não ter imagem quando é o certo: {boas} de {julgados} "
        f"({boas / max(1, julgados):.0%})"
    )
    sem_resposta = [m["id"] for m in ler_momentos() if m["id"] not in resultados]
    if sem_resposta:
        print(f"momentos sem resposta dos serviços, fora da conta: {len(sem_resposta)} ({', '.join(sem_resposta)})")
    for linha in faltam:
        print(f"sem veredito: {linha}")
    return 1 if faltam else 0


def principal(argumentos: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("acao", choices=("buscar", "tabela"))
    p.add_argument("--fluxo", choices=tuple(FLUXOS), required=True)
    p.add_argument("--pasta", type=Path, required=True, help="onde ficam o cache, as folhas e os resultados")
    p.add_argument("--so", default="", help="só estes momentos, separados por vírgula")
    p.add_argument("--espera", type=float, default=60.0, help="por quantos segundos insistir com um serviço ocupado")
    args = p.parse_args(argumentos)
    args.pasta.mkdir(parents=True, exist_ok=True)
    if args.acao == "tabela":
        return tabela(args.fluxo, args.pasta)
    return 1 if buscar(args.fluxo, args.pasta, args.so, args.espera) else 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
