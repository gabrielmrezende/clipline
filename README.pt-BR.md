<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/marca/clipline/clipline-logo-rente-escuro.svg">
  <img src="docs/marca/clipline/clipline-logo-rente-claro.svg" alt="Clipline" width="200">
</picture>

# Cole o link do podcast. Receba os cortes prontos.

[English](README.md) | Português (Brasil)

O Clipline é um editor de vídeo gratuito que você usa pelo Claude Code ou pelo Codex. O seu computador transcreve a
conversa, o seu agente escolhe os trechos e cada um vira um vídeo vertical de 1080x1920, com quem fala no quadro,
legenda, música, fotos e os textos do post. Todo corte é conferido antes de você ver, e nada é publicado sem você mandar.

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
nascem ao lado de `Automacao`. Se nos seus vídeos se fala outro idioma, rode antes do instalador
`py -3.13 -m esteira init --sem-perguntas --idioma es`, com o código do idioma.

<!-- pendente: feat/instalar-sem-travar -->
<!-- Trocar o parágrafo abaixo por: O instalador mostra o que falta (ffmpeg, modelos de fala e de rosto, músicas), com tamanho e licença, e baixa depois do seu sim. E trocar o "rode antes do instalador" de cima por: use a opção -Idioma do instalador. -->
<!-- /pendente -->

O instalador termina com a lista do que ainda falta. O ffmpeg, dois modelos de rosto (38 MB), o yt-dlp e as músicas vêm à
parte: [os comandos estão aqui](docs/instalacao.md#o-que-o-git-não-traz).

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

- **O vídeo**, de 60 a 120 segundos por padrão. Começa e termina em frase inteira. Pausas longas, "hum" e palavras
  repetidas saem, e tudo o que saiu fica numa lista. <!-- pendente: feat/instalar-sem-travar --><!--
  Trocar "60 a 120" por "30 a 120". --><!-- /pendente -->
- **Quem fala no quadro.** O Clipline acha os rostos, aproxima e segue quem está na tela. <!-- pendente: feat/quadro-cheio --><!--
  Quem fala pode ocupar a tela inteira. --><!-- /pendente -->
- **Legenda no vídeo**, e uma cópia `.srt` que você pode editar. A palavra falada pode acender. <!-- pendente: feat/legenda-e-gancho --><!--
  Há mais três estilos de legenda (`impacto`, `caixa` e `limpa`), e um gancho curto pode aparecer na tela nos primeiros segundos. --><!-- /pendente -->
- **Música** no clima do trecho, de uma lista de 40 faixas livres. O crédito entra sozinho nos textos do post.
- **Fotos** que combinam com a fala, do Wikimedia Commons, só com licença que permite. Elas são baixadas depois do seu
  sim, e o autor e a licença ficam guardados com o corte. <!-- pendente: feat/imagens-certas --><!--
  O Clipline também procura em FONTES, e deixa o momento sem foto quando nenhuma serve. --><!-- /pendente -->
- **Textos do post** para YouTube, Instagram e TikTok, dentro do limite de cada rede.
- **Uma conferência do arquivo pronto**: volume, tela preta ou parada, rosto, legenda, fim das frases, palavras perdidas e
  créditos. O Clipline conserta o que sabe consertar e lista o resto, com o segundo em que acontece. O que não deu para
  medir sai como "não conferido", nunca como aprovado. <!-- pendente: feat/olhar-o-corte --><!--
  O seu agente também olha doze quadros do corte pronto e tira a imagem que não combina com a fala. --><!-- /pendente -->

Você assiste aos cortes num painel no seu computador, ou no celular pela mesma Wi-Fi. Ali você aprova, baixa, copia os
textos ou escreve o que mudar: "começa mais tarde e tira a segunda foto".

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
- Python 3.12 ou 3.13, Node.js 22.12 ou mais novo e ffmpeg. <!-- pendente: feat/instalar-sem-travar --><!--
  Trocar por: Python, Node.js e ffmpeg, que o instalador se oferece para trazer se faltarem. --><!-- /pendente -->
- Espaço em disco para o modelo de fala: cerca de 3 GB com placa NVIDIA, 1,5 GB sem.
- Placa NVIDIA é opcional, e faz muita diferença na transcrição.

Tempos que medimos, num computador com RTX 4070 e 16 núcleos:

- Montar um corte de 60 segundos: 14,5 segundos com a placa, 20,6 segundos sem ela.
- Transcrever 97 segundos em inglês só com o processador: 65 segundos.
<!-- TODO-MEDIR: tirar do comentário cada linha que ganhar um número de verdade.
- Instalar tudo num computador novo: TODO-MEDIR minutos, com internet de TODO-MEDIR Mbps.
- Um episódio de uma hora, do link a TODO-MEDIR cortes prontos, com a placa: TODO-MEDIR minutos.
- O mesmo episódio sem a placa: TODO-MEDIR horas.
-->
<!-- pendente: feat/transcricao-fiel -->
<!-- - Transcrever 10 minutos na RTX 4070: 13 segundos, mais 15 segundos quando o canal tem uma lista de nomes. -->
<!-- /pendente -->

## O que ele ainda não faz bem

- **Sem placa NVIDIA é lento.** Ele usa um modelo de fala menor, e um episódio longo pode levar horas.
- **O macOS é experimental.** O instalador foi escrito para ele, mas ninguém testou num Mac de verdade.
- **Quem fala não ocupa a tela toda.** A imagem fica numa faixa no meio, sobre uma cópia desfocada, com a legenda
  embaixo. <!-- pendente: feat/quadro-cheio --><!-- Apagar este item. --><!-- /pendente -->
- **Separar as vozes pede uma conta gratuita no Hugging Face** e uma instalação a mais. Sem isso, o quadro segue o rosto
  que aparece, e num plano aberto ele pode não ser o de quem está falando. <!-- pendente: feat/som-e-ritmo --><!-- Apagar este item. --><!-- /pendente -->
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
  pequenas das fotos, para escolher. Se você pedir ao agente que olhe um corte pronto, ele também vê quadros dele. <!-- pendente: feat/olhar-o-corte --><!--
  Depois de cada corte pronto, vão também doze quadros dele. Para desligar, `olhar = false`. --><!-- /pendente -->
- **Para o Wikimedia Commons:** as palavras da busca de fotos. <!-- pendente: feat/imagens-certas --><!--
  As mesmas palavras vão para FONTES. --><!-- /pendente -->
- **Para a OpenAI ou o Google:** a descrição de uma imagem de IA, só se você ligou isso.
- **Para o YouTube, o Instagram ou o TikTok:** o corte e os textos, só depois de você confirmar.
<!-- pendente: feat/textos-e-capa -->
<!-- - **Para a Wikipédia:** nomes que a transcrição pode ter ouvido errado, só se você ligar o `corrigir_nomes`. -->
<!-- /pendente -->

Os downloads vêm do site do link que você cola, do Hugging Face (modelo de fala), do GitHub (modelos de rosto) e do
incompetech.com (músicas). As chaves das contas ficam no cofre de credenciais do sistema, e o Clipline nunca grava uma
delas em arquivo.

## Documentação

| Página | O que tem |
|---|---|
| [Instalação](docs/instalacao.md) | Opções do instalador, Docker e o que o git não traz |
| [Fazer sem parar](docs/automatico.md) | `fazer`, `refazer` e o que você libera uma vez só |
| [Todos os comandos](docs/comandos.md) | Cada comando e opção, etapa por etapa |
| [Configuração](docs/configuracao.md) | O `clipline.toml`, chave por chave |
| [Painel](docs/painel.md) | Revisar no computador e no celular |
| [Conferência](docs/conferencia.md) | O que é medido e o que é consertado |
| [Enquadramento](docs/enquadramento.md) e [idiomas](docs/entrada-e-idiomas.md) | Seguir o rosto, tela dividida, computador sem placa |
| [Publicação](docs/publicacao.md) | Agendar no YouTube, no Instagram e no TikTok |
| [Servidor MCP](docs/mcp.md) | O Clipline como ferramentas para um agente, sem terminal |
| [Desenvolvimento](docs/desenvolvimento.md) | Estrutura do código, princípios, testes e o que vem depois |

## Contribuir

Um corte que saiu ruim é a coisa mais útil que você pode mandar:
[conte qual corte e em que segundo](https://github.com/gabrielmrezende/clipline/issues/new?template=corte-ruim.yml).
Para mexer no código, leia o [CONTRIBUTING.md](CONTRIBUTING.md). Pode escrever em português ou em inglês. Falha de
segurança vai pelo [SECURITY.md](SECURITY.md), não por uma issue pública.

## Licença e créditos

O código é [MIT](LICENSE). Use só vídeos seus ou que você tem o direito de editar.

Músicas de Kevin MacLeod ([incompetech.com](https://incompetech.com)), CC BY 4.0. Fonte da legenda, Montserrat, e do
painel, Schibsted Grotesk, as duas com SIL OFL 1.1. Modelos de rosto YuNet (MIT) e SFace (Apache 2.0), do OpenCV Zoo. Cada
foto segue a licença do autor. O código adaptado de outros projetos está em
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). O nome e a marca Clipline não fazem parte da licença do código.
