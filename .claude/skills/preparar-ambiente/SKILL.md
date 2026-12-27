---
name: preparar-ambiente
description: Installs clipline and fixes the environment (Python, ffmpeg, GPU, Whisper, face models, review panel). Instala o clipline e conserta o que faltar. Use when the user says "install clipline", "set this up", "instala isso", "prepara o ambiente", "deu erro de ffmpeg", "não acha a GPU", when `esteira doctor` reports a failure, or when another clipline skill finds no `.venv`.
---

# Preparar o ambiente

## Instalar

O clipline fica **dentro da pasta do canal**: as pastas `1 - Programas`, `2 - Cortes` e `Contexto` nascem ao lado dele.

```powershell
git clone https://github.com/gabrielmrezende/clipline "<pasta do canal>\Automacao"
```

Depois, dentro de `Automacao`:

| Sistema | Comando |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1` |
| Linux e macOS | `scripts/instalar.sh` |

O script cria o `.venv`, o painel e as pastas, e termina com o `doctor`. Rodar de novo não estraga nada.

## Consertar

Rode `esteira doctor` e resolva **só o que ele apontar**, de cima para baixo. Rode de novo até ficar limpo.

| Falta | Conserto |
|---|---|
| ffmpeg | Windows: `winget install Gyan.FFmpeg`. macOS: `brew install ffmpeg`. Linux: pacote `ffmpeg` da distribuição |
| Python 3.12 ou 3.13 | Windows: `winget install Python.Python.3.13` |
| Modelos de rosto | `modelos/LEIA.md`: diga nome, origem e tamanho (38 MB) e peça o sim antes de baixar |
| GPU não reconhecida | Tudo funciona na CPU, só mais devagar. Não pare por isso |
| Músicas | `esteira musicas baixar` traz a biblioteca livre (CC BY 4.0) |
| Token do pyannote | Opcional, separa quem fala. A pessoa cria a conta e põe em `HF_TOKEN`; você nunca vê o valor |
| Travas do agente diferentes | Só a pessoa atualiza: mostre o comando de `travas/LEIA.md` |

## Limites

- Diga antes o que vai instalar e quanto baixa. O modelo de transcrição tem cerca de 3 GB na GPU e 1,5 GB na CPU, só na
  primeira vez.
- Nunca peça, leia ou digite chave, senha ou token.
- `esteira init` cria o `clipline.toml` de um canal novo. Com um já existente, quem muda é o dono.

Terminou quando o `doctor` não mostra falha. Diga em uma frase o que ficou opcional e siga para o que a pessoa pediu.
