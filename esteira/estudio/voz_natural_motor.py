"""O programa que fala com a voz natural. Roda no ambiente próprio dela (voz_natural.py o abre), com torch e qwen-tts, e
por isso não importa nada da esteira.

    python -I voz_natural_motor.py <pasta do modelo>

Cada linha da entrada é um pedido em JSON, e cada linha da saída, a resposta. O som volta em arquivos: float32, mono.
    {"textos", "saidas", "idioma", "semente", "descricao"}            inventa uma voz a partir da descrição
    {"textos", "saidas", "idioma", "semente", "referencia", "dito"}   fala com a voz da referência
Os textos de um pedido são feitos de uma vez, o que é bem mais rápido do que um por um. `dito` é o que a referência diz.
Vazio: usa só o timbre, para falar outra língua.
"""

import json
import os
import sys

import numpy as np

QUADROS_POR_SEGUNDO = 12.5
LETRAS_POR_SEGUNDO = 5  # ninguém lê mais devagar: o que passar disso é o modelo que não achou o fim


def _responder(saida, **dados) -> None:
    print(json.dumps(dados, ensure_ascii=False), file=saida, flush=True)


def principal(pasta: str) -> int:
    # As bibliotecas escrevem na saída padrão: a das respostas fica só para as respostas.
    respostas = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        import torch

        if not torch.cuda.is_available():
            _responder(respostas, erro="a placa de vídeo não respondeu")
            return 1
        from qwen_tts import Qwen3TTSModel

        modelo = Qwen3TTSModel.from_pretrained(
            pasta, device_map="cuda:0", dtype=torch.bfloat16, attn_implementation="sdpa")
    except Exception as erro:  # noqa: BLE001 - vira mensagem para quem abriu o programa
        _responder(respostas, erro=f"{type(erro).__name__}: {erro}")
        return 1
    _responder(respostas, pronto=True)

    vozes = {}  # a referência é lida uma vez só
    for linha in sys.stdin:
        pedido = json.loads(linha)
        try:
            textos, idioma = pedido["textos"], pedido["idioma"]
            limite = int((max(map(len, textos)) / LETRAS_POR_SEGUNDO + 3) * QUADROS_POR_SEGUNDO)
            if referencia := pedido.get("referencia"):
                chave = (referencia, pedido["dito"])
                if chave not in vozes:
                    vozes[chave] = modelo.create_voice_clone_prompt(
                        ref_audio=referencia, ref_text=chave[1] or None, x_vector_only_mode=not chave[1])
                torch.manual_seed(pedido["semente"])
                sons, taxa = modelo.generate_voice_clone(
                    text=textos, language=[idioma] * len(textos), voice_clone_prompt=vozes[chave],
                    max_new_tokens=limite)
            else:
                torch.manual_seed(pedido["semente"])
                sons, taxa = modelo.generate_voice_design(
                    text=textos, language=[idioma] * len(textos), instruct=[pedido["descricao"]] * len(textos),
                    max_new_tokens=limite)
            for som, saida in zip(sons, pedido["saidas"], strict=True):
                np.asarray(som, np.float32).tofile(saida)
            _responder(respostas, taxa=taxa)
        except Exception as erro:  # noqa: BLE001
            _responder(respostas, erro=f"{type(erro).__name__}: {erro}")
    return 0


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    raise SystemExit(principal(sys.argv[1]))
