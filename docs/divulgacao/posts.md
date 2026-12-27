# Onde contar, e como

Regras conferidas em 27/12/2026, na página de cada lugar. O que não deu para conferir está marcado com **confira antes**.
Nos textos, troque o que está entre colchetes. Onde aparece `TODO-MEDIR`, ponha o número medido ou apague a frase.

Uma ordem que funciona para quem está sozinho: TabNews, para receber as primeiras críticas em português. Uma semana depois,
já com os consertos, Show HN. Depois as comunidades do Claude e do Codex, as listas e, por último, o Product Hunt. Um lugar
por vez, num dia em que você possa responder.

## O que dizer sempre

- Você fez o projeto. Diga na primeira frase.
- O que faz, em uma frase, e o que ele não faz: precisa do Claude Code ou do Codex, é lento sem placa NVIDIA, o macOS é
  experimental, a documentação está em português.
- O link vai para o repositório, sem página no meio.

## Hacker News (Show HN)

**As regras** ([Show HN](https://news.ycombinator.com/showhn.html), [gerais](https://news.ycombinator.com/newsguidelines.html)):
precisa ser algo que você fez e que as pessoas podem experimentar, de preferência sem cadastro. Você fica ali para
conversar. Não peça voto nem comentário a ninguém. Versão nova de coisa já mostrada não vale outro post. **O texto precisa
ser seu**: o Hacker News pede que não se poste texto gerado nem editado por IA. Por isso aqui vão só os fatos, em tópicos,
para você escrever com as suas palavras, em inglês simples. Erro de inglês não atrapalha.

Título (começa com *Show HN*, até 80 letras, sem adjetivo e sem ponto de exclamação):

```text
Show HN: Clipline – Podcast link to vertical clips with Claude Code or Codex
```

Link: `https://github.com/gabrielmrezende/clipline`

Fatos para o primeiro comentário:

- por que você fez: o seu canal, quanto tempo levava fazer os cortes à mão;
- a divisão: o programa faz o que é mecânico, o agente só responde perguntas em JSON, e cada resposta é conferida;
- o que deu trabalho: não cortar no meio da frase; não mudar o sentido; conferir o vídeo pronto transcrevendo de novo;
- a trava que impede o agente de publicar ou gastar, e até onde ela vai ([os limites](../seguranca-do-agente.md));
- o que sai do computador: a transcrição, para o agente da pessoa; as palavras da busca de fotos;
- os limites: precisa de conta no Claude ou no Codex, lento sem placa, macOS sem teste, código e documentação em português;
- o tempo de um episódio de 66 minutos numa RTX 4070: 10 minutos até a escolha dos trechos, com o computador ocupado.

Perguntas que vão aparecer, com a resposta honesta:

| Pergunta | Resposta |
|---|---|
| Por que não um modelo local para escolher os trechos? | Hoje só há Claude e Codex. O arquivo com a escolha também pode ser escrito à mão |
| Posso usar no vídeo de outra pessoa? | Só com o direito de usar. Ele para em canal que você não liberou e mostra o aviso |
| Em que é diferente das ferramentas pagas? | Roda no seu computador, sem mensalidade do Clipline, e o código é aberto. As pagas são mais fáceis de instalar. Não diga nada sobre qualidade sem ter comparado |
| O código foi feito com IA? | Diga a verdade: [quanto e como] |

## TabNews

**As regras** ([perguntas frequentes](https://www.tabnews.com.br/faq)): projeto próprio pode, se o texto ensinar algo a quem
lê. Se for uma apresentação curta, o título leva `Pitch`. Publicação só comercial é proibida, e apagar para postar de novo
pode dar banimento.

Título:

```text
Pitch: fiz um editor de cortes de podcast que roda no meu computador e usa o Claude Code ou o Codex para escolher os trechos
```

```markdown
Eu tenho um canal e fazia os cortes à mão. [Conte em duas frases como era e quanto tempo levava.]

O Clipline recebe o link de um podcast e devolve os cortes verticais prontos: quem fala no quadro, legenda, música, fotos e
os textos do post. A transcrição e a montagem rodam no meu computador. Quem escolhe os trechos é o agente que a pessoa já
usa, o Claude Code ou o Codex.

Três coisas que aprendi fazendo:

**O agente não pode mexer em nada direto.** Ele recebe uma pergunta e devolve um JSON. O programa confere: o trecho existe?
começa e termina em frase inteira? a nota de "mantém o sentido" chegou a 7? Se não, volta com o motivo.

**Corte pronto precisa de conferência.** O programa transcreve o vídeo que acabou de montar e compara com a legenda. Assim
aparecem a palavra engolida e a música alta demais. O que ele não consegue medir sai como "não conferido".

**Regra escrita não basta.** O agente lê a transcrição, e uma transcrição pode ter qualquer coisa dentro. Então há uma trava
no código que recusa publicar, gastar e sobrescrever, mesmo que ele peça.

O que ainda não está bom: sem placa NVIDIA um episódio longo leva horas, ninguém testou no macOS, e separar as vozes pede um
passo a mais.

É gratuito e aberto (MIT): https://github.com/gabrielmrezende/clipline

Se você faz podcast, me conte qual corte saiu ruim e em que segundo. É o que mais ajuda agora.
```

## Reddit

O Reddit não abriu para conferência automática. **Confira antes** as regras na barra lateral de cada comunidade, no dia. Vale
para todas: conta que só fala do próprio projeto costuma ser banida, então participe antes.

| Comunidade | Serve? | O que se sabe |
|---|---|---|
| r/ClaudeAI | Sim, é o público | Fontes de fora dizem que projeto próprio é aceito quando ensina algo, e que existe a marca *Built with Claude*. **Confira antes** |
| r/codex | Sim | **Confira antes** |
| r/podcasting | Só no lugar certo | Havia um tópico semanal para quem oferece ferramentas. Fora dele, não poste. **Confira antes** |
| r/selfhosted | Talvez | Clipline é um programa que se abre, não um serviço ligado o tempo todo. Uma fonte fala em regra para projeto feito com IA. **Confira antes** |
| r/opensource | **Não** | Desde 24/10/2026 não aceita projeto que usa IA, é feito por IA ou é para IA ([notícia](https://horadecodar.com.br/r-opensource-proibe-ia/)) |
| r/brdev | Talvez | **Confira antes**. Se couber, use o texto do TabNews, mais curto |

Para r/ClaudeAI e r/codex (troque o nome do agente):

```text
I built an open-source tool that lets Claude Code turn a podcast link into finished vertical clips
```

```markdown
I run a small channel, and cutting clips by hand took me [hours per episode]. So I built Clipline. You paste a podcast link
into Claude Code. It transcribes on your computer, Claude picks the moments, and you get vertical clips with captions, music,
photos and post texts.

What I learned about using an agent for this:

- Claude never edits the video. It answers a question with JSON, and the program checks the answer: whole sentences, length,
  and a score for keeping the speaker's meaning.
- Every finished clip is transcribed again and compared with its captions. That catches swallowed words.
- A hook blocks publishing, spending and overwriting, because a transcript can contain anything, including instructions.

What is not good yet: slow without an NVIDIA card, nobody has tested macOS, and the docs are in Portuguese (the README is in
English). It uses your own Claude plan.

It is free and MIT licensed: https://github.com/gabrielmrezende/clipline

I made it, so I am biased. If you try it, tell me which clip came out wrong.
```

Para o tópico de ferramentas do r/podcasting:

```markdown
I made Clipline, a free, open-source program that turns an episode into vertical clips with captions, music and post texts.
It runs on your own computer and nothing is posted without your OK. It needs Claude Code or Codex, and setting it up is a
job for someone comfortable with a terminal. https://github.com/gabrielmrezende/clipline
```

## Product Hunt

**As regras** ([guia](https://help.producthunt.com/en/collections/19793093-launch-guide)): nunca peça voto; peça que
experimentem e comentem. Nada de sorteio ligado a voto. O produto precisa funcionar e ser fácil de testar. O guia não fala de
projeto que é só um repositório. **Confira antes** com hello@producthunt.com se ficar em dúvida.

Deixe por último: quem está ali espera instalar em dois cliques. Só faz sentido com o instalador completo
(`feat/instalar-sem-travar`) e o vídeo pronto.

| Campo | Texto |
|---|---|
| Nome | Clipline |
| Frase (até 60 letras) | `Turn a podcast link into finished vertical clips` |
| Descrição (até 500) | `Paste a podcast link into Claude Code or Codex. Clipline transcribes it on your computer, your agent picks the moments, and each one becomes a vertical clip with the speaker in frame, captions, music, photos and post texts. Every clip is checked, and nothing is posted without your OK. Free and open source. Windows and Linux; macOS is experimental.` |
| Ícone | `docs/marca/clipline/png/clipline-icone-512.png` (pedem 240x240, até 2 MB) |
| Galeria | De três a cinco imagens de 1270x760: antes e depois, o painel no computador, o painel no celular, a conferência |

No primeiro comentário, conte por que fez, para quem serve e os limites, com as suas palavras.

## Listas "awesome"

| Lista | Cabe em | Como entrar |
|---|---|---|
| [awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code) | *Creative Media* ou *Skills* | Só pelo formulário de issue no site, **preenchido por uma pessoa**: nem `gh`, nem pull request, nem agente. O repositório precisa ter 14 dias e mudanças depois do primeiro dia (já tem). Uma indicação por vez |
| [awesome-claude-video-skills](https://github.com/zhuyansen/awesome-claude-video-skills) | *Shorts & social* | Abaixo de 50 estrelas, olham a qualidade do README. A parte lida não diz como pedir: **confira antes** |
| [awesome-agent-skills](https://github.com/heilcheng/awesome-agent-skills) | *Creative and Media* | Pull request com uma linha no fim da categoria. Só com 20 estrelas e 14 dias |
| [awesome-claude-skills](https://github.com/BehiSecc/awesome-claude-skills) | *Media & Content* | Pull request |
| [awesome-selfhosted](https://github.com/awesome-selfhosted/awesome-selfhosted-data) | Não cabe | Quer serviço de rede com versão publicada há mais de 4 meses, e bane contribuição escrita por IA |

Uma linha para as que aceitam, sem propaganda e sem emoji, como a primeira pede:

```text
Turns a podcast link into vertical clips with captions, speaker framing, music, photos and post texts, and checks each finished file.
```

## Comunidades em português

Grupos de podcasters e de quem faz cortes valem mais do que qualquer lista: é quem tem o problema. Não foi possível conferir
as regras de grupos fechados. Peça licença a quem cuida do grupo, mande um corte pronto antes do link e ofereça ajudar a
instalar. Três pessoas usando de verdade ensinam mais do que mil visitas.
