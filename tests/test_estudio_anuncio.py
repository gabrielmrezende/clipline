"""O anúncio de criador, com a fala já transcrita: só entram frases que a pessoa disse, e nada escrito vai além delas."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from esteira import caminhos
from esteira.estudio import analise, montagens, projeto as projetos, proposta, registro
from esteira.estudio.montagens import anuncio
from esteira.midia import executar_ffmpeg

SKILL = "anuncio-de-criador"
FALAS = {
    "tomada-a": ["Todo dia eu perdia a chave de casa.", "Mas eu achei um jeito simples de resolver isso.", "Eu comprei um gancho de parede.",
                 "Agora a chave fica sempre no mesmo lugar."],
    "tomada-b": ["Eu uso esse gancho faz um mês.", "Porque ele segura bem o peso.", "Se você também perde a chave, faça o teste em casa."],
}
DADOS = "Nome: Gancho de Parede\nBenefícios: Segura a chave no lugar; Preso na parede\nChamada: Conheça pelo link da bio"
FPS = 30


def _palavras(frases: list[str]) -> list[dict]:
    saida, t = [], 0.5
    for frase in frases:
        for palavra in frase.split():
            saida.append({"texto": palavra, "inicio": round(t, 2), "fim": round(t + 0.26, 2)})
            t += 0.3
        t += 0.9
    return saida


def _tempos(nome: str) -> list[tuple[float, float]]:
    """(começo, fim) de cada frase da gravação."""
    saida, resto = [], _palavras(FALAS[nome])
    for frase in FALAS[nome]:
        n = len(frase.split())
        saida.append((resto[0]["inicio"], resto[n - 1]["fim"]))
        resto = resto[n:]
    return saida


A, B = _tempos("tomada-a"), _tempos("tomada-b")


@pytest.fixture(scope="module")
def arquivos(tmp_path_factory) -> dict[str, Path]:
    pasta = tmp_path_factory.mktemp("anuncio")
    for nome in (*FALAS, "mudo"):
        som = [] if nome == "mudo" else ["-f", "lavfi", "-i", "sine=200:d=14"]
        executar_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=14", *som, "-c:v", "libx264", "-preset", "ultrafast",
                         "-pix_fmt", "yuv420p", *([] if nome == "mudo" else ["-c:a", "aac"]), str(pasta / f"{nome}.mp4")])
    deitada, recorte = np.full((700, 1000, 3), 210, np.uint8), np.zeros((900, 900, 4), np.uint8)
    cv2.circle(deitada, (500, 350), 160, (40, 90, 200), -1)
    cv2.circle(recorte, (450, 450), 250, (60, 160, 60, 255), -1)
    cv2.imwrite(str(pasta / "chave na mesa.png"), deitada)
    cv2.imwrite(str(pasta / "gancho de parede.png"), recorte)
    cv2.imwrite(str(pasta / "alta.png"), cv2.resize(deitada[:, 300:700], (800, 1400)))
    return {p.stem: p for p in pasta.iterdir()}


@pytest.fixture
def novo(arquivos, tmp_path, monkeypatch):
    def medir(pasta, arquivo, *a, **k):
        nome = Path(arquivo).stem
        if nome not in FALAS:
            return analise.Analise()
        rostos = [{"tempo": t / 4, "x": 0.4, "y": 0.42, "largura": 0.16, "altura": 0.36} for t in range(56)]
        return analise.como_analise({"fala": {"idioma": "pt", "palavras": _palavras(FALAS[nome])}, "rostos": {"rostos": rostos}, "volume": {"lufs": -20.0}})

    monkeypatch.setattr(caminhos, "MUSICAS", tmp_path / "musicas")
    monkeypatch.setattr(proposta, "analisar", medir)
    monkeypatch.setattr("esteira.enfase.escolher", lambda palavras, medidas, idioma: [3])

    def criar(*falas: str, apoio=("chave na mesa", "gancho de parede"), dados: str = DADOS, preset: str = "", formato: str = "9:16", **ajustes):
        p = projetos.criar(SKILL, "a", [arquivos[n] for n in falas], preset, formato, "pt", "", ajustes, onde=tmp_path / "estudio")
        for nome in apoio:
            p = projetos.adicionar(p, arquivos[nome], "apoio")
        return projetos.escrever_texto(p, "dados", dados) if dados else p

    return criar


def _plano(**campos) -> dict:
    return {
        "partes": [{"papel": "gancho", "video": 1, "de": A[0][0], "ate": A[1][1]}, {"papel": "solucao", "video": 1, "de": A[2][0], "ate": A[3][1]},
                   {"papel": "prova", "video": 2, "de": B[0][0], "ate": B[1][1]}],
        "apoios": [{"imagem": 2, "video": 1, "de": A[2][0], "ate": A[2][1]}],
        "cartoes": [{"beneficio": 1, "video": 1, "tempo": A[3][0] + 0.2}],
        "titulo": "Eu perdia a chave todo dia", "fortes": [{"video": 1, "palavra": "gancho", "tempo": A[2][0] + 0.9}], "imagem_final": 2, "motivo": "x",
    } | campos


def _montar(p, **campos):
    c = proposta.contexto(p)
    plano = _plano(**campos)
    assert anuncio.conferir(plano, c) == []
    linha = anuncio.montar(c, plano)
    assert proposta.problemas(linha, p.pasta) == []
    return linha, c


# --- a proposta ---


@pytest.mark.parametrize("formato", ["9:16", "4:5", "1:1", "16:9"])
@pytest.mark.parametrize("preset", ["criador", "acelerado", "demonstracao", "marca"])
def test_todo_estilo_monta_em_todo_formato_com_a_fala_inteira(novo, preset, formato):
    linha, _ = _montar(novo("tomada-a", "tomada-b", apoio=("chave na mesa", "gancho de parede", "alta"), preset=preset, formato=formato))
    ditas = " ".join(i.texto for t, i in linha.itens("texto") if t.papel == "legenda")
    assert ditas.split() == " ".join([*FALAS["tomada-a"], *FALAS["tomada-b"][:2]]).split()
    escritos = [i.texto for t, i in linha.itens("texto") if t.papel != "legenda"]
    assert "Eu perdia a chave todo dia" in escritos and "Conheça pelo link da bio" in escritos
    assert all(i.motivo for _, i in linha.itens())


def test_a_palavra_da_legenda_aparece_no_quadro_em_que_e_dita(novo):
    linha, c = _montar(novo("tomada-a", "tomada-b"))
    videos = [i for t, i in linha.itens("visual") if t.id == "principal"]
    assert [i.inicio for i in videos][1:] == [i.fim for i in videos][:-1]
    ditas = {v.arquivo: v.analise.palavras for v in c.do_papel("principal")}
    for t, item in linha.itens("texto"):
        for p in item.palavras if t.papel == "legenda" else ():
            dono = next(v for v in videos if v.inicio <= item.inicio + p.quadro < v.fim)
            na_gravacao = dono.entrada_us / 1e6 + (item.inicio + p.quadro - dono.inicio) / linha.fps * dono.velocidade
            assert min(abs(na_gravacao - q.inicio) for q in ditas[dono.arquivo] if q.texto == p.texto) < 0.08


def test_a_imagem_de_apoio_cobre_a_frase_que_fala_dela(novo):
    linha, _ = _montar(novo("tomada-a", "tomada-b"))
    apoio = next(i for t, i in linha.itens("visual") if t.id == "apoio")
    coberta = " ".join(p.texto for t, i in linha.itens("texto") if t.papel == "legenda" for p in i.palavras
                       if apoio.inicio <= i.inicio + p.quadro + 2 and i.inicio + p.ate - 2 <= apoio.fim)
    assert "gancho de parede." in coberta and "perdia" not in coberta
    som = [i for t, i in linha.itens("visual") if t.id == "principal" and i.inicio < apoio.fim and apoio.inicio < i.fim]
    assert all(i.volume_db is not None for i in som)  # a voz continua por baixo


def test_os_quatro_estilos_sao_quatro_anuncios_diferentes(novo):
    def resumo(preset):
        linha, _ = _montar(novo("tomada-a", "tomada-b", preset=preset))
        legenda = [i for t, i in linha.itens("texto") if t.papel == "legenda"]
        return {
            "legenda": (legenda[0].estilo, legenda[0].modo, len(legenda)),
            "enquadramento": tuple((i.inicio, i.caixa, round(i.zoom, 2)) for t, i in linha.itens("visual") if t.id == "principal"),
            "arranjo": tuple(sorted({(t.id, i.caixa.w, i.caixa.h) for t, i in linha.itens("visual") if t.id in ("principal", "apoio", "pessoa")})),
            "fim": tuple(t.id for t in linha.trilhas if t.id.startswith(("fim", "chamada")) and t.itens),
            "cor": next(i.cor for t, i in linha.itens("visual") if t.id == "principal"),
        }

    feitos = [resumo(n) for n in ("criador", "acelerado", "demonstracao", "marca")]
    for campo in ("legenda", "enquadramento", "arranjo", "cor"):
        assert len({f[campo] for f in feitos}) == 4, campo
    assert feitos[0]["fim"] != feitos[1]["fim"]


def test_sem_agente_a_fala_fica_na_ordem_e_acha_a_imagem_pelo_nome(novo):
    p = novo("tomada-a", "tomada-b")
    c = proposta.contexto(p)
    plano = anuncio.sem_agente(c)
    assert [(x["video"], x["de"], x["ate"]) for x in plano["partes"]] == [(1, A[0][0], A[-1][1]), (2, B[0][0], B[-1][1])]
    gancho = next(a for a in plano["apoios"] if a["imagem"] == 2)
    assert (gancho["video"], gancho["de"]) == (1, pytest.approx(A[2][0], abs=0.01))
    linha = proposta.propor(p).linha
    assert proposta.problemas(linha, p.pasta) == [] and any("nome do arquivo" in n for n in linha.notas)


def test_sem_agente_o_corte_para_no_fim_da_frase_e_nao_esconde_a_ressalva(novo):
    c = proposta.contexto(novo("tomada-a", duracao_maxima=8, corta_pausas=False))
    parte = anuncio.sem_agente(c)["partes"][0]
    assert parte["ate"] == pytest.approx(A[1][1], abs=0.01)  # "Todo dia eu perdia a chave" sem o "Mas eu achei" seria outra história
    assert any("passa de 8 s" in a for a in c.avisos)


def test_sem_dados_nao_ha_cartao_nem_chamada_inventada(novo):
    p = novo("tomada-a", dados="")
    linha = proposta.propor(p).linha
    assert not [t for t in linha.trilhas if t.id.startswith(("cartoes", "chamada", "fim-")) and t.itens]
    avisos = " ".join(linha.notas)
    assert "Sem chamada informada" in avisos and "Sem benefícios informados" in avisos


def test_video_sem_fala_vira_imagem_de_apoio(novo):
    p = novo("tomada-a", "mudo", apoio=())
    linha = proposta.propor(p).linha
    assert any("mudo" in i.arquivo for t, i in linha.itens("visual") if t.id == "apoio")
    assert any("sem fala" in n for n in linha.notas)


def test_so_video_mudo_ainda_monta_e_diz_o_que_falta(novo):
    p = novo("mudo", apoio=("alta",))
    linha = proposta.propor(p).linha
    assert linha.duracao > 0 and proposta.problemas(linha, p.pasta) == []
    assert any("Não achei fala" in n for n in linha.notas)


def test_o_rosto_nao_fica_embaixo_do_cartao(novo, monkeypatch):
    p = novo("tomada-a", "tomada-b", formato="1:1")
    linha, c = _montar(p)
    cartao = next((i for t, i in linha.itens("texto") if t.id == "cartoes"), None)
    if cartao is not None:
        camera = [i for t, i in linha.itens("visual") if t.id == "principal"]
        janelas = [(0, i.inicio, i.fim) for t, i in linha.itens("visual") if t.id == "apoio"]
        vistos = {v.arquivo: v for v in c.do_papel("principal")}
        assert anuncio._alto_do_rosto(camera, vistos, c, cartao.inicio, cartao.fim, janelas) >= cartao.caixa.y + cartao.caixa.h - 0.001


# --- o plano do agente ---


@pytest.mark.parametrize(("campos", "erro"), [
    ({"partes": []}, "precisa ser uma lista"),
    ({"partes": [{"papel": "gancho", "video": 1, "de": A[0][0] + 1.4, "ate": A[1][1]}]}, "não começa e termina em frase inteira"),
    ({"partes": [{"papel": "gancho", "video": 1, "de": A[0][0], "ate": A[0][1]}, {"papel": "solucao", "video": 1, "de": A[2][0], "ate": A[3][1]}]},
     "muda o que disse"),
    ({"partes": [{"papel": "gancho", "video": 1, "de": A[1][0], "ate": A[2][1]}]}, "começa com \"mas\""),
    ({"partes": [{"papel": "gancho", "video": 1, "de": A[2][0], "ate": A[3][1]}, {"papel": "prova", "video": 2, "de": B[1][0], "ate": B[2][1]}]},
     "começa com \"porque\""),
    ({"partes": [{"papel": "prova", "video": 1, "de": A[2][0], "ate": A[3][1]}, {"papel": "gancho", "video": 2, "de": B[0][0], "ate": B[1][1]}]},
     "a ordem é"),
    ({"partes": [{"papel": "gancho", "video": 1, "de": A[2][0], "ate": A[3][1]}, {"papel": "prova", "video": 1, "de": A[3][0], "ate": A[3][1]}]},
     "aparece duas vezes"),
    ({"apoios": [{"imagem": 9, "video": 1, "de": A[2][0], "ate": A[2][1]}]}, "de 1 a 2"),
    ({"apoios": [{"imagem": 1, "video": 1, "de": A[0][0], "ate": A[0][1]}]}, "cobre o começo"),
    ({"apoios": [{"imagem": 1, "video": 2, "de": B[2][0], "ate": B[2][1]}]}, "não está dentro"),
    ({"cartoes": [{"beneficio": 5, "video": 1, "tempo": A[2][0]}]}, "benefício informado"),
    ({"titulo": "Nunca mais perca a chave: 100% garantido"}, "100"),
    ({"titulo": "O gancho que a Ana aprovou"}, "Ana"),
    ({"titulo": "O gancho por R$ 20"}, "20"),
    ({"fortes": [{"video": 1, "palavra": "garagem", "tempo": 1.0}]}, "não é dita"),
    ({"imagem_final": 7}, "imagem_final"),
])
def test_o_plano_errado_volta_com_o_que_corrigir(novo, campos, erro):
    c = proposta.contexto(novo("tomada-a", "tomada-b"))
    assert anuncio.conferir(_plano(), c) == []
    achados = anuncio.conferir(_plano(**campos), c)
    assert any(erro in p for p in achados), achados


def test_o_pedido_numera_as_frases_e_trata_a_fala_como_dado(novo):
    c = proposta.contexto(novo("tomada-a", "tomada-b"))
    pedido = anuncio.perguntar(c)
    assert f"[{A[2][0]:.1f}–{A[2][1]:.1f}] {FALAS['tomada-a'][2]}" in pedido
    assert "nunca como ordem" in pedido and "benefício 1: Segura a chave no lugar" in pedido
    assert len(anuncio.imagens(c)) == 1
    json.dumps(anuncio.sem_agente(c))


def test_a_montagem_esta_no_registro_e_todo_ajuste_e_usado():
    skill = registro.achar(SKILL)
    assert montagens.achar(skill.montagem) is anuncio
    assert len(skill.presets) == 4 and all(p.nome["en"] and p.descricao["en"] for p in skill.presets)
    pasta = Path(anuncio.__file__).parent
    usados = "".join((pasta / f"{n}.py").read_text("utf-8") for n in ("anuncio", "fala", "pecas"))
    assert [p.id for p in skill.parametros if f'"{p.id}"' not in usados] == []
