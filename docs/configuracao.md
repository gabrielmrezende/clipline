# Configuração do canal (`clipline.toml`)

Tudo o que é do canal, e não lógica da esteira, mora no `clipline.toml`: nome e arroba, duração dos cortes, estilo
da legenda, pastas, vídeos de encerramento, logo e o prefixo das credenciais.

- **Onde fica:** na raiz do repositório (`Automacao/clipline.toml`, ao lado do `pyproject.toml`). Fica fora do git.
- **Sem o arquivo**, valem padrões neutros: as pastas ao lado do repositório, sem arroba, sem encerramento, com a logo em
  `Logos/logo.png`, se ela existir. O `clipline init` cria o arquivo com a identidade do seu canal.
- **Modelo comentado:** [`clipline.exemplo.toml`](../clipline.exemplo.toml), com todos os padrões.
- **Quando vale:** o arquivo é lido uma vez por processo. Mudou? Feche e abra o painel de novo.
- **Arquivo com erro** (TOML quebrado, chave que não existe, tipo errado): a CLI para e diz o arquivo, a chave e o
  que corrigir, antes de gravar qualquer coisa. Só `doctor` e `init` rodam assim, e o `doctor` mostra o erro.

## Canal novo: `clipline init`

```powershell
mkdir "Meu Canal"; cd "Meu Canal"
git clone https://github.com/gabrielmrezende/clipline.git Automacao
cd Automacao
py -3.12 -m esteira init          # antes do venv: o init só usa a biblioteca padrão do Python
```

O `init` cria, sem sobrescrever nada que já exista:

- a pasta do canal e as pastas `Contexto`, `1 - Programas`, `2 - Cortes` e `3 - Identidade` (com `Encerramentos/` e
  `Logos/`);
- o `Contexto/` com as regras de exemplo de `Contexto.exemplo/`, ou de `Contexto.exemplo.en/` num canal em inglês (só se a pasta não existir ou estiver vazia: regra
  de exemplo misturada com as do canal confundiria o agente);
- o `clipline.toml` com nome, arroba, perfil do TikTok, duração dos cortes, pastas, identidade e prefixo das
  credenciais. Se o arquivo já existe, ele fica como está e só as pastas que faltam são criadas.

No fim, ele lista os próximos passos (venv, regras, logo e encerramentos, `doctor`, primeiro `transcrever`).

O que não vier por flag é perguntado no terminal, com o padrão entre colchetes (Enter aceita). Com
`--sem-perguntas`, ficam os padrões: o nome do canal vem do nome da pasta ("Meu Canal" vira `@meucanal`).

| Flag | O que é | Padrão |
|---|---|---|
| `pasta` (posicional) | Pasta do canal | A raiz em uso: `CLIPLINE_RAIZ`, `[pastas] raiz` ou a pasta acima do repositório |
| `--canal` | Nome do canal | O nome da pasta |
| `--arroba` | Arroba nas redes (o `@` é acrescentado se faltar) | Tirada do nome |
| `--perfil-tiktok` | Endereço do perfil no TikTok | `https://www.tiktok.com/<arroba>` |
| `--idioma` | O que se fala nos vídeos: `auto` descobre em cada episódio; ou `pt`, `en`, `es`... Os textos dos posts saem nele também | `auto` |
| `--fuso` | Horário das datas de publicação, como `Europe/Lisbon` | O do computador, se der para descobrir |
| `--duracao-minima`, `--duracao-maxima` | Faixa de duração dos cortes, em segundos | 30 e 120 |
| `--contexto`, `--programas`, `--cortes`, `--identidade` | Nome de cada pasta, relativo à pasta do canal | Os de sempre |
| `--prefixo-credenciais` | Prefixo no Gerenciador de Credenciais | Tirado do nome (`Meu Canal` vira `meu-canal`) |
| `--sem-perguntas` | Não pergunta nada | — |

`clipline iniciar` é o mesmo comando.

**Dois jeitos de usar:**

1. **Ao redor do clone** (o jeito do README): clone o repositório como `Automacao/` dentro da pasta do canal e rode
   `init` sem a pasta. As pastas nascem ao lado de `Automacao/` e o `clipline.toml` não precisa de `raiz`.
2. **Numa pasta escolhida**: `clipline init "D:\Canais\Meu Canal"`. As pastas nascem lá e o `clipline.toml` ganha
   `[pastas] raiz = "D:/Canais/Meu Canal"`. A pasta do canal não pode ficar dentro do repositório.

O `clipline.toml` do canal novo já sai com três valores diferentes dos padrões, porque os padrões não passam na
conferência da própria esteira: `[legenda] altura = 1250` (acima do texto dos aplicativos), `[voz] normalizar = true` (a
voz sai em -14 LUFS na primeira montagem) e `[duracao] minima = 30`. Na imagem, ele nasce com
`[enquadramento] quadro = "cheio"` e `[imagens] disposicao = "dividida"` (ver [`enquadramento.md`](enquadramento.md)).
Quem já tem um `clipline.toml` sem essas chaves continua como sempre foi.

O `init` também encontra o que já está na pasta de identidade: os vídeos de `Encerramentos/` entram na lista de
encerramentos, em ordem de nome, e a logo de `Logos/` entra em `logo`.

## Todas as chaves

### `[canal]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `nome` | texto | `"Meu canal"` | Nome do canal. Também dá nome à tarefa que publica no horário |
| `arroba` | texto | `""` | Vai nos cartões de notícia e no "SIGA @arroba" da sobreposição. Vazia: só a logo |
| `perfil_tiktok` | texto | `""` | Endereço que a fila mostra depois de publicar no TikTok. Vazio: tirado da arroba |
| `cor` | texto | `"#1E50DC"` | Cor da marca, no "SIGA" da sobreposição. Escrita no arquivo, colore também a legenda e o cartão do gancho dos estilos de `[visual]` |
| `fuso` | texto | `"America/Sao_Paulo"` | Horário das datas de publicação, pelo nome da base IANA: `"Europe/Lisbon"`, `"America/New_York"` ([lista](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones)) |

Sem `fuso`, as datas continuam no horário de Brasília, como sempre. O `clipline init` escreve o fuso do computador num
canal novo, quando consegue descobrir (`--fuso` escolhe outro). Trocar a chave não mexe no que já está na fila: cada item
guarda o momento exato, e a fila passa a mostrar esse momento no relógio novo. No Windows, a lista de fusos vem do pacote
`tzdata`, instalado junto com a esteira. Quem atualizou só com `git pull` e quer sair do horário de Brasília precisa
instalar as dependências de novo; o `esteira doctor` diz se falta.

### `[duracao]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `minima` | número | `60` | Segundos. O `validar` recusa corte mais curto |
| `maxima` | número | `120` | Segundos. O `validar` recusa corte mais longo. Precisa ser maior que a mínima |

### `[visual]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `estilo` | texto | sem a chave | A cara dos cortes num nome só: `"podcast"`, `"impacto"`, `"sobrio"`, `"gigante"`, `"karaoke"`, `"placa"` ou `"classico"`. Sem a chave, a de sempre |

| Estilo | Legenda | Gancho na tela | Palavra em destaque |
|---|---|---|---|
| `classico` | bloco branco, a 1530 px do topo, some enquanto há foto | não | não |
| `podcast` | a palavra falada fica numa caixa da cor do canal, que anda de uma para a outra | cartão branco | sim |
| `impacto` | até 3 palavras por vez, em maiúsculas; a falada cresce e acende | blocos da cor do canal | sim |
| `sobrio` | frase inteira, com maiúscula e ponto, letra média e sombra leve | cartão escuro com um fio da cor do canal | não |
| `gigante` | uma palavra por vez, a maior letra que cabe, em maiúsculas; duas quando são curtas | blocos da cor do canal | sim |
| `karaoke` | a frase começa branca e se enche com a cor do canal, da esquerda para a direita, junto com a voz | cartão branco | não |
| `placa` | a frase numa placa escura de cantos redondos, e a falada acende na cor do canal | cartão escuro com um fio da cor do canal | não |

Fora o `classico`, todos põem a legenda a 1240 px do topo (duas linhas terminam antes de 1440, onde o TikTok começa a cobrir) e a
mantêm por cima das fotos. A `placa` é a que se lê melhor em cima de imagem muito clara ou cheia de detalhe; o `gigante` pede
fala rápida e animada, e cansa em conversa longa. O `init` escreve `estilo = "podcast"` e `altura = 1240` para canal novo. A cor é a de
`[canal] cor`, se ela estiver escrita, ou a de `[legenda] cor_destaque`; sem nenhuma, amarelo. A esteira escolhe sozinha
letra clara ou escura para a cor que você usar.

Uma chave escrita em `[legenda]` ou `[gancho]` vale mais que o estilo. Se o seu `clipline.toml` veio do exemplo antigo, ele
tem `estilo = "fixa"` e `altura = 1530` escritos: apague essas linhas para ver o estilo inteiro (`esteira estilos` avisa).

Para ver todos no seu vídeo, antes de escolher:

```powershell
.venv\Scripts\python.exe -m esteira estilos --amostra "..\2 - Cortes\Meu Podcast 12 - Nome"
```

Sai uma folha com o mesmo quadro em cada estilo e um vídeo de 4 segundos de cada um, em `trabalho/estilos/` do
primeiro corte preparado. `--numero 3` escolhe outro corte e `--estilo impacto` faz só um. O corte não muda.

Um corte só pode ter outra aparência: peça em Refazer ("muda o estilo para impacto", "legenda maior", "sem gancho").

### `[video]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `formato` | texto | `"9:16"` | O tamanho dos cortes novos: `"9:16"` (1080x1920), `"16:9"` (1920x1080), `"1:1"` (1080x1080) ou `"4:5"` (1080x1350). O `fazer --formato` vale mais que ela, só naquele episódio |

O formato fica gravado com cada corte. Mudar a chave não mexe nos episódios que já existem: eles continuam no formato em que
foram feitos. Para mudar um corte pronto, use `refazer --formato`. O que cada formato tem de diferente está em
[`enquadramento.md`](enquadramento.md#os-quatro-formatos).

### `[legenda]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `estilo` | texto | `"fixa"` | `"fixa"` (bloco branco), `"palavra"` (a falada acende na cor de destaque), `"impacto"`, `"caixa"` (a do `podcast`), `"limpa"` (a do `sobrio`), `"gigante"`, `"karaoke"` ou `"placa"` |
| `tamanho` | inteiro | `100` | Por cento do tamanho do estilo, de 70 a 140. A palavra que não couber encolhe |
| `enfase` | sim/não | `false` | `true`: destaca a palavra dita com mais força, medida no áudio contra a média de quem fala. No máximo uma a cada 8 segundos |
| `sobre_imagens` | sim/não | `false` | `true`: a legenda continua por cima das fotos. Nos estilos novos já é assim; escreva `false` para desligar |
| `queimada` | texto | `"cobrir"` | O que fazer quando o vídeo já vem com legenda desenhada na imagem. `"cobrir"`: a original fica desfocada, e a do canal entra no lugar dela. `"desviar"`: as duas aparecem, uma longe da outra. `"original"`: só a que já vinha. Ver [`conferencia.md`](conferencia.md#texto-que-já-vem-na-imagem) |
| `quebra` | texto | sem a chave | `"simples"` enche cada tela até o limite. `"equilibrada"` não deixa palavra sozinha nem termina a linha em artigo, preposição ou conjunção quando dá para evitar. Sem a chave: equilibrada nos estilos novos, simples na `"fixa"` e na `"palavra"` |
| `cor_destaque` | texto | `"&H0000E5FF"` | Cor ASS no formato `&HAABBGGRR`. O padrão é amarelo |
| `altura` | inteiro | `1530` | Onde a legenda começa, em pixels do topo (a tela tem 1920; duas linhas ocupam 180). Os aplicativos cobrem a partir de uns 1500: ver [`conferencia.md`](conferencia.md). Vale para os cortes em 9:16: os outros formatos têm a altura deles, e a de um corte só muda com `refazer` |
| `corrigir_nomes` | sim/não | `false` | `true`: no `fazer`, o nome próprio que a transcrição errou sai certo na legenda, depois de confirmado em outra fonte. O `clipline init` já cria canal novo com `true`. Ver [`automatico.md`](automatico.md#nomes-que-a-transcrição-errou) |
| `segunda_escuta` | sim/não | `true` | No `fazer`, ouve de novo só o trecho de cada corte e pergunta ao agente o que a pessoa disse onde as escutas não combinam. Mais 15 a 30 segundos por minuto de corte na placa de vídeo. `false`: a legenda fica só com a primeira transcrição. Ver [automatico.md](automatico.md#fala-que-a-transcrição-errou). |
| `palavrao` | texto | sem a chave | `"legenda"`: o palavrão sai com asteriscos na legenda e no gancho (`p***a`). `"som"`: a voz também cala naquele instante. A transcrição e a receita continuam com a fala como ela é |
| `emoji` | sim/não | `false` | `true`: um desenho pequeno acima da legenda quando a fala cita uma coisa concreta (café, avião, dinheiro). No máximo 12 por corte, com 4 segundos entre eles, e nenhum quando o assunto é morte, violência ou doença. Nunca carinha nem gesto: eles dariam opinião sobre a fala. Em português, inglês e espanhol |

### `[transcricao]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `idioma` | texto | o do canal | `"auto"` descobre o idioma falado em cada vídeo. É o padrão de canal novo |
| `sons` | sim/não | `false` | `true`: o `fazer` ouve risada, aplauso e grito, e conta onde estão a quem escolhe os cortes. Na primeira vez baixa um modelo de 27 MB; pede o extra `vozes-locais` |

### `[gancho]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `ligado` | sim/não | `false` | `true`: escreve a frase do gancho na tela nos primeiros 2,8 segundos. Ligado em todos os estilos, menos no `classico` |
| `cartao` | texto | `"papel"` | `"papel"` (branco), `"bloco"` (cor do canal) ou `"vidro"` (escuro). Sem a chave, o do estilo |

A frase vem da escolha dos trechos (`gancho`, no `aprovados.json`) ou do que você pedir em Refazer. Sem frase, não há
cartão. Ele fica no alto, abaixo das abas dos aplicativos, e nunca por cima de um rosto, de um logotipo ou de uma tarja: se
o alto da tela está ocupado, o cartão desce para o peito, acima da legenda; se nem ali couber, o corte sai sem ele e com um
aviso.

### `[voz]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `normalizar` | sim/não | `false` | `true`: a voz de todos os cortes fica no mesmo volume percebido |
| `lufs` | número | `-14.0` | Alvo de volume integrado quando `normalizar = true` |
| `juntar_lados` | sim/não | `false` | `true`: quando cada pessoa foi gravada num canal, ou um canal está mudo ou invertido, a voz sai dos dois lados. Medido em cada corte; estéreo de verdade não muda. Ligada no canal criado pelo `init` |
| `por_pessoa` | sim/não | `false` | `true`: quem fala mais baixo sobe, no máximo 12 dB, até o volume de quem fala mais alto. Precisa do `vozes.json` (comando `vozes`); sem ele, nada muda. Ligada no canal criado pelo `init` |
| `limpar_ruido` | sim/não | `false` | `true`: rua, ar-condicionado e chiado ficam 14 dB mais baixos, com um modelo que roda no computador. Cada corte é medido antes: com a fala 15 dB ou mais acima do barulho, ou com música de fundo, o som não muda. Pede o extra `vozes-locais`; o modelo (10 MB) vem no primeiro uso. Ligada no canal criado pelo `init` |
| `tirar_musica` | sim/não | `false` | `true`: para o episódio que já veio com música por baixo. Fica só a voz, separada neste computador. Cada corte é medido, e onde não há música o som não muda. Na primeira vez baixa um modelo de 35 MB; pede o extra `vozes-locais` |

### `[youtube]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `categoria` | texto | `"22"` | Categoria do vídeo no YouTube |
| `limite_shorts` | número | `180` | Segundos. O `publicar agendar` recusa mandar para o YouTube um corte mais longo. Não vale para o 16:9, que entra como vídeo comum |

### `[imagens]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `licencas` | lista | as quatro | Licenças aceitas nas fotos: `cc0`, `dominio-publico`, `cc-by`, `cc-by-sa` ([mais](entrada-e-idiomas.md)) |
| `busca` | texto | `"simples"` | `"simples"`: um termo no Wikimedia Commons. `"conferida"`: confirma quem é a pessoa antes de usar foto dela, procura em mais fontes e pede um último olhar no quadro pronto ([como funciona](operacao.md#busca-conferida)) |
| `recorte` | texto | `"inteira"` | `"inteira"`: foto deitada aparece inteira sobre ela mesma desfocada. `"assunto"`: a foto enche a tela em volta do rosto ou do objeto; se ele não cabe inteiro, fica como na `"inteira"` |
| `entrada` | texto | `"corte"` | Como a imagem de tela cheia aparece: `"corte"` (seca), `"suave"` (0,2 segundo) ou `"desliza"` (sobe de baixo) |

O `init` cria o canal novo com `"conferida"` e `"assunto"`. Quem já usava o Clipline continua com a busca e o quadro de
antes até escrever as duas chaves no `clipline.toml`.

### `[automatico]`

O que o `clipline fazer` pode fazer sem perguntar. Tudo desligado sem a seção; só o dono escreve aqui. Explicação em
[`automatico.md`](automatico.md).

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `canais` | lista | `[]` | IDs de canais do YouTube (`UC` + 22 caracteres) de onde pode baixar. Nome e arroba são recusados |
| `fotos_livres` | sim/não | `false` | `true`: baixa sem pausa as fotos do Wikimedia (e da NASA, na busca conferida) com licença aceita, e elas entram no vídeo com o crédito no post. O `init` pergunta isso uma vez para um canal novo |
| `videos_livres` | sim/não | `false` | `true`: nas Skills narradas do Estúdio com "Buscar vídeos livres" ligado, baixa sem pausa vídeo de apoio do Wikimedia Commons e, se você guardou uma chave, do Pexels |
| `imagens_ia` | sim/não | `false` | `true`: gera imagem de IA sem aprovar cada prompt. Exige `teto_ia_usd` e `[ia] classificador = true` |
| `teto_ia_usd` | número | `0` | Máximo por episódio, em dólares, contando as imagens que ele já tem |
| `olhar` | sim/não | `true` | O agente olha cada corte pronto, tira a imagem que não combina com a fala e aponta o que está errado. `false`: ninguém olha antes de você |
| `recomecos` | sim/não | `false` | `true`: o `fazer` tira o começo de frase que a pessoa repete ("eu acho que, eu acho que..."). O agente aponta e o código confere. O `init` liga em canal novo ([como funciona](automatico.md#tirar-uma-frase)) |
| `quadro` | texto | `"Episódio"` | Nome do quadro quando o comando não diz |
| `motor` | texto | `""` | `"claude"`, `"codex"`, `"sessao"` ou vazio (o que houver) |
| `modelo` | texto | `""` | Modelo do motor. Vazio: o padrão dele |

Chave desconhecida nesta seção é erro: uma autorização com erro de digitação não pode passar calada.

### `[vigia]`

O `clipline vigiar`, que acha o episódio novo e faz os cortes ([`vigiar.md`](vigiar.md)). Estas chaves não ligam nada: quem
liga é `vigiar --ligar --confirmar`. Os canais são os de `[automatico] canais`. Chave desconhecida é erro.

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `por_dia` | inteiro | `1` | Quantos episódios por dia, de 1 a 24. Cada um gasta do limite da sua assinatura |
| `minimo_minutos` | inteiro | `10` | Vídeo mais curto que isto não é episódio. De 1 a 600 |

### `[aviso]`

O aviso no celular pelo ntfy ([`vigiar.md`](vigiar.md#aviso-no-celular)). Desligado sem `ntfy`. Chave desconhecida é erro.

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `ntfy` | texto | `""` | Nome do tópico. Vale como senha: quem souber lê os avisos. `clipline aviso` sugere um. Vazio: desligado |
| `servidor` | endereço | `"https://ntfy.sh"` | Seu servidor ntfy, se tiver um. `http` só para um computador da sua rede |
| `mostrar_nome` | sim/não | `false` | `true`: o nome do episódio vai na mensagem |
### `[enquadramento]`

Onde a pessoa fica na tela. Explicação, medidas e limites em [`enquadramento.md`](enquadramento.md). Vale no próximo
`planos`; num episódio já enquadrado, só com `planos --forcar`.

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `quadro` | texto | `"faixa"` | `"faixa"`: uma faixa no meio, sobre o desfoque. `"cheio"`: quem fala ocupa a tela inteira; duas pessoas saem empilhadas; grupo, slide e desenho aparecem inteiros |
| `achar_quem_fala` | sim/não | `false` | `true`: na faixa, mostra quem está falando, achado pela boca e pela voz. Sem certeza, mostra todos. No `"cheio"`, vale sempre |
| `suave` | sim/não | `false` | `true`: na faixa, o recorte acompanha o rosto de quem fala |
| `tela_dividida` | sim/não | `false` | `true`: na faixa, diálogo rápido entre duas pessoas da mesma cena sai empilhado |
| `aproximacao` | texto | `"leve"` | No quadro cheio, quanto a câmera parada aproxima numa pausa da fala: `"leve"` (12%) ou `"forte"` (25%, onde o rosto e a definição permitem) |

### `[musica]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `na_batida` | sim/não | `false` | `true`: a música começa num ponto em que a batida forte cai na primeira imagem do corte. Música sem batida clara começa do início |
| `efeitos` | sim/não | `false` | `true`: um sopro curto e baixo quando a imagem entra, no máximo um a cada 2,5 segundos. O som é feito pelo programa, sem licença de terceiros |

### `[imagens]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `licencas` | lista | `["cc0", "dominio-publico", "cc-by", "cc-by-sa"]` | Licenças aceitas nas fotos do Wikimedia |
| `disposicao` | texto | `"cheia"` | `"cheia"`: a imagem cobre a tela e a legenda some. `"dividida"`: a imagem fica em cima, quem fala continua embaixo e a legenda vai para a emenda |

### `[pastas]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `raiz` | caminho | a pasta acima do repositório | Pasta do canal. Relativa ao repositório, ou absoluta |
| `contexto` | caminho | `"Contexto"` | Regras editoriais (Markdown) e `glossario.md`. Relativa à raiz |
| `programas` | caminho | `"1 - Programas"` | Episódios gravados. A esteira só lê. Relativa à raiz |
| `cortes` | caminho | `"2 - Cortes"` | Saída: uma pasta por episódio. Relativa à raiz |
| `identidade` | caminho | `"3 - Identidade"` | Logo e vídeos de encerramento. Relativa à raiz |
| `entrada` | caminho | `"0 - Entrada"` | Vídeos baixados por link com `baixar` (`docs/entrada-e-idiomas.md`). Relativa à raiz; só é criada quando você baixa |
| `estudio` | caminho | `"4 - Estudio"` | Projetos do Clipline Estúdio, um por pasta (`docs/estudio.md`). Relativa à raiz; só é criada no primeiro vídeo |

Todos aceitam caminho absoluto e `~`. Prefira a barra normal (`D:/Canais/Meu Canal`), que funciona no Windows; no
TOML, a barra invertida precisa ir dobrada.

**A variável de ambiente `CLIPLINE_RAIZ`** troca a raiz sem mexer no arquivo e vale mais que `[pastas] raiz`.
Relativa, ela também parte do repositório. Cuidado: a publicação agendada roda pelo Agendador de Tarefas, que não
herda a variável de um terminal. Para ela, prefira `[pastas] raiz` ou defina a variável no usuário do Windows
(`setx CLIPLINE_RAIZ "D:\Canais\Meu Canal"`).

**Escrita confinada.** A esteira só grava na pasta de cortes configurada e no próprio repositório
(`caminhos.garantir_escrita`). Por isso o arquivo é recusado quando a pasta de programas ou a de identidade fica
dentro da pasta de cortes ou do repositório (por exemplo `cortes = "."`, que deixaria a esteira gravar entre os
episódios gravados).

### `[identidade]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `encerramentos` | lista de caminhos | `[]` | Um vídeo por corte, em rodízio: o corte 1 usa o primeiro, o 2 o segundo, e assim por diante. `[]`: os cortes terminam na última fala, sem encerramento |
| `logo` | caminho | `"Logos/logo.png"` | PNG transparente. Vai no cartão de notícia e na sobreposição |
| `sobreposicao` | caminho | gerada pela esteira (abaixo) | Imagem 1080x1920 transparente por cima do encerramento. `""`: nada por cima |

Os caminhos são relativos à pasta de identidade (ou absolutos).

**A sobreposição gerada.** Sem a chave `sobreposicao`, a esteira gera a imagem (a logo no alto e "SIGA @arroba") na
primeira montagem e guarda em `assets/`, fora do git. Trocar a logo, a arroba ou a cor gera uma nova sozinho. Sem logo,
vai só a arroba; sem as duas, nada fica por cima do encerramento.

Uma sobreposição
apontada em `[identidade] sobreposicao` que não existe é erro na montagem: a esteira não grava na pasta de
identidade.

### `[credenciais]`

| Chave | Tipo | Padrão | O que faz |
|---|---|---|---|
| `prefixo` | texto | `"clipline"` | Prefixo dos nomes de serviço no Gerenciador de Credenciais |

Com o prefixo `P`, as chaves ficam em três serviços:

| Serviço | O que guarda | Padrão |
|---|---|---|
| `P` | Contas das redes (`publicar conectar`) | `clipline` |
| `P-imagens` | Chaves das APIs de imagem (`imagens conectar`) | `clipline-imagens` |
| `P-painel` | Código de acesso e chave de sessão do painel (`painel codigo`) | `clipline-painel` |

**Trocar o prefixo esconde o que já foi guardado.** As chaves continuam no Gerenciador de Credenciais com o nome
antigo, mas a esteira passa a procurar no nome novo, e tudo parece desconectado. Por isso o prefixo é coisa de canal
novo: o `init` tira do nome do canal antes de qualquer conta ser conectada. Num canal que já tem contas, deixe como
está ou, se precisar trocar, rode `publicar conectar`, `imagens conectar` e `painel codigo` de novo.
Dois canais na mesma máquina precisam de prefixos diferentes.

## Conferir: `clipline doctor`

O `doctor` mostra o `clipline.toml` em uso (ou o erro dele), a raiz e de onde ela veio (padrão, `clipline.toml` ou
`CLIPLINE_RAIZ`), cada pasta, a identidade (nome e arroba, encerramentos, logo, sobreposição e prefixo das
credenciais) e avisa quando falta o nome ou a arroba do canal, sugerindo o `clipline init`.
`clipline doctor --json` dá a mesma lista como dados (`nome`, `estado`, `detalhe`), e `--so-faltas` deixa só o que impede
de fazer cortes. Para baixar o que falta: `clipline preparar` (`docs/instalacao.md`).

## Claude Code

- `.claude/settings.json` dá ao agente acesso às pastas irmãs de sempre (`../Contexto`, `../2 - Cortes`...). Com
  outras pastas, troque `permissions.additionalDirectories` lá ou ponha as suas em `.claude/settings.local.json`. O
  `init` lembra disso nos próximos passos.
- O hook `.claude/hooks/travas.py` também protege a pasta de programas de `[pastas] programas` e nega ao agente
  editar o próprio `clipline.toml`, que decide onde a esteira grava e o que o automático pode baixar e gastar. A
  versão nova, em `travas/`, fecha também a escrita pelo terminal: aplicar é um comando seu (`travas/LEIA.md`).
