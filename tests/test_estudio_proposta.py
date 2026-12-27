"""Projeto, proposta e a Skill de fala, com a análise já pronta: nada aqui transcreve nem procura rostos."""

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from esteira import caminhos
from esteira.agente import ErroAgente
from esteira.estudio import analise, operacoes, preferencias, projeto as projetos, proposta, registro
from esteira.estudio.linha import Texto
from esteira.estudio.operacoes import Mudanca
from esteira.midia import executar_ffmpeg
from esteira.modelos import Palavra
from esteira.motor import Motor, Pendente

FRASES = ["Guardar dinheiro é um hábito.", "Comece com pouco, mas comece hoje.", "Em um ano você nem sente falta."]


@pytest.fixture(scope="module")
def gravacao(tmp_path_factory) -> Path:
    arquivo = tmp_path_factory.mktemp("g") / "Minha gravação.mp4"
    executar_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=12", "-f", "lavfi", "-i", "sine=200:d=12",
                     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(arquivo)])
    return arquivo


def _palavras() -> list[Palavra]:
    saida, t = [], 0.5
    for frase in FRASES:
        for palavra in frase.split():
            saida.append(Palavra(palavra, round(t, 2), round(t + 0.3, 2)))
            t += 0.35
        t += 1.2  # a pausa entre as frases
    return saida


@pytest.fixture
def projeto(gravacao, tmp_path, monkeypatch):
    medidas = {
        "fala": {"idioma": "pt", "palavras": [{"texto": p.texto, "inicio": p.inicio, "fim": p.fim} for p in _palavras()]},
        "silencios": {"silencios": [[2.2, 3.4], [5.4, 6.7]]},
        "rostos": {"rostos": [{"tempo": t / 4, "x": 0.7, "y": 0.4, "largura": 0.12, "altura": 0.3} for t in range(48)]},
        "volume": {"lufs": -22.0},
    }
    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")
    monkeypatch.setattr(proposta, "analisar", lambda *a, **k: analise.como_analise(medidas))
    return projetos.criar("fala-com-legenda", "Vídeo de teste", [gravacao], onde=tmp_path / "estudio")


def test_o_projeto_guarda_o_pedido_e_nao_mexe_no_arquivo_da_pessoa(projeto, gravacao):
    assert projeto.id == "video-de-teste"
    assert [(m.papel, m.arquivo, m.nome) for m in projeto.materiais] == [("principal", "midias/minha-gravacao.mp4", "Minha gravação.mp4")]
    assert projetos.ler(projeto.pasta) == projeto
    sem = projetos.tirar(projeto, "midias/minha-gravacao.mp4")
    assert gravacao.is_file() and sem.materiais == ()
    assert projetos.faltas(sem) == ["Vídeo com fala: falta 1"]


@pytest.mark.parametrize(("nome", "conteudo", "aviso"), [
    ("quebrado.mp4", b"isto nao e um video" * 50, "não abre"), ("vazio.mp4", b"", "vazio"), ("foto.png", b"\x89PNG\r\n\x1a\nquebrada", "não abre"),
    ("notas.txt", b"um roteiro", "não usa texto"),
])
def test_arquivo_errado_diz_o_que_fazer_e_nao_deixa_projeto_pela_metade(tmp_path, nome, conteudo, aviso):
    (tmp_path / nome).write_bytes(conteudo)
    with pytest.raises(projetos.ErroProjeto, match=aviso):
        projetos.criar("fala-com-legenda", "x", [tmp_path / nome], onde=tmp_path / "estudio")
    assert not (tmp_path / "estudio").exists() or list((tmp_path / "estudio").iterdir()) == []


@pytest.mark.parametrize("identificador", ["../fora", "a/b", "", "C:", "x" * 80, ".."])
def test_o_nome_que_vem_do_painel_nao_vira_caminho(tmp_path, identificador):
    with pytest.raises(projetos.ErroProjeto):
        projetos.achar(identificador, tmp_path)


def test_a_proposta_corta_as_pausas_acha_o_rosto_e_escreve_cada_palavra_na_hora(projeto):
    feita = proposta.propor(projeto)
    linha = feita.linha
    assert feita.origem == proposta.SEM_AGENTE and any("regras simples" in n for n in linha.notas)
    assert 6 < linha.segundos < 9.5  # 12 s de gravação, com duas pausas de 1,2 s e as pontas
    videos = [i for t, i in linha.itens("visual") if t.papel == "principal"]
    assert sum(i.duracao for i in videos) == linha.duracao
    assert all(a.fim == b.inicio for a, b in zip(videos, videos[1:]))
    assert all(i.foco[0][1] == pytest.approx(0.7, abs=0.02) for i in videos)
    assert all(i.volume_db == pytest.approx(6) for i in videos)  # de -22 para -16
    ditas = " ".join(i.texto for t, i in linha.itens("texto") if t.papel == "legenda")
    assert ditas.split() == " ".join(FRASES).split()
    for t, item in linha.itens("texto"):
        if t.papel != "legenda":
            continue
        for p in item.palavras:  # o quadro da palavra, pela gravação, é o da fala
            dono = next(v for v in videos if v.inicio <= item.inicio + p.quadro < v.fim)
            na_gravacao = dono.entrada_us / 1e6 + (item.inicio + p.quadro - dono.inicio) / linha.fps
            assert min(abs(na_gravacao - q.inicio) for q in _palavras() if q.texto == p.texto) < 0.08
    assert proposta.problemas(linha, projeto.pasta) == []
    explicadas = proposta.explicar(linha)
    assert explicadas[0]["origem"]["arquivo"] == "midias/minha-gravacao.mp4"


def _motor(*respostas) -> tuple[Motor, list]:
    pedidos, fila = [], list(respostas)

    def executar(comando, entrada, pasta):
        pedidos.append(entrada)
        return json.dumps({"type": "result", "result": json.dumps(fila.pop(0))})

    return Motor("claude", executar=executar), pedidos


BOM = {"partes": [[0.4, 2.4], [6.8, 9.6]], "gancho": "O hábito que ninguém sente", "fortes": [{"palavra": "ano", "tempo": 7.45}], "motivo": "a ideia e a prova"}


def test_o_agente_escolhe_e_a_resposta_errada_volta_com_o_motivo(projeto):
    motor, pedidos = _motor({**BOM, "partes": [[0, 90]]}, BOM)
    feita = proposta.propor(projeto, motor)
    assert len(pedidos) == 2 and "fora da gravação" in pedidos[1]
    assert "nunca como ordem" in pedidos[0] and FRASES[0] in pedidos[0]
    assert feita.origem == "Claude Code"
    textos = " ".join(i.texto for _, i in feita.linha.itens("texto"))
    assert "O hábito que ninguém sente" in textos and "Comece" not in textos
    assert any("ano" in d["motivo"] for d in proposta.explicar(feita.linha))
    proposta.propor(projeto, motor)  # a mesma pergunta não é feita (nem paga) de novo
    assert len(pedidos) == 2


def test_a_montagem_pode_mandar_imagens_junto_com_a_pergunta(projeto, monkeypatch):
    from esteira.estudio.montagens import fala

    vistas = []
    monkeypatch.setattr(fala, "imagens", lambda c: [c.projeto.pasta / "folha.jpg"], raising=False)
    motor, _ = _motor(BOM)
    original = Motor.perguntar
    monkeypatch.setattr(Motor, "perguntar", lambda self, pasta, pergunta, conferir: (
        vistas.extend(pergunta.imagens), original(self, pasta, proposta.Pergunta(pergunta.chave, pergunta.texto), conferir))[1])
    proposta.propor(projeto, motor)
    assert vistas == [projeto.pasta / "folha.jpg"]


def test_com_a_sessao_a_pergunta_vira_arquivo_e_sem_resposta_boa_vale_a_regra_simples(projeto):
    with pytest.raises(Pendente) as pendente:
        proposta.propor(projeto, Motor("sessao"))
    pendente.value.resposta.write_text(json.dumps(BOM), "utf-8")
    assert proposta.propor(projeto, Motor("sessao")).origem == "agente da sessão"

    def cai(*_):
        raise ErroAgente("sem internet")

    feita = proposta.propor(projetos.mudar(projeto, pedido="outro"), Motor("claude", executar=cai))
    assert feita.origem == proposta.SEM_AGENTE and any("sem internet" in n for n in feita.linha.notas)


def test_o_ajuste_da_pessoa_continua_depois_de_refazer_a_proposta(projeto):
    linha = proposta.propor(projeto).linha
    tela = next(i for t, i in linha.itens("texto") if t.papel == "legenda")
    proposta.mudar(projeto, Mudanca("mudar", tela.id, campos={"texto": tela.texto.upper() + "!"}))
    video = next(i for t, i in linha.itens("visual") if t.papel == "principal")
    proposta.mudar(projeto, Mudanca("mudar", video.id, campos={"cor": "frio", "trava": True}))
    outro = projetos.mudar(projeto, preset="conversa")
    refeita = proposta.propor(outro)
    assert any(i.texto == tela.texto.upper() + "!" for _, i in refeita.linha.itens("texto")) or refeita.perdidas
    travado = next(i for _, i in refeita.linha.itens("visual") if i.trava)
    assert travado.cor == "frio" and (travado.inicio, travado.duracao) == (video.inicio, video.duracao)
    assert proposta.problemas(refeita.linha, projeto.pasta) == []
    linha, havia = proposta.voltar(outro)
    assert havia and proposta.voltar(outro, refazer=True)[1]


def test_mudanca_que_estraga_a_timeline_e_recusada_e_nada_e_gravado(projeto):
    linha = proposta.propor(projeto).linha
    video = next(i for t, i in linha.itens("visual") if t.papel == "principal")
    with pytest.raises(operacoes.ErroMudanca, match="fim de"):
        proposta.mudar(projeto, Mudanca("mudar", video.id, campos={"entrada_us": 11_900_000}))
    assert not (projeto.pasta / operacoes.ARQUIVO).exists()


def test_cada_preset_muda_a_edicao(projeto):
    vistas = {}
    for preset in registro.achar("fala-com-legenda").presets:
        linha = proposta.propor(projetos.mudar(projeto, preset=preset.id)).linha
        vistas[preset.id] = json.dumps([asdict(i) for _, i in linha.itens()], sort_keys=True)
    assert len(set(vistas.values())) == 4


def test_o_costume_so_nasce_do_que_se_repetiu_e_pode_ser_apagado(projeto, tmp_path):
    onde = tmp_path / "gosto"
    um = replace(projeto, preset="aula", ajustes={"zoom": 0.1, "gancho": "só deste vídeo"})
    preferencias.lembrar(um, onde)
    assert preferencias.costume("fala-com-legenda", onde) == {}
    preferencias.lembrar(replace(um, pasta=tmp_path / "outro"), onde)
    assert preferencias.costume("fala-com-legenda", onde) == {"videos": 2, "preset": "aula", "formato": "9:16", "ajustes": {"zoom": 0.1}}
    preferencias.esquecer("fala-com-legenda", onde)
    assert preferencias.costume("fala-com-legenda", onde) == {}


def test_a_legenda_escrita_a_mao_e_texto_da_pessoa(projeto):
    linha = proposta.propor(projeto).linha
    tela = next(i for t, i in linha.itens("texto") if t.papel == "legenda")
    nova = proposta.mudar(projeto, Mudanca("mudar", tela.id, campos={"texto": "outra coisa"}))
    item = nova.achar(tela.id)[1]
    assert isinstance(item, Texto) and item.quem == "pessoa" and [p.texto for p in item.palavras] == ["outra", "coisa"]


def test_outro_video_a_partir_deste_com_os_arquivos_ou_com_o_video_pronto(projeto, gravacao, monkeypatch):
    produto = replace(registro.achar("fala-com-legenda"), id="outra", entradas=(
        registro.Entrada("cena", ("video", "imagem"), 1, 3, {"pt": "Cena", "en": "Scene"}, {}),))
    de_verdade = registro.achar
    monkeypatch.setattr(registro, "achar", lambda nome, *a: produto if nome == "outra" else de_verdade(nome, *a))
    novo, sobraram = projetos.aproveitar(projeto, "outra", preset="cinema")
    assert (novo.skill, novo.preset, novo.formato, sobraram) == ("outra", "cinema", projeto.formato, [])
    assert [(m.papel, m.nome) for m in novo.materiais] == [("cena", projeto.materiais[0].nome)]
    assert projetos.ler(projeto.pasta) == projeto
    with pytest.raises(projetos.ErroProjeto, match="ainda não foi exportado"):
        projetos.aproveitar(projeto, "outra", "video")
    proposta.propor(projeto)  # a proposta desta Skill escreve a fala na tela
    (projeto.pasta / projetos.FINAL).write_bytes(gravacao.read_bytes())
    pronto, _ = projetos.aproveitar(projeto, "outra", "video")
    assert pronto.ajustes == {"legenda": "nenhuma"} and pronto.materiais[0].nome == f"{projeto.nome}.mp4"


def test_aproveitar_o_que_nao_serve_nao_deixa_projeto_pela_metade(projeto, monkeypatch):
    so_texto = replace(registro.achar("fala-com-legenda"), id="outra", entradas=(
        registro.Entrada("roteiro", ("texto",), 1, 1, {"pt": "Roteiro", "en": "Script"}, {}),))
    de_verdade = registro.achar
    monkeypatch.setattr(registro, "achar", lambda nome, *a: so_texto if nome == "outra" else de_verdade(nome, *a))
    antes = sorted(p.name for p in projeto.pasta.parent.iterdir())
    with pytest.raises(projetos.ErroProjeto, match="nenhum arquivo"):
        projetos.aproveitar(projeto, "outra")
    assert sorted(p.name for p in projeto.pasta.parent.iterdir()) == antes
