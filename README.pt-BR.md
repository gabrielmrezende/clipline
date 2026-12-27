<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/marca/clipline/clipline-logo-rente-escuro.svg">
  <img src="docs/marca/clipline/clipline-logo-rente-claro.svg" alt="Clipline" width="200">
</picture>

# Cole o link do podcast. Receba os cortes prontos.

[English](README.md) | Português (Brasil)

O Clipline é um editor de vídeo gratuito que você usa pelo Claude Code ou pelo Codex. O seu computador transcreve a
conversa, o seu agente escolhe os trechos e cada um vira um vídeo com quem fala no quadro, legenda, música, fotos e os
textos do post. Em pé para Shorts, Reels e TikTok, deitado para o YouTube, quadrado ou 4:5. Todo corte é conferido antes
de você ver, e nada é publicado sem você mandar.

Não tem gravação? Mande fotos, um roteiro ou uma frase, e o [Clipline Estúdio](#clipline-estúdio) edita um vídeo curto com isso:

<p>
  <img src="docs/midia/estudio.webp" width="830" alt="Quatro vídeos verticais lado a lado: uma história narrada sobre uma estrada, um antes e depois de uma costa, letras grandes animadas e uma montagem de cinema de um lago.">
</p>

Estes quatro saíram do Estúdio como você vê, a partir de fotos paradas e texto.

<!-- pendente: midia -->
<!--
<p>
  <img src="docs/midia/demo.webp" width="830" alt="À esquerda, a gravação larga de um podcast. À direita, o corte vertical feito dela, com quem fala no quadro e a legenda.">
</p>

<p>
  <img src="docs/midia/corte-1.webp" width="32.4%" alt="CORTE-1: quem fala e sobre o quê">
  <img src="docs/midia/corte-2.webp" width="32.4%" alt="CORTE-2: quem fala e sobre o quê">
  <img src="docs/midia/corte-3.webp" width="32.4%" alt="CORTE-3: quem fala e sobre o quê">
</p>

Feito com o Clipline a partir de um podcast da NASA, em domínio público nos Estados Unidos. A NASA não endossa este projeto.
-->
<!-- /pendente -->

## Faça o primeiro corte

### Pelo Claude Code ou pelo Codex

Abra um dos dois no seu computador, numa pasta vazia, e cole isto com o seu link. O agente ajuda a
instalar o resto [do que você precisa](#o-que-você-precisa).

```text
Instale o Clipline nesta pasta: https://github.com/gabrielmrezende/clipline
Siga o skills/preparar-ambiente/SKILL.md. Antes de começar, me diga o que vai baixar e o
tamanho. Depois faça um corte deste episódio: https://www.youtube.com/watch?v=...
```

Na primeira vez que ele encontra um canal do YouTube, ele para e mostra como liberar, porque só você sabe se tem o direito
de usar aquele vídeo. Também dá para apontar um arquivo de vídeo do seu computador.

Para ter as skills em qualquer sessão, instale também o plugin:

- Claude Code: `/plugin marketplace add gabrielmrezende/clipline` e depois `/plugin install clipline@clipline`
- Codex: `codex plugin marketplace add gabrielmrezende/clipline`; depois abra `/plugins` dentro do Codex e instale o Clipline

O chat comum do Claude e do ChatGPT, no navegador, não roda o Clipline: ele precisa trabalhar no seu computador.

### Pelo terminal

```powershell
mkdir "Meus cortes"; cd "Meus cortes"
git clone https://github.com/gabrielmrezende/clipline Automacao; cd Automacao
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
```

No Linux e no macOS, a última linha é `scripts/instalar.sh`. As pastas dos episódios, dos cortes e das regras do canal
nascem ao lado de `Automacao`. O idioma da fala é descoberto em cada vídeo.

O instalador mostra o que falta no seu computador (Python, ffmpeg, modelos de fala, de rosto e de voz, músicas), com o
tamanho e a licença de cada coisa, e só baixa depois do seu sim. Se a internet cair, rode de novo: ele continua.

Depois abra o painel, cole o link e clique em `Fazer os cortes`:

```powershell
.venv\Scripts\clipline painel     # http://127.0.0.1:8765
```

Ou siga pelo terminal. Rodar de novo continua de onde parou:

```powershell
.venv\Scripts\clipline fazer "https://www.youtube.com/watch?v=..." --quantos 3
```

## O que você recebe

De oito a dez cortes por episódio, se você não pedir outro número. Cada um tem a própria pasta, com:

- **O vídeo**, de 30 a 120 segundos num canal novo. Começa e termina em frase inteira. Pausas longas, "hum", frases
  recomeçadas e palavras repetidas saem, e tudo o que saiu fica numa lista.
- **Quem fala, na tela inteira.** O Clipline ouve de quem é a voz, acha o rosto dessa pessoa e a segue. Numa conversa de
  dois, o quadro troca junto com a fala.
- **Legenda no vídeo**, em sete estilos (`podcast`, `impacto`, `sobrio`, `gigante`, `karaoke`, `placa` e `classico`), com a
  palavra falada em destaque, e uma cópia `.srt` que você pode editar. Se o vídeo já vem com legenda, tarja ou logotipo na
  imagem, a sua não fica por cima. Um gancho curto aparece na tela nos primeiros segundos.
- **Música** no clima do trecho, de uma lista de 40 faixas livres. O crédito entra sozinho nos textos do post.
- **Fotos** que combinam com a fala, do Wikimedia Commons e, quando o assunto é espaço, da NASA, só com licença que permite.
  A Wikidata confirma quem é a pessoa citada, o seu agente olha cada foto antes de ela entrar, e o momento fica sem foto
  quando nenhuma serve. O download acontece depois do seu sim, e o autor e a licença ficam guardados com o corte.
- **Textos do post** para YouTube, Instagram e TikTok, dentro do limite de cada rede, e três quadros para a capa.
- **Uma conferência do arquivo pronto**: volume, tela preta ou parada, rosto, legenda, fim das frases, palavras perdidas e
  créditos. O Clipline conserta o que sabe consertar e lista o resto, com o segundo em que acontece. O que não deu para
  medir sai como "não conferido", nunca como aprovado. Depois, o seu agente olha doze quadros do corte pronto e tira a
  imagem que não combina com a fala.

Você assiste aos cortes num painel no seu computador, ou no celular pela mesma Wi-Fi. Ali você aprova, baixa, copia os
textos ou escreve o que mudar: "começa mais tarde e tira a segunda foto".

Vai postar à mão? `pacote "<pasta>"` faz uma pasta por corte, com o vídeo, a capa e o texto de cada rede. `kit "<pasta>"` escreve títulos,
descrição, capítulos e frases do episódio inteiro, e `procurar "as palavras"` acha quem disse aquilo, e quando.
`sons "<arquivo>"` marca risada, aplauso e música, e `parecidas "pôr do sol" "<pasta>"` acha as fotos e os vídeos que combinam.

Quer deitado? `fazer "<link>" --formato 16:9`, e `refazer "<pasta>" --numero 2 --formato 1:1` muda um corte pronto. Só um assunto?
`fazer "<link>" --sobre "impostos"`. Mais três cortes? `fazer "<pasta>" --mais 3`. Quer que os cortes de um episódio novo se façam sozinhos? O
[`vigiar`](docs/vigiar.md) olha os canais que você liberou e avisa no celular quando eles ficam prontos.

## Clipline Estúdio

O Estúdio faz um vídeo curto com os seus arquivos, e não só a partir de uma gravação longa. Você escolhe uma Skill, manda os arquivos e
recebe uma edição pronta numa linha do tempo que dá para mudar.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/midia/painel-criar.escuro.webp">
    <img src="docs/midia/painel-criar.webp" width="830" alt="A página Criar do painel, com as Skills para escolher e um quadro de verdade de cada uma.">
  </picture>
</p>

| Skill | O que você manda |
|---|---|
| Fala com legenda viva | um vídeo de alguém falando |
| Cortes de um vídeo longo | um podcast, aula ou entrevista |
| Vitrine de produto | fotos, nome e preço |
| Anúncio de criador | vídeos de quem usa |
| Montagem de cinema | vídeos, fotos e música |
| Narração sem rosto | a sua narração ou um roteiro |
| Tipografia animada | um texto ou uma fala |
| Tela dividida e reação | dois vídeos |
| História com virada | uma história, contada ou escrita |
| Antes e depois | pares de imagens |

```powershell
.venv\Scripts\clipline exemplo                                      # um vídeo pronto a partir de nada, para ver funcionando
.venv\Scripts\clipline skills                                       # as dez Skills e os estilos
.venv\Scripts\clipline criar antes-e-depois antes.jpg depois.jpg
```

Cada Skill tem uma composição própria em 16:9, 1:1, 4:5 e 9:16. Os mesmos dois projetos, nos quatro:

<p>
  <img src="docs/midia/formatos.webp" width="830" alt="Dois projetos do Estúdio, cada um em 16:9, 1:1, 4:5 e 9:16: uma montanha com o título Longe de tudo e um microfone com o preço e o botão Peça o seu. O texto e a foto mudam de lugar em cada formato.">
</p>

- **Dá para ver o porquê.** Cada decisão diz o motivo e de que segundo do seu arquivo ela saiu.
- **Dá para mudar.** Mova, encurte, esconda, cale ou tranque qualquer coisa na linha do tempo. O que você mudou continua lá quando a
  proposta é refeita.
- **Dá para guardar.** Salve os seus ajustes como um estilo, use a sua letra ou escreva uma Skill nova. Tudo fica na pasta do seu canal,
  fora deste repositório.
- **Ele narra.** Oito vozes naturais, feitas no seu computador, em português, inglês, espanhol e francês. Elas pedem uma placa NVIDIA com
  8 GB e um download de 11,5 GB. Sem isso, há uma voz menor, que soa artificial. Nenhuma imita uma pessoa de verdade.
- **Cabe onde você vai mandar.** `--ate-mb 16` faz também uma cópia menor, para o WhatsApp, e `--otio` grava a edição para abrir em outro editor.

O Estúdio é novo. Fala com legenda, tela dividida, anúncio e montagem de cinema já fizeram vídeo com gravação de verdade, em pé e
deitado, e foram olhadas em quadros parados. As escolhas feitas por um agente ainda não foram testadas com gravação de verdade. [Como o Estúdio funciona](docs/estudio.md).

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/midia/painel-ajustar.escuro.webp">
    <img src="docs/midia/painel-ajustar.webp" width="830" alt="A página Ajustar: o vídeo, a linha do tempo com as trilhas e as opções do item escolhido.">
  </picture>
</p>

## Como funciona

```mermaid
flowchart LR
    A[Link ou arquivo de vídeo] --> B[Transcrição<br/>seu computador]
    B --> C{{Trechos, fotos e textos<br/>seu agente}}
    C --> D[Quadro, legenda e música<br/>seu computador]
    D --> E[Conferência e conserto<br/>seu computador]
    E --> F([Você assiste e aprova])
```

O Clipline faz o trabalho mecânico. O Claude ou o Codex faz as escolhas editoriais, com as regras que você escreve para o
seu canal, e o Clipline confere cada resposta. O agente precisa dar uma nota para o quanto o trecho mantém o sentido da
fala, e nota baixa é recusada. Cada etapa guarda o resultado, um corte que falha não para os outros, e o corte que você
editou ou aprovou fica como está.

Se você já publica cortes, `clipline aprender-estilo "<link do canal>"` mede os seus (duração, ritmo, legenda, tamanho do
rosto) e sugere os ajustes para ficar parecido.

## O que ele nunca faz sem você

- **Publicar.** O trabalho dele acaba no corte pronto. Antes de um corte ir para o YouTube, o Instagram ou o TikTok, você
  vê um resumo e confirma.
- **Gastar dinheiro.** Imagem de IA vem desligada, e para ligar é preciso pôr um limite de preço por episódio. Fazer os
  cortes usa o seu plano do Claude ou do ChatGPT, como qualquer conversa com o seu agente.
- **Apagar ou sobrescrever o seu trabalho.** As gravações são só lidas, e o corte que você editou ou aprovou é mantido.
- **Baixar de um canal que você não liberou.**

Ele também recusa pedido de imagem de IA de pessoa real. Quando você abre o agente dentro da pasta do Clipline, uma trava
impede que ele publique, gaste e sobrescreva, mesmo que um texto que ele leu mande fazer isso. No Codex, aprove essa trava
uma vez com `/hooks`. O plugin sozinho traz as skills, não a trava.
[Como a trava funciona, e até onde vai](docs/seguranca-do-agente.md).

## O que você precisa

- Windows 10 ou 11, ou Linux.
- [Claude Code](https://claude.com/claude-code) ou [Codex](https://developers.openai.com/codex), com a sua conta.
- Python, Node.js e ffmpeg. O instalador se oferece para trazer o que faltar.
- Cerca de 5 GB de disco com placa NVIDIA (3 GB são o modelo de fala), ou 2,5 GB sem ela.
- Placa NVIDIA é opcional, e faz muita diferença na transcrição.

Tempos que medimos, num computador com RTX 4070 e 16 núcleos:

- Montar um corte de 60 segundos: 14,5 segundos com a placa, 20,6 segundos sem ela.
- Transcrever 10 minutos na RTX 4070: 13 segundos, mais 15 segundos quando o canal tem uma lista de nomes.
- Transcrever 97 segundos em inglês só com o processador: 65 segundos.
- Um episódio de 66 minutos com duas pessoas, do arquivo até a hora de o agente escolher os trechos: 10 minutos, com o
  mesmo computador ocupado em outras tarefas. Entram a transcrição e a separação de quem fala.

## O que ele ainda não faz bem

- **Sem placa NVIDIA é lento.** Ele usa um modelo de fala menor, e um episódio longo pode levar horas.
- **O macOS é experimental.** O instalador foi escrito para ele, mas ninguém testou num Mac de verdade.
- **Som ruim vira legenda ruim.** Com a gravação estourada ou muita gente falando junta, o Clipline erra mais palavras. Ele
  mostra as que ouviu com dúvida, para você conferir.
- **Os idiomas não são iguais.** A legenda funciona em letras latinas, cirílicas e gregas, mas não em árabe, hebraico,
  hindi, tailandês, chinês, japonês nem coreano. O "hum" só sai em português, inglês e espanhol.
- **As fotos nem sempre acertam.** O Wikimedia Commons é bom para pessoas, lugares e acontecimentos, e fraco para ideias
  abstratas.
- **Ele foi feito para conversa.** Entrevista e podcast funcionam. Jogo, esporte e vlog não eram o objetivo.
- **Postar direto pelo Clipline pede contas de desenvolvedor suas.** Até cada rede analisar a conta, o YouTube deixa o
  vídeo privado e o TikTok põe nos rascunhos. Baixar o corte e postar você mesmo sempre funciona.

## Privacidade

A sua gravação nunca sai do computador. O Clipline não tem servidor, nem conta, nem rastreamento de uso. O que sai, e
quando:

- **Para o Claude ou o Codex, na sua própria conta:** a transcrição, as regras do canal, a legenda do corte e versões
  pequenas das fotos, para escolher. Depois de cada corte pronto, vão também doze quadros dele. Para desligar, `olhar = false`.
- **Para o Wikimedia Commons, a Wikidata, a Wikipédia e a NASA:** as palavras da busca de fotos e os nomes citados na fala.
- **Para a OpenAI ou o Google:** a descrição de uma imagem de IA, só se você ligou isso.
- **Para o YouTube, o Instagram ou o TikTok:** o corte e os textos, só depois de você confirmar.
- **Para o ntfy:** o nome do episódio e quantos cortes ficaram prontos, só se você ligar o aviso no celular.

Os downloads vêm do site do link que você cola, do Hugging Face (modelo de fala), do GitHub (modelos de rosto, texto e voz) e do
incompetech.com (músicas). As chaves das contas ficam no cofre de credenciais do sistema, e o Clipline nunca grava uma
delas em arquivo.

## Documentação

O [índice](docs/README.md) lista cada página pelo que você quer fazer.

| Página | O que tem |
|---|---|
| [Instalação](docs/instalacao.md) | Opções do instalador, Docker e o que o git não traz |
| [Fazer sem parar](docs/automatico.md) | `fazer`, `refazer` e o que você libera uma vez só |
| [Clipline Estúdio](docs/estudio.md) | As dez Skills, os projetos e como criar uma Skill |
| [Todos os comandos](docs/comandos.md) | Cada comando e opção, etapa por etapa |
| [Configuração](docs/configuracao.md) | O `clipline.toml`, chave por chave |
| [Painel](docs/painel.md) | Revisar no computador e no celular |
| [Conferência](docs/conferencia.md) | O que é medido e o que é consertado |
| [Enquadramento](docs/enquadramento.md) e [idiomas](docs/entrada-e-idiomas.md) | Seguir o rosto, tela dividida, computador sem placa |
| [Publicação](docs/publicacao.md) | Agendar no YouTube, no Instagram e no TikTok |
| [Servidor MCP](docs/mcp.md) | O Clipline como ferramentas para um agente, sem terminal |
| [Arquitetura](docs/arquitetura.md) | O mapa do código, módulo por módulo |
| [Desenvolvimento](docs/desenvolvimento.md) | Princípios, testes e o que vem depois |

## Contribuir

Um corte que saiu ruim é a coisa mais útil que você pode mandar:
[conte qual corte e em que segundo](https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml).
Para mexer no código, leia o [CONTRIBUTING.md](CONTRIBUTING.md). Pode escrever em português ou em inglês. Falha de
segurança vai pelo [SECURITY.md](SECURITY.md), não por uma issue pública.

## Licença e créditos

O código é [MIT](LICENSE). Use só vídeos seus ou que você tem o direito de editar.

Músicas de Kevin MacLeod ([incompetech.com](https://incompetech.com)), CC BY 4.0. Fonte da legenda, Montserrat, e do
painel, Schibsted Grotesk, as duas com SIL OFL 1.1. Modelos de rosto YuNet (MIT) e SFace (Apache 2.0), do OpenCV Zoo. Cada
foto segue a licença do autor. Modelos de voz: pyannote segmentation 3.0 (MIT) e 3D-Speaker (Apache 2.0), e de ruído, DPDFNet
(Apache 2.0), pelo sherpa-onnx. Narração com o Qwen3-TTS (Apache 2.0) ou o Supertonic 3 (OpenRAIL-M). As fotos de exemplo desta página e do
Estúdio são do [StockSnap](https://stocksnap.io), CC0. O código adaptado de outros projetos está em
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). O nome e a marca Clipline não fazem parte da licença do código.
