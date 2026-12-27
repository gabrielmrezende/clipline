# Todos os comandos

Na pasta do clipline (a que tem o `clipline.exemplo.toml`):

| Sistema | Como chamar |
|---|---|
| Windows | `.venv\Scripts\clipline <comando>` |
| Linux e macOS | `.venv/bin/clipline <comando>` |

`.venv\Scripts\python.exe -m esteira <comando>` faz o mesmo; é a forma que os outros documentos e as skills usam.
`--help` depois de um comando mostra as opções dele.

Os comandos que agem sobre um episódio recebem a pasta dele em `2 - Cortes/`. Os que agem sobre cortes aceitam `--numero N`
para um corte só, e o resultado sai por corte: `ok`, `ok com alertas: ...` ou `erro: ...`.

## Do link ao corte pronto

| Comando | O que faz |
|---|---|
| `fazer <link, arquivo ou pasta>` | Faz tudo, sem perguntas no caminho. Rodar de novo continua de onde parou |
| `refazer <pasta> --numero N "pedido"` | Muda um corte pronto, em texto livre ou pelas opções |
| `traduzir <pasta> --para en` | A legenda dos cortes prontos em outro idioma, num arquivo `.srt` ou na tela |
| `procurar "a frase"` | Em que episódio e segundo alguém disse isso, e se já virou corte. `"impost*"` vale para as variações |
| `pacote <pasta>` | Uma pasta por corte, com o vídeo, a capa e o texto de cada rede, para postar à mão sem conta de desenvolvedor |
| `separar <arquivo>` | A voz de um lado e a música do outro, de um vídeo ou som já misturado. Grava dois arquivos novos em `4 - Estudio/sons-separados` (ou em `--para`) |
| `parecidas <imagem ou "palavras"> <pasta ou vídeo>` | As fotos e os vídeos da pasta mais parecidos com uma imagem, ou com o que você descrever. Com um vídeo no lugar da pasta, mostra os momentos dele. `--quantas` muda o número. Na primeira vez baixa um modelo de 410 MB |
| `sons <arquivo>` | Onde há risada, aplauso, grito e música num vídeo ou som. Na primeira vez baixa um modelo de 27 MB |
| `skills [<skill>]` | Os tipos de vídeo do Estúdio; com o nome de um, o que ele recebe, os presets e os ajustes |
| `criar <skill> <arquivos>` | Um vídeo novo com os seus arquivos, no Clipline Estúdio |
| `exemplo` | Um vídeo de verdade em cerca de um minuto, sem arquivo nenhum e sem agente: serve para ver se o computador está pronto |
| `kit <pasta>` | Títulos, descrição, capítulos, frases para citar e carrossel do episódio inteiro, em `kit-do-episodio.md` |
| `conferir-corte <pasta>` | Mede os cortes prontos e diz o que está errado, em que segundo e o conserto |
| `estilos` | Mostra as aparências de legenda. Com `--amostra`, desenha cada uma num vídeo seu |
| `capa <pasta>` | Separa três quadros bons de cada corte para a capa; você escolhe um |
| `aprender-estilo <canal ou pasta>` | Mede os Shorts que o canal já publicou e compara com os cortes da esteira |
| `resultados [<pasta>]` | Quanto cada corte publicado rendeu, e o que isso ensina para a próxima escolha |
| `vigiar` | Olha os canais liberados e faz os cortes do episódio novo |
| `aviso` | Manda um recado para o seu celular quando os cortes ficam prontos |
| `painel` | Abre a tela de revisão em `http://127.0.0.1:8765` |

**`fazer`** ([`automatico.md`](automatico.md))

| Opção | Para quê |
|---|---|
| `--quantos N` | Quantos cortes. Padrão: 8 a 10 |
| `--mais N` | Num episódio que já tem cortes: mais N, sem mexer nos que existem. Aceita `--sobre` |
| `--sobre "impostos e pão"` | Só trechos sobre este assunto. `--sobre ""` volta aos melhores trechos |
| `--quadro "Nome"`, `--numero N`, `--convidado "Nome"` | Nome da pasta do episódio. Padrão: o quadro do `clipline.toml`, o próximo número e o título do vídeo |
| `--pessoas N` | Quantas pessoas falam no vídeo. Sem isso, a esteira conta; com o pyannote, são 3 |
| `--formato 16:9` | O tamanho dos cortes deste episódio: `9:16`, `16:9`, `1:1` ou `4:5`. Padrão: o de `[video] formato`, que é `9:16` ([os quatro formatos](enquadramento.md#os-quatro-formatos)) |
| `--estilo NOME` | A aparência da legenda nos cortes deste episódio. Os nomes estão no `refazer`. Padrão: a do canal |
| `--motor claude`, `codex` ou `sessao` | Quem escolhe os trechos, as imagens e os textos. Padrão: o que houver |
| `--modelo NOME` | Modelo do motor |
| `--fotos-livres --confirmar` | Só o dono: baixa nesta rodada as fotos escolhidas, com licença livre e crédito |
| `--json` | Resposta em JSON; o andamento vai para o stderr |

Códigos de saída: `0` pronto, `3` esperando respostas da sessão, `1` parado ou com erro.

**`refazer`**

| Opção | Para quê |
|---|---|
| `--numero N` | Obrigatória |
| `--inicio S`, `--fim S` | Novo começo e novo fim, em segundos do episódio. Vão para a frase mais próxima |
| `--tirar "a frase"`, `--devolver "a frase"` | Tira do meio uma frase inteira, como foi dita, ou a traz de volta. Pode repetir; `--devolver tudo` traz todas |
| `--clima NOME`, `--volume DB` | Outra música, deste clima; volume de -30 a -18 dB |
| `--formato 1:1` | Refaz o corte em `9:16`, `16:9`, `1:1` ou `4:5`. O enquadramento e a legenda são refeitos para o novo tamanho; um enquadramento ajustado à mão se perde, e a resposta avisa |
| `--estilo NOME` | A aparência da legenda: `podcast`, `impacto`, `sobrio`, `gigante`, `karaoke`, `placa` ou `classico` |
| `--legenda-tamanho N`, `--legenda-altura N` | Tamanho em por cento (70 a 140) e onde a legenda começa, em pixels do topo |
| `--gancho "frase"`, `--sem-gancho` | A frase escrita na tela nos primeiros segundos, até 60 letras; ou nenhuma |
| `--tirar-imagem CHAVE`, `--sem-imagens` | Tira uma imagem (`0012-porto`) ou todas |
| `--foto CHAVE=BUSCA` | Procura outra foto para esse momento |
| `--motor`, `--modelo` | Os mesmos do `fazer`, para entender o pedido em texto |
| `--json` | Resposta em JSON; o andamento vai para o stderr |

**`criar`** ([`estudio.md`](estudio.md))

| Opção | Para quê |
|---|---|
| `--papel PAPEL=ARQUIVO`, `--texto PAPEL=TEXTO` | Diz para que serve um arquivo, ou manda um texto digitado |
| `--preset NOME`, `--ajuste NOME=VALOR` | O estilo pronto e a mudança de um ajuste dele |
| `--formato 9:16`, `1:1`, `16:9` ou `4:5` | O formato da tela |
| `--idioma IDIOMA`, `--nome NOME` | O idioma da fala e dos textos; o nome do vídeo |
| `--pedido "..."` | O que você quer, nas suas palavras |
| `--projeto NOME` | Continua um vídeo já começado |
| `--em SKILL`, `--usar material` ou `video` | Com `--projeto`: outro vídeo a partir daquele, com os mesmos arquivos ou com o vídeo pronto |
| `--mudar JSON`, `--desfazer N` | Uma mudança na linha do tempo; desfaz as últimas |
| `--outra`, `--mesmo-plano` | Pede outra proposta; troca o estilo sem perguntar de novo ao agente |
| `--so-proposta`, `--previa`, `--versoes 2` ou `3`, `--versao PRESET` | Para antes do vídeo final: só as decisões, a prévia leve ou prévias para comparar |
| `--qualidade leve`, `normal` ou `maxima` | Quanto o vídeo final ocupa |
| `--ate-mb 16` | Faz também uma cópia que cabe nesse tamanho: 16 para o WhatsApp, 10 para o Discord. O vídeo inteiro continua lá |
| `--otio` | Grava a edição para outro editor e a legenda em `.srt` |
| `--guardar-preset NOME` | Com `--projeto`: guarda o estilo e os ajustes dele para os próximos vídeos |
| `--motor`, `--modelo`, `--json` | Os mesmos do `fazer`; `--motor nenhum` usa só as regras simples |

**`skills`**: `--nova NOME --de SKILL` cria uma Skill sua a partir de outra; `skills <skill> --tirar-preset ESTILO` tira um estilo
que você guardou; `--aprender sim`, `nao` ou `apagar` diz se o Estúdio aprende o seu gosto com o que você exporta; `--json`.

**`exemplo`**: `--idioma pt` ou `en`; `--json`.

**`procurar`**: `--episodio "Nome"` procura só nos episódios com isso no nome; `--json`.

**`sons`**: `--tipo risada`, `aplauso`, `grito` ou `musica` mostra só esse som; `--json`.

**`separar`**: `--para PASTA` diz onde gravar; `--json`. **`parecidas`**: `--quantas N`; `--json`.

**`pacote`**: `--numero N` para um corte só; `--json`.

**`kit`**: aceita `--motor`, `--modelo` e `--json`, os mesmos do `fazer`. Cada frase citada precisa existir na fala. Nada é publicado.

**`traduzir`**

| Opção | Para quê |
|---|---|
| `--para IDIOMA` | Obrigatória. O código do idioma: `en`, `es`, `fr`, `it`, `de`... |
| `--numero N` | Só este corte |
| `--video` | Monta também `corte.en.mp4`, com a legenda e o gancho no outro idioma. O `corte.mp4` não muda |
| `--motor`, `--modelo`, `--json` | Os mesmos do `fazer` |

Os arquivos ficam em `legendas/`, na pasta do corte: um `.srt` com a fala original e um com a tradução, prontos para subir no
YouTube como legenda. A voz continua a da pessoa. O comando avisa quando a tradução perdeu uma negação ou quando a
transcrição parece errada, para você ouvir o trecho antes de publicar. Em idiomas de outro alfabeto (árabe, hindi, chinês,
japonês, coreano, tailandês) sai só o `.srt`.

**`conferir-corte`** ([`conferencia.md`](conferencia.md)): `--numero N`, `--sem-ouvir` (não transcreve o corte de novo, mais
rápido) e `--json`.

**`estilos`** ([`configuracao.md`](configuracao.md)): `--amostra PASTA` desenha um quadro de cada estilo com a fala de um corte
já preparado; `--numero N` escolhe o corte; `--estilo NOME` faz só este, num vídeo de 4 segundos; `--json`.

**`capa`**: `--numero N` para um corte só; `--escolher 1`, `2` ou `3` guarda a capa que você quer, e `0` desfaz a escolha;
`--json`.

**`resultados`** ([`resultados.md`](resultados.md)): `--cortes PASTA` usa outra pasta de episódios.

**`vigiar`** ([`vigiar.md`](vigiar.md)): sem opções, procura uma vez, agora. `--ligar` cria a tarefa que procura sozinha e
`--desligar` a tira; as duas só mostram o que fariam, até o dono acrescentar `--confirmar`.

**`aviso`** ([`vigiar.md`](vigiar.md)): `--testar` manda um aviso de teste para o seu celular.

**`aprender-estilo`** ([`estilo.md`](estilo.md)): `--quantos N` (só os mais recentes) e `--cortes PASTA` (episódio com cortes
prontos, para comparar; pode repetir).

**`painel`** ([`painel.md`](painel.md)): `painel codigo` cria o código de acesso, uma vez; `--rede` abre para o celular na
mesma Wi-Fi; `--porta N` troca a 8765; `--cortes PASTA` usa outra pasta de episódios.

## Etapa por etapa

O `fazer` passa por estas etapas sozinho. Rode uma a uma quando quiser decidir cada passo ou refazer só um deles. O roteiro,
com as pausas para confirmação, está em [`operacao.md`](operacao.md).

| # | Etapa | Comando | O que faz |
|---|---|---|---|
| 0 | Baixar (opcional) | `baixar <url>` | Mostra o resumo e o aviso de direitos; com `--confirmar`, baixa para `0 - Entrada/` |
| 1 | Transcrever | `transcrever <vídeo> --quadro Q --numero N --convidado C` | Cria a pasta do episódio e a transcrição com tempo por palavra |
| 2 | Vozes | `vozes <vídeo> <pasta>` | Quem fala e quando |
| 3 | Escolher | o agente, ou `sugerir-cortes <pasta>` | Escolhe os trechos e grava `aprovados.json` (o `sugerir-cortes` grava só uma proposta, `aprovados.proposta.json`) |
| 4 | Validar | `validar <pasta>` | Confere os cortes escolhidos e os arquivos do agente |
| 5 | Enquadrar | `planos <pasta>` | Rostos, quem fala e zoom, com a folha `planos.jpg` para conferir |
| 6 | Preparar | `preparar <pasta>` | Pausas, legenda e música; grava a receita `montagem.json` |
| 7 | Imagens | `imagens buscar\|resumo\|sugerir\|gerar <pasta>` | Candidatas do Wikimedia, resumo do download, fotos preparadas e imagens de IA |
| 8 | Montar | `montar <pasta>` | Monta o `corte.mp4` de cada corte |
| 9 | Textos | o agente | `post.md` de cada corte e `calendario.md` |
| 10 | Revisão | `revisao <pasta>` | Resumo do episódio em `revisao.md` |
| 11 | Aprovar | `painel` | Revisão e aprovação no navegador |
| 12 | Publicar | `publicar agendar <pasta> --numero N --data "AAAA-MM-DD HH:MM"` | Mostra o resumo; com `--confirmar`, envia |

O começo de um episódio, à mão:

```powershell
.venv\Scripts\clipline transcrever "..\1 - Programas\Meu Podcast 03.mp4" --quadro "Meu Podcast" --numero 3 --convidado "Nome do Convidado"
.venv\Scripts\clipline vozes "..\1 - Programas\Meu Podcast 03.mp4" "..\2 - Cortes\Meu Podcast 03 - Nome do Convidado"
```

As opções de cada etapa (aqui, `--numero N` pode repetir):

| Comando | Opções |
|---|---|
| `baixar` | `--confirmar` baixa de fato; `--forcar` baixa de novo um vídeo que já está na pasta |
| `transcrever` | `--quadro`, `--numero` e `--convidado` são obrigatórias; `--forcar`; `--dispositivo auto`, `cuda` ou `cpu` |
| `vozes` | `--pessoas N`, `--forcar`, `--dispositivo auto`, `cuda` ou `cpu` |
| `sugerir-cortes` | `--modelo NOME` |
| `validar` | `--json` diz arquivo, campo e correção como dados |
| `planos` | `--numero N`, `--forcar`, `--religar` (recalcula a ligação entre voz e pessoa e inclui o `--forcar`) |
| `preparar <pasta>` | `--numero N`, `--forcar` |
| `imagens` | `--numero N`; `--confirmar`, só no `gerar`, que gasta. `imagens conectar openai` (ou `google`, `anthropic`, `pexels`) pede a chave e guarda no cofre do sistema |
| `montar` | `--numero N`, `--forcar`, `--sem-imagens` |

**`preparar`**, sem pasta, prepara o computador: lista o que falta baixar, com origem, tamanho e licença, e baixa depois do sim.
`--sim` não pergunta, `--essencial` deixa de fora os opcionais (as músicas, as bibliotecas
da placa e o modelo de texto na imagem), e `--faltas` só diz o que falta.

## Apoio

| Comando | O que faz | Opções |
|---|---|---|
| `init [<pasta>]` (ou `iniciar`) | Cria as pastas e o `clipline.toml` de um canal novo, sem sobrescrever nada | Ver abaixo |
| `doctor` | Confere o computador e diz o que falta: placa, modelos, músicas, extras, chaves, tarefa agendada | `--json`; `--so-faltas` mostra só o que impede de fazer cortes |
| `status [<pasta>]` | Em que etapa está cada corte e qual o próximo comando | `--json`; `--regras` mostra só a marca das regras de `Contexto/` |
| `limpar` | Mostra quanto ocupam os arquivos que o Clipline refaz sozinho (pedaços já montados, versões para comparar) | `--confirmar` apaga, e só o dono roda; `--json` |
| `trecho <pasta> --de S --ate S` | Palavras, tempos e quem fala de um intervalo do episódio | `--margem S` (padrão 5), `--json` |
| `musica <pasta>` | Recalcula a música de um corte já preparado | `--numero N` |
| `musicas propor` e `musicas baixar` | Sugere uma seleção por clima; baixa as faixas de `musicas/aprovadas.json` que faltam | `--forcar`, no `propor` |
| `cartao` | Gera um cartão de notícia avulso | `--manchete`, `--veiculo`, `--data`, `--saida`, todas obrigatórias |
| `aprendizado <pasta>` | Compara a proposta do agente com o `aprovados.json` final | |
| `revisao-visual <pasta>` | Um modelo de visão olha quadros de cada corte e grava `revisao-visual.md`. Sem `--confirmar`, só mostra o custo | `--numero N`, `--quadros 4`, `5` ou `6`, `--confirmar` |
| `mcp` | Servidor MCP (stdio): a esteira em ferramentas para o agente, sem shell ([`mcp.md`](mcp.md)) | `--cortes PASTA`; `--configuracao` mostra o bloco para colar no aplicativo do Claude; `--configuracao codex`, o do Codex |

**`init`** aceita `--canal`, `--arroba`, `--perfil-tiktok`, `--idioma`, `--fuso`, `--duracao-minima`, `--duracao-maxima`, `--contexto`,
`--programas`, `--cortes`, `--identidade`, `--prefixo-credenciais` e `--sem-perguntas`. O que cada uma faz está em
[`configuracao.md`](configuracao.md). Ele roda antes da instalação, só com o Python: `py -3.13 -m esteira init`.
Pergunta também se as fotos livres podem entrar sozinhas nos cortes. O dono pode responder direto na linha de comando, com
`--fotos-livres --confirmar`. Sem resposta, elas ficam desligadas.

## Publicar

Nada aqui acontece sem o dono. O passo a passo está em [`publicacao.md`](publicacao.md).

| Comando | O que faz | Opções |
|---|---|---|
| `publicar conectar youtube` (ou `instagram`, `tiktok`) | Liga a conta da rede | `--playlist`, no YouTube, pede também a permissão de pôr o vídeo na playlist |
| `publicar agendar <pasta>` | Mostra o resumo do envio. Com `--confirmar`, envia ou põe na fila | `--numero N` e `--data "AAAA-MM-DD HH:MM"` (no fuso do canal) são obrigatórias; `--redes youtube,instagram` (padrão: as três); `--confirmar` |
| `publicar programar <pasta>` | Propõe uma data para cada corte aprovado do episódio e mostra o resumo. Com `--confirmar`, programa todos | `--inicio AAAA-MM-DD` (padrão: amanhã), `--hora HH:MM` (padrão: 18:00), `--intervalo DIAS`, `--numeros 1,3`, `--redes`, `--sem-calendario` (ignora as datas que os cortes já têm), `--confirmar` |
| `publicar fila [<pasta>]` | O que está agendado | |
| `publicar rodar` | Envia o que venceu na fila. É o que a tarefa agendada chama | |
| `publicar cancelar <pasta>` | Tira um corte da fila | `--numero N` (obrigatória), `--redes` |
| `publicar marcar <pasta> feito` (ou `reenviar`) | Corrige o estado de um envio | `--numero N` e `--rede`, obrigatórias |
| `publicar instalar-tarefa` e `publicar desinstalar-tarefa` | Cria ou remove a tarefa que chama o `rodar` a cada 15 minutos | `--confirmar` |

## O que só o dono roda

`--confirmar`, `--forcar`, `--religar`, `publicar conectar` e `publicar marcar` publicam, gastam ou sobrescrevem. `limpar --confirmar` apaga. As travas
recusam essas chamadas quando vêm do agente ([`seguranca-do-agente.md`](seguranca-do-agente.md)).
