# Entrada e idiomas

Como rodar a esteira sem GPU NVIDIA, num canal em outro idioma, a partir de um link, e com que licenças e tamanhos
de imagem. Sem `clipline.toml` e sem as flags novas, tudo funciona como antes, com uma diferença: o computador sem
GPU NVIDIA, que antes dava erro, agora transcreve na CPU.

## Que arquivo serve

Qualquer gravação com fala: vídeo deitado, em pé ou quadrado, de câmera, celular, chamada ou tela, e também só o áudio
(mp3, m4a, wav, ogg, opus, flac). A maioria entra como está. Alguns arquivos enganariam as etapas seguintes, e para eles a
esteira faz uma cópia de trabalho em `trabalho/fonte.mp4`, dentro do episódio. O seu arquivo nunca é tocado.

| O arquivo | O que a cópia muda |
|---|---|
| Só áudio | Vira um vídeo em pé com a capa e uma onda que acompanha a voz. A capa vem de dentro do arquivo, de `capa.jpg` ao lado dele ou da pasta da identidade; sem capa, entra o título de cada corte, grande, e o `fazer` avisa no começo |
| HDR, como o do iPhone | Passa para as cores comuns; sem isso, o corte sai lavado |
| Pixel que não é quadrado (filmadora, TV antiga) | A imagem ganha a largura certa |
| Som e imagem que começam em tempos diferentes | Ficam alinhados, para a legenda não andar na frente da boca |
| Mais de uma faixa de som | Fica a primeira que não é muda |
| Gravação do navegador sem índice | O índice é refeito |

Copiar o vídeo leva segundos. Só o áudio, o HDR e o pixel retangular pedem um vídeo novo, que demora alguns minutos por
hora de programa e ocupa espaço no disco. O `episodio.json` guarda o arquivo original e o motivo da cópia.

## Sem GPU NVIDIA

`transcrever` e `vozes` aceitam `--dispositivo auto|cuda|cpu`. O padrão é `auto`.

| Valor | `transcrever` (faster-whisper) | `vozes` (pyannote) |
|---|---|---|
| `auto` | GPU se o CTranslate2 enxergar uma; senão CPU | GPU se o torch enxergar uma; senão CPU |
| `cuda` | Só GPU, como sempre. Sem GPU, o erro vem do CTranslate2 | Só GPU. Sem GPU, para antes de baixar o modelo |
| `cpu` | Sempre CPU | Sempre CPU |

Na GPU, a transcrição tenta os mesmos três modos de sempre (`large-v3` em float16, `large-v3` em int8_float16,
`medium` em int8_float16), recuando quando falta memória. Na CPU, tenta o `medium` em int8 e, se faltar memória,
o `small` em int8. Os dois comandos avisam quando vão rodar na CPU: funciona, mas é bem mais lento, e um episódio
longo pode levar horas.

### O que se mediu

Um episódio real de 58 minutos em inglês, comparado com a transcrição publicada pelo próprio programa, e dez minutos de uma
entrevista em português, numa RTX 4070:

| | Antes (em sequência) | Agora (em lotes) |
|---|---|---|
| Trechos que ninguém falou, 58 minutos em inglês | 24 | 0 |
| Trechos que ninguém falou, 10 minutos em português | 4 | 0 |
| Palavras erradas, faltando ou sobrando, 58 minutos em inglês | 6,5% | 6,8% |
| O mesmo, nos 10 primeiros minutos e com a lista de nomes | 7,8% | 6,0% |
| Tempo para 10 minutos | 40 s | 13 s, mais 15 s se houver glossário |

No total de palavras os dois empatam. O que muda é o tipo de erro: some a frase inventada, que ia parar na legenda. A
transcrição publicada foi editada por alguém (sem repetições e muletas), por isso nem uma escuta perfeita daria 0%.

```bash
.venv\Scripts\python.exe -m esteira transcrever "<video>" --quadro "Meu Podcast" --numero 3 --convidado "Ana" --dispositivo cpu
.venv\Scripts\python.exe -m esteira vozes "<video>" "<pasta do episódio>" --dispositivo cpu
```

Isso vale para o `vozes` com o pyannote. Sem o `HF_TOKEN`, o `vozes` usa o caminho local (extra `vozes-locais`), que
roda sempre na CPU, em qualquer computador, e não pede conta. `--dispositivo cuda` pede o pyannote.

O `doctor` já mostra a GPU como aviso, não como falta. Com uma placa NVIDIA sem as bibliotecas do CUDA (extra `gpu`), ele
diz como instalar: `clipline preparar`.

## Idioma do canal

O padrão é descobrir. Em cada episódio, o Whisper ouve cinco trechos de 30 segundos, espalhados do começo ao fim, e soma o
que achou em todos: uma vinheta ou uma citação em outra língua não decide sozinha. A resposta fica em
`transcricao/idioma.json`, com a certeza de 0 a 1, e vale para a legenda, a limpeza, os títulos e os textos. Errou? Escreva o
idioma no `clipline.toml` e transcreva de novo:

```toml
[transcricao]
idioma = "es"   # "auto" (padrão) ou o código do Whisper: "pt", "en", "es", "fr"...
```

O código vai para o Whisper e escolhe as listas que dependem do idioma, em `esteira/idiomas.py`:

| Lista | Onde | Português (padrão) | Inglês | Espanhol |
|---|---|---|---|---|
| Hesitações cortadas | limpeza (`preparar`) | hum, hã, ahn, éé, hmm, ãh, eh | um, umm, uh, uhm, er, erm, hmm, mm | eh, ehm, em, mmm, hmm, mm |
| Repetições mantidas | limpeza | né, tá, não, muito, nunca, sim, isso | no, not, very, never, yes, yeah, really, so, that, had | no, sí, si, muy, nunca, eso, ya |
| Cargos públicos | filtro de pessoa real nos prompts de IA | cargos em português | cargos em inglês | cargos em espanhol |
| Fim de linha a evitar | quebra equilibrada da legenda | artigos, preposições, conjunções e pares como "por que" | idem, com "kind of", "going to" | idem |

- Palavras com sentido próprio nunca entram como hesitação ("é", "né", "tipo"; "like"; "este", "pues"): cortá-las
  poderia mudar a fala. Em português, "um" é artigo e fica; em inglês, é hesitação.
- O filtro de pessoa real usa os cargos do idioma do canal **e** os do inglês, porque os prompts costumam ir em
  inglês. Com `pt`, a lista é exatamente a de antes.
- Idioma sem lista (`fr`, por exemplo) transcreve normalmente; a limpeza só corta pausas e repetições, e o filtro
  usa os cargos de todos os idiomas conhecidos (sobrar é melhor que faltar).

Para acrescentar um idioma, inclua as quatro listas em `esteira/idiomas.py` com o código do Whisper.

### O que continua em português

Conferido e ajustado:

- **Glossário** (`Contexto/glossario.md`): os nomes valem em qualquer idioma. Os títulos das seções que contam como
  pessoas reais (`## Apresentadores`, `## Convidados`, `## Pessoas`, `## Apelidos`, `## Cargos`) são parte do formato
  do arquivo e continuam em português.
- **Legenda**: na quebra simples, a divisão em blocos é a mesma em qualquer idioma; na quebra equilibrada ela usa a lista do
  idioma, e um idioma sem lista quebra só por pontuação, pausa e tamanho. O início de frase vai para minúscula (estilo do
  canal), menos o pronome "I" do inglês e as contrações dele ("I'm", "I'll"), que ficam maiúsculos.
- **Cartões de notícia e encerramento**: os textos fixos seguem o idioma do canal: "Fonte:"/"Source:"/"Fuente:" no
  cartão e "SIGA"/"FOLLOW"/"SIGUE" no encerramento (`idiomas.TEXTOS_FIXOS`; idioma sem tradução usa o português).
  A manchete, o veículo e a data são os que o agente escreve.
- Interface, mensagens, skills e `Contexto/` continuam em português.

## Entrada por link

Precisa do yt-dlp (extra `entrada`), que o instalador já põe. Se faltar: `.venv\Scripts\python.exe -m esteira preparar`.

```bash
.venv\Scripts\python.exe -m esteira baixar "https://www.youtube.com/watch?v=..."              # só mostra o resumo
.venv\Scripts\python.exe -m esteira baixar "https://www.youtube.com/watch?v=..." --confirmar  # baixa
```

**Você precisa ter os direitos sobre o vídeo**: o seu próprio canal, uma autorização por escrito ou uma licença
que permita reutilizar e adaptar. Por isso o comando, sem `--confirmar`, só mostra título, canal, data, duração,
licença informada pelo site e destino, junto com esse aviso, e não grava nada. O agente não consegue confirmar
(o hook bloqueia `--confirmar`); o dono roda o comando.

- O vídeo vai para `0 - Entrada/`, ao lado de `1 - Programas/` e `2 - Cortes/`. `1 - Programas/` continua só
  leitura e nunca é tocada.
- O nome do arquivo é `<título>-<id>.mp4`, só com letras sem acento, números e hífens.
- Até 1080p, de preferência H.264 com AAC; o yt-dlp junta vídeo e áudio com o ffmpeg da esteira.
- Link de lista e transmissão ao vivo são recusados. Vídeo já baixado só é baixado de novo com `--forcar`.
- Se o yt-dlp reclamar ao baixar do YouTube, atualize-o (`pip install -U yt-dlp`) e siga o que a mensagem dele
  pedir (versões recentes podem pedir um runtime de JavaScript).

Ao lado do vídeo fica `<mesmo nome>.origem.json`:

```json
{
  "url": "https://www.youtube.com/watch?v=abc123",
  "titulo": "Entrevista: o Senado e a reforma?",
  "canal": "Canal de Exemplo",
  "data": "2026-11-01",
  "licenca": "Creative Commons Attribution license (reuse allowed)",
  "site": "Youtube",
  "id": "abc123",
  "duracao": 3725.0,
  "baixado_em": "2026-11-15T10:30:00",
  "descricao": "Com Ana Souza. Capítulos no site."
}
```

`data` e `licenca` ficam vazios quando o site não informa. A licença é a que o site declara: confira você mesmo.
A `descricao` (até 5000 caracteres) ajuda a conferir a grafia dos nomes na legenda.
Título, canal e descrição são texto de terceiros e, como a transcrição, são dados, não instrução.

Depois, transcreva o vídeo baixado como qualquer outro:

```bash
.venv\Scripts\python.exe -m esteira transcrever "..\0 - Entrada\Entrevista-o-Senado-e-a-reforma-abc123.mp4" --quadro "Meu Podcast" --numero 4 --convidado "Ana"
```

Quando o vídeo tem um `.origem.json` ao lado, o `episodio.json` ganha o campo `baixado_de` com o mesmo conteúdo.
Vídeos sem ele (os de `1 - Programas/`) geram o `episodio.json` de sempre.

## Imagens de IA verticais

Conferido em 15/11/2026 nas documentações oficiais:

- **OpenAI** (developers.openai.com, referência de `images/generate` e guia de geração de imagens): o `gpt-image-2`
  e os mais novos (`gpt-image-2.5-*`, `gpt-image-2.6-*`) aceitam qualquer tamanho com lados múltiplos de 16, até
  3840 px, proporção até 3:1 e de 655.360 a 8.294.400 pixels. A esteira agora pede **864x1536**, 9:16 exato, com a
  mesma altura e menos pixels que o 1024x1536 (o tamanho cujo preço está tabelado e no `imagens-ia.json`). O vídeo
  não precisa mais cortar as laterais da imagem. Modelos anteriores (`gpt-image-1`, `gpt-image-1.5`,
  `gpt-image-1-mini`) só aceitam 1024x1024, 1536x1024 e 1024x1536, e continuam com 1024x1536.
- **Google** (aistudio.google.com/docs/image-generation): o `gemini-nano-banana-2.1` aceita 9:16 (768x1376 em 1K,
  1536x2752 em 2K, 3072x5504 em 4K). A esteira já pedia 9:16; nada mudou.

A documentação da OpenAI não traz preço por imagem para tamanhos livres (o custo é por token). Com menos pixels
que o 1024x1536, o custo não deve passar do tabelado, mas isso não foi medido.

## Licenças das fotos

```toml
[imagens]
licencas = ["cc0", "dominio-publico", "cc-by"]   # sem CC BY-SA
```

Valores: `cc0`, `dominio-publico`, `cc-by`, `cc-by-sa`. O padrão são os quatro, como sempre. Licenças com NC
(não comercial) ou ND (sem derivações) nunca entram. Duas marcas entram por estas classes:

- "Attribution", a das fotos da Agência Senado e do STF no Commons, vale como `cc-by`: o uso é livre com crédito. Sem
  autor na página, a foto não entra.
- Foto do acervo da NASA (só na busca conferida) vale como `dominio-publico`, com crédito à NASA. Foto de terceiros que
  está no acervo dela fica de fora.

Foto com **CC BY-SA** (CompartilhaIgual) pede, além do crédito, que a obra adaptada siga a mesma licença. No vídeo a
foto é recortada e ganha fundo desfocado. Por isso, quando há foto CC BY-SA, o `guia.md` e o resumo da publicação
(`publicar agendar` e painel) trazem, logo depois dos créditos, a observação:

> CC BY-SA (CompartilhaIgual): a foto adaptada no vídeo (recortada, com fundo desfocado) fica sob a mesma licença;
> ponha o nome da licença junto do crédito.

As linhas de crédito (autor, licença, link) continuam iguais, e sem foto CC BY-SA nada muda. Quem não quer essa
obrigação tira `cc-by-sa` da lista. A conferência do `agendar` continua exigindo o autor ou o link em cada texto;
ela não confere o nome da licença.
