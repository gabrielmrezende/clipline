"""A busca conferida contra um servidor de mentira com a busca em texto ocupada para sempre, como aconteceu de verdade."""

import dataclasses
import io

import numpy as np
import pytest
from PIL import Image

from esteira import acervos, config, fluxo_imagens, identidade, servicos
from esteira.fluxo_imagens import buscar_episodio
from esteira.pedidos import Momento, ler_pedidos
from tests import auxiliares_fotos
from tests.auxiliares_fotos import OCUPADA, pagina, servidor_de_fotos
from tests.auxiliares_identidade import responder
from tests.test_fluxo_imagens import _episodio
from tests.test_servicos import rapido  # noqa: F401 (as esperas em décimos de segundo)

UM_ROSTO = ((180.0, 60.0, 90.0, 120.0), 0.9, [])


@pytest.fixture(autouse=True)
def conferida(monkeypatch):
    ajustes = dataclasses.replace(config.Config(), imagens_busca="conferida", imagens_recorte="assunto")
    monkeypatch.setattr(config, "atual", lambda: ajustes)
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: lambda quadro: [UM_ROSTO])
    monkeypatch.setattr(identidade, "WIKIPEDIAS", [dataclasses.replace(w, intervalo=0.0) for w in servicos.WIKIPEDIAS])
    for modulo in (identidade, acervos):
        monkeypatch.setattr(modulo, "WIKIDATA", dataclasses.replace(servicos.WIKIDATA, intervalo=0.0))
    monkeypatch.setattr(acervos, "NASA", dataclasses.replace(servicos.NASA, intervalo=0.0))
    feitas = []

    def foto(*_):
        """Cada miniatura é uma cena diferente; a mesma cor em todas viraria "repetida"."""
        feitas.append(1)
        cena = np.random.default_rng(len(feitas)).integers(20, 230, (6, 8, 3), dtype=np.uint8)
        saida = io.BytesIO()
        Image.fromarray(cena).resize((500, 320), Image.Resampling.BICUBIC).save(saida, "JPEG", quality=92)
        return saida.getvalue()

    monkeypatch.setattr(auxiliares_fotos, "foto_jpeg", foto)


def _momento(**extra):
    return Momento(10.0, 13.0, "fala", "foto", "Momento", **extra)


def _regra(servidor, texto=OCUPADA, categorias=None, quebrar=()):
    """Wikidata e Wikipédia gravados; no Commons, a categoria e a imagem principal respondem, e o texto não."""
    def regra(p, vez):
        def paginas(*nomes, **info):
            return {"query": {"pages": [pagina(servidor[0].url, n, i, **info) for i, n in enumerate(nomes, 1)]}}

        if "q" in p:
            return {"collection": {"items": []}}
        if p.get("generator") == "search":
            return {"query": {"pages": []}} if "haswbstatement" in p["gsrsearch"] else texto
        if p.get("generator") == "categorymembers":
            nome = p["gcmtitle"].split(":", 1)[1]
            return paginas(f"{nome} em 2024", "Evento com Beltrano da Silva", f"{nome} logo")
        if p.get("srnamespace") == "14":
            return {"query": {"search": [{"title": f"Category:{c}"} for c in categorias or []]}}
        if p["action"] == "wbgetentities" and p["ids"].startswith("M"):
            return {"entities": {}}
        if p["action"] == "query" and "titles" in p and p.get("prop") != "pageprops":
            return paginas(p["titles"].removeprefix("File:").removesuffix(".jpg"))
        return responder(p)
    return regra


def _buscar(tmp_path, momentos, prazo=3.0, **opcoes):
    ep, corte = _episodio(tmp_path, momentos)
    servidor = []
    with servidor_de_fotos(lambda p, vez: _regra(servidor, **opcoes)(p, vez)) as s:
        servidor.append(s)
        resultado = buscar_episodio(ep, None, [], servicos=s.servicos(prazo))[1]
        return resultado, ler_pedidos(corte / "trabalho"), corte, s


def test_busca_ocupada_para_sempre_e_a_pessoa_ainda_tem_foto(tmp_path):
    _, [m], corte, s = _buscar(tmp_path, [_momento(quem="João Campos", contexto="prefeito do Recife, PSB")])
    assert len(m.candidatas) == 2 and all(c["prova"] for c in m.candidatas)
    assert "Beltrano" not in " ".join(c["titulo"] for c in m.candidatas)
    assert m.identidade.startswith("João Campos (") and "Recife" in m.identidade and not m.pendente
    assert not any(p.get("generator") == "search" and "haswbstatement" not in p["gsrsearch"] for p in s.pedidos)
    assert m.candidatas[0]["rostos"] == [[0.36, 0.1875, 0.18, 0.375]]
    assert (corte / "trabalho" / "candidatas" / "miniaturas" / "01-1-1.jpg").is_file()


def test_nome_errado_na_transcricao_vira_o_certo_com_aviso(tmp_path):
    resultado, [m], *_ = _buscar(tmp_path, [_momento(quem="Chell Lindgren", contexto="NASA astronaut")])
    assert "Kjell Lindgren" in m.identidade and "Chell Lindgren" in m.aviso and m.aviso in resultado
    assert m.candidatas and all("Kjell" in c["prova"] for c in m.candidatas)


def test_xara_sem_prova_fica_sem_foto_e_diz_por_que(tmp_path):
    resultado, [m], *_ = _buscar(tmp_path, [_momento(quem="Marcos Pereira", contexto="vereador de Campinas")])
    assert m.candidatas == [] and not m.pendente  # não é para tentar de novo: não existe confirmação
    assert m.motivo.startswith("sem imagem: ") and "Marcos Pereira" in m.motivo and "sem candidata" in resultado


def test_coisa_sem_verbete_vem_das_categorias_parecidas(tmp_path):
    momento = _momento(buscas=["plataforma de petróleo"])
    _, [m], *_ = _buscar(tmp_path, [momento], categorias=["Oil platforms"])
    assert [c["titulo"] for c in m.candidatas][0] == "File:Oil platforms em 2024.jpg"
    assert "ocupado" in m.faltou and not m.pendente  # deu para escolher, mas a procura ficou incompleta


def test_nada_respondeu_fica_para_depois_e_nao_sem_imagem(tmp_path):
    _, [m], *_ = _buscar(tmp_path, [_momento(buscas=["buraco na rua"])], prazo=1.5)
    assert m.pendente.startswith("o Wikimedia") and not m.motivo and not m.descartar


def test_sem_o_detector_so_vale_a_imagem_principal(tmp_path, monkeypatch):
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: None)
    _, [m], *_ = _buscar(tmp_path, [_momento(quem="João Campos", contexto="prefeito do Recife, PSB")])
    assert [c["fonte"] for c in m.candidatas] == ["principal"]


def test_foto_de_grupo_nao_serve_para_uma_pessoa(tmp_path, monkeypatch):
    outro = ((20.0, 60.0, 88.0, 118.0), 0.9, [])
    monkeypatch.setattr(fluxo_imagens, "detector_de_rostos", lambda: lambda quadro: [UM_ROSTO, outro])
    _, [m], *_ = _buscar(tmp_path, [_momento(quem="João Campos", contexto="prefeito do Recife, PSB")])
    assert m.candidatas == [] and "mostra só João Campos" in m.motivo


def test_termo_escrito_no_painel_que_e_nome_de_gente_segue_a_regra_de_pessoa(tmp_path):
    _, [m], *_ = _buscar(tmp_path, [_momento(busca="Reid Wiseman")])
    assert "Wiseman" in m.identidade and m.candidatas and all(c["prova"] for c in m.candidatas)
