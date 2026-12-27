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

**Antes de rodar, uma mensagem só, com as duas perguntas:**

1. Qual idioma se fala nos vídeos? (`pt`, `en`, `es`...)
2. Posso baixar o que falta e pôr um atalho na área de trabalho? Diga o que vem: Python e pacotes, ffmpeg, modelos de
   rosto (39 MB), modelo de transcrição (3,1 GB com placa NVIDIA, 1,5 GB sem), bibliotecas da placa (1,3 GB, só com
   NVIDIA) e 40 músicas livres (320 MB). Tudo de endereço oficial.

Com o sim, dentro de `Automacao`, em segundo plano (leva de 5 a 30 minutos, conforme a internet):

| Sistema | Comando |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1 -Sim -Idioma pt` |
| macOS e Linux | `bash scripts/instalar.sh --sim --idioma pt` |

Sem o sim, rode sem `-Sim`: ele instala os pacotes e mostra a lista do resto, sem baixar. No fim, diga à pessoa a linha
"Próximo passo" que o instalador escreveu. Caiu no meio? Rode o mesmo comando: continua de onde parou.

## Consertar

`esteira doctor --so-faltas` diz só o que impede de trabalhar. `esteira preparar` lista tudo o que falta baixar, com
origem, tamanho e licença. Sem terminal ele não baixa: mostre a lista, peça o sim e rode `esteira preparar --sim`.

| Falta | Conserto |
|---|---|
| ffmpeg, legenda (libass), modelos, yt-dlp, músicas, placa NVIDIA | `esteira preparar` |
| ffmpeg no macOS | O `preparar` usa o Homebrew e a fórmula `ffmpeg-full`: a `ffmpeg` vem sem legenda. Sem o Homebrew, a pessoa instala pelo brew.sh |
| ffmpeg no Linux | O `sudo` pede a senha: mostre o comando e a pessoa roda no terminal dela |
| Python 3.12 ou 3.13 | O instalador traz um só para o clipline, em `bin/`. O do computador não muda |
| Painel sem build | Rode o instalador de novo. Sem Node.js 22.12, use o zip de uma versão, que já traz o painel |
| Placa NVIDIA não reconhecida | Tudo funciona no processador, só mais devagar. Não pare por isso |
| Pouco disco ou internet curta | `esteira preparar --essencial` deixa de fora as músicas e as bibliotecas da placa |
| Quem fala (vozes) | O `esteira preparar` traz o que precisa, sem conta nem token. Quem já usa o pyannote continua com o `HF_TOKEN` dele, e você nunca vê o valor |
| O painel diz que não há Claude Code nem Codex | O aplicativo sozinho não basta para o painel. A pessoa instala o Claude Code ou o Codex de terminal e entra na conta uma vez, ou pede os cortes aqui na conversa, que não precisa disso. Os lugares em que ele procura estão em `docs/automatico.md` |
| Travas do agente diferentes | Só a pessoa atualiza: mostre o comando de `travas/LEIA.md` |

No Codex, instalar e baixar pedem permissão de rede: peça no primeiro comando, junto com as duas perguntas.

## Limites

- Baixar e instalar programa pede o sim da pessoa. `-Sim` e `--sim` são para depois dele.
- Nunca peça, leia ou digite chave, senha ou token.
- `esteira init` cria o `clipline.toml` de um canal novo. Com um já existente, quem muda é o dono.
- Canal novo: pergunte uma vez se as fotos de licença livre podem entrar nos cortes sozinhas, com o crédito no post. Com o
  sim, mostre `fotos_livres = true`, em `[automatico]`, para a pessoa pôr no `clipline.toml`. Nunca escreva por ela.

Terminou quando o `esteira doctor --so-faltas` não mostra nada. Diga em uma frase o que ficou opcional e siga para o que a
pessoa pediu.
