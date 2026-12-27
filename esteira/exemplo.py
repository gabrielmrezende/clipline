"""`clipline exemplo`: um vídeo de verdade em cerca de um minuto, sem arquivo nenhum, sem agente e sem placa de vídeo.

Serve para ver se o computador está pronto. O texto é nosso, e o vídeo pode ser apagado pelo painel ou à mão."""

import json
import sys
import time

FORMATO = "9:16"
TEXTOS = {
    "pt": "Este vídeo saiu de um *texto*.\n\nVocê escreve.\nO Clipline escolhe a *letra*, o *ritmo* e a *cor*.\n\nTudo no seu *computador*.\n"
          "Nada é publicado sem o seu *clique*.\n\nAgora é a sua *vez*.",
    "en": "This video came from *text*.\n\nYou write.\nClipline picks the *type*, the *pace* and the *color*.\n\nAll on your *computer*.\n"
          "Nothing is posted without your *click*.\n\nNow it is your *turn*.",
}
NOMES = {"pt": "Exemplo", "en": "Example"}


def fazer(idioma: str, avisar) -> dict:
    from esteira.estudio import entrega, projeto as projetos, proposta

    comeco = time.monotonic()
    p = projetos.criar("tipografia-animada", NOMES[idioma], [], "", FORMATO, idioma, "", {})
    p = projetos.escrever_texto(p, "roteiro", TEXTOS[idioma])
    proposta.propor(p, None, avisar)
    e = entrega.exportar(p, avisar)
    return {"projeto": p.id, "arquivo": str(e.arquivo), "segundos": round(e.segundos, 1), "certo": e.certo,
            "achados": [a.mensagem for a in e.achados], "levou_s": round(time.monotonic() - comeco, 1)}


def do_terminal(args) -> int:
    from esteira.estudio.projeto import ErroProjeto
    from esteira.estudio_comandos import _andamento
    from esteira.midia import ErroMidia

    para = sys.stderr if args.json else sys.stdout
    try:
        feito = fazer(args.idioma, _andamento(para))
    except (ErroProjeto, ErroMidia) as erro:
        print(f"Erro: {erro}\nPara saber o que falta neste computador: clipline doctor", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(feito, ensure_ascii=False, indent=2))
        return 0 if feito["certo"] else 1
    for achado in feito["achados"]:
        print(f"  {achado}")
    print(f"Vídeo pronto: {feito['arquivo']} ({feito['segundos']} s, feito em {feito['levou_s']:.0f} s)")
    print("Para fazer com os seus arquivos: clipline skills, ou a aba Criar do painel.")
    return 0 if feito["certo"] else 1
