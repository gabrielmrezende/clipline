"""Do material à proposta: mede uma vez, pergunta ao agente uma vez, confere a resposta e monta a timeline.

A proposta fica guardada à parte do que a pessoa mudou. Refazer a proposta não apaga a mudança dela."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from esteira import caminhos
from esteira.agente import ErroAgente
from esteira.estudio import montagens, operacoes, projeto as projetos, quadros, registro
from esteira.estudio.analise import Analise, analisar
from esteira.estudio.conferir_linha import Problema, conferir, erros
from esteira.estudio.letreiro import com_letra
from esteira.estudio.linha import Item, Linha, gravar as gravar_linha, ler as ler_linha
from esteira.estudio.meus import arquivo_da_fonte
from esteira.estudio.montagens import Contexto, Visto
from esteira.motor import Motor, Pergunta

PLANO = "plano.json"
SEM_AGENTE = "regras simples"
Avisar = Callable[[str, str, float], None]  # (etapa, arquivo, de 0 a 1)
Parar = Callable[[], bool]


class Parado(Exception):
    """A pessoa parou no meio. O que já foi medido continua guardado."""


@dataclass(frozen=True)
class Proposta:
    linha: Linha  # com o que a pessoa já tinha mudado
    origem: str  # quem decidiu: o agente ou as regras simples
    perdidas: tuple[str, ...] = ()  # mudanças dela que não couberam na proposta nova


def _nada(etapa: str, arquivo: str, quanto: float) -> None:
    pass


def _fps(materiais: list[Visto]) -> int:
    """O do vídeo principal, para a imagem não engasgar; 30 quando ele é outro ou não há vídeo."""
    for visto in materiais:
        if visto.video and visto.medidas.fps:
            return next((f for f in (24, 25) if abs(visto.medidas.fps - f) < 0.45), 30)
    return 30


def contexto(projeto: projetos.Projeto, avisar: Avisar = _nada, parar: Parar = lambda: False) -> Contexto:
    """Mede o que a Skill pede de cada arquivo. O que já foi medido não é medido de novo."""
    from esteira import fala

    skill = registro.achar(projeto.skill)
    if falta := projetos.faltas(projeto):
        raise projetos.ErroProjeto("; ".join(falta))
    pede = {e.papel: e.medir for e in skill.entradas}
    materiais: list[Visto] = []
    for material in projeto.materiais:
        if parar():
            raise Parado
        caminho = projeto.pasta / material.arquivo
        if not caminho.is_file():
            raise projetos.ErroProjeto(f"o arquivo {material.nome} saiu da pasta do projeto. Envie de novo.")
        if material.tipo == "texto":
            materiais.append(Visto(material, texto=caminho.read_text("utf-8-sig", errors="replace").strip()))
            continue
        try:
            medidas = quadros.medir(caminho)
            analise = analisar(
                projeto.pasta, material.arquivo, pede.get(material.papel, ()),
                lambda etapa, quanto, nome=material.nome: avisar(etapa, nome, quanto), projeto.idioma)
        except (RuntimeError, OSError) as erro:
            raise projetos.ErroProjeto(f"não consegui analisar {material.nome}: {str(erro)[-200:]}") from erro
        materiais.append(Visto(material, medidas, analise))
    idioma = projeto.idioma or next((m.analise.idioma for m in materiais if m.analise.palavras), "") or fala.idioma()
    c = Contexto(projeto, skill, skill.ajustes(projeto.preset, projeto.ajustes), tuple(materiais), _fps(materiais), idioma)
    _avisar_da_qualidade(c)
    return c


def _avisar_da_qualidade(c: Contexto) -> None:
    largura, altura = c.tamanho
    for visto in c.materiais:
        c.avisos += [a for a in visto.analise.avisos if a not in c.avisos]
        if visto.medidas and visto.medidas.largura:
            menor = min(visto.medidas.largura, visto.medidas.altura)
            if menor < 480:
                c.avisos.append(f"{visto.material.nome} é pequeno ({visto.medidas.largura}×{visto.medidas.altura}): vai aparecer sem nitidez.")
            deitado = visto.medidas.largura / visto.medidas.altura > 1.2
            if visto.video and deitado and altura > largura and menor < 720:
                c.avisos.append(f"{visto.material.nome} é deitado e está em baixa definição: em pé, a imagem fica ampliada.")


def _pedido(projeto: projetos.Projeto) -> str:
    """A digital do que foi pedido. Se ela mudou, a proposta guardada é de outro pedido."""
    skill = registro.achar(projeto.skill)
    # Um estilo guardado ou uma letra nova na pasta não muda este vídeo: da Skill, conta só o que ele usa.
    skill = replace(skill, presets=(skill.preset(projeto.preset),), parametros=tuple(replace(x, opcoes=()) for x in skill.parametros))
    dados = asdict(projeto) | {"pasta": "", "nome": "", "criado": "", "ajustes": dict(projeto.ajustes), "skill": skill}
    return hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False, default=repr).encode("utf-8")).hexdigest()[:16]


def em_dia(projeto: projetos.Projeto) -> bool:
    """A proposta guardada responde ao pedido de agora."""
    return (projeto.pasta / projetos.PROPOSTA).is_file() and ler_plano(projeto).get("pedido") == _pedido(projeto)


def _recusadas(projeto: projetos.Projeto) -> list[dict]:
    """Os planos que a pessoa já viu e recusou, quando ela pede outra proposta."""
    guardado = ler_plano(projeto)
    antes = list(guardado.get("anteriores") or [])
    if guardado.get("plano") and projeto.tentativa > int(guardado.get("tentativa") or 0):
        antes.append(guardado["plano"])
    return antes[-3:] if projeto.tentativa else []


def _decidir(c: Contexto, montagem, motor: Motor | None, recusadas: list[dict]) -> tuple[dict, str]:
    pergunta = montagem.perguntar(c)
    if not pergunta:
        return montagem.sem_agente(c), SEM_AGENTE
    if motor is None:
        c.avisos.append("Proposta feita por regras simples, sem um agente de IA escolher pelo assunto.")
        if recusadas:
            c.avisos.append("Sem agente, a proposta é sempre a mesma para o mesmo pedido. Mude o preset ou os ajustes.")
        return montagem.sem_agente(c), SEM_AGENTE
    if recusadas:
        pergunta += ("\nA pessoa já viu e recusou estas propostas. Escolha outra abordagem, com outro começo:\n"
                     + "\n".join(json.dumps(r, ensure_ascii=False) for r in recusadas) + "\n")
    regras = f"{c.skill.regras}\n\n" if c.skill.regras else ""
    try:
        imagens = tuple(montagem.imagens(c)) if hasattr(montagem, "imagens") else ()
        plano = motor.perguntar(c.projeto.pasta, Pergunta("plano", regras + pergunta, imagens), lambda dados: montagem.conferir(dados, c))
        return plano, motor.rotulo
    except ErroAgente as erro:
        c.avisos.append(f"O agente não respondeu ({erro}). A proposta saiu por regras simples.")
        return montagem.sem_agente(c), SEM_AGENTE


def _com_os_travados(nova: Linha, antiga: Linha | None) -> Linha:
    """O item travado fica onde está; o que a proposta nova pôs em cima dele, na mesma trilha, sai."""
    if antiga is None:
        return nova
    for trilha, item in antiga.itens():
        if not item.trava or item.inicio >= nova.duracao:
            continue
        item = replace(item, duracao=min(item.fim, nova.duracao) - item.inicio)
        destino = next((t for t in nova.trilhas if t.id == trilha.id), replace(trilha, itens=()))
        pedacos: list[Item] = []
        for outro in destino.itens:
            if outro.fim <= item.inicio or outro.inicio >= item.fim:
                pedacos.append(outro)
                continue
            for n, (de, ate) in enumerate(((outro.inicio, item.inicio), (item.fim, outro.fim))):
                if ate - de >= operacoes.MINIMO_DE_QUADROS and (parte := operacoes.aparar(outro, de, ate, nova.fps)):
                    pedacos.append(replace(parte, id=outro.id if n == 0 else f"{outro.id}~{ate}"))
        usados = {i.id for t in nova.trilhas if t.id != destino.id for i in t.itens} | {i.id for i in pedacos}
        while item.id in usados:
            item = replace(item, id=f"{item.id}-travado")
        nova = nova.com_trilha(replace(destino, itens=tuple(sorted([*pedacos, item], key=lambda i: (i.inicio, i.fim)))))
    return nova


def duracoes(linha: Linha, pasta: Path) -> dict[str, float]:
    """Os segundos de cada vídeo e som usados, para conferir se algum item passa do fim."""
    saida = {}
    for _, item in linha.itens():
        relativo = getattr(item, "arquivo", "")
        if relativo and relativo not in saida and (Path(pasta) / relativo).is_file():
            medidas = quadros.medir(Path(pasta) / relativo)
            if not medidas.parada:
                saida[relativo] = medidas.duracao
    return saida


def problemas(linha: Linha, pasta: Path) -> list[Problema]:
    return conferir(linha.como_aparece(), pasta, duracoes(linha, pasta))


def com_o_mesmo_plano(projeto: projetos.Projeto, avisar: Avisar = _nada, parar: Parar = lambda: False) -> Linha:
    """A edição deste projeto com outros ajustes, sem perguntar de novo e sem gravar nada: serve às versões."""
    c = contexto(projeto, avisar, parar)
    montagem = montagens.achar(c.skill.montagem)
    plano = ler_plano(projeto).get("plano")
    if not isinstance(plano, dict) or (montagem.perguntar(c) and montagem.conferir(plano, c)):
        plano = montagem.sem_agente(c)
    with com_letra(arquivo_da_fonte(str(c.ajustes.get("fonte") or ""))):
        linha = montagem.montar(c, plano)
    if ruins := erros(problemas(linha, projeto.pasta)):
        raise projetos.ErroProjeto("esta versão saiu com problema: " + "; ".join(str(p) for p in ruins[:3]))
    return linha


def propor(
    projeto: projetos.Projeto, motor: Motor | None = None, avisar: Avisar = _nada, parar: Parar = lambda: False, mesmo_plano: bool = False,
) -> Proposta:
    """Mede, decide e monta a timeline. Com o motor "sessao", levanta Pendente até a resposta chegar. `mesmo_plano`: a
    pessoa escolheu uma versão que já viu, e o agente não é perguntado de novo."""
    c = contexto(projeto, avisar, parar)
    montagem = montagens.achar(c.skill.montagem)
    avisar("proposta", "", 0.0)
    recusadas = _recusadas(projeto)
    guardado = ler_plano(projeto)
    if mesmo_plano and isinstance(guardado.get("plano"), dict) and not (montagem.perguntar(c) and montagem.conferir(guardado["plano"], c)):
        plano, origem = guardado["plano"], str(guardado.get("origem", ""))
    else:
        plano, origem = _decidir(c, montagem, motor, recusadas)
    antiga = _atual_ou_nada(projeto)
    with com_letra(arquivo_da_fonte(str(c.ajustes.get("fonte") or ""))):
        nova = _com_os_travados(montagem.montar(c, plano), antiga)
    if ruins := erros(problemas(nova, projeto.pasta)):
        raise projetos.ErroProjeto("a proposta saiu com problema: " + "; ".join(str(p) for p in ruins[:3]))
    texto = json.dumps({
        "pedido": _pedido(projeto), "tentativa": projeto.tentativa, "origem": origem, "plano": plano, "avisos": c.avisos,
        "creditos": c.creditos, "anteriores": recusadas}, ensure_ascii=False, indent=2)
    gravar_linha(nova, projeto.pasta / projetos.PROPOSTA)  # antes do plano: se parar aqui, a proposta é refeita
    caminhos.gravar_atomico(caminhos.garantir_escrita(projeto.pasta / PLANO, base_extra=projeto.pasta), texto + "\n", newline="\n")
    linha, perdidas = operacoes.ler(projeto.pasta / operacoes.ARQUIVO).sobre(nova)
    avisar("proposta", "", 1.0)
    return Proposta(linha, origem, tuple(perdidas))


def _atual_ou_nada(projeto: projetos.Projeto) -> Linha | None:
    try:
        return atual(projeto)[0]
    except (projetos.ErroProjeto, ValueError):
        return None


def atual(projeto: projetos.Projeto) -> tuple[Linha, list[str]]:
    """A timeline em uso: a proposta com as mudanças da pessoa por cima."""
    arquivo = projeto.pasta / projetos.PROPOSTA
    if not arquivo.is_file():
        raise projetos.ErroProjeto("este vídeo ainda não tem uma proposta")
    return operacoes.ler(projeto.pasta / operacoes.ARQUIVO).sobre(ler_linha(arquivo))


def mudar(projeto: projetos.Projeto, *mudancas: operacoes.Mudanca) -> Linha:
    """Aplica as mudanças da pessoa, todas ou nenhuma. A que deixaria a timeline com erro é recusada com o motivo."""
    arquivo = projeto.pasta / operacoes.ARQUIVO
    historico = operacoes.ler(arquivo)
    linha, _ = historico.sobre(ler_linha(projeto.pasta / projetos.PROPOSTA))
    antes = {str(p) for p in erros(problemas(linha, projeto.pasta))}
    for mudanca in mudancas:
        linha = historico.fazer(linha, mudanca)
    if novos := [str(p) for p in erros(problemas(linha, projeto.pasta)) if str(p) not in antes]:
        raise operacoes.ErroMudanca("; ".join(novos[:2]))
    operacoes.gravar(historico, arquivo)
    return linha


def voltar(projeto: projetos.Projeto, refazer: bool = False) -> tuple[Linha, bool]:
    """Desfaz (ou refaz) a última mudança. (timeline, se havia o que voltar)."""
    arquivo = projeto.pasta / operacoes.ARQUIVO
    historico = operacoes.ler(arquivo)
    havia = historico.refazer() if refazer else historico.desfazer()
    if havia:
        operacoes.gravar(historico, arquivo)
    return historico.sobre(ler_linha(projeto.pasta / projetos.PROPOSTA))[0], havia


def ler_plano(projeto: projetos.Projeto) -> dict:
    """{"origem", "plano", "avisos", "creditos"} da última proposta."""
    try:
        return json.loads((projeto.pasta / PLANO).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def explicar(linha: Linha) -> list[dict]:
    """As decisões, na ordem do vídeo: o que foi feito, por quê e de que trecho veio."""
    saida = []
    for trilha, item in sorted(linha.itens(), key=lambda par: par[1].inicio):
        if item.motivo or item.quem == "pessoa":
            saida.append({
                "id": item.id, "tipo": trilha.papel, "de": round(item.inicio / linha.fps, 2), "ate": round(item.fim / linha.fps, 2),
                "motivo": item.motivo or "mudado por você", "quem": item.quem,
                "origem": {"arquivo": item.prova.arquivo, "de": item.prova.de_us / 1e6, "ate": item.prova.ate_us / 1e6,
                           "trecho": item.prova.trecho} if item.prova else None})
    return saida


__all__ = ["Analise", "Parado", "Proposta", "atual", "com_o_mesmo_plano", "contexto", "em_dia", "explicar", "ler_plano", "mudar", "problemas", "propor", "voltar"]
