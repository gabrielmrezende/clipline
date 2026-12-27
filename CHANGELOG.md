# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [0.5.0] - 2026-12-27

A suíte de testes não rodou depois destas mudanças. Os vídeos foram montados e olhados em quadros parados.

### Cortes em 16:9, 1:1 e 4:5
- `fazer <link> --formato 16:9` para um episódio, ou `formato` em `[video]`, no `clipline.toml`, para o canal. Sem a chave, continua 9:16.
- `refazer --formato 1:1` muda o formato de um corte pronto. Também vale pedir em texto, como "na horizontal" ou "quadrado".
- Em 16:9, a gravação larga ocupa a tela inteira, o quadro se aproxima de quem fala, duas imagens separadas ficam lado a lado e a gravação
  de tela aparece inteira com a câmera.
- O formato fica gravado com o corte: conferir, refazer, capa, prévia, pacote e publicar usam o tamanho certo.
- Um corte em 16:9 entra no YouTube como vídeo comum, sem o limite de tempo dos Shorts.
- O nome que já vem escrito na gravação de uma chamada aparece inteiro ou fica fora do quadro, nos quatro formatos, sempre que isso não
  estraga o rosto. No mosaico em 9:16, os nomes das pontas não saem mais cortados. Sem tarja, o enquadramento não muda.
- Fora do 9:16, a legenda muda de lugar junto com a troca de plano, para não ficar sobre um rosto.

### Estúdio em 16:9, 1:1 e 4:5
- Vitrine de produto, antes e depois, cinematográfico, sem rosto, história e tipografia animada têm composição própria em cada
  formato. No 16:9 da vitrine, o texto fica numa margem e o produto ao lado; nome longo quebra em linhas e não fica atrás da foto.
- Antes e depois: foto em pé em vídeo deitado aparece inteira, em cartão. No fim, as duas ficam lado a lado.
- A câmera anda pela foto que não cabe na tela e termina no assunto.
- O 4:5 tem área segura própria: no feed, os botões não ficam em cima do vídeo. A legenda desce um pouco nesse formato.
- Sem rosto e história: título legível sobre céu claro, episódio e aviso de voz no canto, e legenda que não repete o cartão.
- Antes e depois "obra": o rótulo acompanha o que está na tela enquanto a linha volta. A tarja de um texto entra junto com as palavras.
- Vitrine: no cartaz em pé, o nome sobe quando o produto recortado o cobriria.
- Vitrine: logo escura ganha placa clara sobre cor forte. Letra pequena não perde mais o espaço entre as palavras.

### Estúdio com gravação de verdade
- Cinematográfico: a abertura em pé enche a tela, tomada repetida sai, o enquadramento segue a cabeça inteira e o título desvia dos
  rostos. Em 16:9, as faixas não cobrem mais a imagem. Se faltar trecho bom para a duração pedida, a proposta avisa.
- A pausa é achada pela voz, e não só pelo volume: gravação com barulho de fundo também perde as pausas longas.
- Em 9:16, duas pessoas que não cabem juntas ficam uma em cima da outra, com a legenda na emenda. A câmera acompanha quem está em cena.
- A legenda sai de cima do rosto e do texto que já vem na imagem, e fica numa altura só. O volume é acertado frase a frase.
- O gancho automático só usa frase inteira, e o título fica numa faixa ou ao lado da pessoa.
- Com duas pessoas empilhadas, a legenda fica entre o queixo de uma e o cabelo da outra; com o rosto muito grande, desce e diminui.
- Tela dividida: o nome que já vem escrito na gravação aparece inteiro ou fica fora do quadro, sem sair cortado.
- Anúncio de criador: o vídeo de apoio com gente já começa com a pessoa na imagem.
- Reação: quando nenhum canto fica livre do rosto e do cabelo, os dois vídeos dividem a tela, e a proposta diz o motivo.
- Tela dividida: o círculo escolhe um canto sem texto, e a sobra do fim é aparada quando um vídeo acaba um pouco antes do outro.

### Painel
- Escolha do formato do vídeo ao pedir os cortes, com o do canal já marcado. "Mais cortes" segue o formato do episódio e diz qual é.
- Player, miniaturas, amostras, enquadramento, capa e Programar aparecem na proporção de cada corte, no computador e no celular. As
  áreas das redes só aparecem em vídeo 9:16.
- Estúdio nos quatro formatos: vídeo deitado maior em Ajustar, miniaturas na proporção certa e escolha do formato com o uso de cada um.
  Quem troca o formato de um vídeo pronto vê em que formato ele ainda está.
- Teclado em Ajustar: o foco não some ao abrir uma escolha nem para atrás do vídeo ou do rodapé.
- O enquadramento não quebra mais em cenas de conteúdo e de cartão.

### Para quem já tem projeto no Estúdio
- Fala com legenda, tela dividida e anúncio agora olham também as trocas de cena. Um projeto deles feito na 0.4.0 aparece como
  desatualizado, e `clipline criar --projeto` monta outra proposta. O vídeo já exportado não muda.

### Claude Code e Codex
- O painel e a vigia acham o Claude Code e o Codex instalados mesmo quando o comando não está no PATH. **Quem usa a vigia e não
  tinha nenhum dos dois no PATH pode passar a ter os trechos escolhidos com a própria conta.** Para continuar escolhendo na conversa,
  `[automatico] motor = "sessao"`, que a vigia agora respeita.
- `clipline mcp --configuracao codex`: o bloco pronto do servidor MCP para o Codex, com prazo que não corta a montagem.
- `sugerir-cortes` chama o Claude sem ferramentas, como o `fazer`: a transcrição é texto de terceiros.
- Os pedidos ao agente servem para qualquer canal: saíram as frases que falavam só de política.

### Correções
- Se a montagem falha ao trocar o formato, o corte não passa mais a constar como mexido à mão.
- A altura da legenda é conferida com os limites do formato do corte, no terminal, no servidor MCP e no pedido em texto.
- `aprender-estilo --cortes` compara só cortes em pé com os Shorts do canal.
- Em cortes com o recorte 4:5 sobre o desfoque ou com cartão, a imagem perdia um quadro em cada trecho e se adiantava em relação à legenda e
  às fotos (0,37 s num corte de 90 s). **Para corrigir um corte antigo, monte de novo.**
- A prévia de estilos podia quebrar ao desenhar a amostra.
- Em programa só de áudio e sem capa, a conferência dizia que o gancho não apareceu, mesmo com o título na tela.
- Anúncio de criador com dois vídeos de apoio parava com erro.
- Vitrine com vídeo de produto e anúncio com trecho muito curto podiam parar com erro na hora de montar.
- Alguns vídeos curtos paravam na hora de ouvir de novo os trechos em dúvida.
- Antes e depois com a linha que volta: o texto do resultado aparecia desde o início, em cima do título.
- O topo do painel cabe em tela de 320 px com a letra aumentada.

## [0.4.0] - 2026-12-27

A primeira versão publicada no GitHub. O Estúdio e tudo o que está marcado como experimental ainda não passou pela suíte de testes
inteira: ver a seção 5 de `docs/estudio-relatorio.md`.

### Clipline Estúdio
- `clipline criar <skill> <arquivos>` e a página Criar do painel: um vídeo curto a partir dos seus arquivos, numa linha do tempo
  que dá para mudar, desfazer e exportar. Ver `docs/estudio.md`.
- Dez Skills, cada uma com quatro presets: fala com legenda, cortes de um vídeo longo, vitrine de produto, anúncio de criador,
  montagem de cinema, narração sem rosto, tipografia animada, tela dividida, história com virada e antes e depois.
- Cada decisão da proposta diz o motivo e de que trecho do arquivo ela saiu. Até três versões para comparar.
- Nas Skills narradas, `fotos_livres` procura no Wikimedia uma foto de coisa ou lugar para a frase sem imagem, com o crédito. Desligado
  por padrão, e só baixa com a autorização do dono do canal ou o pedido feito no painel.
- `videos_livres`: o mesmo para vídeo de apoio, do Wikimedia Commons e, com a sua chave gratuita, do Pexels. Desligado por padrão.
- `emoji` e `tirar_musica`, ajustes das Skills com fala: um desenho acima da legenda quando a fala cita uma coisa concreta, e só a
  voz de uma gravação que já veio com música. Desligados por padrão.
- `clipline criar --otio`: a edição em OpenTimelineIO e a legenda em `.srt`, para continuar em outro editor. `--qualidade leve` ou
  `maxima` muda quanto o vídeo final ocupa.
- A biblioteca de Skills tem miniaturas com fotos de verdade, em três momentos que se alternam, em português e em inglês.
- `clipline exemplo`: um vídeo de verdade em cerca de um minuto, sem arquivo, sem agente e sem placa.
- Letra, estilo e Skill próprios, guardados em `4 - Estudio/`, fora do repositório: `--guardar-preset`, `skills --nova` e a pasta `fontes/`.
- Cada trilha pode ser calada, escondida ou trancada. O que está trancado não muda quando a proposta é refeita.
- `--ate-mb 16`: uma cópia menor, para o WhatsApp ou o Discord, ao lado do vídeo inteiro.
- A legenda desvia do texto que a gravação já traz na imagem, e a conferência do vídeo pronto aponta imagem parada, com o segundo.
- `skills --aprender sim|nao|apagar`: o Estúdio só aprende o seu gosto se você deixar, e esquece quando você manda.
- Narração por computador, na sua máquina, com oito vozes naturais (Qwen3-TTS, Apache 2.0) em português do Brasil, inglês, espanhol e
  francês. Pedem uma placa NVIDIA com 8 GB e 11,5 GB de download. Sem elas vale a voz menor (Supertonic 3), que é experimental e soa
  artificial. `voz` e `voz_dos_personagens` são `"auto"`: a melhor voz instalada. O vídeo avisa que a voz é de computador.
- Cada estilo pronto mostra no painel um quadro de verdade, feito pela mesma montagem que faz o vídeo, e não um desenho.
- No antes e depois, quando a linha passa de lado, cada rótulo fica sobre a imagem dele. Na história, a frase da virada pode ocupar o meio da tela.
- Letra `revista`, com serifa, para abertura e legenda, e a letra discreta mais legível em fundo claro.
- Avisos, motivos e opções do Estúdio também em inglês no painel.
- A legenda na faixa não abre mais com a faixa vazia: ela cresce com as palavras. O cartão de benefício não fica mais embaixo da chamada.
- `clipline fazer --estilo impacto`: a aparência dos cortes daquele episódio. Sem a opção, vale a do canal, como antes.

### Cortes
- `clipline kit "<pasta>"`: títulos, descrição, capítulos com o tempo, frases para citar, perguntas e carrossel do episódio inteiro.
  Cada frase citada é conferida contra a fala. Nada é publicado.
- `clipline pacote "<pasta>"`: uma pasta por corte com o vídeo, a capa e o texto de cada rede, para postar à mão.
- `clipline separar <arquivo>` e `[voz] tirar_musica`: a voz e a música de um som já misturado, separadas neste computador.
- `clipline parecidas <imagem ou "descrição"> <pasta>`: acha numa pasta as fotos e os vídeos parecidos. Nada é enviado.
- `parecidas "palavras" <vídeo>`: os momentos de um vídeo que combinam com a descrição.
- `clipline sons <arquivo>` e `[transcricao] sons`: onde há risada, aplauso, grito e música. Com a chave ligada, quem escolhe os cortes
  fica sabendo onde a plateia reagiu. Desligado por padrão.
- `clipline limpar`: quanto ocupam os arquivos que o Clipline refaz sozinho. Só o dono apaga, com `--confirmar`.
- O `fazer.json` guarda quanto tempo cada etapa levou.
- `[legenda] emoji`: um desenho pequeno acima da legenda. Desligado por padrão, e nenhum em assunto pesado.
- `[musica] efeitos`: um sopro baixo quando a imagem entra. Desligado por padrão.
- `clipline procurar "a frase"`: em que episódio e segundo alguém disse isso, e se já virou corte.
- `[legenda] palavrao`: palavrão com asteriscos na legenda ou, com `"som"`, também calado na voz. Desligado por padrão.
- `[imagens] entrada`: a imagem aparece suave ou deslizando. Canal já configurado continua com o corte seco.
- `[enquadramento] aproximacao = "forte"`: 25% de zoom nas pausas da fala, em vez de 12%.
- `[musica] na_batida`: a batida forte da música cai na primeira imagem do corte.

### Fazer sozinho
- `clipline fazer <link, arquivo ou pasta>`: do vídeo aos cortes prontos sem nenhuma pergunta no caminho. O Claude Code
  ou o Codex escolhem os trechos, as imagens e os textos; a esteira confere cada resposta, ajusta as pontas para a
  frase inteira e recusa trecho com risco de mudar o sentido. Rodar de novo continua de onde parou, e um corte com
  erro não para os outros. Nada é publicado. Ver `docs/automatico.md`.
- `clipline refazer`: muda um corte pronto pelo começo, fim, música, imagens ou textos, em opções ou em texto livre
  ("mais curto e sem a foto do Senado"). Só mexe no que o automático fez e a pessoa não tocou.
- Resposta recusada diz o motivo em uma frase, no terminal e no começo do pedido, com os segundos em que o corte pode começar e
  terminar. Quando chega uma foto depois da resposta, só ela é perguntada: o que já foi respondido continua valendo.
- Os pedidos ao agente ficaram um quarto menores e não se contradizem mais: levam só a parte da skill que serve à etapa.
- O modelo de `Contexto/` que ninguém preencheu não vai mais ao agente como se fosse regra do canal.
- Seção `[automatico]` no `clipline.toml`: o que o dono libera de uma vez (canais pelo ID, fotos livres, imagem de IA
  com teto por episódio). Sem ela, nada muda para um canal já configurado.
- `fazer "<pasta>" --mais 3`: mais cortes de um episódio pronto. Os que existem não mudam, e os novos não repetem trecho.
- `fazer --sobre "impostos e pão"`: só trechos sobre esse assunto. Quando o episódio não fala dele, a esteira diz isso em
  vez de inventar um corte.
- `refazer --tirar "a frase"` e `--devolver`: tira uma frase inteira do meio do corte, ou a traz de volta, também no painel.
- `[automatico] recomecos`: sai a frase que a pessoa começou, largou e disse de novo. Ligado em canal novo.
- `clipline vigiar`: procura episódio novo nos canais liberados e faz os cortes. Só o dono liga
  (`vigiar --ligar --confirmar`). `clipline aviso` manda um recado para o celular, pelo ntfy, quando os cortes ficam
  prontos. Ver `docs/vigiar.md`.
- `clipline resultados`: quanto cada corte publicado rendeu, e o que isso diz para a próxima escolha. Ver
  `docs/resultados.md`.
- Aceita o link de qualquer site que o yt-dlp conhece, só o áudio (vira um corte com fundo e legenda), gravação de tela,
  vídeo em pé, quadrado, 4:3, HDR, 4K, com quadros por segundo variáveis e com mais de uma faixa de som.

### Instalar sem travar
- `clipline preparar`, sem pasta: mostra o que falta no computador, com origem, tamanho e licença, e baixa depois do sim.
  Uma queda de internet no meio continua de onde parou, e cada arquivo é conferido por SHA-256.
- O instalador traz o Python só para o clipline quando não há um, oferece o ffmpeg e o Node, e cria um atalho do painel.
- `doctor --so-faltas`: só o que impede de fazer cortes.

### Transcrição
- `[transcricao] idioma = "auto"`: o idioma é descoberto em cada vídeo. É o padrão de canal novo.
- `[legenda] corrigir_nomes`: o nome próprio que a transcrição ouviu errado sai certo, depois de confirmado em outra fonte,
  e continua certo quando você tira uma frase, muda o trecho ou troca a aparência.
- `[legenda] segunda_escuta`, **ligada para todos os canais**: antes de preparar os cortes, o `fazer` ouve de novo só os
  trechos escolhidos, de outros jeitos. Onde as escutas não combinam, o agente diz o que a pessoa falou, e a legenda, os
  textos e o gancho saem com a fala certa. Só vale o que alguma escuta ouviu ou o que soa parecido no idioma; "não" e
  número só mudam se alguma escuta ouviu. O que mudou aparece nos avisos, no `edicoes.md` e na conferência. Demora mais:
  de 15 a 30 segundos por minuto de corte na placa. `segunda_escuta = false` volta ao que era.
- O nome certo não é mais posto dentro de hashtag, @ ou link dos textos: `#wikipedia` virava `#Wikipédia`.
- As palavras em que o modelo ficou na dúvida são guardadas: o agente não abre um corte num trecho confuso, e a
  conferência lista as que foram para a legenda.
- O modo de cálculo é escolhido pela memória livre da placa: com outro programa usando a placa, a transcrição não cai mais.
- A palavra não sai mais em pedaços na legenda: “j 'étais”, “d 'água”, “yuna .com” e “100 %” saem inteiras. As transcrições
  já feitas também saem certas, sem transcrever de novo.
- **A fala que a transcrição pulava volta.** Onde há voz e nenhuma palavra, e onde uma palavra saiu partida ao meio, a
  esteira ouve de novo só aquele pedaço. O que aparece só entra quando duas escutas diferentes concordam.
- **Transcrição sem pontos ganha pontos.** O trecho que veio sem pontuação é ouvido de novo com um exemplo pontuado, no
  idioma do vídeo. Só os pontos e as maiúsculas são aproveitados: nenhuma palavra muda. A troca de pessoa também passa a
  valer como fim de frase, na escolha e na conferência dos trechos.
- O nome de quem fala, que o modelo às vezes escrevia na frente da frase (“MARTIN SPLITT-”), não entra mais.
- Som gravado acima do limite (comum em Opus e AAC) não estoura mais antes da transcrição, e um canal invertido não anula
  o outro.

### Pausas, começo e fim do corte
- **Mudança de padrão.** Quem diz o que é pausa agora é um detector de voz, e não o volume: a pausa com barulho de rua ou
  música no fundo também sai, e uma risada ou uma fala que a transcrição não entendeu fica. Vale para os cortes preparados
  daqui em diante; um corte pronto não muda. Sem o faster-whisper instalado, continua valendo o volume.
- A última palavra sai inteira, com uma folga curta e o som descendo, e a legenda dela fica na tela até o fim. O corte
  também não abre mais com segundos só de música antes da voz.

### Quem fala
- `vozes` separa quem fala **sem conta nem token**, no processador (extra `vozes-locais`, que o `preparar` instala), e conta
  as pessoas sozinho. Quem já usa o pyannote continua nele.
- `[enquadramento] quadro = "cheio"`: quem fala ocupa a tela inteira. A esteira liga cada voz a um rosto, também pelo
  movimento da boca, e troca o quadro junto com a fala; com dois na conversa, pode dividir a tela. Ligado em canal novo.
- Vídeo quadrado ou em pé não sai mais achatado na faixa do meio.
- No quadro cheio, a disposição é escolhida para o corte inteiro: a mesma pessoa falando fica sempre do mesmo jeito, e a tela
  só muda quando muda a voz ou o que está sendo mostrado.
- As tarjas lisas em volta da imagem saem antes do enquadramento, e na chamada dividida cada pessoa é recortada dentro da
  janela dela, sem um pedaço da vizinha.
- Gravação de tela com a câmera de quem fala num canto: o slide vai em cima e a pessoa embaixo, os dois grandes.
- Vídeo em pé com a câmera parada alterna entre o quadro inteiro e uma aproximação em quem fala, na troca de frase.
- Quem fala quase o tempo todo, ou está de máscara ou longe, também é ligado à voz dele. Quando nem assim dá para saber, o
  `fazer` pergunta uma vez por episódio ao agente.
- Capa parada o corte inteiro: aparece toda, num cartão com movimento lento e a onda da voz. Só áudio sem capa ganha o título
  do corte grande no meio da tela, e o `fazer` avisa no começo que faltou a capa.

### Legenda e aparência
- `[visual] estilo`: `podcast`, `impacto`, `sobrio` ou `classico`, com a palavra falada em destaque, linhas quebradas pelo
  sentido e um gancho escrito nos primeiros segundos. `clipline estilos --amostra` desenha todos no seu vídeo.
- `refazer --estilo`, `--legenda-tamanho`, `--legenda-altura`, `--gancho` e `--sem-gancho` mudam um corte só.
- `clipline capa`: três quadros bons de cada corte para a capa, e você escolhe.
- `clipline traduzir <pasta> --para en`: a legenda dos cortes prontos em outro idioma, num `.srt` para subir na rede e, com
  `--video`, na tela de um segundo arquivo. O agente traduz a frase inteira, no tamanho que dá para ler; o programa confere
  números, negações e tamanho, e avisa quando a transcrição parece errada.
- A legenda não junta mais o fim de uma ideia com o começo de outra na mesma tela ("muestran tu portafolio hablan"), não
  separa o número do que ele conta e não fica parada quando a pessoa estica uma palavra. Vale também para francês,
  italiano e alemão. Em 19 cortes de teste, as telas mal quebradas caíram de 34 para 1.
- Nos estilos animados, a vírgula aparece no meio da tela ("para ele, ele joga"). O `legenda.srt` e a legenda do painel
  mostram as telas exatamente como elas saem no vídeo. Um corte já pronto só muda quando você o monta de novo.
- Na tela dividida, a legenda de uma linha fica em cima do traço que separa as duas pessoas, e não riscada por ele.
- Vídeo que já vem com legenda desenhada na imagem não sai mais com duas: a original fica desfocada e a do canal entra no
  lugar dela, com um aviso no corte. `[legenda] queimada` muda isso para todos os cortes, e "deixa a legenda original", em
  Refazer, para um só.
- A legenda sai de cima da tarja com o nome da pessoa, e o cartão do gancho não tapa mais o logotipo do programa. Para achar
  esse texto, rode `clipline preparar`: ele baixa um modelo de 2,4 MB. Sem ele, os cortes saem como antes.
- A conferência reprova legenda por cima de outro texto e cartão do gancho por cima de um logotipo.
- Três estilos novos: `gigante` (uma palavra por vez), `karaoke` (a frase se enche com a cor do canal, junto com a voz) e
  `placa` (fundo escuro atrás da frase). `clipline estilos --amostra` mostra todos no seu vídeo.
- Nos estilos novos, a legenda maior sobe o bastante para não ficar atrás do texto dos aplicativos, e a escolhida só para um
  corte também sai na área livre. A do `classico` continua a 1530 px, onde a conferência avisa.

### Imagens
- `[imagens] busca = "conferida"`: confirma na Wikidata quem é a pessoa citada, procura também na NASA quando o assunto é
  espaço, mostra cada foto ao agente antes de ela entrar e deixa o momento sem foto quando nenhuma serve. Ligada em canal
  novo. Num teste com 46 momentos, as imagens certas foram de 88% para 98%.
- `[imagens] disposicao = "dividida"`: a foto em cima e quem fala embaixo. `recorte = "assunto"`: o recorte procura o rosto
  ou o assunto da foto.
- Quando o serviço de fotos está ocupado, a esteira espera, tenta de novo e marca o momento como pendente.
- A procura vai pelos títulos do Wikimedia. A busca por texto livre quase sempre respondia "ocupado", e sobravam fotos de
  assunto vizinho. Foto que não cita a coisa pedida no título, na descrição, nas categorias nem nos dados fica de fora. Em
  40 momentos de 11 vídeos, os que têm uma foto certa para escolher foram de 21 para 38.
- Na imagem dividida, a foto é cortada em volta do que precisa aparecer (o rosto, o objeto, a placa com o texto todo), e o
  que não cabe entra inteiro. O último olhar mostra a foto nessa mesma tela, e não mais em tela cheia. A folha diz certo
  se a foto é vertical, quadrada ou horizontal.
- Na imagem dividida, a foto entra e sai na troca de tela da legenda. Antes, a frase começava na emenda e pulava para o
  lugar de sempre na última palavra. Corte já montado não muda nem aparece como desatualizado.
- Num corte de muitos pedaços, a parte de cima não pisca mais preta por um quadro na entrada da foto.
- O crédito da foto e a fonte da notícia saem também em francês, italiano e alemão. Antes, saíam em português.
- O `fazer` diz na primeira linha o que vai acontecer com as fotos e como liberar. O instalador e o `init` perguntam uma
  vez, para canal novo, se as de licença livre podem entrar sozinhas; o Enter vale não. Sem a permissão, a proposta sai numa
  procura só, e o último olhar vem depois do ok.
- "Nenhuma foto serve" é resposta final: o corte sai sem imagem ali, em vez de pedir para rodar de novo. A segunda procura
  não traz de volta uma foto recusada.
- `[automatico] olhar`: o agente olha doze quadros do corte pronto e tira a imagem que não combina com a fala. O que ele acha
  grave (pessoa errada na tela, tela vazia, legenda errada ou que não se lê, fala cortada) não passa mais por pronto: a
  esteira tenta um conserto, o agente olha de novo e, se continua, o corte aparece como **precisa de revisão**, com o motivo,
  no terminal, no `revisao.md`, no `fazer.json` e no painel.

### Som
- O corte nivelado sai no volume pedido: a montagem mede o som pronto, com a música, e acerta o que falta, com o pico abaixo
  de -1 dBTP. Antes saía até 2 LU abaixo, e a conferência aprovava; agora ela aceita 1 LU para cada lado. Um corte antigo que
  ficou baixo é acertado na próxima vez que o `fazer` passar por ele. Sem `normalizar`, nada muda.
- O crédito da música sai no idioma do vídeo, também quando a esteira ou você muda só o volume, e a conferência aceita o
  mesmo crédito em qualquer idioma: título, autor e licença.
- `[voz] normalizar`: todos os cortes saem no mesmo volume. `por_pessoa`: aproxima o volume de quem fala baixo.
  `juntar_lados`: um microfone gravado só de um lado toca nos dois. Ligados em canal novo.
- `[voz] limpar_ruido`: rua, ar-condicionado e chiado ficam 14 dB mais baixos, com um modelo de 11 MB que roda no próprio
  computador. Cada corte é medido antes, e o som limpo ou com música de fundo não muda. Ligado em canal novo.
- A imagem e o som não se afastam mais da legenda em cortes com muitas emendas (a diferença passava de 0,3 s com 45
  emendas; agora fica abaixo de 0,02 s), e a emenda não estala.
- O corte sai a 30 quadros por segundo constantes, também de gravação de tela e de celular.

### Programar
- `publicar programar <pasta>` e `Programar os aprovados`, no painel: propõem uma data para cada corte e mostram o resumo
  antes. `[canal] fuso` define o fuso das datas (sem a chave, continua o de Brasília).
- Os comandos `publicar` não aceitam mais opção abreviada: `--confirma` não vale como `--confirmar`.
- Instagram: a versão da API passa a ser a 27, porque a 21 sai do ar em 21/01/2027. Vídeo com imagem de IA leva o rótulo do
  próprio Instagram. `publicar conectar instagram` aceita também um token do Facebook, o único caminho em que a Meta
  documenta o envio direto do arquivo. Vídeo fora dos limites do Reels (3 s a 15 min, 300 MB) é avisado antes.

### Conferência
- `clipline conferir-corte`: mede o corte pronto (formato, volume, tela preta ou parada, rosto, legenda, pontas da frase,
  palavras perdidas, começo, ritmo e créditos) e diz o segundo e o conserto. O `fazer` confere cada corte e conserta
  sozinho o que sabe, no máximo duas vezes. Ver `docs/conferencia.md`.
- Um conserto automático nunca piora o corte: a versão de antes fica guardada inteira, as duas são comparadas e a melhor
  fica. Se a luz cai no meio, o corte volta ao que era na próxima vez que o episódio, ou o painel, é aberto.
- O conserto do enquadramento mantém na tela quem mais fala em cada plano. O rosto do vizinho cortado na borda é só aviso.
- Menos aviso falso. Só áudio, capa parada e foto não reclamam mais de rosto nem de quem fala, e a esteira não gasta minutos
  procurando rosto neles. O rosto que enche a tela e o pequeno demais também contam, e o número do episódio pode aparecer no
  texto sem estar na fala. A pausa só conta onde não há voz: a palavra esticada e a que a transcrição não entendeu não são
  mais pausa. A frase que só muda de altura quando o plano muda não é mais "sem tempo de ler".
- O rosto é olhado no instante exato. Antes, o quadro vinha até 0,25 s depois, e na entrada e na saída de cada foto dividida a
  conferência via a legenda em cima do rosto sem estar: o corte era remontado à toa e saía com falha.
- `[legenda] altura` no `clipline.toml`: sobe ou desce a legenda. O padrão continua 1530.
- `THIRD_PARTY_NOTICES.md` com o que foi adaptado de outros projetos.

### Painel novo
- Tela inicial: cole o link, veja o passo em linguagem comum, pare e continue. Cada episódio é uma fita com os cortes
  acesos no ponto da conversa de onde saíram.
- Tela do corte: o vídeo, os textos com botão de copiar, `Aprovar` e `Refazer` (por escrito ou em um clique). Os blocos de
  antes continuam inteiros em `Edição avançada`, desligada por padrão.
- **As fotos entram com um toque.** Na tela inicial, `Colocar fotos que combinam com a fala` vale para o pedido que você
  está fazendo; num episódio com fotos já escolhidas, `Colocar nos cortes` baixa todas e monta de novo. Sempre de licença
  livre e com crédito. No terminal, `fazer --fotos-livres` só funciona com o `--confirmar` do dono, e `[automatico]
  fotos_livres` continua valendo como autorização permanente.
- `Baixar o vídeo` na tela do corte, e o botão de copiar também funciona no celular pela Wi-Fi. `Baixar tudo para postar à
  mão` entrega um zip com o vídeo, a capa e o texto de cada rede.
- **Tire uma palavra só.** Em `O que é dito`, além da frase inteira, dá para tocar num "né", num "tipo" ou numa palavra
  repetida e tirar só ela. A tela mostra como a fala fica.
- **Reenquadre à mão.** Cada cena do corte aparece com o quadro original: arraste para quem fala, aproxime ou mostre a
  imagem inteira, e monte tudo de uma vez.
- **Aparência antes de montar.** Os quatro estilos desenhados no começo do seu corte, com o tamanho e a altura da legenda e o
  gancho; a tela avisa quando ele não cabe sem cobrir o rosto.
- **Capa e fotos na tela do corte.** Três quadros para escolher a capa, com a parte que o perfil do Instagram corta; e as
  fotos que entraram, com o motivo da escolha, o autor e a licença, para tirar ou pôr de volta.
- **A esteira conta o que decidiu**: por que escolheu o trecho, o que corrigiu na legenda e, num corte que precisa de
  revisão, o motivo em uma frase.
- Todas as telas em português e inglês, também os avisos e as respostas que vêm da esteira; só a edição avançada continua em
  português. Ver `docs/painel.md`.

### Projeto universal
- **Mudança de padrão.** Sem `clipline.toml`, o Clipline não assume mais a identidade de um canal: nome, arroba, perfil do
  TikTok, encerramentos, logo e prefixo das credenciais agora são neutros. Quem usava os padrões antigos recupera tudo
  gravando o `clipline.toml` com os valores de antes, na pasta do clipline, **antes** de montar ou publicar:

  ```powershell
  cmd /c "git show a6130cb:clipline.exemplo.toml > clipline.toml"
  ```

  As contas e chaves guardadas voltam a aparecer, porque o prefixo volta a ser o mesmo.
- `clipline init --idioma`: os títulos, os posts e o crédito da música saem no idioma do canal, e um canal em inglês ganha
  as regras de exemplo em inglês. O glossário aceita as seções em português, inglês e espanhol.
- `[canal] cor`: a cor da marca no "SIGA" do encerramento. A sobreposição funciona só com a arroba, sem logo, e é refeita
  quando a logo muda.
- O `doctor` avisa quando há vídeos em `Encerramentos/` que nenhum corte usa.
- Saíram do repositório a imagem de encerramento, o histórico de músicas e os testes de um canal específico.

### Estilo do canal
- `clipline aprender-estilo`: mede os Shorts publicados (duração, trocas de plano, volume, legenda, rosto, começo), compara
  com os cortes da esteira e propõe o `clipline.toml`, com o motivo de cada linha. Só baixa de canal liberado. Ver
  `docs/estilo.md`.

### Skills e agentes
- Nove skills em `skills/`, a fonte única, copiadas por `scripts/copiar_skills.py` para `.claude/skills` e `.agents/skills`.
  Novas: `editar-video`, `preparar-ambiente`, `aprender-estilo`, `gancho-e-ritmo`, `legenda-e-som` e `conferir-corte`.
- `AGENTS.md` com as regras comuns ao Claude Code e ao Codex; o `CLAUDE.md` aponta para ele.
- Instalação como plugin nos dois (`.claude-plugin/`, `.codex-plugin/`) e travas no Codex (`.codex/hooks.json`).

### Segurança
- `travas/travas.py`: a versão nova das travas nega também a escrita pelo terminal no `clipline.toml`, nas próprias
  travas, na fila e na aprovação, e entende o `apply_patch` do Codex. A cópia do Claude Code só o dono atualiza:
  `Copy-Item travas\travas.py .claude\hooks\travas.py` (o `doctor` avisa).

### Servidor MCP
- As ferramentas fazem o mesmo que o terminal: `fazer` com assunto, `refazer` com frases, aparência e gancho. `esteira mcp
  --configuracao` mostra o bloco para colar no aplicativo do Claude.

### Consertos
- `sugerir-cortes` no Windows: o `claude` instalado pelo npm é um `.cmd` e não era achado.
- Gravação de arquivo no Windows insiste por até 1,5 s quando outro programa está com ele aberto.

### Dependências
- `av` aceita a 18 (o teto era 17). O 18.1 decodifica wav e mp4 igual ao 17 pelo faster-whisper; o 19 quebra a
  transcrição (`metadata_errors`) e continua fora.
- Painel no TypeScript 7. Ele confere as importações de `.css` só de efeito, que ganharam a declaração
  `painel-web/src/estilos.d.ts`.
- Ações do CI na versão 7 (`checkout`, `setup-python`, `setup-node`).
- O Dependabot não propõe mais o `av` 19 nem a pilha do `vozes` (`torch`, `torchaudio`, `pyannote.audio`,
  `huggingface_hub`): o CI não instala nenhum dos dois e passaria verde com versões que quebram.

## [0.3.0] - 2026-11-15

A esteira sai do computador e do canal de origem: roda sem GPU NVIDIA, fora do Windows e em Docker, serve a outro
canal com um `clipline init` e ganha um editor de trecho no painel. Sem `clipline.toml`, tudo continua como antes.

### Instalação e canal
- Instalação em um comando: `scripts/instalar.ps1` no Windows e `scripts/instalar.sh` no Linux e no macOS. Confere o
  Python e o Node, cria o `.venv`, gera o build do painel, cria as pastas que faltam e roda o `doctor`.
- `clipline init` cria as pastas e o `clipline.toml` de um canal novo, sem sobrescrever nada.
- `clipline.toml` cobre as pastas (`[pastas]`, inclusive a de entrada), os encerramentos, a logo, a sobreposição, o
  idioma e o prefixo das credenciais. A variável `CLIPLINE_RAIZ` troca a raiz.
- Imagem Docker em CPU com o painel e o `baixar`; `compose.yaml` monta as pastas do canal, com as de leitura só para
  leitura, e publica a porta só em `127.0.0.1`.
- `doctor` mostra as pastas e a identidade em uso, os extras opcionais, se a chave da Anthropic existe (sem mostrá-la),
  onde o `transcrever` vai rodar (GPU ou CPU) e quantas músicas do catálogo estão no disco.

### Esteira
- `transcrever` e `vozes` aceitam `--dispositivo auto|cuda|cpu`. Sem GPU NVIDIA, ou com a GPU sem o cuBLAS, o `auto`
  transcreve na CPU com o `medium` em int8. Uma falta de biblioteca do CUDA no meio da transcrição também recua para a
  CPU.
- Idioma do canal (`[transcricao] idioma`): vale para o Whisper, as listas da limpeza, o filtro de pessoa real, a
  legenda e os textos fixos dos cartões ("Fonte"/"Source", "SIGA"/"FOLLOW"). O "I" do inglês fica maiúsculo na
  legenda.
- `baixar <url>`: baixa um vídeo com o yt-dlp para `0 - Entrada/`, depois do resumo e do aviso de direitos
  (`--confirmar`).
- Imagens de IA verticais na OpenAI (864x1536) nos modelos que aceitam; licenças aceitas do Wikimedia no
  `clipline.toml`, com aviso da CC BY-SA.

### Enquadramento
- Acompanhamento suave: dentro de um plano, o recorte segue o rosto de quem fala sem tremer.
- Tela dividida: diálogo rápido entre duas pessoas da mesma cena sai empilhado.
- Os dois ficam desligados por padrão, na seção `[enquadramento]` do `clipline.toml`.

### Painel
- Bloco **Trecho**: o início e o fim do corte mudam com um clique na transcrição, com as falas dos outros cortes
  marcadas. Antes de trocar, o painel diz o que muda e o que se perde; o corte é preparado e montado de novo.
- Player de revisão com atalhos (J, K, L, quadro a quadro, velocidade), lista de atalhos no `?` e as áreas que o
  TikTok, os Shorts e os Reels cobrem.
- As remoções da limpeza aparecem na linha do corte, com a lista do que saiu.
- Fila persistente: sobrevive a um reinício (o que rodava aparece como interrompido), cancela e tenta de novo. O
  andamento chega por eventos (SSE), com consulta periódica de reserva.
- Diálogo de confirmação próprio no lugar do `window.confirm`, com o custo no botão e o foco em Cancelar quando a ação
  gasta ou não volta.
- Tema claro, escuro ou do sistema, escolhido no topo; esqueletos no lugar do "Carregando…"; telas carregadas sob
  demanda.
- React Router 7, Vite 8 e Vitest 5; `npm audit` sem nenhum aviso. O build pede Node 22.12 ou mais novo.

### Publicação
- Tarefa agendada também no Linux (systemd do usuário ou cron) e no macOS (launchd); `publicar desinstalar-tarefa`.
  Registro em `logs/publicar.log`, com rotação, e trava com PID e hora de início.
- YouTube: envio retomável em partes; tags, playlist e miniatura opcionais no `post.md`.
- TikTok: PKCE no login, no formato do Login Kit para desktop.

### Agente
- Servidor MCP (`esteira mcp`): a esteira em ferramentas tipadas, com gravações pelo contrato e nenhuma ferramenta que
  confirme. Com ele, dá para tirar o shell do agente.
- `revisao-visual`: um modelo de visão olha quadros de cada corte montado e grava `revisao-visual.md`. Sem
  `--confirmar`, só mostra o custo.
- Classificador opcional de pessoa real (`[ia] classificador = true`), uma segunda trava antes de gerar imagem de IA.
- As travas valem também para a ferramenta PowerShell, protegem a pasta de programas do `clipline.toml` e o próprio
  `clipline.toml`, e bloqueiam mexer em tarefas agendadas.

### Correções
- `musicas baixar` pulava toda faixa do catálogo; num clone novo, sem os `.mp3`, não baixava nada e o `montar` parava
  com "música não encontrada". Agora baixa a faixa catalogada que falta no disco.
- `transcrever --dispositivo auto` numa GPU sem o cuBLAS baixava o `large-v3` e quebrava; agora vai para a CPU.
- O editor de trecho mostrava `[Errno 2]` com o caminho inteiro quando faltava o `episodio.json`.
- `%` no nome da pasta de entrada virava campo do yt-dlp.
- Um log que não abre não impede mais o `publicar rodar`.
- Log do servidor MCP em UTF-8.
- O instalador não chama o `init` quando já há `clipline.toml`, `CLIPLINE_RAIZ` ou as pastas do canal.

### Repositório
- CI com Python 3.12 e 3.13, um job no Windows, cache do pip, ffmpeg fixado por SHA e Dependabot;
  `requirements-ci.txt` com versões fixas; ruff também em `scripts/`.
- `CODE_OF_CONDUCT.md`, `.editorconfig`, pre-commit e `CITATION.cff`.
- Extras `entrada`, `mcp` e `ia` no `pyproject.toml`.

## [0.2.0] - 2026-11-11

Rodada de melhorias a partir da auditoria de 11/11/2026 (`docs/historico/auditoria/`).

### Agente (Claude Code)
- `CLAUDE.md` versionado, com as regras invioláveis e o aviso de que conteúdo é dado, não instrução.
- Travas por hook (`.claude/hooks/travas.py`): o agente não confirma, não sobrescreve, não mexe em credenciais nem
  grava em pastas protegidas. Falha fechada, com testes.
- Skills `escolher-cortes` (com nota explicada por corte e gancho), `momentos-de-imagem` e `textos-e-calendario`;
  comandos `/episodio`, `/corrigir-corte` e `/agendar`.
- `Contexto.exemplo/` com modelos das regras editoriais.
- Contrato dos arquivos do agente (`esteira/contrato.py`, `docs/esquemas/`) e campo `origem` (modelo, data, regras).

### CLI
- `validar` confere todos os arquivos do agente e aceita `--json`.
- Novos: `trecho` (palavras, tempos e quem fala de um intervalo), `status` (etapa e próximo passo; `--regras`),
  `doctor` (ambiente). Instalável com `pip install -e .`; comando `clipline`.
- JSON quebrado, arquivo ausente ou campo errado viram mensagem de uma linha, sem traceback.
- `vozes` grava `transcricao/texto-falantes.md`: transcrição com quem fala e as pausas longas.

### Esteira
- A limpeza só corta uma pausa se o áudio confirmar o silêncio (ffmpeg `silencedetect`) e ninguém falar nela;
  as mantidas aparecem como "pausa com som mantida" em `edicoes.md`. Repetição com vírgula ("muito, muito") é ênfase.
- O glossário inteiro vai para o Whisper em `hotwords`; o `initial_prompt` não corta mais nome no meio.
- Prompt de IA que cita cargo público ("o presidente", "a senator") é recusado, além dos nomes do glossário.
- `clipline.toml` (opcional): duração dos cortes, identidade, legenda e voz. Sem ele, tudo como antes.
- Legenda "palavra": a palavra falada acende (opcional). Voz normalizada por EBU R128 (opcional).
- `imagens sugerir` não perde mais as fotos anteriores se o download falhar.
- Gravação atômica dos arquivos de estado; ffmpeg pelo `PATH` fora do Windows.

### Publicação
- Rótulo nativo de conteúdo de IA: `status.containsSyntheticMedia` no YouTube e `post_info.is_aigc` no TikTok direto.
- O agendamento exige o crédito de cada foto livre que está no vídeo, em cada texto publicado.
- PKCE no login do Google; erro claro quando a porta do retorno está ocupada pelo painel.

### Painel
- Bloco **Publicar**: resumo, confirmação do resumo exato, fila do corte e cancelar.
- Bloco **Legenda**: corrigir o texto das telas e montar de novo.
- Recusa de pedidos de outra origem, CSP e cabeçalhos de segurança; sessão de 7 dias; `POST /api/sair`; trava de
  login por aparelho, com tempo que dobra.
- Linha do corte pelo teclado; abas com `aria-controls` corretos; fala dos trechos para leitor de tela; borda dos
  campos com contraste 3:1; volta à página depois de entrar; manifesto completo.

### Repositório
- CI no GitHub Actions (pytest, ruff, tsc, Vitest, build, Playwright).
- `CONTRIBUTING.md`, `SECURITY.md`, modelos de issue e de pull request.
- Testes rodam fora do Windows; e2e com `PLAYWRIGHT_CHROMIUM`.

## [0.1.0] - 2026-11-10

Primeira versão pública.
