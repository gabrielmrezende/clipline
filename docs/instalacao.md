# Instalação em um comando, Docker e ferramentas do repositório

## Instalar em um comando

Clone o repositório dentro da pasta do canal (a esteira usa a pasta *acima* do clone como raiz) e rode:

```powershell
# Windows
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1 -Idioma pt
```

```bash
# macOS e Linux (também roda no Git Bash do Windows)
bash scripts/instalar.sh --idioma pt
```

Ou cole no Claude Code ou no Codex: "Instala o clipline de https://github.com/gabrielmrezende/clipline na pasta do meu
canal". A skill `preparar-ambiente` faz o resto.

O script:

1. acha o Python 3.12 ou 3.13. Sem nenhum, oferece baixar o 3.13 só para o clipline, em `bin/python/`, com o
   [uv](https://github.com/astral-sh/uv) (versão e SHA-256 fixos no script). O Python do computador não muda;
2. confere se o painel já vem pronto. No zip de uma versão, vem, e o Node não é preciso. No clone, monta com o Node 22.12
   ou mais novo; sem ele, oferece instalar (winget ou Homebrew) ou segue sem o painel;
3. cria o `.venv` e instala o pacote com os extras `painel` e `entrada` (o `baixar` por link);
4. cria `1 - Programas/`, `2 - Cortes/`, `3 - Identidade/` e `Contexto/` ao lado do repositório se faltarem, com o
   `esteira init --sem-perguntas`, que também grava um `clipline.toml` para o canal novo. Com um `clipline.toml` ou a
   variável `CLIPLINE_RAIZ`, as pastas são as da configuração e o script não mexe nelas; com as pastas já no lugar e sem
   `clipline.toml`, também não (nenhum `clipline.toml` aparece onde hoje não há);
5. roda o `esteira preparar`, que baixa o resto (veja abaixo);
6. mostra o que ainda impede de fazer cortes (`esteira doctor --so-faltas`), oferece um atalho do painel na área de
   trabalho (Windows e macOS) e escreve o próximo passo.

Rodar de novo não estraga nada: o `.venv` é reaproveitado, os pacotes só são atualizados e nenhuma pasta ou regra do
canal é sobrescrita. Se o `.venv` existente for de outro Python, o script para e pede para apagá-lo.

| Opção | Para quê |
|---|---|
| `-Sim` / `--sim` | Responde sim a tudo: baixa e cria o atalho sem perguntar |
| `-Idioma pt` / `--idioma pt` | Idioma falado nos vídeos, repassado ao `esteira init` |
| `-Canal "Nome"` / `--canal "Nome"` | Nome do canal, repassado ao `esteira init` |
| `-SemPainel` / `--sem-painel` | Não prepara o painel e dispensa o Node |
| `-SemAtalho` / `--sem-atalho` | Não oferece o atalho |
| `-Dev` / `--dev` | Instala também o extra `dev` (pytest e ruff), para mexer no código |
| `CLIPLINE_PYTHON` (variável) | Caminho de um Python 3.12 ou 3.13 específico |

Sem ninguém para responder (um agente, a CI) e sem `-Sim`, cada pergunta vale "não": o script instala os pacotes, mostra a
lista do que falta baixar e o comando para baixar depois.

Para separar quem fala, o extra `vozes-locais` basta (cerca de 20 MB, sem conta e sem GPU):
`python -m pip install -e ".[vozes-locais]"`. Os modelos (35 MB) vêm no primeiro uso. O `torch` e o `pyannote` (extra
`vozes`) continuam à parte, para quem já tem o `HF_TOKEN` (veja [Vozes](#vozes-quem-fala-e-quando)).

## O que o git não traz: `clipline preparar`

```powershell
.venv\Scripts\python.exe -m esteira preparar
```

Sem pasta, o comando prepara o computador. (Com a pasta de um episódio, `preparar` continua sendo a etapa que enquadra e
legenda os cortes.) Ele lista só o que falta, com origem, tamanho e licença, pergunta uma vez e baixa:

| O quê | De onde | Tamanho | Licença |
|---|---|---|---|
| ffmpeg com legenda (libass) | winget `Gyan.FFmpeg`, Homebrew `ffmpeg-full`, apt ou pacman | 264 MB no Windows | GPL |
| Modelos de rosto | opencv_zoo, no GitHub | 39 MB | MIT e Apache 2.0 |
| yt-dlp | PyPI | 3 MB | Unlicense |
| Bibliotecas da placa NVIDIA (opcional) | PyPI (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`) | 1,3 GB | da NVIDIA |
| Modelo de transcrição | Systran, no Hugging Face | 3,1 GB com placa, 1,5 GB sem | MIT |
| 40 músicas (opcional) | incompetech.com | 320 MB | CC BY 4.0, com crédito |

- `--sim` não pergunta. `--essencial` deixa de fora as músicas e as bibliotecas da placa.
- `--faltas` não baixa nada: diz numa frase o que ainda falta e o comando que resolve. É a última linha do instalador.
- Pode rodar de novo quando quiser: o que já está no lugar é pulado. Queda de internet ou janela fechada não perdem o que já
  veio dos modelos: o download continua dali.
- Os modelos têm endereço, tamanho e SHA-256 fixos. Um arquivo diferente do esperado é apagado e nunca é usado.
- O modelo de transcrição fica fora do repositório, em `~/.cache/clipline/` (ou em `HF_HOME`, se você mudou), e serve a
  todos os canais do computador. Quem já o tem no cache do Hugging Face não baixa de novo.
- As bibliotecas da placa saíram da instalação básica e são o extra `gpu`. Para pôr à mão: `pip install -e ".[gpu]"`. Quem
  já as tinha continua com elas.
- No macOS, a fórmula `ffmpeg` do Homebrew vem sem a libass, e a legenda não sai. A `ffmpeg-full` tem, e o clipline a acha
  sozinho.

O `fazer` confere o essencial antes de começar (ffmpeg com legenda, modelos de rosto, espaço no disco e, para um link, o
yt-dlp). Num terminal, oferece baixar na hora; fora dele, para e diz o comando.

## Zip de uma versão

`python scripts/gerar_zip.py` gera `dist/clipline-<versão>.zip` com o último commit e o painel já montado. Quem instala por
ele não precisa do git nem do Node. O script não publica nada.

## Docker

A imagem tem a esteira em CPU (com o ffmpeg do Debian, que renderiza com `libx264`), o painel e o `baixar` (yt-dlp).
O `transcrever` roda na CPU (`--dispositivo auto` escolhe sozinho: modelo `medium` em int8, bem mais lento que numa
GPU NVIDIA). O `vozes` precisa do `torch` e do `pyannote`, que não entram na imagem: rode-o fora dela.

```bash
docker compose up --build                                   # painel em http://localhost:8765
docker compose run --rm clipline python -m esteira doctor
docker compose run --rm clipline python -m esteira status "/canal/2 - Cortes/<episódio>"
```

O `compose.yaml` monta as pastas do canal (por padrão, a pasta acima do repositório; troque com
`CLIPLINE_CANAL=/caminho/do/canal`): `1 - Programas/`, `3 - Identidade/` e `Contexto/` só para leitura e
`2 - Cortes/` para gravação. Também monta `musicas/` e `modelos/` do repositório e guarda os downloads do Whisper num
volume. As pastas precisam existir; o script de instalação cria as que faltam. Para baixar os modelos sem o script:
`docker compose run --rm clipline python -m esteira preparar`. O contêiner roda sem root, com o
uid 1000; no Linux, se o seu usuário tiver outro uid, acrescente `user: "<uid>:<gid>"` ao serviço para ele conseguir
gravar em `2 - Cortes/` e `musicas/`.

O painel publica a porta só em `127.0.0.1` do computador. Dentro do contêiner ele escuta em todas as interfaces
(`scripts/painel_conteiner.py`, que se recusa a rodar fora de um contêiner), porque o Docker não alcança o
`127.0.0.1` de dentro. Para abrir no celular, use o painel fora do Docker com `--rede` e o código de acesso.

Publicar não funciona no contêiner: as credenciais ficam no Gerenciador de Credenciais do Windows.

## Ferramentas do repositório

- **pre-commit:** `pip install pre-commit && pre-commit install` liga as conferências antes de cada commit: o mesmo
  `ruff check` da CI, arquivo grande esquecido (mais de 1 MB), conflito de merge, nome que o Windows não aceita e
  JSON, TOML e YAML válidos. Nenhum hook reescreve arquivo.
- **`requirements-ci.txt`:** as dependências da CI em versões fixas. Para reproduzir a CI num venv limpo:
  `python -m pip install -r requirements-ci.txt` e depois `python -m pytest -n 4`.
- **Dependabot:** uma vez por mês, um pull request com as versões menores e as correções de cada ecossistema (pip, npm
  e GitHub Actions) e um pull request por versão maior. O React 19 fica de fora até a rodada própria.
- **Teste de ponta a ponta em paralelo:** `ESTEIRA_E2E_PORTA=8777 npm run e2e` sobe o painel de teste em outra porta
  (o padrão é 8766), para rodar duas cópias do repositório ao mesmo tempo.

## O que o git não traz

O `clipline doctor` diz o que falta de cada item. Rode os comandos na pasta do clipline.

| O quê | Como |
|---|---|
| ffmpeg e ffprobe | Windows: `winget install Gyan.FFmpeg`. macOS: `brew install ffmpeg`. Linux: o pacote `ffmpeg` da distribuição. Também servem dentro de `bin/` |
| Modelos de rosto (38 MB) | Dois arquivos do [OpenCV Zoo](https://github.com/opencv/opencv_zoo), em `modelos/`: `face_detection_yunet_2023mar.onnx` e `face_recognition_sface_2021dec.onnx`. Os links estão em [`modelos/LEIA.md`](../modelos/LEIA.md) |
| yt-dlp, para baixar por link | `.venv\Scripts\python.exe -m pip install -e ".[entrada]"` |
| Músicas | `.venv\Scripts\clipline musicas baixar` traz as 40 faixas de `musicas/aprovadas.json`, do [incompetech.com](https://incompetech.com). O git guarda só o catálogo. Para escolher outras, `musicas propor` sugere uma seleção por clima |
| Modelo de transcrição | Vem sozinho na primeira transcrição: cerca de 3 GB com placa NVIDIA, 1,5 GB sem |

No Linux e no macOS, troque `.venv\Scripts\` por `.venv/bin/`.

### Vozes: quem fala e quando

É opcional. Sem ele, o enquadramento segue o rosto que aparece. O comando `vozes` precisa de duas coisas:

1. o extra `vozes` (`torch` 2.5.1 e `pyannote.audio`): `pip install -e ".[vozes]"`. O comando certo do `torch` para a sua
   placa está em [pytorch.org](https://pytorch.org/get-started/previous-versions/);
2. um token do Hugging Face com acesso ao `pyannote/speaker-diarization-3.1`, na variável `HF_TOKEN`.

### Extras opcionais

`entrada` (yt-dlp, para o `baixar`), `mcp` (servidor MCP) e `ia` (revisão visual e classificador de pessoa real):
`pip install -e ".[entrada,mcp,ia]"`.
