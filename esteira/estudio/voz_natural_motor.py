"""O programa que fala com a voz natural. Roda no ambiente próprio dela (voz_natural.py o abre), com torch e voxcpm, e por
isso não importa nada da esteira.

    python -I voz_natural_motor.py <pasta do modelo>

Cada linha da entrada é um pedido em JSON, e cada linha da saída, a resposta. O som volta num arquivo: float32, mono.
    {"texto", "descricao", "semente", "saida"}                      inventa uma voz a partir da descrição
    {"texto", "referencia", "dito", "semente", "saida"}             fala com a voz da referência
`dito` é o que a referência diz. Vazio: usa só o timbre, para falar outra língua.
"""

import json
import os
import sys

import numpy as np

PASSOS = 10
FIRMEZA = 2.0  # quanto a fala obedece ao texto e à voz pedida; os dois são os valores dos autores do modelo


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
        from voxcpm import VoxCPM

        modelo = VoxCPM(pasta, zipenhancer_model_path=None, enable_denoiser=False, optimize=False, device="cuda")
    except Exception as erro:  # noqa: BLE001 - vira mensagem para quem abriu o programa
        _responder(respostas, erro=f"{type(erro).__name__}: {erro}")
        return 1
    motor = modelo.tts_model
    _responder(respostas, pronto=True, taxa=motor.sample_rate)

    vozes: dict[tuple[str, str], dict] = {}  # a referência é lida uma vez só
    for linha in sys.stdin:
        pedido = json.loads(linha)
        try:
            texto, voz = " ".join(pedido["texto"].split()), None
            if referencia := pedido.get("referencia"):
                chave = (referencia, pedido.get("dito", ""))
                if chave not in vozes:
                    vozes[chave] = motor.build_prompt_cache(
                        reference_wav_path=referencia, prompt_text=chave[1] or None,
                        prompt_wav_path=referencia if chave[1] else None)
                voz = vozes[chave]
                texto = f" {texto}" if chave[1] else texto
            else:
                texto = f"({pedido['descricao']}){texto}"
            torch.manual_seed(pedido["semente"])
            som, _, _ = next(motor._generate_with_prompt_cache(
                target_text=texto, prompt_cache=voz, max_len=4096, inference_timesteps=PASSOS, cfg_value=FIRMEZA,
                retry_badcase=True))
            som.squeeze(0).float().numpy().astype(np.float32).tofile(pedido["saida"])
            _responder(respostas, feito=True)
        except Exception as erro:  # noqa: BLE001
            _responder(respostas, erro=f"{type(erro).__name__}: {erro}")
    return 0


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    raise SystemExit(principal(sys.argv[1]))
