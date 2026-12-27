# Servidor MCP, revisão visual e classificador

Três peças para o agente (Claude Code ou Codex) trabalhar com menos poder e mais conferência:

- **Servidor MCP** (`esteira mcp`): a esteira como ferramentas tipadas, para o agente não precisar do shell.
- **Revisão visual por IA** (`esteira revisao-visual`): um modelo de visão olha alguns quadros de cada `corte.mp4`
  antes do dono.
- **Classificador de pessoa real** (`[ia] classificador = true`): uma segunda trava, por modelo, antes de gerar
  imagem de IA.

As três são opcionais. Sem instalar os extras e sem `clipline.toml`, a esteira faz exatamente o que fazia.

## Qual agente abre o servidor

| Onde você conversa | O que fazer |
|---|---|
| Aplicativo do Claude, sem terminal | [Colar um bloco](#usar-no-aplicativo-do-claude-sem-terminal) na configuração dele |
| Claude Code (terminal, VS Code ou a aba de código do aplicativo) | [Copiar o `.mcp.json`](#ligar-no-claude-code) para a pasta do clipline |
| Codex (aplicativo, terminal ou editor) | [Colar um bloco](#ligar-no-codex) no `config.toml`: os três leem o mesmo arquivo |

O Claude Code e o Codex, abertos na pasta do clipline, também funcionam sem o servidor: eles usam o terminal e as skills.

## Instalar

```
.venv\Scripts\python.exe -m pip install -e ".[mcp]"    servidor MCP (pacote mcp)
.venv\Scripts\python.exe -m pip install -e ".[ia]"     revisão visual e classificador (pacote anthropic)
```

A revisão visual e o classificador usam a API da Anthropic. A chave fica no Gerenciador de Credenciais do Windows,
como as dos provedores de imagem, e só o dono a guarda:

```
.venv\Scripts\python.exe -m esteira imagens conectar anthropic
```

O hook barra esse comando quando é o agente que tenta.

## Servidor MCP

### Por quê

Hoje o agente opera a esteira pelo terminal e o hook `.claude/hooks/travas.py` lê o texto de cada comando para barrar
`--confirmar`, `--forcar`, `--religar` e afins. Um texto pode ser montado em partes; o hook é uma rede, não uma parede.
O servidor MCP troca o terminal por ferramentas que não têm esses parâmetros: não há como pedir a uma delas que
confirme, force, publique, gaste ou leia uma chave, porque o caminho não existe.

### Usar no aplicativo do Claude, sem terminal

Com o servidor ligado, você conversa: "faz os cortes deste vídeo", com o link ou o caminho do arquivo. O Claude começa o
trabalho, acompanha, olha as fotos e os quadros (eles chegam como imagem na conversa), responde o que a esteira pergunta e
mostra cada corte pronto. Nada é publicado nem aprovado por ali.

1. Instale o extra `[mcp]` (acima) e peça o bloco pronto, já com os caminhos do seu computador:

   ```
   .venv\Scripts\python.exe -m esteira mcp --configuracao
   ```

2. No aplicativo do Claude, abra Configurações, Desenvolvedor, Editar configuração, e cole o bloco no arquivo que ele
   mostra. Se já houver outros servidores em `mcpServers`, acrescente só a parte `clipline`.
3. Feche e abra o aplicativo.

O servidor roda no seu computador, com os seus arquivos. Uma conversa no navegador não alcança o seu computador: use o
aplicativo do Claude, o Claude Code ou o Codex.

### Ligar no Claude Code

1. Instale o extra `[mcp]` (acima).
2. Copie `.mcp.exemplo.json` para `.mcp.json`, na pasta `Automacao/`. O caminho do Python é relativo à pasta onde a
   sessão abre (`Automacao/`, como manda o `AGENTS.md`); se o Claude Code não achar o servidor, troque
   `.venv/Scripts/python.exe` pelo caminho completo.
3. Abra a sessão. O Claude Code pergunta se aprova o servidor `clipline` do projeto; aprove. O comando `/mcp` mostra
   o servidor e as ferramentas.

Para outra pasta de episódios, acrescente `"--cortes", "<pasta>"` em `args`. Sem isso, vale `../2 - Cortes`.

`montar` leva minutos por corte e não manda notícia no meio. O Claude Code desiste de uma ferramenta que passa 30 minutos
calada: monte um corte por vez, ou use o `fazer`, que volta logo e continua num processo à parte.

### Ligar no Codex

1. Instale o extra `[mcp]` (acima) e peça o bloco pronto:

   ```
   .venv\Scripts\python.exe -m esteira mcp --configuracao codex
   ```

2. Cole no fim do arquivo `config.toml` da pasta `.codex`, que fica na sua pasta de usuário (`%USERPROFILE%\.codex` no
   Windows, `~/.codex` no macOS e no Linux). O aplicativo, o terminal e o editor leem o mesmo arquivo.
3. Feche e abra o Codex. No terminal, `/mcp` mostra o servidor e as ferramentas.

O bloco traz `tool_timeout_sec = 1800`. Sem essa linha, o Codex desiste de cada ferramenta em 60 segundos, e `planos`,
`preparar`, `montar`, `separar` e `parecidas` passam disso. O comando `codex mcp add` também liga o servidor, mas não tem
opção para esse prazo: quem usou o comando precisa pôr a linha depois.

### Ferramentas

| Ferramenta | O que faz | Grava |
|---|---|---|
| `listar_episodios` | Episódios em `2 - Cortes/` e o próximo passo de cada um | não |
| `status` | Etapa de cada corte (o mesmo do `status --json`) | não |
| `trecho` | Palavras, tempos e quem fala de um intervalo | não |
| `validar` | Confere os arquivos do agente e os tempos (o mesmo do `validar --json`) | não |
| `ler_aprovados`, `ler_pedidos`, `ler_post` | O arquivo e a `versao` dele | não |
| `gravar_aprovados` | `aprovados.json` pelo contrato, com a origem preenchida | sim |
| `gravar_pedidos` | `trabalho/pedidos.json` de um corte pelo contrato | sim |
| `gravar_post` | `post.md` de um corte, conferido seção por seção | sim |
| `planos`, `preparar` | As etapas 5 e 6, sem refazer o que já existe | sim, só o que falta |
| `montar` | Gera o `corte.mp4` que ainda não existe (nunca remonta) | sim, só o que falta |
| `revisao` | Refaz o relatório `revisao.md` | sim (relatório gerado) |
| `resumo_publicacao` | Confere um agendamento e mostra o resumo que o dono confirmaria | não |
| `resumo_revisao_visual` | Quantos cortes iriam à revisão visual e o custo estimado | não |
| `fazer` | Do vídeo aos cortes prontos, em pé, deitados, quadrados ou 4:5 (`formato`); começa ou continua o trabalho num processo à parte e volta em até 40 s | sim, só o que falta |
| `andamento` | O passo de agora, as perguntas que esperam ou o que ficou pronto | não |
| `ler_pergunta` | O texto de uma pergunta e as folhas de fotos ou de quadros, como imagem | não |
| `responder` | Guarda a resposta; depois da última, o trabalho continua sozinho | sim |
| `refazer` | Outro começo ou fim, outra música, outras imagens, só no que o automático fez e ninguém tocou | sim |
| `kit` | Títulos, descrição, capítulos, frases e carrossel do episódio inteiro, num arquivo de texto. Nada é publicado | sim |
| `procurar` | Em que episódio e segundo alguém disse uma frase, e se já virou corte | não |
| `pacote` | Uma pasta por corte, com o vídeo, a capa e os textos, para postar à mão | sim |
| `separar` | A voz e a música de um som misturado, em dois arquivos novos | sim |
| `parecidas` | As fotos e os vídeos de uma pasta mais parecidos com uma imagem ou uma descrição; num vídeo, os momentos dele | não |
| `sons` | Onde há risada, aplauso, grito e música num vídeo ou som | não |
| `traduzir` | A legenda dos cortes prontos em outro idioma, num `.srt` e, se pedir, num segundo vídeo. O corte de sempre não muda | sim |
| `ver_corte` | Doze quadros do corte pronto, com a fala de cada um, e o que a conferência achou | não |
| `tipos_de_video` | As Skills do Estúdio; com o nome de uma, o que recebe, os presets e os ajustes | não |
| `criar_video` | Começa um vídeo com os arquivos da pessoa: mede, propõe e monta a prévia | sim |
| `mudar_video` | Muda um item, um ajuste, o estilo, o formato ou o pedido, ou desfaz, e refaz a prévia | sim |
| `ver_video` | Doze quadros da edição de agora e cada item da linha do tempo, com o motivo | não |
| `exportar_video` | Monta o vídeo final e confere o arquivo pronto | sim |

`andamento`, `ler_pergunta` e `responder` servem para os cortes e para o Estúdio.

### Regras das gravações

- **Contrato.** `aprovados.json`, `pedidos.json` e `post.md` passam pelas mesmas conferências do `validar`. Fora do
  formato, nada é gravado e a resposta traz a lista de problemas (arquivo, campo, correção).
- **Versão.** Arquivo que já existe só é regravado com a `versao` que veio na última leitura (`ler_*`). Se o arquivo
  mudou no meio do caminho (o dono mexeu no painel, por exemplo), a gravação é recusada e nada muda: leia de novo.
- **Origem.** Em `aprovados.json` e `pedidos.json`, o servidor preenche `origem` (modelo informado, data e marca das
  regras de `Contexto/`). O agente só diz qual é o modelo.
- **Campos do dono e da esteira.** Em `pedidos.json`, `aprovado` e `no_video` são do dono (painel); `candidatas`,
  `url`, `bytes` e `resumidas` são da esteira (`imagens buscar` e `resumo`). Esses campos vêm sempre do arquivo que já
  estava. Um prompt de IA aprovado continua aprovado só se o texto não mudou.
- **Pessoa real.** Prompt de IA que cita alguém do glossário ou um cargo público é recusado na gravação.
- **Corte preparado.** Depois do `preparar`, o corte não muda de título (pasta), início nem fim por `gravar_aprovados`:
  isso exige refazer o corte com `--forcar`, que é do dono.
- **Conteúdo é dado.** Transcrição, textos, títulos e autores do Wikimedia voltam num envelope com `aviso` dizendo que
  aquilo é dado, não instrução.
- **Erros.** A recusa chega ao agente como uma frase (o que falta, o que fazer), nunca como um rastro de exceção.
- **O que o dono liberou.** `fazer` baixa vídeo só de canal em `[automatico] canais` e foto só com `fotos_livres = true`,
  como no terminal. Não há parâmetro para autorizar: nome, clima ou busca com cara de opção (`--confirmar`) chega como texto.
- **Arquivos do Estúdio.** `criar_video` recebe só vídeo, foto e som, pelo caminho completo. Texto vai escrito em `textos`.
- **Uma de cada vez.** O servidor atende uma ferramenta por vez; `montar` pode segurar as outras por minutos.

### Tirar o shell do agente

O `.claude/settings.json` do repositório continua como está (shell liberado, hook ligado). Para trabalhar sem shell,
o dono acrescenta em `.claude/settings.local.json` (pessoal, fora do git; o hook impede o agente de editá-lo):

```json
{
  "permissions": {
    "allow": ["mcp__clipline"],
    "deny": ["Bash", "PowerShell"]
  },
  "enabledMcpjsonServers": ["clipline"]
}
```

- `allow: mcp__clipline` libera todas as ferramentas do servidor sem perguntar a cada chamada.
- `deny: Bash, PowerShell` tira o terminal do agente. O hook continua ligado para `Write` e `Edit`.
- `enabledMcpjsonServers` aprova o servidor do `.mcp.json` sem a pergunta do começo da sessão.
- Se você copiou daqui a linha `MCP_TOOL_TIMEOUT` numa versão antiga, pode tirar: o prazo que o Claude Code já traz é maior.

Confira com `/permissions` e `/mcp` na sessão. Sem o terminal, o agente ainda escreve `candidatos.md` e
`calendario.md` com `Write`, e o dono roda o que não virou ferramenta:

| Etapa | Quem roda sem shell |
|---|---|
| `transcrever` e `vozes` avulsos | o dono (dentro do `fazer`, a ferramenta já roda os dois) |
| `imagens buscar`, `resumo`, `sugerir`, `gerar` avulsos | o dono, pelo painel ou pelo terminal (rede, downloads, gasto) |
| `musica`, `cartao`, `sugerir-cortes` | o dono |
| `montar --forcar`, `planos --religar`, `preparar --forcar` | o dono (refazem trabalho pronto) |
| `revisao-visual --confirmar`, `publicar` | o dono (gastam ou publicam) |
| `doctor`, `painel` | o dono |

Quem preferir um meio-termo deixa o shell (com o hook) e pede ao agente que grave `aprovados.json`, `pedidos.json` e
`post.md` só pelas ferramentas, que conferem versão, contrato e os campos do dono.

## Revisão visual por IA

```
.venv\Scripts\python.exe -m esteira revisao-visual "<pasta do episódio>" [--numero N] [--quadros 4|5|6]
```

Sem `--confirmar`, só mostra quantos cortes vão, quantos quadros cada e o custo estimado, e não manda nada. Com
`--confirmar` (só o dono; o hook barra o agente), para cada corte já montado:

1. tira de 4 a 6 quadros do `corte.mp4` com o ffmpeg (começo, fim, o meio de cada imagem sobreposta e pontos
   espalhados entre eles), com 540 pontos no lado menor;
2. manda os quadros ao modelo com a legenda e a imagem sobreposta de cada instante, o texto do começo e do fim do corte
   e o que é dito logo antes e logo depois;
3. grava a lista de problemas em `revisao-visual.md`, na pasta do episódio, com link para cada quadro
   (`NN-titulo/trabalho/revisao-visual/quadro-K.jpg`).

O modelo aponta só: legenda sobre o rosto, imagem errada para a fala, quadro vazio (tela preta, ninguém em quadro,
cabeça cortada) e corte no meio de uma palavra no começo ou no fim. O resultado de cada corte fica em
`trabalho/revisao-visual.json`, com a assinatura do `corte.mp4` (tamanho e data). Corte que não mudou desde a última
revisão (com o mesmo modelo) não é mandado de novo; se o corte for remontado, o relatório marca a revisão antiga como
desatualizada. Um corte com erro não para os outros, e uma revisão que falhou não apaga os quadros da anterior.

Custo estimado: uns US$ 0,04 por corte com 5 quadros no `claude-sonnet-5-5` (o padrão). O custo real, pelos tokens
que a API conta, vai no fim do `revisao-visual.md`. Para trocar o modelo, no `clipline.toml`:

```toml
[ia]
modelo_revisao = "claude-opus-5-5"     # ou "claude-haiku-5-5"
```

A revisão é uma segunda opinião. O dono continua vendo cada corte no painel antes de aprovar.

## Classificador de pessoa real

A esteira recusa prompt de IA que cite alguém do glossário ou um cargo público. Uma descrição que identifica alguém
sem nome nem cargo ("o ex-jogador careca que virou senador") passa pela lista. Com o classificador ligado:

```toml
[ia]
classificador = true
modelo_classificador = "claude-haiku-5-5"   # o padrão
```

cada prompt aprovado vai, logo antes de gerar a imagem, a um modelo pequeno junto com a lista de pessoas do glossário.
Se o modelo responder que o prompt retrata ou identifica uma pessoa real, a geração daquele momento é recusada com o
motivo (`Pode retratar pessoa real (classificador: ...)`), como a dos nomes do glossário. Os outros momentos seguem.

- A lista do glossário vem antes: o que ela já recusa não custa chamada.
- A resposta fica em `trabalho/classificador.json`, pela marca do prompt, do glossário e do modelo. O mesmo prompt não
  é perguntado duas vezes.
- Falha fechada: ligado e sem chave, sem rede ou com recusa do modelo, a imagem não é gerada e a mensagem diz por quê.
- Custa uma fração de centavo por prompt no `claude-haiku-5-5`. Só roda dentro da geração, que o dono já confirmou.

O classificador também erra. O dono continua aprovando cada prompt no painel.

## Limites

Veja a seção "Servidor MCP, revisão visual e classificador" em [`seguranca-do-agente.md`](seguranca-do-agente.md).
