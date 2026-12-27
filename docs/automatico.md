# Fazer sozinho: do link ao corte pronto

```powershell
.venv\Scripts\python.exe -m esteira fazer "https://www.youtube.com/watch?v=..."
```

Um comando, nenhuma pergunta no caminho. No fim, os cortes estão em `2 - Cortes/<episódio>/`, com legenda, música,
imagens e os textos das redes. **Nada é publicado**: você vê cada corte no painel e decide.

O alvo pode ser um link, um arquivo de vídeo ou a pasta de um episódio já começado.

## O que acontece

| Passo | Quem faz |
|---|---|
| Pegar o vídeo (só de canal que você liberou) | esteira |
| Transcrever e separar quem fala | esteira, no seu computador |
| Escolher os trechos, com nota e motivo | Claude ou Codex, com as regras de `Contexto/` |
| Ajustar cada ponta para a frase inteira e recusar trecho que muda o sentido | esteira |
| Enquadrar, tirar pausas, legendar, escolher a música | esteira |
| Escolher os momentos de imagem, as fotos (olhando cada uma) e escrever os textos | Claude ou Codex |
| Corrigir [nome próprio que a transcrição errou](#nomes-que-a-transcrição-errou), se você ligou | esteira |
| Conferir limites das redes, crédito da música, formato | esteira |
| Montar e pôr o crédito das fotos do vídeo no fim dos três textos | esteira |
| [Conferir cada corte](conferencia.md) e consertar o que der, no máximo duas vezes | esteira |
| Olhar cada corte pronto, tirar a imagem que não combina com a fala e apontar o que está errado | Claude ou Codex |
| Separar três quadros de cada corte para você escolher a [capa](publicacao.md#capa) | esteira |

- **Rodar de novo continua de onde parou.** Cada passo olha o que já está pronto.
- **Um corte com problema não para os outros.** O motivo aparece no fim e em `fazer.json`.
- **Começo fraco não toma o lugar de começo forte.** Cada corte leva uma nota de gancho, de 0 a 10, dada à primeira frase.
  Abaixo de 6, ele só entra se não houver nada melhor, e com aviso.
- **Só vai entre aspas o que foi dito.** Os textos das redes voltam para refazer se citam palavras que não estão na fala do
  corte. Número que ninguém disse vira aviso.
- **O que você mudou fica como está.** Se você editou a legenda, trocou uma foto, aprovou ou agendou, a esteira não
  mexe mais naquele corte.
- **Alguém olha antes de você.** O agente recebe doze quadros do vídeo pronto, com a fala de cada um. A imagem que ele
  reprova sai e o corte é montado de novo. Um [problema grave](conferencia.md#o-que-o-agente-vê) a esteira tenta consertar
  uma vez, e o agente olha de novo; se continua, o corte aparece como **precisa de revisão**, com o motivo. O resto vira
  aviso com o minuto. É uma pergunta a mais por corte (duas, se houve conserto); para desligar, `olhar = false`.
- Sem o extra `vozes-locais` (nem o pyannote), o enquadramento segue o rosto que aparece, sem separar as vozes.

Opções: `--quantos 5`, `--sobre "impostos e pão"`, `--quadro "Meu Podcast"`, `--numero 12`, `--convidado "Nome"`,
`--pessoas 2`, `--formato 16:9`, `--motor claude|codex|sessao`, `--modelo`, `--json`.

## Em pé, deitado, quadrado ou 4:5

```powershell
.venv\Scripts\python.exe -m esteira fazer "<link>" --formato 16:9
```

`9:16` é em pé, para Shorts, Reels e TikTok, e é o que sai se você não disser nada. `16:9` é deitado, para o YouTube de sempre.
`1:1` é quadrado e `4:5` é quase em pé, para o feed. Para o canal inteiro, `formato = "16:9"` em `[video]`, no `clipline.toml`.

## Mais cortes do mesmo episódio

```powershell
.venv\Scripts\python.exe -m esteira fazer "..\2 - Cortes\Meu Podcast 12 - Nome" --mais 3
```

Os cortes que existem ficam como estão. Os novos recebem os números seguintes, não repetem trecho dos outros e podem ser
sobre um assunto: `--mais 2 --sobre "impostos"`. Se o episódio não tem mais nada bom, a esteira diz isso e não faz corte
fraco para completar a conta.

## Cortes sobre um assunto

```powershell
.venv\Scripts\python.exe -m esteira fazer "<link>" --sobre "impostos e pão"
```

No painel é o campo **Sobre o quê?**, logo abaixo do link. Só entram trechos em que o assunto é de fato tratado; citar a
palavra de passagem não conta. Com vários assuntos no pedido, cada corte trata de pelo menos um.

- O agente copia, para cada corte, a frase que mostra o assunto, e a esteira confere que ela está no trecho. Sem essa
  frase, o corte fica de fora e o motivo vai para o `candidatos.md`.
- O que não apareceu na conversa vira aviso: "Não achei trecho sobre “reforma” neste episódio". Se nada apareceu, o
  comando para com essa frase e **não faz corte nenhum**.
- `--quantos` vira o máximo: a conta não é completada com outro assunto.
- Mudou de ideia antes de os cortes serem escolhidos? Rode com outro `--sobre`, ou com `--sobre ""` para voltar aos
  melhores trechos. Depois de escolhidos, eles ficam como estão.

A esteira confere que a frase foi dita, não se ela responde ao que você queria: isso você vê ao assistir.

## Fala que a transcrição errou

A transcrição ouve o episódio uma vez só, e às vezes escreve outra coisa: "joga na lata política" no lugar de "joga na
lata do lixo", ou um "não" que ninguém disse. Por isso, depois de escolher os trechos e antes de preparar os cortes, o
`fazer` ouve de novo só esses trechos, cinco vezes, de jeitos diferentes. Onde as escutas não combinam, ele pergunta ao
Claude ou ao Codex o que a pessoa disse, com as versões ouvidas e a fala que vem antes e depois.

A resposta só entra na legenda quando:

- alguma das escutas ouviu aquilo; ou
- soa parecido com o que foi ouvido, no idioma do vídeo ("like" e "lack").

"Não", número e o contrário de uma palavra ("legal" e "ilegal") só mudam quando alguma escuta ouviu a mudança. Fala que
todas ouviram não sai da legenda.

O que mudou aparece nos avisos do corte, no fim do `trabalho/edicoes.md` e na conferência, assim: "0:33 ouvi “no”,
corrigi para “uno”". A troca que muda o sentido vem marcada: ouça esse ponto antes de aprovar. As correções ficam em
`transcricao/correcoes.json` e valem se você mudar o trecho ou a aparência. A legenda que você corrige no painel continua
valendo mais do que tudo isto.

As escutas usam o melhor modelo que está no computador, nunca um menor que o da transcrição: um modelo fraco erra mais, e
as escutas dele ganhariam da palavra certa. Com a placa de vídeo livre, demora de 15 a 40 segundos por minuto de corte.
Sem placa, ou com ela ocupada por outro programa, o trecho é ouvido uma vez só, no processador, e pode levar alguns
minutos. Sem o programa de transcrição, o `fazer` avisa e segue com a primeira escuta. Para desligar:
`segunda_escuta = false` em `[legenda]`.

## Nomes que a transcrição errou

A transcrição ouve "Kjell Lindgren" e escreve "Chell Lindgren". Com `corrigir_nomes = true` em `[legenda]`, o `fazer`
troca o nome na legenda, no texto de gancho e nos textos das redes. O Claude ou o Codex só aponta o nome; quem decide é a
esteira, e ela só troca quando tudo isto é verdade:

- as palavras ouvidas são nome próprio na transcrição, e não número nem negação;
- a grafia certa soa parecida e não tem mais palavras do que foi dito;
- outra fonte confirma a grafia: o `glossario.md`, o título ou a descrição do vídeo, ou o título de um artigo da Wikipédia;
- o nome ouvido não é, ele mesmo, o de outra pessoa.

Nenhuma outra palavra muda, nem os tempos da legenda. O que mudou, onde e quem confirmou fica em `trabalho/nomes.json`,
no fim do `trabalho/edicoes.md` e nos avisos do corte. O que não passou vai para o `nomes-suspeitos.json`, com o motivo:
confira e corrija a tela no painel. Sem internet e sem o nome no glossário, nada é trocado. Legenda que você editou não é
tocada.

Para confirmar, a esteira manda à Wikipédia só os dois nomes, o ouvido e o certo.

## O que você libera uma vez só

Sem a seção `[automatico]` no `clipline.toml`, o `fazer` funciona com um arquivo seu, sem baixar nada nem gastar: as
fotos ficam escolhidas, esperando o seu clique no painel (`Colocar nos cortes`, um para o episódio todo). A primeira
linha do comando já diz o que vai acontecer com elas. Para um canal novo, o instalador e o `init` perguntam isso uma vez;
o Enter vale não. Para ele ir até o fim sozinho, abra o `clipline.toml` e escreva o que você autoriza:

```toml
[automatico]
canais = ["UCxxxxxxxxxxxxxxxxxxxxxx"]  # de quais canais do YouTube pode baixar sem perguntar
fotos_livres = true                    # pode baixar as fotos do Wikimedia com licença aceita
quadro = "Meu Podcast"              # nome do quadro quando você não diz
```

- O canal vale pelo **ID**, não pelo nome: nome qualquer um copia. Rode o `fazer` com um link do seu canal e ele mostra
  a linha pronta para colar.
- Imagem de IA fica desligada. Para ligar são três chaves: `imagens_ia = true`, `teto_ia_usd = 0.50` (o máximo por
  episódio) e, em `[ia]`, `classificador = true`, a segunda trava contra retratar pessoa real.
- Só você muda esse arquivo. O Claude e o Codex são barrados pelas travas (`travas/LEIA.md`): eles mostram a mudança e
  você aplica.

Publicar não tem chave aqui, de propósito.

Com o canal liberado, dá para nem colar o link: o `vigiar` acha o episódio novo e faz os cortes sozinho, um por dia, e pode
avisar no celular ([como ligar](vigiar.md)).

Com o canal liberado, o `fazer` também lê, a cada 3 dias, quantas visualizações os cortes já publicados tiveram, e usa isso
como indício na próxima escolha ([como](resultados.md)).

## Quem escolhe: o motor

| Motor | Quando |
|---|---|
| `claude` | O Claude Code instalado e com a sua conta. Roda sem ferramentas e sem servidores MCP: só lê e responde |
| `codex` | O Codex instalado e com a sua conta, em modo só leitura |
| `sessao` | O agente com quem você já está conversando responde (ver abaixo). Não abre outro agente nem gasta outra sessão |

Sem `--motor`, vale o de `[automatico] motor`; depois `sessao`, se o comando foi rodado de dentro do Claude Code ou do
Codex; depois o que estiver instalado, primeiro o do `PATH`.

### Tenho só o aplicativo, sem o comando `claude` ou `codex`

Abra a pasta do clipline no aplicativo e peça na conversa: "faz os cortes deste episódio: <link>". Quem responde é a própria
conversa (`sessao`), e nada mais precisa ser instalado.

O **painel**, o Estúdio aberto pelo painel e a **vigia** trabalham sem conversa, então precisam de um programa que o clipline
possa chamar. Ele procura no `PATH` e, se não achar, nestes lugares:

| Agente | Onde |
|---|---|
| Claude Code | `.local/bin` (o instalador oficial), WinGet, npm e Homebrew, e a cópia que vem na extensão do VS Code ou do Cursor |
| Codex | `.local/bin`, `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin` (o instalador oficial), WinGet, npm e Homebrew, a extensão do VS Code e a cópia que o aplicativo do Codex guarda |

- O aplicativo do Claude não oferece um programa para os outros chamarem. Para o painel usar o Claude, instale o Claude Code
  de terminal ([como](https://code.claude.com/docs/en/setup)) e entre na sua conta uma vez.
- O Codex de terminal e o aplicativo do Codex usam a mesma conta: quem já entrou em um não precisa entrar no outro.
- A cópia de dentro de um aplicativo ou de uma extensão pode mudar de lugar numa atualização. O instalador oficial é o caminho
  garantido.
- Falta entrar na conta? A mensagem de erro mostra o comando para colar no terminal.

### Dentro de uma conversa (`sessao`)

O comando para com código 3 e lista perguntas em `<episódio>/agente/`. Para cada uma, o agente lê `<nome>.pedido.md`,
grava **só o JSON pedido** em `<nome>.resposta.json` e roda o `fazer` de novo. São até cinco paradas: os cortes, a fala que
as escutas não ouviram igual (`NN-escuta`), as imagens e textos de cada corte, as fotos (olhando as folhas de miniaturas) e o olhar final (a folha do corte pronto). Com
`[imagens] busca = "conferida"` e as fotos liberadas há mais uma, o último olhar nas fotos já montadas (`NN-quadros`), e
outra quando nenhuma foto serviu na primeira procura (`NN-fotos-2`). Sem as fotos liberadas é uma procura só: a proposta
espera o seu ok, e o último olhar vem depois dele. O corte com problema grave que a esteira consertou volta para um segundo
olhar (`NN-olhar-de-novo`).

Resposta que não passa na conferência volta com o motivo no começo do pedido e, em uma frase, no terminal e no
`fazer.json`; a que foi recusada fica em `<nome>.recusada.json`. Se chega uma foto depois da resposta, só o momento novo é
perguntado: as escolhas dos que não mudaram continuam valendo. Quando a transcrição veio quase sem pontuação, o pedido dos
cortes traz a lista dos segundos em que um corte pode começar e terminar.

Códigos de saída: `0` pronto, `3` esperando respostas, `1` parado ou com erro (a mensagem diz o que fazer).

## Quando um serviço de fotos está ocupado

O Wikimedia às vezes responde que a busca está ocupada. A procura das fotos de um corte dura no máximo 60 segundos (120 na busca conferida), com
as esperas. O momento que não teve resposta fica marcado como `pendente` no `pedidos.json`; os outros seguem com as fotos
deles, e o corte sai pronto sem a que faltou. O aviso diz quantas ficaram para depois e por quê (`fotos_para_depois`, no
`fazer.json`).

As perguntas a cada serviço saem uma por vez. Se ele pede para diminuir o ritmo (resposta 429), nenhuma outra pergunta vai
para ele antes da hora que ele marcou. Se essa hora passa do prazo do corte, o corte sai sem essas fotos.

Rode `fazer` de novo na pasta do episódio: ele procura só o que faltou, pergunta só dessas fotos e monta de novo só os
cortes que mudaram. Isso é diferente de "sem imagem", que é resposta final: nada foi encontrado, ou o agente viu as fotos
e nenhuma servia. Aí o corte sai sem foto naquele momento, e rodar de novo não muda isso. As respostas ficam guardadas por 7 dias em `.cache/fotos`, dentro do repositório; pode apagar quando quiser.

## Refazer um corte

```powershell
.venv\Scripts\python.exe -m esteira refazer "..\2 - Cortes\Meu Podcast 12 - Nome" --numero 3 "mais curto e sem a foto do porto"
```

O texto livre vira uma mudança conferida: começo e fim (sempre em frase inteira), música, imagens, aparência e textos.
Também dá para dizer direto: `--inicio`, `--fim`, `--clima tenso`, `--volume -24`, `--tirar-imagem 0012-porto`,
`--foto "0012-porto=navio de carga"`, `--sem-imagens`, `--estilo impacto`, `--legenda-tamanho 115`,
`--legenda-altura 1120`, `--gancho "a frase"`, `--sem-gancho`. Se a montagem falhar, o corte volta ao que era.

Pedido só de aparência ("legenda maior", "legenda mais para cima", "sem gancho", "muda o estilo para impacto", "bigger
captions", "no hook") é entendido na hora, em português ou inglês, sem gastar uma pergunta ao agente. A mudança vale só para
aquele corte e continua valendo se você trocar o trecho ou a música depois.

O `refazer` usa os mesmos códigos de saída. Com o motor `sessao`, ele também para com o código 3: responda e rode o mesmo
comando, com o mesmo texto.

### Tirar uma frase

```powershell
.venv\Scripts\python.exe -m esteira refazer "..\2 - Cortes\Meu Podcast 12 - Nome" --numero 3 --tirar "deixa eu beber uma água"
```

Escreva a frase como foi dita. Maiúscula, acento e pontuação não importam, e `--tirar` pode repetir. O vídeo é emendado no
silêncio mais próximo, a legenda sai junto e a imagem que ficava em cima da frase também. O comando mostra como a fala
ficou na emenda: leia antes de aprovar.

- Só sai **frase inteira** ou **recomeço** (a pessoa começa, para e começa de novo a mesma frase).
- Frase com negação ou ressalva ("não", "mas", "só", "se") fica. Pergunta e resposta saem juntas ou não saem. Essa
  conferência olha as palavras, não o sentido: quem confere o sentido é você.
- Se a frase aparece mais de uma vez, o comando pede qual: `--tirar "eu acho que #1"`.
- Se ela não aparece, ele recusa e mostra as mais parecidas.
- Para desfazer: `--devolver "deixa eu beber uma água"`, ou `--devolver tudo`.

Com `recomecos = true` em `[automatico]`, o `fazer` tira os recomeços sozinho. O agente aponta, e o código só aceita quando
as mesmas palavras voltam logo em seguida, ditas pela mesma pessoa. O que saiu aparece no aviso do corte e em
`edicoes.md`, e volta do mesmo jeito.

Pelo terminal, `refazer` só mexe no que o automático fez e ninguém tocou. No painel, o clique é seu, então vale para
qualquer corte.
