# Painel

Página local, no computador ou no celular: cole o link do episódio, acompanhe e aprove cada corte. A revisão completa
(trecho, legenda, música, imagens, calendário e publicação) fica na edição avançada. O painel grava o
`post.md` de cada corte e as escolhas de imagem; quando você troca a música ou
monta com as imagens, remonta o `corte.mp4` (ver "Música" e "Imagens no vídeo");
e o botão Aprovar copia o corte para `video-final/` (ver "Aprovar"). Nada é
publicado.

## Do link à aprovação

1. **Cole o link** na tela inicial e clique em `Fazer os cortes`, ou escolha um vídeo da pasta `1 - Programas`. O painel
   lê o título e o canal antes de baixar. Se o canal não está em `[automatico] canais`, ele pergunta se o vídeo é seu ou
   se você pode usar, e só baixa depois do sim. `Colocar fotos que combinam com a fala` autoriza, para esse pedido, baixar
   as fotos que o agente escolher: só de licença livre e com crédito. Em `Sobre o quê?`, que é opcional, escreva um
   assunto para receber só trechos sobre ele ([como funciona](automatico.md#cortes-sobre-um-assunto)). Em `Formato do
   vídeo`, escolha 9:16, 16:9, 1:1 ou 4:5; o do canal já vem marcado. A escolha vale para esse episódio, e `Mais cortes`
   continua nela e diz qual é.
2. **Acompanhe.** A tela diz o que está sendo feito e em que passo está. Pode fechar o navegador; o painel precisa
   continuar aberto no computador. `Parar` guarda o que já ficou pronto e `Continuar` segue dali. Um pedido por vez: os
   outros esperam na fila.
3. **Veja os cortes.** Cada episódio aparece como uma fita com a conversa inteira e os cortes acesos no ponto de onde
   saíram: âmbar espera você, azul está aprovado, vermelho não saiu.
4. **Aprove ou refaça.** Em `Refazer`, escreva o que mudar ("começa mais tarde e tira a segunda foto") ou use um dos três
   botões prontos (outra música, música mais baixa, tirar as imagens), que não gastam nada do seu agente. O pedido por
   texto usa o Claude Code ou o Codex. Se falhar, o corte fica como estava.
5. **Mude o que quiser, tocando.** Na tela do corte, cada parte abre com um toque e monta o corte de novo só quando você
   manda. Num corte já aprovado, o painel pergunta antes: o vídeo final não muda, e você precisa aprovar de novo.
   - **O que é dito.** Toque numa frase para tirar do corte, ou numa palavra sublinhada ("né", "tipo", uma palavra
     repetida) para tirar só ela. A tela mostra como a fala fica. O que muda o sentido não sai, e a tela diz por quê.
     `Trazer de volta` desfaz ([regras](automatico.md#tirar-uma-frase)).
   - **Aparência.** Os estilos desenhados no começo deste corte. Dá para aumentar, subir ou descer a legenda e
     ligar o gancho escrito; a amostra acompanha.
   - **Enquadramento.** Cada cena do corte, com o quadro original e a parte que aparece no vídeo. Arraste para o lado de
     quem fala, aproxime, ou mostre a imagem inteira. Com duas pessoas, as janelas ficam uma em cima da outra em 9:16 e
     4:5, e lado a lado em 16:9 e 1:1. As mudanças de várias cenas vão numa montagem só. Precisa do vídeo do
     episódio no computador.
   - **Fotos e imagens.** O que entrou, por que cada foto foi escolhida e de quem ela é, e os momentos que ficaram sem
     imagem, com o motivo. `Tirar do vídeo` e `Pôr de volta` valem na próxima montagem.
6. **Escolha a capa.** Três quadros bons do corte; a parte escura é a que o perfil do Instagram corta. Sem escolha, cada
   rede usa a dela.

O vídeo, as miniaturas, as amostras e a capa aparecem na proporção de cada corte. As áreas que os botões das redes cobrem,
na edição avançada, só existem no 9:16: nos outros formatos o controle some, e a sua escolha volta no próximo corte em pé.

A tela também conta o que a esteira decidiu: por que escolheu o trecho, o que corrigiu na legenda ("Ouvi Wikipedia,
corrigi para Wikipédia") e o que vale olhar antes de aprovar. Um corte que a conferência não liberou aparece como
`Precisa de revisão`, com o motivo em uma frase.

Um episódio feito pelo terminal, sem essa autorização, chega com as fotos escolhidas e ainda fora do vídeo. A tela diz
quantas são, e `Colocar nos cortes` baixa todas e monta de novo o que falta.

Para postar à mão, `Baixar tudo para postar à mão` entrega um zip com o vídeo, a capa e um arquivo de texto por rede.
`Baixar o vídeo` e `Copiar` servem para postar direto do celular. Os três funcionam pela Wi-Fi.

Aprovar guarda o corte como final. **Nada é publicado aqui**: publicar é outra decisão, em `Programar os 6 aprovados`
(abaixo), no bloco Publicar da edição avançada ou no terminal.

## Criar um vídeo com os seus arquivos

A página Criar é o [Clipline Estúdio](estudio.md). Escolha o tipo de vídeo, solte os arquivos e veja a prévia.

- **Arquivos e estilo**: o que você mandou, o estilo pronto, o formato, o pedido em texto livre e cada ajuste. No fim, dá para guardar
  tudo como um estilo seu.
- **Ajustar**: a linha do tempo. Clique num item para mudar o texto, a duração ou o lugar, e veja por que ele está ali. Cada trilha pode
  ser calada, escondida ou trancada. Desfazer vale para tudo.
- **Comparar**: até três estilos lado a lado.
- **Exportar**: a qualidade, a cópia menor para mandar numa conversa e a conferência do arquivo pronto. O que ela acha vem com o segundo, e
  o botão leva o vídeo até lá.

## Programar os aprovados de uma vez

Na tela inicial, um episódio com cortes aprovados e ainda sem data mostra `Programar os 6 aprovados`. O mesmo caminho
aparece depois de aprovar o último corte.

1. **Escolha o ritmo.** `Começar em`, `Horário` e `Espaço` (todo dia, dia sim e dia não, a cada 3 dias, uma vez por
   semana). Mudar um deles refaz as datas. Começa amanhã às 18:00, um corte por dia, e pula os dias em que qualquer
   episódio já tem algo na fila. Um corte com data própria no calendário fica com ela, se for no futuro; a caixa
   `Manter a data` desliga isso.
2. **Ajuste corte a corte**, se quiser: a data, as redes ou `Deixar de fora`. As redes vêm do próprio corte, só as que
   têm conta conectada. Quando falta algo, o motivo aparece no corte, com `Abrir o corte` para resolver, e ele não entra
   na conta.
3. **Leia o resumo.** É o mesmo texto do `publicar agendar`, um por corte, com os textos de cada rede.
4. **Confirme** em `Programar 6 cortes`. O painel só aceita os resumos exatos que você viu: se um vídeo, um texto ou uma
   data mudou, nada é programado e ele pede para ver de novo.

O YouTube recebe os vídeos na hora. Instagram e TikTok saem no horário, se o computador estiver ligado e com a tarefa de
publicação instalada (ver [`publicacao.md`](publicacao.md)); o painel não confere se ela está. Um corte que falha não para
os outros: no fim, a tela diz qual não foi e por quê. `Parar antes do próximo` guarda os que já foram, e `Cancelar`, em
cada corte, tira da fila o que ainda espera o horário. O que já chegou à rede continua lá.

Sem nenhuma conta conectada, a tela diz isso e leva à tela de cada corte, onde dá para baixar o vídeo e copiar o texto.

`Edição avançada`, no fim da tela do corte, liga as telas de blocos descritas abaixo. A escolha fica no navegador e também
está em Configurações, junto com o idioma: as telas principais existem em português e inglês, e a edição avançada, só em
português.

O clique no painel é do dono: os botões `Fazer`, `Continuar`, `Colocar nos cortes` e `Refazer` valem como autorização para aquele pedido, e só
para ele. Um agente não deve usá-los; ele tem os comandos `fazer` e `refazer` (ver [`automatico.md`](automatico.md)).

## Instalar o FastAPI e o uvicorn

Uma vez só, rode `.venv\Scripts\python.exe -m pip install fastapi uvicorn`
(ou `pip install -e ".[painel]"`). Sem eles, o comando
`painel` avisa e não abre.

## Gerar o build

Só na primeira vez, ou depois de mudar o código do painel:

```bash
cd painel-web
npm install
npm run build
```

O build vai para `esteira/painel/estatico/`. Sem ele, o comando avisa e não abre.

## Abrir no notebook

```bash
.venv\Scripts\python.exe -m esteira painel
```

Abra `http://127.0.0.1:8765`. Opções: `--porta N` e `--cortes <pasta>`.

## Abrir no celular (mesma Wi-Fi)

1. Uma vez só, crie o código de acesso. Ele aparece uma única vez, então anote:

   ```bash
   .venv\Scripts\python.exe -m esteira painel codigo
   ```

   É preciso rodar isso antes do primeiro `--rede`.

2. Abra o painel na rede:

   ```bash
   .venv\Scripts\python.exe -m esteira painel --rede
   ```

3. No celular, abra o endereço que o terminal mostra (por exemplo
   `http://192.168.0.10:8765`) e digite o código.

Abrir pelo nome do computador (por exemplo `http://meu-pc:8765`) é recusado com
erro 400. Use sempre o IP mostrado no terminal.

Com VPN ligada, o endereço mostrado pode ser o da VPN, e o celular não abre.
Desligue a VPN antes de rodar `painel --rede`.

## Música

Na tela do corte, o bloco **Música** mostra a música de agora e deixa trocar:

1. Escolha a faixa (primeiro as do episódio, depois a biblioteca por clima) e
   o volume (de -30 a -18 dB). O botão de ouvir toca a faixa sozinha; `Ouvir
   prévia (15 s)` mistura a faixa com a voz do corte a partir do ponto em que o
   player está.
2. Clique em `Montar com esta música`. O painel monta o `corte.mp4` de novo; o
   andamento aparece no bloco e o cartão do episódio mostra `montando…`.
3. Se o corte já tem vídeo final, o painel pede confirmação antes: o vídeo
   final **não muda** e você vai precisar aprovar de novo (ou refazer no
   CapCut). Enquanto isso, o corte fica com o selo `vídeo final desatualizado`.
4. O crédito da música no `post.md` é atualizado sozinho. Se não der, o painel
   avisa e o editor do post mostra o aviso de crédito.
5. O crédito das fotos segue o vídeo: ao montar, entra no fim dos três textos o das
   fotos que estão nele e sai o das que saíram. Se você já editou os textos, eles
   ficam como estão e o painel avisa o que falta.

Se a montagem falhar, o corte volta ao que era antes.

Não feche o painel enquanto aparece "Montando…". Se fechar, o painel desfaz a troca incompleta na próxima vez que abrir.

A variável de ambiente `ESTEIRA_PAINEL_MONTAGEM_FALSA=1` troca a montagem por
uma de mentira (não roda o ffmpeg) e as contas e redes por outras de mentira
(nada é publicado). Existe só para os testes automáticos; não use no dia a dia.

A variável `ESTEIRA_PAINEL_PASTA_MUSICAS` aponta o painel para outra pasta de
músicas (com `catalogo.json` e `uso.json`). Também existe só para os testes
automáticos, para não mexer no `uso.json` real; não use no dia a dia.

Com `--cortes` apontando para uma cópia de teste, use também
`ESTEIRA_PAINEL_PASTA_MUSICAS` com uma cópia da biblioteca, senão o
`uso.json` real é alterado.

## Imagens

Na tela do corte, o bloco **Imagens** lista os momentos em que aparece uma
imagem sobre o vídeo (foto, notícia ou imagem de IA).

1. **Revisar.** Para cada momento de foto, escolha até 3 candidatas do
   Wikimedia Commons ou refaça a busca. Para IA, ajuste o prompt e clique em
   aprovar. Prompt que cita pessoa real não pode ser aprovado. Se o glossário
   (`Contexto/glossario.md`) não puder ser lido, o painel avisa e não aprova
   nem gera nada até ele voltar. Momentos podem ser descartados ou trocar
   entre foto e IA (notícia não troca).
2. **Baixar as fotos.** O painel mostra quantas fotos e quantos MB serão
   baixados (origem: Wikimedia Commons) e só baixa depois do seu clique. Logo
   abaixo do botão aparecem os motivos de um corte não ter fotos para baixar
   (por exemplo, um momento sem foto escolhida ou de IA sem prompt). Durante o
   download, as escolhas do corte ficam travadas.
3. **Gerar as imagens de IA.** O painel mostra o custo estimado (quantidade de
   imagens aprovadas sem versão x preço do provedor) antes de gerar, e gera só
   as imagens dessa confirmação: o que for aprovado depois fica para o próximo
   clique. Cada momento guarda até 3 versões; `Gerar` (ou `Gerar de novo`) cria
   a próxima, depois de confirmar o preço. Se faltar a chave, o pedido termina
   com o aviso do que fazer. Uma imagem já salva nunca é cobrada de novo, mesmo
   que o registro (`ia.json`) falhe; fechar o painel no meio de um pedido para
   antes da próxima imagem.
4. **Chave do provedor.** Rode uma vez, no terminal, `python -m esteira imagens
   conectar openai` (ou `google`). A chave fica no cofre do Windows e nunca
   aparece no painel.
5. **Configurações.** Em Configurações, escolha o provedor e ajuste o preço por
   imagem usado na estimativa. O painel só mostra se há chave conectada.

O aviso de IA continua entrando na publicação: o `post.md` sai sem ele, e o
aviso de imagens de IA é acrescentado ao post quando a publicação é feita. Se o
vídeo aprovado pelo painel tiver imagem de IA, o `publicar agendar` recusa os
textos sem o aviso.

## Imagens no vídeo

O `corte.mp4` já sai com uma imagem por momento pronto: 2 a 5 s no tempo da fala,
vertical em tela cheia, horizontal inteira na faixa central sobre ela mesma
desfocada, sem legenda por baixo e com zoom lento de 8%.

1. **Qual entra.** Em cada cartão, a imagem que vai para o vídeo leva o selo
   `No vídeo`. As outras opções prontas (fotos baixadas, versões de IA) têm o
   botão `Usar no vídeo`. Sem marca, entra a primeira foto escolhida, a versão
   mais nova de IA ou o cartão de notícia. Momento descartado não entra.
2. **Tempo.** O cartão mostra o tempo de tela. Quando o ajuste de 2 a 5 s mudou
   o início, aparece também o tempo proposto (`0:09 (proposto 0:10)`). O ▶ leva
   o player ao tempo de tela.
3. **Montar.** `Montar com as imagens` monta o `corte.mp4` de novo, depois de
   confirmar quantas imagens vão entrar (leva cerca de 1 minuto). O player sai
   da tela enquanto monta. Se a montagem falhar, o corte volta ao que era antes.
   Quando as imagens mudaram desde a última montagem, o bloco avisa.

## Aprovar

Junto do selo do corte, `Aprovar este vídeo` copia o `corte.mp4` para
`video-final/corte-aprovado.mp4`, depois de confirmar. Esse passa a ser o vídeo que
o `publicar agendar` publica.

- Se o corte for montado de novo, o botão vira `Aprovar de novo` e substitui só a
  cópia da esteira.
- Com um vídeo seu em `video-final/` (do CapCut, por exemplo), o painel não
  aprova e diz qual arquivo está lá. A esteira nunca apaga nem altera esse vídeo.
- Enquanto o corte é montado, não dá para aprovar.

A variável de ambiente `ESTEIRA_PAINEL_IMAGEM_FALSA=1` troca os provedores de
IA por um de mentira (devolve uma imagem cinza 1024x1536, sem rede e sem
chave) e faz o painel dizer que há chave conectada. Existe só para os testes
automáticos; não use no dia a dia.

## Cuidados

- Use `--rede` só na Wi-Fi de casa. Nunca em Wi-Fi pública.
- Na primeira vez, o firewall do Windows pergunta se o Python pode receber
  conexões. Permita só para rede privada.
- Feche o painel (Ctrl+C) quando terminar.

## Teste automático

```bash
cd painel-web
npm test        # testes de componentes
npm run e2e     # fumaça no navegador, com um episódio falso (precisa do build)
```

A primeira vez do `e2e` exige `npx playwright install chromium` (cerca de 150 MB).

## Legenda

Na tela do corte, o bloco **Legenda** mostra o texto de cada tela. Clique no tempo para levar o player até ela,
corrija o texto (até 2 linhas de 40 caracteres) e clique em `Salvar`. Depois, `Montar com a legenda nova` monta o
`corte.mp4` de novo. Se o `montagem.json` mudou por fora enquanto a tela estava aberta, o painel recusa e pede para
recarregar.

## Capa

A lista de cortes mostra a capa que você escolheu ou, sem escolha, o melhor quadro que a esteira achou. As três opções de
cada corte e a escolha estão na API:

| Pedido | O que faz |
|---|---|
| `GET /api/episodios/{ep}/cortes/{n}/capas` | `{"prontas": true, "escolhida": 2, "capas": [{"numero": 1, "tempo": 12.4, "nota": 0.91, "rosto": true, "olhos": "parecem abertos", "imagem": "/api/..."}]}` |
| o mesmo, com `"prontas": false` | ninguém separou os quadros ainda ou, com `"mudou": true`, o vídeo mudou depois deles |
| `POST` no mesmo endereço, com `{"confirmado": true}` | separa os quadros, na fila (uns 10 segundos por corte) |
| `PUT` no mesmo endereço, com `{"numero": 2}` | guarda a escolha; `{"numero": null}` desfaz |

O que cada rede recebe está em [`publicacao.md`](publicacao.md#capa).

## Aparência

A API mostra como a abertura do corte fica em cada estilo antes de montar de novo. Quem desenha são as funções da
montagem, num quadro parado dos primeiros segundos; o corte não muda.

| Pedido | O que faz |
|---|---|
| `GET /api/episodios/{ep}/cortes/{n}/aparencia` | o estilo em uso e todos os estilos, cada um com o endereço da amostra, se é igual ao vídeo (`igual`), se o gancho tem lugar sem cobrir o rosto (`cabe`) e os ajustes que ainda mudam algo (`pode`) |
| o mesmo, com `?ajuste=legenda-maior&ajuste=sem-gancho` | os mesmos estilos com esses ajustes, na ordem |
| `POST /api/episodios/{ep}/cortes/{n}/refazer`, com `{"botoes": ["estilo-podcast", "legenda-maior"]}` | monta uma vez só com tudo o que foi escolhido |

## Enquadramento e pacote

| Pedido | O que faz |
|---|---|
| `GET /api/episodios/{ep}/cortes/{n}/cenas` | as cenas do corte, com o quadro original de cada uma e as janelas que aparecem no vídeo (`topo` e `altura`, e também `esquerda` e `largura` quando ficam lado a lado); `"disponivel": false` e o motivo, sem o vídeo do episódio |
| `POST` no mesmo endereço, com `{"confirmado": true, "versao": "...", "cenas": [{"numero": 1, "tela": "", "janelas": [{"x": 0.4, "y": 0.5, "zoom": 1.2}]}]}` | monta com o novo enquadramento; 409 se ele mudou desde que a tela abriu |
| `GET /api/episodios/{ep}/cortes/{n}/pacote.zip` | o vídeo (o final, se já foi aprovado), a capa e os textos de cada rede |

## Publicar

O bloco **Publicar** faz o mesmo que `publicar agendar`, sem terminal:

1. Escolha a data e as redes. A hora é a do fuso do canal, e o rótulo do campo diz a cidade.
2. Clique em `Ver o resumo`. Se faltar algo (vídeo final, crédito, aviso de IA), o painel lista o que corrigir.
3. Confira o resumo e clique em `Confirmar o agendamento`. O painel só aceita o resumo exato que você viu: se o vídeo,
   o texto ou a data mudaram, ele pede para ver de novo.

A lista no topo do bloco mostra o estado de cada rede e deixa cancelar o que ainda está agendado.

Para vários cortes, use `Programar os aprovados de uma vez`, no começo deste documento. Rotas:
`GET /api/episodios/{ep}/programar` (a proposta; `inicio`, `hora`, `intervalo`, `calendario` e `fora` mudam as datas),
`POST .../programar/resumo` (os resumos e a marca do conjunto) e `POST .../programar` (com a marca e
`"confirmado": true`; 409 se algo mudou).

## Sair

`POST /api/sair` apaga o cookie do aparelho. Para derrubar todos os aparelhos, gere um código novo com
`painel codigo`. Na rede, a sessão dura 7 dias e cada aparelho que erra o código 5 vezes fica travado por 1 minuto
(o tempo dobra a cada nova trava, até 15 minutos), sem bloquear os outros.

## Fila de tarefas

Trocar a música, montar, baixar fotos, gerar imagens de IA e agendar a publicação entram numa fila única: um pedido
de cada vez, na ordem dos cliques. O bloco de cada um mostra `Na fila`, o andamento e o resultado.

- **Histórico.** A fila fica em `painel-fila.json`, na pasta de cortes (`2 - Cortes/`, ou a de `--cortes`), com os 50
  pedidos mais recentes. Fechar e abrir o painel não perde o histórico. Ela fica ali, e não em `logs/`, porque os
  pedidos falam dos episódios dessa pasta: um `--cortes` de teste tem a sua própria fila e não mistura com a do canal.
  Não precisa editar nem apagar esse arquivo; se ele estiver ilegível, o painel avisa no terminal e começa vazio.
- **Fechou no meio.** Ao abrir, o que estava montando e o que ainda esperava na fila aparece como `Interrompido`, com
  o motivo. Nada roda sozinho, porque alguns pedidos gastam dinheiro (imagem de IA). No bloco, `Tentar de novo` refaz
  o pedido pelo mesmo caminho do botão de antes, com a mesma confirmação (o custo das imagens, por exemplo), e
  `Descartar o pedido` tira o aviso. A troca de música interrompida continua sendo desfeita ao abrir o painel.
- **Cancelar.** Um pedido `Na fila` tem o botão `Cancelar o pedido`: ele sai da fila sem rodar. Um pedido que já
  começou não para no meio, com duas exceções: a geração de imagens de IA tem `Parar antes da próxima imagem`, e
  programar vários cortes tem `Parar antes do próximo`. As imagens já geradas ficam (e já foram pagas), e os cortes já
  programados também; o próximo não começa. Se o pedido já estava no último, ele termina e o painel avisa.
- **Tempo real.** O navegador acompanha a fila por eventos (`GET /api/tarefas/eventos`, `text/event-stream`), com a
  mesma sessão e a mesma defesa de origem das outras rotas. A conexão só fica aberta enquanto algum pedido anda, uma
  por aba, e se renova a cada 5 minutos. Se os eventos falharem (painel fechado, proxy no meio, navegador antigo), o
  painel volta a perguntar a cada 2 s e tenta os eventos de novo depois de 30 s. Ao fechar o painel (Ctrl+C), as
  conexões terminam na hora, sem deixar o terminal esperando.

Rotas: `GET /api/tarefas` (a lista), `GET /api/tarefas/{id}` (um pedido), `POST /api/tarefas/{id}/cancelar` (com o
corpo `{"confirmado": true}`; 409 se já terminou ou se não para no meio) e `GET /api/tarefas/eventos` (evento
`tarefas` com a lista inteira a cada mudança e um comentário de vida a cada 15 s).

## Trecho

O bloco **Trecho** da tela do corte troca o início e o fim do corte sem editar o `aprovados.json` à mão (é o que
antes exigia mudar o JSON e rodar `preparar --numero N --forcar` e `montar --numero N`).

- A transcrição mostra 30 s antes e depois do corte, com quem fala em cada trecho (cores e nomes do `vozes`), as
  pausas longas e os outros cortes em cinza. O trecho de agora fica sublinhado; o novo, destacado.
- Clique numa palavra para marcar o início; com Shift, marca o fim. A escolha `O clique marca` inverte isso (útil no
  celular, sem Shift). No teclado: as setas andam pelas palavras, `Home`/`End` e `PageUp`/`PageDown` saltam, `Enter`
  marca e `Shift+Enter` marca a outra ponta. `Mostrar mais 30 s antes/depois` amplia a janela (até 10 min).
- A duração aparece com os limites do `clipline.toml` (60 a 120 s, sem ele). Cada seleção é conferida com as regras do
  `validar` (dentro do episódio, duração, ponta numa palavra, sem cortar frase no meio); um problema impede a troca.
  Sobrepor outro corte só gera um aviso, como no `validar`, que não tem essa regra.
- Antes de confirmar, o painel diz o que muda e o que se perde. Confirmado, a troca entra na fila (uma de cada vez
  por corte, como a música e a montagem):
  1. Copia o `aprovados.json` para `aprovados-anteriores/aprovados-AAAAMMDD-HHMMSS.json` e grava o trecho novo
     (só `inicio` e `fim` desse corte mudam; `origem` e o resto ficam como estavam).
  2. Se o corte já foi preparado, prepara de novo (`edicoes.md` e a legenda são refeitos) e, se ele tinha vídeo,
     monta de novo. Corte ainda não preparado: só o `aprovados.json` muda.
  3. Preserva o que o `preparar --forcar` desfaria: a música e o volume escolhidos (o `uso.json` fica como estava),
     as telas da legenda corrigidas no painel (quando o texto daquela tela continua igual no trecho novo) e os
     momentos de imagem do `pedidos.json`, que passam para os tempos novos com as imagens prontas renomeadas. Os
     momentos que ficam fora do trecho novo são descartados, com o motivo, e aparecem como aviso.
- Se o preparar ou a montagem falham, tudo volta ao que era. Se o painel cai no meio, a troca é desfeita na próxima
  vez que ele abrir (o marcador fica em `trabalho/trecho-em-andamento.json`).
- `video-final/` nunca é tocado. Se o corte estava aprovado, a aprovação deixa de valer: confira o corte novo e
  aprove de novo. O enquadramento (`planos`) não é refeito: a parte nova fica no centro, sem zoom, até rodar
  `planos --numero N --forcar` no terminal.
