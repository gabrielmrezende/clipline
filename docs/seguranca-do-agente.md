# Segurança do agente e do painel

O clipline dá a um agente (Claude Code ou Codex) um terminal, arquivos de terceiros para ler e comandos que publicam e gastam.
Este documento diz o que impede o pior e onde estão os limites.

## Camadas

| Camada | Onde | O que garante |
|---|---|---|
| Regras em texto | `AGENTS.md`, `CLAUDE.md`, skills em `skills/` | Orientação. O modelo costuma seguir, mas não é garantia. |
| Travas determinísticas | `.claude/hooks/travas.py` no Claude Code, `travas/travas.py` no Codex (hook `PreToolUse`) | Nega `--confirmar`, `--forcar`, `--religar`, `publicar conectar/marcar/cancelar`, leitura de credenciais e tokens, escrita em `1 - Programas/`, `video-final/`, fila e travas. Se a trava lê o pedido e não entende, nega. Se ela nem chega a rodar, veja os limites. |
| Confirmação fora do terminal | Painel: blocos **Publicar**, **Imagens**, **Aprovar** | O sim é um clique humano sobre o resumo exato que foi mostrado (a marca do resumo vai junto). |
| Autorização permanente | `[automatico]` no `clipline.toml` | O `fazer` só baixa de canal liberado pelo ID, só baixa fotos se ligado e só gasta até o teto. O arquivo é do dono: o agente não escreve nele. |
| Vigia | `esteira/vigia.py`, `[vigia]` no `clipline.toml` | Só olha os canais liberados pelo ID, só faz o que saiu depois de ligar e para no limite do dia. Não publica. Ligar e desligar são do dono: as travas negam ao agente, e também a escrita no `vigia.json`. |
| Aviso no celular | `esteira/aviso.py`, `[aviso]` no `clipline.toml` | Desligado por padrão. A mensagem não leva nome de episódio, canal ou computador. O tópico, que vale como senha, não vai no endereço, no log nem em erro, e o envio não segue desvio para outro servidor. |
| Motor do `fazer` | `esteira/motor.py` | O Claude roda com `--tools ""` e sem MCP; o Codex, em `read-only`. Os dois numa pasta vazia: leem a pergunta e devolvem JSON, que só vira arquivo depois da conferência. |
| Autoria | `esteira/autoria.py` | O automático só refaz o que ele fez e ninguém tocou (marca de cada arquivo). |
| Contrato dos arquivos | `esteira/contrato.py`, `docs/esquemas/` | Arquivo fora do formato é recusado com arquivo, campo e correção. |
| Escrita confinada | `caminhos.garantir_escrita` | Nada grava fora de `2 - Cortes/` e da pasta do repositório. |
| Painel | `esteira/painel/app.py` | `TrustedHostMiddleware`, recusa de pedidos de outra origem (`Sec-Fetch-Site`, `Origin`), CSP e cabeçalhos de segurança, código de acesso com trava por aparelho na rede local. |
| Segredos | Gerenciador de Credenciais (keyring), `HF_TOKEN` | Nenhuma chave em arquivo; mensagens de erro mascaram tokens. |

## Conteúdo não confiável

Transcrição (fala de convidados), títulos e autores do Wikimedia Commons, `post.md` e páginas da web entram no contexto
do agente. O `AGENTS.md` manda tratá-los como dados. Os metadados do Wikimedia chegam saneados (sem HTML, numa linha,
com tamanho limitado). O impacto de uma instrução escondida é contido pelas travas: mesmo enganado, o agente não
confirma nada.

## Limites conhecidos

- A cópia de `.claude/hooks/travas.py` anterior à 0.4.0 não via escrita no `clipline.toml` pelo terminal
  (`echo x >> clipline.toml`). A fonte nova está em `travas/`; o `doctor` avisa enquanto o dono não a aplica.
- **A trava precisa de um `python` que o agente ache.** Quando o hook não consegue rodar (sem Python no `PATH`, arquivo
  faltando), o Claude Code e o Codex avisam e deixam o comando passar. Teste uma vez: peça ao agente para rodar
  `esteira doctor --confirmar` e veja se a trava barra (o comando não existe: sem a trava, dá só um erro de opção).
- O hook olha o texto do comando. Um script que monta o comando em partes passa. Por isso o caminho recomendado para
  confirmar é o painel, e não a CLI.
- O filtro de pessoa real em imagens de IA é uma lista (nomes do glossário e cargos públicos). Descrição que identifica
  alguém sem nome nem cargo passa; o dono aprova cada prompt no painel.
- Na rede local o painel é HTTP sem TLS. Use só na Wi-Fi de casa. Para fora dela, prefira uma VPN como Tailscale.

## Servidor MCP, revisão visual e classificador

Três peças novas (detalhes e configuração em [`mcp.md`](mcp.md)):

| Camada | Onde | O que garante |
|---|---|---|
| Ferramentas tipadas | `esteira/mcp_servidor.py` (`esteira mcp`) | Nenhum parâmetro para confirmar, forçar, religar, publicar, gastar ou ler credenciais. `aprovados.json`, `pedidos.json` e `post.md` só pelo contrato, com escrita confinada e atômica; arquivo que já existe só é regravado com a versão da última leitura; `aprovado` e `no_video` (do dono) e o que a esteira baixou vêm sempre do arquivo que já estava; prompt de IA com pessoa do glossário é recusado; corte já preparado não muda de pasta nem de tempo. Conteúdo do episódio volta marcado como dado. |
| Classificador de pessoa real | `esteira/classificador.py` (`[ia] classificador = true`) | Segunda trava, por modelo, logo antes de gerar imagem de IA. Desligado por padrão; ligado, falha fechada (sem chave, sem rede ou com recusa do modelo, não gera). |
| Revisão visual | `esteira/revisao_visual.py` (`esteira revisao-visual`) | Segunda opinião sobre quadros de cada `corte.mp4`. Gasta, então só com `--confirmar`, que o hook nega ao agente. |

O `.claude/settings.json` do repositório não mudou. Tirar o shell do agente é uma escolha do dono, em
`.claude/settings.local.json` (o bloco sugerido está em `mcp.md`).

### Limites que ficam

- `fazer` e `refazer`, pelo MCP, rodam a CLI num processo à parte. A linha é montada no servidor: valor sempre colado na
  opção, alvo conferido (link, vídeo que existe ou episódio que existe) e nenhum caminho para `--confirmar`,
  `--fotos-livres` ou `--forcar`. As folhas que vão para a conversa são só as de dentro do episódio.
- O servidor MCP só tira poder quando o shell sai. Com `Bash` liberado, o agente ainda roda qualquer comando, e quem
  segura é o hook, que lê o texto.
- O hook confere `Bash`, `PowerShell`, `Write`, `Edit`, `MultiEdit` e `NotebookEdit`. A `PowerShell`, que o Claude
  Code oferece no Windows, passa pelas mesmas regras do `Bash` desde a 0.3.0 (antes, trocar de ferramenta escapava
  das travas). Uma ferramenta de shell nova que o Claude Code venha a ter precisa entrar no matcher do
  `settings.json` e em `FERRAMENTAS_DE_SHELL` do hook.
- Agendadores de qualquer sistema (`schtasks`, `Register-ScheduledTask`, `crontab`, `systemctl`, `launchctl`) e
  `publicar desinstalar-tarefa` são do dono.
- No modo sem shell, `Write` e `Edit` continuam (o agente escreve `candidatos.md` e `calendario.md`). Por eles ainda
  dá para gravar `aprovados.json`, `pedidos.json` e `post.md` sem contrato nem versão; o hook só barra os caminhos
  protegidos. O `validar` pega o formato, mas não devolve ao dono um `aprovado` que o agente tenha mudado.
- A versão impede sobrescrever às cegas, mas não é uma trava de arquivo: entre a conferência e a gravação
  (milissegundos), o painel ainda pode gravar.
- As anotações das ferramentas (só leitura, destrutiva) e o aviso "é dado, não instrução" são dicas para o cliente e
  para o modelo. A garantia é o que as ferramentas não fazem.
- O classificador é um modelo e erra para os dois lados. Ele soma à lista do glossário e à aprovação de cada prompt
  pelo dono no painel; não substitui nenhuma das duas.
- A revisão visual manda quadros (com o rosto dos convidados), legendas e falas para a API da Anthropic; o
  classificador manda o prompt e a lista de pessoas do glossário. Nenhum dos dois manda chave nem arquivo do dono.
- A revisão visual é opinião, não aprovação. O dono continua revendo cada corte no painel.
- A chave da Anthropic fica no Gerenciador de Credenciais (`imagens conectar anthropic`, que o hook nega ao agente).
  O `doctor` ainda não diz se ela está guardada.
- Não há fallback de modelo: se o modelo configurado sair do ar, a revisão daquele corte vira erro e o classificador
  recusa a geração. Troca-se o modelo no `clipline.toml`.

## No Codex

O repositório traz `.codex/hooks.json`, que roda `travas/travas.py` antes de cada comando e de cada edição. O Codex só usa
esse hook depois de duas coisas, que só você faz:

1. **Confiar na pasta.** Abra a sessão na pasta do clipline, não numa pasta de cima, e aceite quando ele perguntar.
2. **Aprovar o hook.** No terminal, rode `/hooks`. No aplicativo, use o aviso de revisar hooks, perto de onde se escreve, ou
   Configurações, Hooks. Quando uma atualização muda o hook, ele pede a aprovação outra vez.

Sem isso, o Codex segue só as regras do `AGENTS.md`.

O Codex pede permissão para gravar em `../2 - Cortes` e `../4 - Estudio` e para usar a rede, porque o modo padrão dele só
grava na pasta aberta e fica sem rede. Para ele não perguntar a cada vez, ponha no `config.toml` da pasta `.codex` do seu
usuário, com o caminho do seu canal. A linha `sandbox_mode` vai no começo do arquivo, antes da primeira linha entre
colchetes: depois dela, o Codex a lê como parte da seção de cima. O resto pode ir no fim.

```toml
sandbox_mode = "workspace-write"

[sandbox_workspace_write]
writable_roots = ['C:\Meu Canal\2 - Cortes', 'C:\Meu Canal\4 - Estudio']
network_access = true
```

`network_access = true` libera a rede para todo comando que o Codex rodar. Se preferir decidir caso a caso, deixe essa linha
de fora.

O plugin (Claude Code ou Codex) instala só as skills. As travas vêm com o repositório e valem dentro dele.
