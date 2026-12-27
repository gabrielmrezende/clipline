# Desenvolvimento: como o projeto é por dentro

Para quem vai mexer no código ou quer entender as escolhas. Para usar o Clipline, comece pelo
[README](../README.pt-BR.md). Para mandar uma mudança, leia também o [`CONTRIBUTING.md`](../CONTRIBUTING.md).

## A divisão do trabalho

- **A CLI em Python** faz o trabalho mecânico e repetível: transcrever, achar quem fala, enquadrar, limpar pausas,
  legendar, pôr música e imagens, montar e conferir.
- **O Claude Code ou o Codex** faz o trabalho de julgamento, com regras escritas: quais trechos viram corte, onde entra
  cada imagem, os textos dos posts e o calendário. Os arquivos que ele grava também podem ser escritos à mão.
- **O dono do canal** revisa e aprova. Nada é publicado sem um sim dele ao resumo da publicação.

As etapas conversam por arquivos JSON e Markdown na pasta de cada episódio (`palavras.json`, `vozes.json`,
`aprovados.json`, `montagem.json`, `pedidos.json`...). Cada etapa pode ser refeita sozinha, e o estado nunca fica só em
memória. A lista de etapas e comandos está em [`comandos.md`](comandos.md).

```mermaid
flowchart LR
    V[Episódio] --> T[transcrever<br/>Whisper]
    V --> VZ[vozes<br/>pyannote, opcional]
    T --> E{{agente escolhe<br/>os cortes}}
    E --> VAL[validar]
    VAL --> P[planos<br/>rostos e zoom]
    VZ --> P
    P --> PR[preparar<br/>pausas, legenda, música]
    PR --> I{{agente escolhe<br/>os momentos}}
    I --> IMG[imagens<br/>Wikimedia e IA]
    PR --> M[montar<br/>ffmpeg]
    IMG --> M
    M --> C[conferir-corte]
    C --> PA[painel<br/>revisão]
    PA --> A[[dono aprova]]
    A --> PUB[publicar<br/>resumo e confirmação]
```

Retângulos são comandos da CLI; hexágonos, decisões do agente; colchetes duplos, decisões do dono.

## Princípios de projeto

1. **Regras editoriais fora do código.** O estilo do canal fica em `Contexto/*.md` e orienta o agente. O código só lê o
   glossário de nomes.
2. **Cada etapa grava em disco e pode ser refeita sozinha.**
3. **Nada é sobrescrito sem `--forcar`**, para proteger as edições feitas à mão.
4. **Um corte com erro não derruba os outros.**
5. **Escrita confinada.** A esteira recusa gravar fora de `2 - Cortes/` e da própria pasta. `1 - Programas/` é só leitura.
6. **Humano no fim.** Só o dono aprova um corte, e publicar exige um sim dele ao resumo.
7. **Lógica pura separada de I/O.** Enquadramento, limpeza e legenda recebem dados e devolvem dados; o que toca modelo,
   ffmpeg ou rede é injetado e pode ser trocado por um falso nos testes.

## Tecnologias

| Peça | Para quê |
|---|---|
| Python 3.12 ou 3.13 | A esteira (`esteira/`) e a CLI |
| ffmpeg e ffprobe | Corte, filtros, medição de áudio e montagem; usa NVENC (`h264_nvenc`) e recua para `libx264` |
| faster-whisper | Transcrição com tempo por palavra: `large-v3` em CUDA ou `medium` em int8 no processador |
| pyannote `speaker-diarization-3.1` | Quem fala e quando (CUDA ou processador, opcional) |
| OpenCV YuNet e SFace | Detecção de rostos e a mesma pessoa entre cenas |
| Pillow | Folhas de contato, cartões de notícia e preparo das fotos |
| Wikimedia Commons API | Fotos com licença livre |
| OpenAI e Google (Gemini) | Imagens de IA, só com aprovação |
| yt-dlp | `baixar <url>` (opcional, extra `entrada`) |
| SDK do MCP e da Anthropic | Servidor MCP, revisão visual e classificador de pessoa real (opcionais, extras `mcp` e `ia`) |
| FastAPI e uvicorn | API do painel, com eventos da fila por SSE |
| React 18, TypeScript, React Router 7 e Vite 8 | Interface do painel |
| pytest, Vitest e Playwright | Testes |

A placa NVIDIA (CUDA 12) é opcional. O uso real, até aqui, foi numa RTX 4060 de 8 GB.

### Créditos de terceiros

| Item | Autor e licença | No repositório? |
|---|---|---|
| Músicas | Kevin MacLeod ([incompetech.com](https://incompetech.com)), CC BY 4.0 | Só o catálogo |
| Fonte da legenda: Montserrat | Julieta Ulanovsky e colaboradores, SIL OFL 1.1 | Sim (`assets/fonts/`) |
| Fonte do painel: Schibsted Grotesk | Bakken & Bæck para a Schibsted, SIL OFL 1.1 | Pelo npm (`@fontsource-variable`) |
| YuNet e SFace | OpenCV Zoo, MIT e Apache 2.0 | Não |
| Fotos | Wikimedia Commons, licença de cada arquivo, creditada nos posts | Não |

O código adaptado de outros projetos está em [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md). As marcas do canal e a do
clipline (`docs/marca/`) não fazem parte da licença do código.

## Estrutura do repositório

```text
Automacao/
├── AGENTS.md, CLAUDE.md  regras do agente
├── skills/               as skills do agente, fonte única
├── .claude/, .agents/    cópias das skills, comandos e o hook das travas
├── .claude-plugin/, .codex-plugin/   o plugin para o Claude Code e para o Codex
├── travas/               fonte das travas do agente
├── Contexto.exemplo/     modelos das regras editoriais do canal (.en, em inglês)
├── clipline.exemplo.toml configuração do canal
├── esteira/              pacote Python
│   ├── cli.py            ponto de entrada, um subcomando por etapa
│   ├── fazer.py, motor.py, julgamento.py, autoria.py   do link ao corte pronto
│   ├── ajustes.py, conferencia.py, consertos.py, estilo.py   refazer, conferir e medir o estilo
│   ├── transcrever.py, vozes.py, rostos.py, pessoas.py, enquadrar.py, planos.py
│   ├── acompanhar.py, dividida.py   acompanhamento suave e tela dividida
│   ├── limpeza.py, legenda.py, receita.py, musica.py, montar.py, render.py
│   ├── pedidos.py, wikimedia.py, imagens.py, imagens_no_video.py, cartao.py
│   ├── contrato.py, falantes.py, diagnostico.py, config.py, caminhos.py, canal.py, idiomas.py
│   ├── entrada.py        baixar por link (yt-dlp)
│   ├── mcp_servidor.py, revisao_visual.py, classificador.py   peças do agente
│   ├── estudio/          o Clipline Estúdio: linha do tempo, montagens, som e entrega
│   ├── imagens_ia/       provedores de imagem de IA
│   ├── painel/           API FastAPI do painel, fila persistente e eventos (SSE)
│   └── publicar/         YouTube, Instagram, TikTok, fila e tarefa agendada
├── painel-web/           interface do painel (React + TypeScript + Vite)
├── estudio/              as dez Skills do Estúdio, declaradas em arquivo
├── scripts/              instalação em um comando, atalho, build do painel e imagens do Estúdio
├── Dockerfile, compose.yaml  imagem em CPU com o painel
├── tests/                testes da esteira e da API
├── docs/                 documentação, marca e material de divulgação
│   └── historico/        auditorias, especificações e planos antigos, com data
├── musicas/              catálogo e uso da biblioteca (os .mp3 ficam fora do git)
├── modelos/              modelos de rosto e de texto (os .onnx ficam fora do git)
├── assets/               fonte da legenda
└── pyproject.toml
```

E as pastas do canal, ao lado do repositório:

```text
Meu Canal/
├── 0 - Entrada/      vídeos que o baixar traz por link (criada no primeiro uso)
├── 1 - Programas/    episódios gravados (a esteira só lê)
├── 2 - Cortes/       saída: uma pasta por episódio, uma subpasta por corte
├── 3 - Identidade/   logo e vídeos de encerramento
├── Contexto/         regras editoriais do canal (Markdown) e glossario.md
└── Automacao/        este repositório
```

Cada pasta grande tem um guia curto: [`docs/`](README.md), [`docs/historico/`](historico/README.md),
[`esteira/`](../esteira/README.md), [`estudio/`](../estudio/README.md) e [`scripts/`](../scripts/README.md). O mapa dos módulos e os
arquivos que ligam as etapas estão em [`arquitetura.md`](arquitetura.md).

## O agente no repositório

| Arquivo | Para quê |
|---|---|
| [`AGENTS.md`](../AGENTS.md) e [`CLAUDE.md`](../CLAUDE.md) | Regras invioláveis e como economizar contexto |
| [`skills/`](../skills) | As skills do agente. `.claude/skills/` e `.agents/skills/` são cópias feitas por `scripts/copiar_skills.py` |
| [`.claude/hooks/travas.py`](../.claude/hooks/travas.py) | Hook `PreToolUse`: nega confirmar, sobrescrever, credenciais e pastas protegidas |
| [`.claude/commands/`](../.claude/commands) | `/episodio`, `/corrigir-corte`, `/agendar` |
| [`docs/esquemas/`](esquemas) | Formato dos arquivos que o agente grava |
| [`Contexto.exemplo/`](../Contexto.exemplo) | Modelos das regras editoriais do canal |
| [`esteira/mcp_servidor.py`](../esteira/mcp_servidor.py) | Servidor MCP: status, trecho, validar, gravações pelo contrato, etapas que só fazem o que falta e resumos. Nenhuma ferramenta confirma |

Abra a sessão dentro de `Automacao/`: as travas só valem ali. As pastas irmãs entram pelo `.claude/settings.json`. Com o
servidor MCP ligado ([`mcp.md`](mcp.md)), dá para tirar o shell do agente. Detalhes e limites em
[`seguranca-do-agente.md`](seguranca-do-agente.md).

## Segurança e credenciais

- Nenhuma chave fica em arquivo. As chaves das APIs de imagem e das redes ficam no cofre de credenciais do sistema, pelo
  `keyring` (no Windows, o Gerenciador de Credenciais), com o prefixo do canal. O token do Hugging Face vem da variável
  `HF_TOKEN` e aparece mascarado nas mensagens de erro.
- O painel abre só em `127.0.0.1`. Na rede local (`--rede`), ele exige o código de acesso, com trava por aparelho, e a
  sessão dura 7 dias. Pedidos vindos de outra página são recusados e as respostas levam CSP.
- Gerar imagem de IA e publicar sempre mostram um resumo, com o custo ou o destino, antes de agir. Vídeo com imagem de IA
  vai com o rótulo nativo de conteúdo sintético (YouTube e TikTok direto), e foto livre no vídeo exige o crédito nos textos.
- Como relatar uma falha: [`SECURITY.md`](../SECURITY.md).

## Testes

```powershell
.venv\Scripts\python.exe -m pytest -n auto   # esteira e API do painel

cd painel-web
npm test                             # componentes do painel (Vitest)
npx playwright install chromium      # uma vez
npm run e2e                          # ponta a ponta, com um episódio falso
```

São mais de 1.900 testes da esteira, no Windows, no Linux e na CI. No macOS, nada foi rodado ainda.

Os testes não usam GPU, rede nem vídeos do canal. Modelos, APIs e downloads entram como dependências trocáveis por falsos,
e o ffmpeg de `bin/` gera vídeos sintéticos de poucos segundos quando é preciso. O teste com os modelos de rosto reais é
pulado se os `.onnx` não estiverem em `modelos/`. Nos testes de ponta a ponta, o painel roda com montagem e geração de
imagem falsas, e o teste das imagens falha se a página tentar acessar a internet.

Dois testes cuidam da documentação: `tests/test_links_da_documentacao.py` confere cada link e âncora, e
`tests/test_comandos_na_documentacao.py` exige que todo comando e toda opção da CLI estejam em [`comandos.md`](comandos.md).

## O que já foi feito e o que falta

Feito:

- [x] Esteira completa: transcrição, vozes, enquadramento, limpeza, legenda, música e montagem
- [x] Imagens: Wikimedia, cartões de notícia e IA com aprovação, já dentro do vídeo
- [x] Do link ao corte pronto em um comando, com conferência de cada corte
- [x] Dez skills de uma fonte só, para o Claude Code e o Codex, e servidor MCP para trabalhar sem shell
- [x] Painel: do link à aprovação, trecho pela transcrição, música, imagens, posts, calendário e publicação
- [x] Publicação no YouTube, Instagram e TikTok com resumo e confirmação, agendada no Windows, no Linux e no macOS, com o
  nome do canal nas tarefas
- [x] Configuração completa por canal no `clipline.toml` (pastas, identidade, idioma, legenda, voz, credenciais) e
  `clipline init`
- [x] Instalação com um comando e imagem Docker
- [x] Acompanhamento suave do rosto e tela dividida (opcionais)
- [x] Transcrição sem placa NVIDIA e entrada por link
- [x] Integração contínua com os testes, travas do agente por hook e licença MIT

Falta:

- [ ] Rodar num Mac de verdade
- [ ] Imagem Docker com GPU (CUDA) e com o `vozes`
- [ ] Edição avançada do painel em inglês e em outros idiomas

As auditorias, as especificações e os planos de cada funcionalidade, como foram escritos na época, estão em
[`historico/`](historico/README.md).

## Todos os documentos

O [índice](README.md) tem a mesma lista, separada pelo que você quer fazer.

| Documento | Conteúdo |
|---|---|
| [`instalacao.md`](instalacao.md) | Instalação em um comando, Docker, o que o git não traz e ferramentas do repositório |
| [`automatico.md`](automatico.md) | `fazer` e `refazer`: do link ao corte pronto |
| [`comandos.md`](comandos.md) | Todos os comandos e opções |
| [`operacao.md`](operacao.md) | Passo a passo de um episódio, do vídeo à publicação |
| [`configuracao.md`](configuracao.md) | O `clipline.toml`, chave por chave, e o `clipline init` |
| [`entrada-e-idiomas.md`](entrada-e-idiomas.md) | Sem GPU NVIDIA, canal em outro idioma, `baixar <url>`, licenças e tamanhos de imagem |
| [`enquadramento.md`](enquadramento.md) | Quadro cheio, quem fala, imagem dividida, acompanhamento suave e tela dividida |
| [`conferencia.md`](conferencia.md) | O que é medido em cada corte pronto e o que é consertado |
| [`estilo.md`](estilo.md) | Medir os Shorts do canal e comparar com a esteira |
| [`estudio.md`](estudio.md) | O Clipline Estúdio: as dez Skills, a voz, os projetos e como criar uma Skill |
| [`estudio-relatorio.md`](estudio-relatorio.md) | O que foi testado no Estúdio, o que não foi, as decisões e os limites |
| [`vigiar.md`](vigiar.md) | O episódio novo do canal vira cortes sozinho, com aviso no celular |
| [`resultados.md`](resultados.md) | Quanto cada corte publicado rendeu |
| [`painel.md`](painel.md) | Instalar, abrir e usar o painel |
| [`painel-revisao.md`](painel-revisao.md) | Player, áreas das redes, remoções, confirmações, blocos e tema |
| [`publicacao.md`](publicacao.md) | Tarefa agendada no Windows, Linux e macOS, registro, trava e extras do YouTube |
| [`mcp.md`](mcp.md) | Servidor MCP, revisão visual e classificador de pessoa real |
| [`seguranca-do-agente.md`](seguranca-do-agente.md) | Travas do agente, defesa do painel e limites |
| [`arquitetura.md`](arquitetura.md) | O mapa do código: cada módulo, os arquivos entre as etapas e as regras |
| [`esquemas/`](esquemas) | JSON Schema dos arquivos que o agente grava e da linha do tempo do Estúdio |
| [`historico/`](historico/README.md) | Auditorias, especificações e planos antigos |
| [`divulgacao/`](divulgacao) e [`midia/`](midia) | Material para divulgar o projeto e os vídeos do README |
| [`CHANGELOG.md`](../CHANGELOG.md) | O que mudou em cada versão |
