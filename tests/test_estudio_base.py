"""A base do Estúdio: a timeline, a conferência, as mudanças da pessoa e o registro das Skills. Sem ffmpeg."""

import json
from dataclasses import replace

import numpy as np
import pytest

from esteira.estudio import operacoes, registro
from esteira.estudio.conferir_linha import conferir, erros
from esteira.estudio.linha import (
    Caixa, ErroLinha, Linha, Movimento, PalavraNaTela, Som, Texto, Transicao, Trilha, Visual, de_dict, gravar, ler, para_json)
from esteira.estudio.movimento import foco_no_quadro, olhar
from esteira.estudio.operacoes import ErroMudanca, Historico, Mudanca, aplicar, tirar_trecho


def _linha() -> Linha:
    return Linha(duracao=300, trilhas=(
        Trilha("v", "visual", "principal", (
            Visual("a", 0, 100, arquivo="midias/a.mp4", entrada_us=2_000_000, foco=((0, 0.2, 0.5), (100, 0.8, 0.5))),
            Visual("b", 100, 200, arquivo="midias/b.mp4", entrada=Transicao("fusao", 10), movimento=Movimento("aproximar", 0.1)),
        )),
        Trilha("t", "texto", "legenda", (
            Texto("t1", 10, 60, texto="um dois três", palavras=(
                PalavraNaTela("um", 0, 20), PalavraNaTela("dois", 20, 40), PalavraNaTela("três", 40, 60))),
        )),
        Trilha("m", "som", "musica", (Som("m1", 0, 300, arquivo="midias/m.mp3", abaixa_na_fala=10, desce=30),)),
    ))


def test_a_linha_vai_e_volta_do_arquivo_sem_perder_nada(tmp_path):
    gravar(_linha(), tmp_path / "linha.json")
    assert ler(tmp_path / "linha.json") == _linha()
    assert para_json(ler(tmp_path / "linha.json")) == para_json(_linha())


@pytest.mark.parametrize(("caminho", "valor", "aviso"), [
    (("trilhas", 0, "itens", 0, "duracao"), 0, "duracao"),
    (("trilhas", 0, "itens", 0, "duracao"), 1.5, "duracao"),
    (("trilhas", 0, "itens", 0, "caixa"), {"x": 0, "y": 0, "w": 0, "h": 1}, "caixa"),
    (("trilhas", 0, "itens", 1, "movimento"), {"tipo": "girar"}, "movimento"),
    (("trilhas", 1, "itens", 0, "modo"), "piscar", "modo"),
    (("trilhas", 0, "itens", 0, "id"), "b", "b"),
    (("fps",), 31, "fps"),
    (("inventado",), 1, "inventado"),
])
def test_linha_errada_diz_o_campo(caminho, valor, aviso):
    dados = json.loads(para_json(_linha()))
    alvo = dados
    for parte in caminho[:-1]:
        alvo = alvo[parte]
    alvo[caminho[-1]] = valor
    with pytest.raises(ErroLinha, match=aviso):
        de_dict(dados)


def test_conferir_acha_arquivo_que_falta_trecho_alem_do_fim_e_pasta_de_fora(tmp_path):
    (tmp_path / "midias").mkdir()
    for nome in ("a.mp4", "b.mp4", "m.mp3"):
        (tmp_path / "midias" / nome).write_bytes(b"x")
    boa = conferir(_linha(), tmp_path, {"midias/a.mp4": 60, "midias/b.mp4": 60, "midias/m.mp3": 60})
    assert erros(boa) == []
    curta = erros(conferir(_linha(), tmp_path, {"midias/a.mp4": 3, "midias/b.mp4": 60, "midias/m.mp3": 60}))
    assert [p.item for p in curta] == ["a"]
    (tmp_path / "midias" / "b.mp4").unlink()
    assert [p.item for p in erros(conferir(_linha(), tmp_path, {}))] == ["b"]
    fora = _linha().com_trilha(Trilha("x", "visual", "apoio", (Visual("x1", 0, 10, arquivo="../segredo.png"),)))
    assert any(p.item == "x1" and "pasta do projeto" in p.mensagem for p in erros(conferir(fora, tmp_path, {})))


# --- as mudanças da pessoa ---


def test_mudar_um_item_guarda_so_o_que_mudou_e_marca_a_pessoa():
    nova = aplicar(_linha(), Mudanca("mudar", "b", campos={"movimento.forca": 0.3, "caixa": {"x": 0, "y": 0, "w": 0.5, "h": 0.5}}))
    _, b = nova.achar("b")
    assert (b.movimento, b.caixa, b.quem) == (Movimento("aproximar", 0.3), Caixa(0, 0, 0.5, 0.5), "pessoa")
    assert b.entrada == Transicao("fusao", 10)
    with pytest.raises(ErroMudanca, match="cor_de_burro"):
        aplicar(_linha(), Mudanca("mudar", "b", campos={"cor_de_burro": 1}))
    with pytest.raises(ErroMudanca, match="não existe"):
        aplicar(_linha(), Mudanca("mudar", "zz", campos={"opacidade": 1}))


def test_corrigir_uma_palavra_nao_perde_o_tempo_das_outras():
    _, t = aplicar(_linha(), Mudanca("mudar", "t1", campos={"texto": "um DOIS três"})).achar("t1")
    assert [(p.texto, p.quadro) for p in t.palavras] == [("um", 0), ("DOIS", 20), ("três", 40)]
    _, t = aplicar(_linha(), Mudanca("mudar", "t1", campos={"texto": "um dois e meio três"})).achar("t1")
    assert [p.texto for p in t.palavras] == ["um", "dois", "e", "meio", "três"]
    assert [p.quadro for p in t.palavras] == sorted(p.quadro for p in t.palavras)
    assert (t.palavras[0].quadro, t.palavras[-1].quadro) == (0, 40)


def test_tirar_um_trecho_fecha_o_espaco_e_a_fala_continua_do_ponto_certo():
    nova = tirar_trecho(_linha(), 40, 70)
    assert nova.duracao == 270
    principal = nova.trilhas[0].itens
    assert [(i.inicio, i.fim) for i in principal] == [(0, 40), (40, 70), (70, 270)]
    # O quadro 70 da gravação é 2 s de entrada + 70 quadros.
    assert principal[1].entrada_us == 2_000_000 + round(70 / 30 * 1_000_000)
    a = _linha().trilhas[0].itens[0]
    for quadro in (0, 15, 29):  # a câmera segue de onde estava
        assert foco_no_quadro(principal[1].foco, quadro) == foco_no_quadro(a.foco, quadro + 70)
    legenda = nova.trilhas[1].itens
    assert " ".join(p.texto for i in legenda for p in i.palavras) == "um dois"  # "três" começa no quadro 50 e sai
    musica = nova.trilhas[2].itens
    assert [(i.inicio, i.fim, i.entrada_us) for i in musica] == [(0, 270, 0)]  # a música não pula
    with pytest.raises(ErroMudanca, match="vídeo inteiro"):
        tirar_trecho(_linha(), 0, 300)


def test_dividir_nao_muda_nada_na_imagem():
    inteiro = _linha().trilhas[0].itens[1]
    partes = aplicar(_linha(), Mudanca("dividir", "b", quadro=80)).trilhas[0].itens[1:]
    for quadro in (0, 79, 80, 81, 199):
        parte = next(p for p in partes if p.inicio <= 100 + quadro < p.fim)
        assert olhar(parte.movimento, 100 + quadro - parte.inicio, parte.duracao) == olhar(inteiro.movimento, quadro, inteiro.duracao)


def test_dividir_e_desfazer_e_refazer():
    proposta, historico = _linha(), Historico()
    atual = historico.fazer(proposta, Mudanca("dividir", "a", quadro=30))
    assert [i.id for i in atual.trilhas[0].itens] == ["a", "a~30", "b"]
    atual = historico.fazer(atual, Mudanca("mudar", "a~30", campos={"opacidade": 0.5}))
    assert historico.sobre(proposta) == (atual, [])
    assert historico.desfazer() and historico.desfazer() and not historico.desfazer()
    assert historico.sobre(proposta)[0] == proposta
    assert historico.refazer()
    assert [i.id for i in historico.sobre(proposta)[0].trilhas[0].itens] == ["a", "a~30", "b"]
    historico.fazer(historico.sobre(proposta)[0], Mudanca("tirar", "t1"))
    assert not historico.refazer()  # mudança nova encerra o que estava desfeito


def test_o_corte_da_pessoa_e_achado_pela_gravacao_numa_proposta_nova():
    historico = Historico()
    historico.fazer(_linha(), Mudanca("tirar_trecho", de=40, ate=70))
    # A proposta nova começa 20 quadros depois na mesma gravação: o corte anda junto.
    a, b = _linha().trilhas[0].itens
    outra = _linha().com_trilha(replace(_linha().trilhas[0], itens=(
        replace(a, duracao=80, entrada_us=a.entrada_us + round(20 / 30 * 1_000_000), foco=((0, 0.5, 0.5),)),
        replace(b, inicio=80, duracao=220))))
    nova, perdidas = historico.sobre(outra)
    assert perdidas == []
    assert [(i.inicio, i.fim) for i in nova.trilhas[0].itens] == [(0, 20), (20, 50), (50, 270)]


def test_numa_proposta_refeita_a_mudanca_vai_para_o_mesmo_trecho_e_nao_para_o_mesmo_numero():
    historico = Historico()
    historico.fazer(_linha(), Mudanca("mudar", "t1", campos={"estilo": "caixa"}))
    velho = _linha().trilhas[1].itens[0]
    outra = _linha().com_trilha(Trilha("t", "texto", "legenda", (
        Texto("t1", 0, 9, texto="frase nova"), replace(velho, id="t2"))))
    nova, perdidas = historico.sobre(outra)
    assert perdidas == []
    assert nova.achar("t1")[1].estilo == "impacto" and nova.achar("t2")[1].estilo == "caixa"


def test_mudanca_que_nao_cabe_mais_e_contada_e_continua_guardada(tmp_path):
    historico = Historico()
    historico.fazer(_linha(), Mudanca("mudar", "t1", campos={"estilo": "caixa"}))
    sem_texto = _linha().com_trilha(Trilha("t", "texto", "legenda", ()))
    nova, perdidas = historico.sobre(sem_texto)
    assert nova == sem_texto and len(perdidas) == 1 and "um dois três" in perdidas[0]
    operacoes.gravar(historico, tmp_path / "mudancas.json")
    assert operacoes.ler(tmp_path / "mudancas.json").feitas == historico.feitas
    assert operacoes.ler(tmp_path / "nada.json").feitas == []


@pytest.mark.parametrize("pedido", [
    {"faz": "apagar_tudo"}, {"faz": "mudar", "id": "a", "extra": 1}, {"faz": "tirar_trecho", "de": -1, "ate": 5},
    {"faz": "mudar", "id": "a", "campos": [1]}, ["mudar"],
])
def test_pedido_torto_do_painel_ou_do_agente_e_recusado(pedido):
    with pytest.raises(ErroMudanca):
        operacoes.de_pedido(pedido)


# --- o registro das Skills ---

COMUNS = """
[parametros.ritmo]
tipo = "numero"
minimo = 0.5
maximo = 6
padrao = 2.5
nome = { pt = "Ritmo", en = "Pace" }
"""
SKILL = """
id = "exemplo"
nome = { pt = "Exemplo", en = "Example" }
descricao = { pt = "Uma", en = "One" }
resultado = { pt = "Sai", en = "Out" }
categoria = "texto"
montagem = "fala"
formatos = ["9:16", "1:1"]
comuns = ["ritmo"]
[[entradas]]
papel = "principal"
tipos = ["video"]
nome = { pt = "Vídeo", en = "Video" }
[parametros.cor]
tipo = "cor"
padrao = "#ffe500"
nome = { pt = "Cor", en = "Color" }
[presets.calmo]
nome = { pt = "Calmo", en = "Calm" }
descricao = { pt = "Devagar", en = "Slow" }
valores = { ritmo = 5 }
[presets.rapido]
nome = { pt = "Rápido", en = "Fast" }
descricao = { pt = "Depressa", en = "Quick" }
valores = { ritmo = 1 }
"""


def _pasta(tmp_path, texto=SKILL):
    (tmp_path / "exemplo").mkdir()
    (tmp_path / "comuns.toml").write_text(COMUNS, "utf-8")
    (tmp_path / "exemplo" / "skill.toml").write_text(texto, "utf-8")
    return tmp_path


def test_skill_nova_e_so_uma_pasta_e_o_pedido_da_pessoa_vence_o_preset(tmp_path):
    skill = registro.achar("exemplo", _pasta(tmp_path))
    assert skill.ajustes() == {"ritmo": 5, "cor": "#ffe500"}
    assert skill.ajustes("rapido", {"cor": "#00aaff"}) == {"ritmo": 1, "cor": "#00AAFF"}
    for ruim in ({"ritmo": 90}, {"ritmo": "x"}, {"cor": "azul"}, {"nada": 1}):
        with pytest.raises(registro.ErroSkill):
            skill.ajustes("", ruim)
    with pytest.raises(registro.ErroSkill, match="não existe a Skill"):
        registro.achar("outra", tmp_path)


def test_skill_que_e_uma_porta_para_os_cortes_nao_vira_projeto(tmp_path, monkeypatch):
    from esteira.estudio import projeto as projetos

    raiz = _pasta(tmp_path)
    arquivo = raiz / "exemplo" / "skill.toml"
    arquivo.write_text(arquivo.read_text("utf-8").replace('montagem = "fala"', 'porta = "cortes"'), "utf-8")
    porta = registro.ler_skill(arquivo.parent)
    assert porta.porta == "cortes"
    monkeypatch.setattr(registro, "achar", lambda nome: porta)
    with pytest.raises(projetos.ErroProjeto, match="clipline fazer"):
        projetos.criar("exemplo", onde=tmp_path / "estudio")
    assert not (tmp_path / "estudio").exists()


@pytest.mark.parametrize(("de", "para", "campo"), [
    ('categoria = "texto"', 'categoria = "x"', "categoria"),
    ('formatos = ["9:16", "1:1"]', 'formatos = ["9:17"]', "formatos"),
    ("valores = { ritmo = 1 }", "valores = { ritmo = 100 }", "ritmo"),
    ("valores = { ritmo = 1 }", "valores = { outro = 1 }", "outro"),
    ('comuns = ["ritmo"]', 'comuns = ["zum"]', "zum"),
    ('nome = { pt = "Cor", en = "Color" }', 'nome = { pt = "Cor" }', "cor.nome"),
    ('id = "exemplo"', 'id = "outro"', "id"),
    ('tipos = ["video"]', 'tipos = ["holograma"]', "tipos"),
])
def test_erro_no_arquivo_da_skill_diz_o_campo(tmp_path, de, para, campo):
    assert de in SKILL
    with pytest.raises(registro.ErroSkill, match=campo):
        registro.ler_skill(_pasta(tmp_path, SKILL.replace(de, para, 1)) / "exemplo")


def test_a_cor_vibrante_realca_o_produto_e_poupa_a_pele():
    from esteira.estudio.cor import tratar

    def forca(cor):
        return max(cor) - min(cor)

    pele, azul = np.float32([[0.78, 0.57, 0.46]]), np.float32([[0.30, 0.42, 0.60]])
    ganho_da_pele = forca(tratar(pele, "vibrante")[0]) / forca(pele[0])
    ganho_do_azul = forca(tratar(azul, "vibrante")[0]) / forca(azul[0])
    assert ganho_da_pele < 1.12 < 1.2 < ganho_do_azul


def _esquema():
    import importlib.util
    from pathlib import Path

    caminho = Path(__file__).resolve().parents[1] / "scripts" / "esquema_da_linha.py"
    spec = importlib.util.spec_from_file_location("esquema_da_linha", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_o_esquema_publicado_e_o_do_codigo():
    assert _esquema().ARQUIVO.read_text("utf-8") == _esquema().texto(), "rode: python scripts/esquema_da_linha.py"


def test_o_esquema_aceita_o_que_o_codigo_aceita_e_recusa_o_que_ele_recusa():
    jsonschema = pytest.importorskip("jsonschema")
    confere = jsonschema.Draft202012Validator(_esquema().esquema())
    certo = json.loads(para_json(_linha()))
    assert list(confere.iter_errors(certo)) == []
    for campo, valor in (("duracao", 0), ("zoom", 99), ("encaixe", "torto"), ("nao_existe", 1)):
        torto = json.loads(para_json(_linha()))
        torto["trilhas"][0]["itens"][0][campo] = valor
        assert list(confere.iter_errors(torto)), campo
        with pytest.raises(ErroLinha):
            de_dict(torto)
