"""As ferramentas do servidor MCP que levam um vídeo aos cortes prontos, sem terminal."""

import inspect
import io
import json
import re
import threading
import tomllib
from pathlib import Path

import pytest

pytest.importorskip("pydantic")

from esteira import cli, fazer  # noqa: E402
from esteira.mcp_producao import FERRAMENTAS_DE_PRODUCAO, LIMITE_DAS_IMAGENS, Trabalhos, configuracao, imagens_para_conversa  # noqa: E402
from esteira.mcp_servidor import ErroFerramenta, Ferramentas, criar_servidor  # noqa: E402
from esteira.motor import Motor, imagens_do_pedido  # noqa: E402
from esteira.olhar import desenhar_folha  # noqa: E402
from esteira.pedidos import ler_pedidos  # noqa: E402
from tests.test_fazer import CORTE, CORTES, mundo, videos  # noqa: E402, F401


class Computador:
    """No lugar do processo à parte: guarda a linha de comando e devolve a saída combinada."""

    def __init__(self, *saidas, segurar=False):
        self.saidas, self.linhas = list(saidas), []
        self.solto = threading.Event()
        if not segurar:
            self.solto.set()

    def __call__(self, argumentos, dizer, parar, ambiente):
        self.linhas.append(argumentos)
        dizer("Transcrever a fala: é a parte mais demorada")
        assert self.solto.wait(10)
        saida = self.saidas.pop(0) if self.saidas else {"estado": "pronto", "mensagem": "1 corte pronto"}
        for linha in (json.dumps(saida, indent=2) if isinstance(saida, dict) else saida).splitlines():
            dizer(linha)
        return 0


@pytest.fixture
def servidor(tmp_path):
    cortes = tmp_path / "2 - Cortes"
    episodio = cortes / "Podcast 01 - Ana"
    (episodio / "agente").mkdir(parents=True)
    (episodio / "episodio.json").write_text(json.dumps({"video": str(tmp_path / "v.mp4")}), "utf-8")
    (episodio / "aprovados.json").write_text(json.dumps({"cortes": [
        {"numero": 1, "titulo": "Um", "inicio": 1.0, "fim": 30.0, "clima": "leve"}]}), "utf-8")

    def criar(*saidas, **extra):
        computador = Computador(*saidas, **extra)
        f = Ferramentas(cortes, tmp_path, trabalhos=Trabalhos(computador))
        f.computador, f.episodio = computador, episodio
        return f

    return criar


# --- começar e acompanhar ------------------------------------------------------------------------------------------


def test_fazer_comeca_acompanha_e_termina(servidor):
    f = servidor({"estado": "pronto", "mensagem": "2 cortes prontos", "pasta": "C:/x/Podcast 01 - Ana", "cortes": {"1": {"titulo": "Um"}}},
                 segurar=True)
    threading.Timer(0.3, f.computador.solto.set).start()
    r = f.fazer("https://youtu.be/abcdefghijk", quantos=3, quadro="Meu Podcast")
    assert r["estado"] == "pronto" and r["episodio"] == "Podcast 01 - Ana" and "ver_corte" in r["proximo"]
    assert f.computador.linhas == [["fazer", "https://youtu.be/abcdefghijk", "--motor=sessao", "--json", "--quantos=3", "--quadro=Meu Podcast"]]


def test_enquanto_trabalha_diz_o_passo_e_recusa_outro(servidor, monkeypatch):
    monkeypatch.setattr("esteira.mcp_producao.ESPERA", 0.2)
    f = servidor(segurar=True)
    r = f.fazer("Podcast 01 - Ana")
    assert r["estado"] == "fazendo" and r["mensagem"].startswith("Transcrever a fala")
    with pytest.raises(ErroFerramenta, match="em andamento"):
        f.fazer("https://youtu.be/abcdefghijk")
    f.computador.solto.set()
    assert f.andamento(esperar=5)["estado"] == "pronto"


@pytest.mark.parametrize("alvo", ["", "--confirmar", "nada.mp4", "../fora", "C:/nao/existe.mp4", "Podcast 99"])
def test_alvo_que_nao_existe_e_recusado(servidor, alvo):
    f = servidor()
    with pytest.raises(ErroFerramenta, match="não achei esse vídeo"):
        f.fazer(alvo)
    assert f.computador.linhas == []


def test_arquivo_que_nao_e_video_e_recusado(servidor, tmp_path):
    segredo = tmp_path / "senhas.txt"
    segredo.write_text("x", "utf-8")
    with pytest.raises(ErroFerramenta):
        servidor().fazer(str(segredo))


def test_nenhum_valor_vira_opcao(servidor):
    """Um nome ou uma busca com cara de opção chega como texto: a linha é lida pelo mesmo parser da CLI."""
    f = servidor()
    f.fazer("Podcast 01 - Ana", convidado="--fotos-livres", quadro="--confirmar")
    f.andamento(esperar=5)
    f.refazer("Podcast 01 - Ana", 1, clima="--confirmar", tirar_imagens=["--forcar"], trocar_fotos={"0012-a": "--confirmar"})
    lidas = [cli.criar_parser().parse_args(linha) for linha in f.computador.linhas]
    assert lidas[0].convidado == "--fotos-livres" and lidas[0].quadro == "--confirmar"
    assert lidas[0].fotos_livres is False and lidas[0].confirmar is False and lidas[0].motor == "sessao"
    assert lidas[1].clima == "--confirmar" and lidas[1].tirar_imagem == ["--forcar"] and lidas[1].foto == ["0012-a=--confirmar"]


def test_nenhuma_ferramenta_de_producao_autoriza_nada():
    proibidos = {"confirmar", "forcar", "fotos_livres", "fotos", "baixar", "dono", "religar"}
    for nome, _, _ in FERRAMENTAS_DE_PRODUCAO:
        assert not set(inspect.signature(getattr(Ferramentas, nome)).parameters) & proibidos, nome


def test_erro_do_processo_vira_frase(servidor):
    r = servidor("Traceback\nErro: falta o ffmpeg").fazer("Podcast 01 - Ana")
    assert r["estado"] == "erro" and r["mensagem"] == "falta o ffmpeg"


def test_andamento_sem_trabalho_e_de_outro_episodio(servidor):
    f = servidor()
    assert f.andamento()["estado"] == "parado"
    with pytest.raises(ErroFerramenta, match="não foi feito"):
        f.andamento("Podcast 01 - Ana")
    (f.episodio / "fazer.json").write_text(json.dumps({"estado": "esperando", "mensagem": "m", "perguntas": ["cortes"]}), "utf-8")
    assert f.andamento("Podcast 01 - Ana")["perguntas"] == ["cortes"]


# --- perguntas -----------------------------------------------------------------------------------------------------


def _pergunta(f, nome):
    pedido = f.episodio / "agente" / f"{nome}.pedido.md"
    pedido.write_text(f"tarefa {nome}\n", "utf-8")
    return {"pedido": str(pedido), "resposta": str(pedido.with_name(f"{nome}.resposta.json"))}


def test_responder_continua_so_depois_da_ultima(servidor):
    f = servidor()
    perguntas = [_pergunta(f, "01-corte"), _pergunta(f, "02-corte")]
    f.computador.saidas = [{"estado": "esperando", "mensagem": "2 perguntas", "perguntas": perguntas, "pasta": str(f.episodio)}]
    assert f.fazer("Podcast 01 - Ana", quantos=2)["perguntas"] == ["01-corte", "02-corte"]
    assert f.ler_pergunta("Podcast 01 - Ana", "01-corte") == ["tarefa 01-corte\n"]
    assert f.responder("Podcast 01 - Ana", "01-corte", {"a": 1}) == {"guardada": True, "faltam": ["02-corte"]}
    r = f.responder("Podcast 01 - Ana", "02-corte", {"b": "é"})
    assert r["guardada"] and r["estado"] == "pronto"
    assert f.computador.linhas[0] == f.computador.linhas[1]  # o mesmo comando, com as mesmas opções
    assert json.loads((f.episodio / "agente" / "02-corte.resposta.json").read_text("utf-8")) == {"b": "é"}


def test_servidor_reaberto_continua_pelo_fazer_json(servidor):
    f = servidor()
    _pergunta(f, "cortes")
    (f.episodio / "fazer.json").write_text(json.dumps({"estado": "esperando", "perguntas": ["cortes", "../x"]}), "utf-8")
    assert f.responder("Podcast 01 - Ana", "cortes", {"cortes": []})["estado"] == "pronto"
    assert f.computador.linhas == [["fazer", str(f.episodio), "--motor=sessao", "--json"]]


@pytest.mark.parametrize("nome", ["../../clipline", "x/y", "", "nao-existe", "C:x"])
def test_pergunta_de_fora_e_recusada(servidor, nome):
    f = servidor()
    with pytest.raises(ErroFerramenta):
        f.ler_pergunta("Podcast 01 - Ana", nome)
    with pytest.raises(ErroFerramenta):
        f.responder("Podcast 01 - Ana", nome, {})
    assert list((f.episodio / "agente").iterdir()) == []


def _foto(caminho, lado=1200):
    from PIL import Image

    caminho.parent.mkdir(parents=True, exist_ok=True)
    Image.effect_noise((lado, lado), 90).convert("RGB").save(caminho, "JPEG", quality=95)
    return caminho


def test_folhas_vao_junto_so_as_do_episodio(servidor, tmp_path):
    f = servidor()
    _pergunta(f, "01-fotos")
    _foto(f.episodio / "01-um" / "folha.jpg", 300)
    _foto(tmp_path / "particular.jpg", 300)
    lista = f.episodio / "agente" / "01-fotos.imagens.json"
    lista.write_text(json.dumps(["01-um/folha.jpg", "../../particular.jpg", "01-um/sumiu.jpg"]), "utf-8")
    texto, *imagens = f.ler_pergunta("Podcast 01 - Ana", "01-fotos")
    assert texto == "tarefa 01-fotos\n" and len(imagens) == 1 and imagens[0][:2] == b"\xff\xd8"


def test_folhas_grandes_encolhem_ate_caber(tmp_path):
    from PIL import Image

    prontas = imagens_para_conversa([_foto(tmp_path / f"{n}.jpg", 1800) for n in range(3)])
    assert len(prontas) == 3 and sum(map(len, prontas)) <= LIMITE_DAS_IMAGENS
    assert max(Image.open(io.BytesIO(prontas[0])).size) >= 700  # ainda dá para ver


# --- refazer e configuração ----------------------------------------------------------------------------------------


def test_frase_do_meio_assunto_e_aparencia_chegam_ao_comando(servidor):
    f = servidor()
    f.refazer("Podcast 01 - Ana", 1, tirar_frases=["deixa eu\nbeber uma água", "--confirmar"], devolver_frases=["tudo"],
              estilo="impacto", legenda_tamanho=120, legenda_altura=1100, gancho="Ninguém avisou", sem_gancho=False)
    linha = f.computador.linhas[0]
    assert linha[5:] == ["--legenda-tamanho=120", "--legenda-altura=1100", "--estilo=impacto", "--gancho=Ninguém avisou",
                         "--tirar=deixa eu beber uma água", "--tirar=--confirmar", "--devolver=tudo"]
    from esteira.cli import criar_parser

    lido = criar_parser().parse_args(linha)
    assert lido.tirar == ["deixa eu beber uma água", "--confirmar"] and lido.estilo == "impacto"  # o texto nunca vira opção
    f = servidor()
    f.fazer("Podcast 01 - Ana", formato="16:9")
    f.trabalhos.esperar(5)
    assert f.computador.linhas.pop()[-1] == "--formato=16:9"
    f.fazer("Podcast 01 - Ana", sobre="impostos e pão")
    assert f.computador.linhas[0][-1] == "--sobre=impostos e pão"


def test_traduzir_monta_a_linha_e_o_idioma_nao_vira_opcao(servidor):
    f = servidor()
    f.traduzir("Podcast 01 - Ana", "en")
    f.trabalhos.esperar(5)
    f.traduzir("Podcast 01 - Ana", "--confirmar", numero=1, video=True)
    assert f.computador.linhas[0] == ["traduzir", str(f.episodio), "--para=en", "--motor=sessao", "--json"]
    assert f.computador.linhas[1][2:] == ["--para=--confirmar", "--motor=sessao", "--json", "--numero=1", "--video"]
    with pytest.raises(ErroFerramenta):
        f.traduzir("Podcast 01 - Ana", "en", numero=7)


def test_refazer_monta_a_linha(servidor):
    f = servidor()
    f.refazer("Podcast 01 - Ana", 1, inicio=2, fim=20.5, volume_db=-24, sem_imagens=True)
    assert f.computador.linhas == [["refazer", str(f.episodio), "--numero=1", "--motor=sessao", "--json", "--inicio=2.0", "--fim=20.5",
                                    "--volume=-24.0", "--sem-imagens"]]
    with pytest.raises(ErroFerramenta, match="o que mudar"):
        f.refazer("Podcast 01 - Ana", 1)
    with pytest.raises(ErroFerramenta, match="não está no aprovados"):
        f.refazer("Podcast 01 - Ana", 7, sem_imagens=True)


def test_configuracao_tem_o_python_deste_computador(capsys):
    import sys

    assert cli.principal(["mcp", "--configuracao"]) == 0
    dados = json.loads(capsys.readouterr().out)
    assert dados == configuracao(sys.executable)
    bloco = dados["mcpServers"]["clipline"]
    assert cli.principal(["mcp", "--configuracao", "codex"]) == 0
    codex = tomllib.loads(capsys.readouterr().out)["mcp_servers"]["clipline"]
    assert codex["tool_timeout_sec"] >= 600 and {k: codex[k] for k in bloco} == bloco
    assert bloco["args"] == ["-m", "esteira", "mcp"] and (Path(bloco["env"]["PYTHONPATH"]) / "esteira" / "cli.py").is_file()


# --- a conversa inteira --------------------------------------------------------------------------------------------


def test_do_video_ao_corte_pronto_pelo_protocolo(mundo):  # noqa: F811
    """Um aplicativo sem terminal: pede, lê as perguntas, vê as fotos, responde e olha o corte."""
    pytest.importorskip("mcp")
    import anyio
    from mcp import Client

    mundo.montador = mundo.montar_de_verdade
    mundo.deps.olhar = desenhar_folha
    mundo.ajustar(auto_fotos_livres=True)

    def no_processo(argumentos, dizer, parar, ambiente):
        a = cli.criar_parser().parse_args(argumentos)
        r = fazer.fazer(a.alvo, Motor(a.motor), fazer.Opcoes(quantos=a.quantos), mundo.deps, dizer)
        for linha in json.dumps({"estado": r.estado, "mensagem": r.mensagem, "pasta": str(r.pasta), "cortes": r.cortes, "perguntas": [
                {"pedido": str(p.pedido), "resposta": str(p.resposta)} for p in r.pedidos]}, indent=2).splitlines():
            dizer(linha)
        return 0

    f = Ferramentas(mundo.cortes, mundo.cortes.parent, trabalhos=Trabalhos(no_processo))

    def responder(nome, texto):
        if nome == "01-olhar":
            na_tela = re.findall(r"^Quadro (\d+), .*IMAGEM na tela", texto, re.M)
            return {"imagens": {n: {"fica": True} for n in na_tela}, "estranhos": []}
        return {"cortes": CORTES, "01-corte": CORTE, "01-fotos": {"escolhas": {"1": [2]}}}[nome]

    vistas, final = {}, {}

    async def conversa():
        async with Client(criar_servidor(f), mode="legacy") as cliente:
            async def chamar(nome, **dados):
                r = await cliente.call_tool(nome, dados)
                assert not r.is_error, r.content[0].text
                return r.content

            estado = json.loads((await chamar("fazer", alvo=str(mundo.video), quantos=1))[0].text)
            for _ in range(40):
                if estado["estado"] == "fazendo":  # o computador está ocupado: a chamada volta antes do fim, como na vida real
                    estado = json.loads((await chamar("andamento", esperar=60))[0].text)
                    continue
                if estado["estado"] != "esperando":
                    break
                for nome in estado["perguntas"]:
                    pergunta = await chamar("ler_pergunta", episodio=estado["episodio"], pergunta=nome)
                    vistas[nome] = [c.type for c in pergunta]
                    novo = json.loads((await chamar(
                        "responder", episodio=estado["episodio"], pergunta=nome, resposta=responder(nome, pergunta[0].text)))[0].text)
                estado = novo
            final.update(estado)
            final["visto"] = await chamar("ver_corte", episodio=estado["episodio"], numero=1)

    anyio.run(conversa)
    assert final["estado"] == "pronto", final
    assert vistas == {"cortes": ["text"], "01-corte": ["text"], "01-fotos": ["text", "image"], "01-olhar": ["text", "image"]}
    ficha = json.loads(final["visto"][0].text)["conteudo"]
    assert ficha["corte"] == 1 and ficha["quadros"] and len(ficha["imagens"]) == 1
    assert final["visto"][1].type == "image" and final["visto"][1].mime_type == "image/jpeg"
    destino = next(p for p in (mundo.cortes / final["episodio"]).iterdir() if p.name.startswith("01-"))
    assert ler_pedidos(destino / "trabalho")[0].escolhas == [2]


def test_lista_de_folhas_some_com_a_pergunta_sem_imagem(tmp_path):
    from esteira.motor import Pendente, Pergunta

    motor, folha = Motor("sessao"), _foto(tmp_path / "ep" / "01" / "f.jpg", 50)
    for imagens, esperadas in (((folha,), [folha.resolve()]), ((), [])):
        with pytest.raises(Pendente) as espera:
            motor.perguntar(tmp_path / "ep", Pergunta("x", f"t{len(imagens)}", imagens), lambda d: [])
        assert imagens_do_pedido(espera.value.pedido) == esperadas
