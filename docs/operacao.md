# Operação da esteira de cortes

> Para ir do link ao corte pronto sem pausas, use `esteira fazer` ([`automatico.md`](automatico.md)). Este roteiro é o
> caminho passo a passo, para quando o dono quer decidir cada etapa ou refazer uma delas.

Roteiro para o Claude Code. Rodar comandos a partir de `Automacao/`, com
`.venv\Scripts\python.exe -m esteira`.

Antes de sugerir qualquer coisa, ler todos os arquivos de `Contexto/`. As regras invioláveis estão em `CLAUDE.md`;
as travas de `.claude/hooks/travas.py` recusam o que só o dono pode fazer.

Comandos que ajudam em qualquer etapa:

- `esteira status "<pasta do episódio>"`: etapa de cada corte e o próximo comando.
- `esteira trecho "<pasta do episódio>" --de S --ate S`: palavras, tempos e quem fala de um intervalo
  (no lugar de abrir o `palavras.json` inteiro).
- `esteira validar "<pasta do episódio>" --json`: confere todos os arquivos que você grava.
- `esteira doctor`: confere o ambiente. `esteira preparar`, sem pasta, lista e baixa o que falta, com o sim do dono.
Nunca alterar pastas de episódios (`1 - Programas/`). A saída vai para
`2 - Cortes/<Quadro NN - Convidado>/`.

O dono do canal diz "faça os cortes do episódio X". O Claude Code segue as
etapas 1 a 10 e entrega cada corte como `corte.mp4`, já com as imagens prontas
de cada momento. O dono do canal revisa no painel, troca o que quiser e aprova
com o botão Aprovar, que copia o corte para `video-final/`. O CapCut é opcional:
quem editar lá salva o vídeo em `video-final/`. A única pausa é a confirmação do
download das fotos (etapa 7). Nada é publicado.

## Pasta do corte

```
2 - Cortes/<Quadro NN - Convidado>/
  transcricao/   texto.md, palavras.json, vozes.json, pessoas.json, pessoas.jpg
  aprovados.json  candidatos.md  calendario.md  revisao.md
  NN-titulo/
    corte.mp4
    imagens-sugeridas/   guia.md, MMSS-nome-K.jpg (fotos), MMSS-nome.png (notícia)
    video-final/         do dono do canal; a esteira só grava nela pelo botão
                         Aprovar do painel (corte-aprovado.mp4)
    post.md
    trabalho/            enquadramento.json, alertas-planos.json, rostos.json,
                         planos.jpg, montagem.json, legenda.srt, edicoes.md,
                         registro.json, pedidos.json, sugeridas.json, candidatas/,
                         creditos.json, ia.json, aprovado.json
```

Em `trabalho/`: `rostos.json` guarda os rostos detectados pelo `planos` (cache);
`alertas-planos.json`, os alertas de quem fala; `edicoes.md`, as remoções
automáticas de pausas e repetições; `sugeridas.json`, a lista das fotos que a
própria esteira gravou em `imagens-sugeridas/`.

`MMSS` é o início proposto do momento no `pedidos.json` (`0112` = 1:12). Na tela,
o tempo pode mudar um pouco com o ajuste de 2 a 5 s; o `guia.md` e o painel mostram
o tempo de tela.

Em `trabalho/`: `registro.json` traz as imagens que entraram no `corte.mp4`
(`imagens`); `aprovado.json`, o que o botão Aprovar copiou para `video-final/`.

## 1. Transcrever

Use a versão publicada do episódio. Se houver dúvida, pergunte.

```bash
.venv\Scripts\python.exe -m esteira transcrever "<video>" --quadro "Meu Podcast" --numero 3 --convidado "Ana Souza"
```

## 2. Vozes

Rodar uma vez por episódio, depois de `transcrever`. Separa quem fala por voz, na CPU e sem conta nenhuma (extra
`vozes-locais`). A esteira conta as pessoas sozinha. Se ela achar gente demais, diga quantas são com `--pessoas`.

```bash
.venv\Scripts\python.exe -m esteira vozes "<video>" "<pasta do episódio>"
```

Grava `transcricao/vozes.json` e `transcricao/texto-falantes.md` (a transcrição com quem fala e as pausas
longas). Use `--forcar` para refazer.

Quem já usa o pyannote (extra `vozes` e a variável `HF_TOKEN`) continua nele, na GPU. Com ele, `--pessoas` é o número
exato (padrão: 3). Nunca gravar o token em arquivo, log ou mensagem. A conta e o aceite dos termos são do dono do canal.

Sem nenhum dos dois, o comando para e diz o que instalar.

## 3. Escolher os cortes

Seguir a skill `escolher-cortes`. Ler `transcricao/texto-falantes.md` (ou `texto.md`, se o `vozes` não rodou) e escolher até 8 a 10 cortes, conforme o episódio
permitir. Conferir em `transcricao/palavras.json` os tempos exatos. Ler o que
vem antes e depois de cada trecho para não mudar o sentido da fala.

Gravar `aprovados.json` com os cortes escolhidos pela esteira. Marcar
`"instagram": true` nos 4 mais fortes. O `clima` é um de quatro: `leve`,
`tenso`, `inspirador` ou `reflexivo`. A etapa 4 acusa qualquer outro valor.
Os demais cortes vão só para TikTok e Shorts.

```json
{"cortes": [{"numero": 1, "titulo": "...", "inicio": 724.12, "fim": 801.40, "clima": "leve", "instagram": true, "gancho": "..."}]}
```

Registrar em `candidatos.md` os trechos descartados e o motivo:

```markdown
## 3. Título em forma de pergunta
Tempo: 00:12:04 a 00:13:21 (1min17)
Abertura: "..."
Fim: "..."
Nota: gancho 8 · autonomia 9 · clareza 7 · risco de contexto 9 · interesse 8
Gancho na tela: "..."
Por que funciona: ...
Riscos: ...
Clima da música: ...
Descartado: motivo (só nos descartados)
```

## 4. Validar

```bash
.venv\Scripts\python.exe -m esteira validar "<pasta do episódio>"
```

## 5. Enquadrar

```bash
.venv\Scripts\python.exe -m esteira planos "<pasta do episódio>"
```

O comando `planos` faz tudo sozinho: detecta rostos, liga cada voz a uma
pessoa e gera o `trabalho/enquadramento.json` de cada corte. Dentro de cada
plano de câmera, divide onde a voz troca. A troca é corte seco.

Regras que a esteira aplica:
- Zoom em 4 níveis: 1,0 / 1,35 / 1,7 / 2,0. Nunca acima de 2,0.
- Meta: rosto com 28% da altura da faixa do vídeo.
- Turno de voz com menos de 2 s não divide. Nenhum trecho fica com menos de 2 s.
- Quem fala fora da tela, com um rosto só: enquadra esse rosto. Com vários
  rostos: zoom no convidado (a pessoa ligada à voz que mais fala no episódio);
  se ele não aparece, zoom 1,0 no centro do grupo. Sem rosto: centro, zoom 1,0
  e alerta.
- Fala sobreposta por mais de 1 s: mantém o enquadramento anterior e alerta.

Os alertas vão para o `registro.json` e aparecem no `revisao.md`.

Conferir, sem parar o fluxo:

1. `transcricao/pessoas.jpg`: rosto, voz e tempo de fala de cada pessoa.
   Preencher `nomes` em `transcricao/pessoas.json` (`{"P1": "Nome"}`). Se uma
   voz estiver ligada à pessoa errada, corrigir a `ligacao` no mesmo arquivo
   (`{"V1": "P2"}`) e rodar `planos --forcar` para refazer o enquadramento com
   a correção.
2. `trabalho/planos.jpg` de cada corte: cada trecho com uma caixa no rosto
   escolhido, o nome de quem fala e as primeiras palavras da fala. Conferir
   todas as folhas.

Se algo estiver errado, editar `trabalho/enquadramento.json` (cada plano tem
`inicio`, `fim`, `x`, `y` e `zoom`, com `x` e `y` entre 0 e 1 na imagem
original e `zoom` de 1,0 a 2,0) e seguir.

Com `[enquadramento]` no `clipline.toml`, um plano pode ter também `trajeto`
(acompanhamento suave; o trajeto manda sobre `x` e `y`) ou `divisao` (tela
dividida), marcados como SUAVE e DIVIDIDA no `planos.jpg`. Ver
[`enquadramento.md`](enquadramento.md).

Rodar `planos` de novo não sobrescreve `enquadramento.json` editado à mão.
`--forcar` refaz o enquadramento, mas preserva a `ligacao` e os `nomes` de
`pessoas.json` (só acrescenta vozes ainda sem pessoa). `--religar` recalcula a
ligação do zero (implica `--forcar`); os nomes continuam. Antes de usar
`--forcar` ou `--religar`, perguntar ao dono do canal. Use `--numero N` para um
corte só.

## 6. Preparar

```bash
.venv\Scripts\python.exe -m esteira preparar "<pasta do episódio>"
```

Cria `montagem.json`, `legenda.srt` e `registro.json` em `trabalho/`. Antes de cortar uma pausa, a esteira procura voz
nela: sai só a parte vazia, mesmo com barulho ou música no fundo. O que parece ser da pessoa (riso, "uhum", fala que a
transcrição perdeu) fica, e o `edicoes.md` registra "pausa com som mantida". A
música sai do clima do corte. Use `--numero N` para um corte só e `--forcar`
para refazer.

Corte sem `trabalho/enquadramento.json` sai no centro, com zoom 1,0, e o
`preparar` alerta `sem enquadramento.json: rode planos`.

Os alertas de quem fala entram no `registro.json` com o tempo do `corte.mp4`
(depois da remoção das pausas).

Se o enquadramento mudar depois do `preparar`, editar o
`enquadramento.json` e remontar (ver "Corrigir um corte"). O `montar` lê o
`enquadramento.json` direto; não é preciso rodar `preparar` de novo.

### Música

O `preparar` já grava a faixa no `montagem.json`. O comando `musica` preenche
ou recalcula a música de receitas já preparadas (por exemplo, depois de mudar
o clima do corte), sem refazer o resto:

```bash
.venv\Scripts\python.exe -m esteira musica "<pasta do episódio>" --numero N
```

O comando mostra a faixa de cada corte, ou `sem música para o clima <clima>`.
Sem faixa para o clima, o corte sai sem música e a revisão mostra
`Música: nenhuma (sem música para o clima <clima>)`. Se a biblioteca ainda não
existir, ver "Biblioteca de música" no fim deste roteiro.

Depois de preparar, gravar `musicas-do-episodio.json` na pasta do episódio com 8
a 12 faixas do `musicas/catalogo.json` que combinem com o tom do episódio, cada
uma com um motivo curto. Formato: `{"faixas": [{"arquivo": "tenso/Ice Flow.mp3",
"motivo": "tensão contida"}]}`. O painel mostra essas faixas primeiro.

Volume da música: padrão -26 dB (`volume_db` no `montagem.json`), aceito de
-30 a -18 dB. Se o dono do canal achar a música alta num corte, baixar o
`volume_db` desse corte e remontar.

Para trocar a faixa ou o volume de um corte, usar o painel (bloco Música na tela
do corte). Ele monta o corte de novo e troca o crédito no `post.md`.

Não marcar destaques à mão: quem decide a cor e o destaque é o estilo do canal
(`[visual]` e `[legenda]`, em [`configuracao.md`](configuracao.md)). Para ver
como cada estilo fica, `estilos --amostra <pasta>`.

## 7. Imagens

Ler `trabalho/legenda.srt` de cada corte e gravar `trabalho/pedidos.json` com
no máximo 6 momentos, ou nenhum se nada na fala pede imagem. Os tempos ficam em segundos, na linha do tempo do `corte.mp4`.
Todo momento tem `nome`, um rótulo curto.

```json
{"momentos": [
  {"inicio": 12.4, "fim": 15.8, "fala": "...", "tipo": "foto", "nome": "Yas Marina", "busca": "Yas Marina Circuit"},
  {"inicio": 40.0, "fim": 43.0, "fala": "...", "tipo": "noticia", "nome": "Manchete", "titulo": "...", "veiculo": "...", "data": "..."},
  {"inicio": 61.2, "fim": 64.0, "fala": "...", "tipo": "ia", "nome": "Chuva", "prompt": "..."}
]}
```

Regras:
- Pessoa real: foto livre ou oficial, depois o próprio vídeo. Agência só por decisão do canal.
- Nunca gerar imagem de IA de pessoa real. A esteira recusa prompt com nome de pessoa do glossário.
- Nunca gerar página imitando veículo real. Notícia: conferir a fonte original; a esteira gera o cartão do canal.
- IA: o Claude escreve o prompt. O dono aprova no painel e gera por lá, ou o Claude roda `imagens gerar` (sem `--confirmar` mostra o resumo e o custo; com `--confirmar` gera) depois do sim do dono ao resumo. A esteira recusa prompt com nome de pessoa do glossário.

Passos:

1. Buscar (não baixa as fotos finais): `.venv\Scripts\python.exe -m esteira imagens buscar "<pasta do episódio>"`.
   Gera `trabalho/candidatas/` e as folhas de cada corte.
2. Escolher olhando a foto, não o título. Em cada foto, gravar
   `"escolhas": [N, M]` no `pedidos.json`: de 1 a 3 números, a melhor primeiro,
   sem repetir e dentro da faixa das candidatas. Ou trocar para `"tipo": "ia"`
   com `prompt`, ou marcar `"descartar": true`. Escolha inválida dá erro claro
   no momento; os outros cortes seguem.
3. Resumo: `... imagens resumo "<pasta do episódio>"`. Mostra quantas fotos,
   quantos MB e a origem (Wikimedia Commons). O `resumo` não baixa nada.
4. Pausa: mostrar o resumo ao dono do canal e pedir a confirmação do download.
   Esta é a única pausa do fluxo. Só seguir com um sim claro.
5. Sugerir: `... imagens sugerir "<pasta do episódio>"`. Baixa as fotos
   escolhidas, prepara em 1080x1920, grava em `imagens-sugeridas/`, gera os
   cartões de notícia e o `guia.md`.

   Atenção: o `sugerir` apaga antes as fotos que a própria esteira gravou
   (as de `trabalho/sugeridas.json`). Sem rede, elas somem e não voltam. Rode
   o `sugerir` só depois de um `resumo` bem-sucedido.

Use `--numero N` em qualquer passo para um corte só. Para trocar uma escolha,
mudar o `pedidos.json`, rodar `resumo`, pedir a confirmação e rodar `sugerir`
de novo.

#### Busca conferida

Com `[imagens] busca = "conferida"` no `clipline.toml` (o `init` já escreve isso no canal novo), cada momento de foto diz
o que precisa aparecer, e a esteira confere:

| Campo do momento | Para quê |
|---|---|
| `quem` | Pessoa, pelo nome completo |
| `o_que` | Coisa com nome próprio: lugar, instituição, objeto, acontecimento |
| `contexto` | Cargo, profissão ou lugar, em poucas palavras. Obrigatório com `quem`: é o que separa dois xarás |
| `buscas` | Até 3 termos, do mais exato ao mais amplo |

1. **Quem é.** O nome vira um item do Wikidata só quando o contexto combina com o cargo, a profissão ou o lugar de lá.
   Se duas pessoas servem, ou nenhuma, o momento fica sem foto e o `motivo` diz por quê. Nome que a transcrição errou é
   corrigido e vira um aviso.
2. **A prova.** Foto de pessoa só entra se a fonte diz que é ela: imagem principal do Wikidata, marca "retrata" ou
   categoria do Commons junto com o nome, ou legenda da NASA. Foto de grupo, ou que cita outra pessoa, fica de fora.
   Ninguém é reconhecido pela aparência.
3. **De onde vem.** Wikimedia Commons (imagem principal, marcas, categorias e texto) e o acervo da NASA quando o assunto
   é espaço. Se a busca em texto está ocupada, as outras continuam.
4. **A escolha.** Quem escolhe vê data, descrição, lugar e prova de cada foto, e escreve o que vê e por que combina. Nada
   serviu: uma segunda procura com termos novos, e depois sem imagem.
5. **O último olhar.** As fotos escolhidas voltam montadas como vão aparecer na tela. Dá para aceitar, trocar por outra
   escolhida ou tirar.

Preparo das fotos: vertical (pelo menos 1,5 vez mais alta que larga) em tela
cheia; horizontal ou quadrada inteira na faixa central, sobre a própria
imagem ampliada e desfocada. Com `[imagens] recorte = "assunto"`, a foto enche a
tela em volta do rosto ou do objeto, sem cortar cabeça; o que não cabe segue
inteiro na faixa central. Foto que falhar no download vira bloco com
"Sem imagem: motivo" no `guia.md`.

O `guia.md` traz o segundo exato de cada imagem, a fala, os arquivos e os
créditos das fotos. Ele serve para quem for editar no CapCut: a esteira já põe as
imagens no corte na etapa 8.

As imagens de IA são geradas depois, pelo dono no painel (ou pelo `imagens
gerar`, com o sim dele). Elas entram no vídeo quando o dono clica em `Montar com
as imagens` no painel.

## 8. Montar

```bash
.venv\Scripts\python.exe -m esteira montar "<pasta do episódio>"
```

Gera `corte.mp4` em cada corte, com legenda, cortes de pausa, música (se
houver), zoom em quem fala, encerramento e as imagens prontas de cada momento
(regras em `Contexto/estilo-de-imagens.md`). De cada momento entra a imagem
marcada no painel ou, sem marca, a primeira foto escolhida, a versão mais nova de
IA ou o cartão de notícia. Momento sem imagem pronta fica de fora, com alerta no
`registro.json` (por exemplo `imagem 0:52 Turistas fora do vídeo: IA ainda não
gerada`). `--sem-imagens` monta sem elas, para editar no CapCut a partir do corte
limpo. Cria `imagens-sugeridas/` e `video-final/` vazias. Um corte com erro não
impede os outros: ver `registro.json`.

Se `corte.mp4` já existir, a esteira não sobrescreve sem `--forcar`. Antes de
usar `--forcar`, perguntar ao dono do canal.

A pasta `video-final/` é do dono do canal. A esteira só grava nela pelo botão
Aprovar do painel, e só substitui a própria cópia (`corte-aprovado.mp4`, conferida
pelo `trabalho/aprovado.json`). Nunca apaga nem altera um vídeo do dono, nem com
`--forcar`. Nem a CLI nem o Claude aprovam um corte: aprovar é um ato do dono.

## 9. Textos e calendário

Escrever `post.md` com título e descrição do YouTube, textos de Instagram e
TikTok e a seção "Publicação sugerida". O `post.md` sai sem o aviso de IA, que é
decidido na publicação, a partir do vídeo final em `video-final/`.

O crédito das fotos (autor, licença e link) quem põe é a esteira, no fim dos três
textos, toda vez que monta o corte: só o das fotos que estão no vídeo. Ela só mexe
no `post.md` que ela mesma escreveu e que ninguém mudou. No que você escreveu à mão
ou o dono editou, o `montar` e o `validar` dizem a linha que falta. Se não couber no
limite da rede, o link sai e ficam o autor e a licença.

A seção "Música" traz a faixa usada e o crédito exato da receita
(`credito` no `montagem.json`). O mesmo crédito entra na descrição do YouTube
e nos textos de Instagram e TikTok. Não buscar música no CapCut. Corte sem
música não leva crédito.

O guia de escrita é `skills/textos-e-calendario/references/textos.md`, o mesmo
do automático. O `validar` confere cada `post.md` com a legenda do corte: o que
está entre aspas precisa ter sido dito com as mesmas palavras. Ele mostra o que
achou, sem mudar o código de saída: o texto é do dono do canal. Limites de
hashtags: 5 no Instagram e 60 no YouTube (o `agendar` recusa mais). No TikTok,
acima de 5 é só aviso.

Sempre gerar `calendario.md` na pasta do episódio, sem esperar pedido:
- TikTok e Shorts: todos os cortes, 1 a 2 por dia.
- Instagram: só os cortes com `instagram: true`, nos horários fixos de
  `Contexto/redes-e-publicacao.md`.
- Tudo antes do próximo episódio. Quando a data dele for conhecida, nenhum corte
  do episódio atual pode ficar nessa data ou depois dela.
- Começar pelos cortes mais amplos e informar o motivo da ordem.
- Se houver métricas novas, usar esses dados e dizer de onde vieram. Nunca
  afirmar que um horário é garantidamente o melhor.

Gravar a data de cada corte no campo `data` de `aprovados.json`.

## 10. Revisão

Antes de rodar, gravar em `nomes-suspeitos.json`, na pasta do episódio, os
nomes que podem ter saído errados na legenda, comparando com
`Contexto/glossario.md`. Formato: `{"4": ["Massa: conferir 'Felipe Massa'"]}`,
com o número do corte como chave. O `revisao` e o painel mostram esses nomes
nos alertas. O `fazer` já grava esse arquivo; no que ele fez, só acrescentar o que
faltou. Não editar o `revisao.md` à mão.

```bash
.venv\Scripts\python.exe -m esteira revisao "<pasta do episódio>"
```

Gera `revisao.md` na pasta do episódio, com um bloco por corte: links do
`corte.mp4` e do `guia.md`, título, redes, data, música, frase anterior e
posterior ao trecho, alertas de quem fala e se `video-final/` está vazia. No
fim, os descartados e o motivo.

Parar e esperar o dono do canal. Ele revisa o corte no painel e aprova com o
botão Aprovar (que copia o `corte.mp4` para `video-final/corte-aprovado.mp4`), ou
edita no CapCut e salva o vídeo em `video-final/`. Corte sem vídeo ali não foi
aprovado. Nada é publicado.

## 11. Publicar

Só quando o dono do canal pedir, por exemplo "agende o corte 1 para domingo
18h". O comando é `.venv\Scripts\python.exe -m esteira publicar ...`.

### Fluxo

O caminho recomendado é o bloco **Publicar** do painel: o dono escolhe a data e as redes, vê o mesmo resumo e
confirma ali. Pelo terminal:

1. Rodar sem `--confirmar`. O comando confere tudo e mostra o resumo, sem
   enviar nada:

   ```bash
   .venv\Scripts\python.exe -m esteira publicar agendar "<pasta do episódio>" --numero N --data "AAAA-MM-DD HH:MM"
   ```

   `--redes youtube,instagram` limita as redes (padrão: as três). A hora é
   a do fuso do canal (`[canal] fuso`; sem a chave, Brasília), e o resumo diz a cidade.
2. Mostrar o resumo inteiro ao dono do canal e esperar um sim claro.
3. Com o sim, rodar o mesmo comando com `--confirmar`. O YouTube sobe na
   hora. Instagram e TikTok entram na fila, e a tarefa do Windows publica
   no horário, ou assim que o PC ligar, se ele estava desligado.

Para um episódio inteiro, o dono usa `Programar os aprovados` na tela inicial do painel. Pelo terminal,
`publicar programar "<pasta do episódio>"` mostra as datas e o resumo de todos (ver [`publicacao.md`](publicacao.md)).
Mostre o resultado e deixe a confirmação com o dono.

Regras:
- O sim vale para aquele corte, aquelas redes e aquela data. Outro pedido
  pede outro resumo e outro sim.
- Nunca rodar `--confirmar` sem esse sim.
- Corte sem vídeo em `video-final/` não pode ser agendado.

O `agendar` recusa, e diz o motivo, quando:
- falta vídeo em `video-final/` ou há mais de um;
- o vídeo não é 1080x1920, ou passa de 3:00 no YouTube;
- falta o `post.md`, ou falta a seção de alguma rede;
- falta o crédito da música em algum texto;
- a data já passou, ou é uma hora que não existe (o relógio adianta nesse dia, no horário de verão);
- o corte já está agendado naquela rede.
- o vídeo em `video-final/` é mais antigo que o `corte.mp4` (o corte foi montado de novo, por exemplo ao trocar a música ou as imagens no painel): aprovar de novo no painel, ou refazer no CapCut e salvar o vídeo novo em `video-final/`.
- o vídeo foi aprovado pelo painel, tem imagem de IA e falta o aviso de IA em algum texto das redes pedidas.
- o vídeo foi aprovado pelo painel, tem foto livre e falta o crédito dela (o autor ou o link) em algum texto.

Vídeo com imagem de IA vai com o rótulo nativo de conteúdo sintético no YouTube, no Instagram e no TikTok direto. No
TikTok em rascunho, o resumo lembra de ligar o rótulo no app.

Com o vídeo aprovado pelo painel, o resumo diz quantas imagens de IA estão no vídeo
e lista os créditos das fotos que estão nele (autor, licença e link). Com o vídeo
do CapCut, o resumo lembra das imagens de IA geradas e pede para conferir.

### Acompanhar

```bash
.venv\Scripts\python.exe -m esteira publicar fila
```

Estados de cada rede:
- `agendado`: espera o horário.
- `privado`: no YouTube, antes da auditoria. O dono muda para "agendado"
  no Studio.
- `rascunho`: no TikTok, antes da auditoria. O vídeo está nos rascunhos do
  app, sem o texto. O dono cola o texto do `post.md` e publica.
- `publicado`: saiu, ou ficou agendado no próprio YouTube.
- `erro`: o motivo aparece na fila. "Reconecte" pede `publicar conectar
  <rede>`. Depois de corrigir, agendar de novo.
- `conferir`: o envio foi interrompido. A esteira não reenvia sozinha para
  não postar duas vezes. O dono confere no app, e então:

  ```bash
  .venv\Scripts\python.exe -m esteira publicar marcar "<pasta do episódio>" --numero N --rede R feito
  ```

  Ou `reenviar`, se o post não saiu.

Cancelar o que ainda não saiu:

```bash
.venv\Scripts\python.exe -m esteira publicar cancelar "<pasta do episódio>" --numero N
```

A esteira nunca apaga nem edita nada nas redes. O que já foi enviado, o
dono apaga no app.

### Cadastro (uma vez, feito pelo dono do canal)

Contas de desenvolvedor, em nome do canal:
1. **YouTube.** Em https://console.cloud.google.com:
   - criar um projeto e ativar a "YouTube Data API v3";
   - configurar a tela de consentimento OAuth e clicar em "Publicar app"
     ("Em produção"). Em modo de teste, o Google derruba o login a cada
     7 dias. Não é preciso verificar o app para uso próprio: no login,
     basta aceitar o aviso de "app não verificado";
   - em Credenciais, criar um "ID do cliente OAuth" do tipo "App para
     computador".
2. **Instagram.** Em https://developers.facebook.com:
   - criar um app com o caso de uso "Gerenciar mensagens e conteúdo no
     Instagram" (API do Instagram com login do Instagram);
   - adicionar @meucanal como testadora do Instagram e aceitar o
     convite no app;
   - em "Gerar tokens de acesso", gerar o token da conta.

   A Meta só documenta o envio direto do arquivo para quem entra pelo Facebook. Se o Instagram recusar o vídeo com
   "não aceitou o envio direto", use o outro caminho: ligue o Instagram profissional a uma Página, peça no app as
   permissões `instagram_basic`, `instagram_content_publish`, `pages_show_list` e `pages_read_engagement`, gere um token
   de longa duração do Facebook e cole no mesmo `publicar conectar instagram`. O clipline reconhece qual é e guarda só o
   token da Página.
3. **TikTok.** Em https://developers.tiktok.com:
   - criar um app com Login Kit e Content Posting API;
   - registrar o endereço de retorno `http://localhost:8765/retorno`.

Depois, no terminal, um por vez:

```bash
.venv\Scripts\python.exe -m esteira publicar conectar youtube
```

```bash
.venv\Scripts\python.exe -m esteira publicar conectar instagram
```

```bash
.venv\Scripts\python.exe -m esteira publicar conectar tiktok
```

O dono cola o id, o segredo e o token quando o terminal pedir; o que ele
digita não aparece na tela. Tudo vai para o Gerenciador de Credenciais do
Windows. O Claude Code nunca digita, lê ou grava esses valores.

Por fim, a tarefa do Windows. Sem `--confirmar`, o comando só mostra o que
vai criar:

```bash
.venv\Scripts\python.exe -m esteira publicar instalar-tarefa
```

Ela roda `publicar rodar` a cada 15 minutos e ao entrar no Windows. O
registro fica em `Automacao/logs/publicar.log`.

### Auditorias

Até as auditorias saírem, o YouTube sobe vídeos privados e o TikTok manda
para os rascunhos. Os modos ficam em `Automacao/publicacao.json`:
- **YouTube:** pedir a auditoria pelo formulário da YouTube API Services
  (https://support.google.com/youtube/contact/yt_api_form). Aprovada,
  trocar `"youtube"` para `"agendado"`.
- **TikTok:** pedir a revisão do app para Direct Post no portal de
  desenvolvedores. Aprovada, trocar `"tiktok"` para `"direto"`.

## Corrigir um corte

Para zoom ou quem fala errado: editar `trabalho/enquadramento.json` do corte
(zoom de 1,0 a 2,0; fora disso o `montar` dá erro no corte). O `montar` usa o
`enquadramento.json` editado, sem precisar de novo `preparar`. Se a voz estiver
ligada à pessoa errada em todo o episódio, corrigir a `ligacao` em
`transcricao/pessoas.json` e rodar `planos --forcar` (com `--numero N` para um
corte só), que preserva a correção.
Para trocar ou tirar uma imagem: no painel, bloco Imagens, marcar outra opção com
`Usar no vídeo` ou descartar o momento, e clicar em `Montar com as imagens`.
Para legenda, faixa ou outro ajuste: editar `trabalho/montagem.json`. Depois,
remontar só esse corte:

```bash
.venv\Scripts\python.exe -m esteira montar "<pasta do episódio>" --numero N --forcar
```

Perguntar ao dono do canal antes de usar `--forcar`. Depois, rodar `revisao`
de novo e mostrar o corte.

Correção que vale para os próximos cortes vira regra em `Contexto/`, com
aprovação. Nomes errados da transcrição vão para `Contexto/glossario.md`.

## Biblioteca de música

As faixas ficam em `Automacao/musicas/`, por clima, com `catalogo.json`.
Só entra música aprovada pelo dono do canal.

1. Gerar a proposta (não baixa músicas):

```bash
.venv\Scripts\python.exe -m esteira musicas propor
```

2. Mostrar `musicas/proposta.md` ao dono do canal e esperar a aprovação.
3. Depois da aprovação, informar nome, origem e tamanho e baixar:

```bash
.venv\Scripts\python.exe -m esteira musicas baixar
```

Faixa que falhar fica fora do catálogo e o comando informa. Faixa já baixada
não é baixada de novo.

## Painel de revisão

Para revisar os cortes no navegador (notebook ou celular), abra o painel com
`.venv\Scripts\python.exe -m esteira painel`. Ele mostra os vídeos e o
calendário, deixa editar o `post.md`, trocar a música, revisar as imagens, montar
o corte com as imagens e aprovar o vídeo. Como gerar o build, usar na rede e os
cuidados estão em `docs/painel.md`.
