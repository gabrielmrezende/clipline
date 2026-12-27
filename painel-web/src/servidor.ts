import { lerIdioma } from "./textos";

type Troca = string | ((partes: string[]) => string);

/** "0:03.2 a 0:05.1 e mais 2" vira "0:03.2 to 0:05.1 and 2 more". */
const trechos = (t: string) => t.replace(/ e mais (\d+)$/, " and $1 more").replace(/ a (?=\d)/g, " to ");
const redes = (t: string) => t.replace(/ e ao? /g, " and ").replace(/ e /g, " and ");

const dataLonga = (data: string) =>
  new Date(`${data}Z`).toLocaleString("en", { dateStyle: "full", timeStyle: "short", timeZone: "UTC" });

/**
 * As frases que a esteira escreve em português e as telas mostram como vieram, com a tradução de cada uma.
 * O `tests/dados_servidor.json` tem um exemplo de cada: o servidor.test.ts confere que todos têm tradução, e o pytest, que
 * o código do servidor ainda escreve assim. O que não está aqui aparece em português.
 */
export const FRASES: [RegExp, Troca][] = [
  // --- o andamento
  [/^Entendendo o pedido$/, "Reading your request"],
  [/^Conferindo o corte$/, "Checking the clip"],
  [/^Separando os quadros da capa$/, "Picking out cover frames"],
  [/^Mudando os textos$/, "Changing the texts"],
  [/^Mudando as imagens$/, "Changing the images"],
  [/^Mudando a aparência$/, "Changing the look"],
  [/^Mudando o começo e o fim$/, "Changing the start and the end"],
  [/^Mudando as frases$/, "Changing the sentences"],
  [/^Trocando a música$/, "Changing the music"],
  [/^Montando o corte(?: de novo)?…?$/, "Putting the clip together"],
  [/^Montando com o novo enquadramento$/, "Putting it together with the new framing"],
  [/^Preparando o trecho novo…$/, "Preparing the new section"],
  [/^Enquadrando para o formato novo$/, "Framing it for the new format"],
  [/^Procurando os melhores quadros…$/, "Looking for the best frames"],
  [/^Baixando (\d+) de (\d+)…$/, "Downloading $1 of $2"],

  // --- o formato do vídeo
  [/^em pé, para Shorts, Reels e TikTok$/, "vertical, for Shorts, Reels and TikTok"],
  [/^deitado, para o YouTube de sempre$/, "widescreen, for regular YouTube videos"],
  [/^quadrado, para o feed$/, "square, for the feed"],
  [/^quase em pé, para o feed do Instagram$/, "almost vertical, for the Instagram feed"],
  [/^O formato (\S+) vale para os cortes novos\. [\s\S]+$/, "The $1 format applies to the new clips. The ones you already have stay as they are."],
  [/^o enquadramento que você tinha ajustado foi refeito para o formato novo: .+$/, "the framing you had adjusted was redone for the new format: check the scenes"],
  [/^Não deu para reenquadrar: a cena (\d+) mostra a imagem inteira e não tem janela para mover\.$/, "Scene $1 shows the whole picture, so there is nothing to move."],

  // --- o que um pedido respondeu
  [/^Tirei “(.+)”\. A fala ficou assim: “(.*)”$/, "I took out “$1”. It now sounds like this: “$2”"],
  [/^Voltou ao corte: “(.+)”$/, "Back in the clip: “$1”"],
  [/^Este corte já está sendo montado\. Espere terminar\.$/, "This clip is already being put together. Wait for it to finish."],
  [/^Este corte está sendo montado\. Espere terminar para baixar\.$/, "This clip is being put together. Wait for it to finish, then download."],
  [/^Este episódio (?:já )?está sendo feito(?: agora)?\.(?: Espere terminar\.)?$/, "This episode is being worked on. Wait for it to finish."],
  [/^Este vídeo já está sendo feito em outra janela\. Espere terminar\.$/, "Another window is already working on this video. Wait for it to finish."],
  [/^Este episódio ainda não tem cortes\.$/, "This episode has no clips yet."],
  [/^Traduzindo o corte (\d+) de (\d+)…$/, "Translating clip $1 of $2"],
  [/^Corte (\d+): montando com a legenda em .+$/, "Clip $1: putting it together with the translated captions"],
  [/^Para traduzir, instale .+$/, "To translate, install Claude Code or Codex on this computer and sign in."],
  [/^Nenhum corte deste episódio tem vídeo para traduzir\.$/, "No clip from this episode has a video to translate."],
  [/^Já há uma tradução em andamento\. Espere terminar\.$/, "A translation is already being made. Wait for it to finish."],
  [/^Esta tradução está sendo feita\. .+$/, "This translation is being made. Wait for it to finish, then download."],
  [/^O episódio já está neste idioma\.$/, "The episode is already in this language."],
  [/^corte (\d+): ([\s\S]+)$/, ([n, resto]) => `clip ${n}: ${doServidor(resto)}`],
  [/^não deu para traduzir \((.+)\)$/, ([porque]) => `it couldn't be translated (${doServidor(porque)})`],
  [/^sem legenda, nada a traduzir$/, "no captions, nothing to translate"],
  [/^ouça o trecho “(.+)”: a transcrição parece errada, e a tradução seguiu o sentido \(“(.+)”\)$/, "listen to “$1”: the transcript looks wrong, and the translation followed the meaning (“$2”)"],
  [/^confira a frase “(.+)”: tem uma negação, e a tradução não \(“(.+)”\)$/, "check the sentence “$1”: it has a negative, and the translation doesn't (“$2”)"],
  [/^Um corte deste episódio está sendo montado\. Espere terminar\.$/, "A clip from this episode is being put together. Wait for it to finish."],
  [/^Foram pedidos (\d+) cortes a mais e entraram (\d+): .+$/, "You asked for $1 more clips and $2 came in: the other moments weren't good enough."],
  [/^Não há mais trecho bom neste episódio: ([\s\S]+)$/, "There is no other good moment in this episode: $1"],
  [/^Este corte está sem música\.$/, "This clip has no music."],
  [/^A música já está no volume mais baixo\.$/, "The music is already at its lowest volume."],
  [/^Este corte ainda não tem um gancho\. .+$/, "This clip has no hook yet. Write: change the hook to \"your sentence\"."],
  [/^Escreva o que mudar ou escolha um dos botões\.$/, "Write what to change or pick one of the buttons."],
  [/^Toque numa frase primeiro\.$/, "Tap a sentence first."],
  [/^Esta frase não está mais no corte\. Abra a página de novo\.$/, "This sentence is no longer in the clip. Reload the page."],
  [/^Não tirei “(.+)”: ([\s\S]+)\.$/, ([frase, porque]) => `I didn't take out “${frase}”: ${doServidor(porque)}.`],
  [/^nada para mudar$/, "there is nothing to change"],
  [/^este corte está sem música: peça uma pelo clima$/, "this clip has no music: ask for one by mood"],
  [/^não há outra música baixada para o clima (.+)$/, "there is no other downloaded music for the mood $1"],
  [/^O vídeo do episódio não está mais neste computador, .+$/, "The episode video is no longer on this computer, and the framing can't be changed without it."],
  [/^O enquadramento mudou desde que você abriu\. .+$/, "The framing changed since you opened it. Reload the page."],
  [/^O pedidos\.json mudou desde que você abriu\.$/, "The images changed since you opened this. Try again."],
  [/^Já há um pedido de fotos em andamento para este corte\.$/, "The photos for this clip are already being downloaded."],
  [/^Espere o download das fotos terminar\.$/, "Wait for the photos to finish downloading."],
  [/^Para pedir com as suas palavras, .+$/, "To ask in your own words, install Claude Code or Codex on this computer and sign in. The ready-made buttons work without it."],
  [/^Não consegui ler (?:um quadro do vídeo|o episódio|o enquadramento deste corte|as frases deste corte): .+$/, "I couldn't read this clip's files. Open the panel again."],
  [/^Não consegui desenhar a aparência deste corte: .+$/, "I couldn't draw this clip's samples."],
  [/^Não deu para reenquadrar: o enquadramento já está assim\.$/, "The framing is already like that."],
  [/^não separei quadros para a capa: .+$/, "I couldn't pick out cover frames."],
  [/^Cole o link do vídeo, começando com https:\/\/, ou escolha um vídeo da lista\.$/, "Paste the video link, starting with https://, or choose a video from the list."],
  [/^Cole um link só, sem espaços\.$/, "Paste just one link, with no spaces."],
  [/^Confirme que o vídeo é seu ou que você pode usá-lo\.$/, "Confirm that the video is yours or that you may use it."],
  [/^Outra publicação em andamento[;.] [Tt]ente em alguns minutos\.$/, "Another post is being sent. Try again in a few minutes."],
  [/^duração fora de (\S+) a (\S+) segundos$/i, "it would last less than $1 or more than $2 seconds"],
  [/^o corte já está assim$/, "the clip is already like that"],
  [/^corte ainda não preparado$/, "clip not prepared yet"],
  [/^o corte ainda não tem vídeo$/, "the clip has no video yet"],
  [/^nenhum quadro deste vídeo serve de capa$/, "no frame of this video works as a cover"],
  [/^as capas são de outra versão do vídeo; gere de novo$/, "these covers are from another version of the video; pick them out again"],
  [/^não consegui ler as imagens de .+$/, "I couldn't read the video"],
  [/^sem cortes aprovados$/, "no clips yet"],
  [/^corte não montado$/, "the clip has no video yet"],
  [/^o painel foi fechado (?:antes de montar este|no meio deste) pedido$/, "the panel was closed before this was done"],
  [/^cancelado no meio: .+$/, "canceled halfway: what was already done was kept"],
  [/^O cancelamento chegou depois do último passo: .+$/, "It was canceled after the last step, so it finished anyway."],
  [/^Não consegui falar com o painel\. Ele ainda está aberto\?$/, "I couldn't reach the panel. Is it still open?"],
  [/^Erro (\d+)\.$/, "Error $1."],
  [/^Falta preparar o computador/, "This computer still needs to be set up. Run: clipline doctor"],

  [/^não consegui ler o vídeo do corte$/, "I couldn't read the clip's video"],
  [/^Não deu para escolher: ([\s\S]+)\.$/, ([porque]) => `I couldn't choose it: ${doServidor(porque)}.`],
  [/^a capa (\d+) não existe$/, "cover $1 doesn't exist"],
  [/^Os quadros deste corte já estão sendo separados\.$/, "The frames of this clip are already being picked out."],
  [/^Muitas tentativas\. Tente de novo em (\d+) s\.$/, "Too many tries. Try again in $1 s."],
  [/^Este vídeo já está na fila\.$/, "This video is already in the queue."],
  [/^O painel fechou antes de terminar\. .+$/, "The panel closed before it finished. What was ready is saved."],
  [/^Você parou aqui\. .+$/, "You stopped here. What was ready is saved."],
  [/^O trabalho parou sem (?:resposta\.|explicar o motivo\. .+)$/, "The work stopped without saying why. Click Continue to go on from here."],
  [/^Este painel mostra outra pasta de cortes\. .+$/, "This panel shows another folder of clips. To make new clips, open the panel without --cortes."],
  [/^a montagem parou(?: sem resposta| \(.*\))$/, "it stopped before it was done"],

  // --- as imagens
  [/^Não consegui ler o glossário .+$/, "I couldn't read the glossary (Contexto/glossario.md): nothing was approved or generated."],
  [/^Nenhum corte com momentos de imagem\.$/, "No clip has moments for images."],
  [/^Nenhuma imagem aprovada para gerar\.$/, "There is no approved image to generate."],
  [/^Já há um pedido de imagens em andamento para este corte\.$/, "The images for this clip are already being made."],
  [/^Essa imagem não está pronta para este momento\.$/, "That image isn't ready for this moment."],
  [/^Só momentos de foto buscam no Wikimedia\.$/, "Only photo moments search Wikimedia."],
  [/^Só momentos de IA têm aprovação\.$/, "Only AI moments need approval."],
  [/^Notícia não troca de tipo pelo painel\.$/, "News can't change type here."],
  [/^No máximo (\d+) escolhas\.$/, "$1 choices at most."],
  [/^Escreva o prompt antes de aprovar\.$/, "Write the prompt before approving it."],
  [/^Escreva o que buscar\.$/, "Write what to look for."],
  [/^Cita pessoa real \((.+)\): não pode gerar$/, "It names a real person ($1): it can't be generated"],
  [/^Não consegui buscar no Wikimedia: .+$/, "I couldn't search Wikimedia. Try again."],
  [/^Provedor indisponível: .+$/, "The image service isn't available."],
  [/^Configuração de imagens inválida: confira o preço\.$/, "Check the price: it isn't valid."],

  // --- programar
  [/^O mesmo corte aparece duas vezes\.$/, "The same clip shows up twice."],
  [/^Há cortes que ainda não dá para programar\.$/, "Some clips can't be scheduled yet."],
  [/^(\d+) de (\d+) programados$/, "$1 of $2 scheduled"],
  [/^Já há um agendamento destes cortes em andamento\.$/, "These clips are already being scheduled."],
  [/^Fuso do canal: .+$/, "The channel's time zone isn't valid. Check it in clipline.toml."],

  // --- por que uma frase não pode sair
  [/^ela tem “(.+)”, e sem ela a fala pode mudar de sentido$/, "it has “$1”, and without it the meaning can change"],
  [/^ela é a pergunta que “(.*)” responde: .+$/, "it is the question that “$1” answers, and the answer would point to something else"],
  [/^ela responde a “(.*)”: .+$/, "it answers “$1”, which would be left without an answer. Take out both or neither"],
  [/^é tudo o que se ouve no corte$/, "it is all you hear in the clip"],
  [/^é só um pedaço de .+Dá para tirar a frase inteira$/, "it is only part of a sentence. You can take out the whole sentence"],

  // --- o que a conferência achou
  [/^o vídeo saiu em (\S+) a (\S+) quadros por segundo; o certo é (\S+) a (\S+)$/, "the video came out at $1, $2 frames per second; it should be $3, $4"],
  [/^o vídeo saiu sem som$/, "the video has no sound"],
  [/^o vídeo tem (\S+) s e a fala, (\S+) s: o fim foi cortado$/, "the video is $1 s and the speech is $2 s: the end was cut off"],
  [/^com (\S+) s, passa do limite de (\S+) s dos Shorts$/, "at $1 s, it is over the $2 s limit for Shorts"],
  [/^o corte está mudo$/, "the clip is silent"],
  [/^a voz está baixa demais \((\S+) LUFS; o alvo é (\S+)\)$/, "the voice is too quiet ($1 LUFS; the target is $2)"],
  [/^a voz está alta demais \((\S+) LUFS; o alvo é (\S+)\)$/, "the voice is too loud ($1 LUFS; the target is $2)"],
  [/^o som estoura \(pico de (\S+) dBTP\)$/, "the sound clips (peak at $1 dBTP)"],
  [/^o som está perto de estourar \(pico de (\S+) dBTP\)$/, "the sound is close to clipping (peak at $1 dBTP)"],
  [/^a voz varia muito de volume \((\S+) LU\): .+$/, "the voice volume changes a lot ($1 LU): quiet parts get lost on a phone"],
  [/^tela preta em (.+)$/, ([t]) => `black screen at ${trechos(t)}`],
  [/^imagem parada em (.+)$/, ([t]) => `frozen picture at ${trechos(t)}`],
  [/^nada se mexe em (.+)$/, ([t]) => `nothing moves at ${trechos(t)}`],
  [/^há rosto em só (\S+) do vídeo$/, "there is a face in only $1 of the video"],
  [/^o rosto sai pela borda em (\S+) do vídeo$/, "the face goes past the edge in $1 of the video"],
  [/^não dá para saber quem fala neste corte$/, "I can't tell who is speaking in this clip"],
  [/^quem fala está na tela em só (\S+) da fala(?:: (.+))?$/, ([p, t]) => `the speaker is on screen for only ${p} of the speech${t ? `: ${trechos(t)}` : ""}`],
  [/^há rosto cortado pela borda em (\S+) do vídeo: (.+)$/, ([p, t]) => `a face is cut by the edge in ${p} of the video: ${trechos(t)}`],
  [/^a imagem corre atrás da pessoa rápido demais em (\S+)$/, "the picture chases the person too fast at $1"],
  [/^o rosto está borrado em (\S+): .+$/, "the face is blurry at $1: the episode doesn't have enough detail for this size"],
  [/^o corte está sem legenda$/, "the clip has no captions"],
  [/^a legenda encosta na borda em (\S+): "(.+)"$/, "the caption touches the edge at $1: \"$2\""],
  [/^a legenda passa da área livre em (\S+): "(.+)"$/, "the caption goes past the safe area at $1: \"$2\""],
  [/^a legenda passa por cima do rosto em (\d+) momentos, o primeiro em (\S+)$/, "the caption covers the face $1 times, first at $2"],
  [/^a legenda vai até a altura (\d+), perto demais da borda de baixo .+$/, "the caption goes down to $1, too close to the bottom edge"],
  [/^a legenda fica perto demais da borda de baixo$/, "the caption is too close to the bottom edge"],
  [/^a legenda fica perto demais da borda de cima$/, "the caption is too close to the top edge"],
  [/^a legenda vai até a altura .+$/, "the caption goes low enough for the apps to cover it with the post's name and text"],
  [/^a legenda começa na altura .+$/, "the caption starts high enough to sit under the apps' tabs"],
  [/^não há fala no trecho escolhido$/, "there is no speech in the chosen section"],
  [/^o começo parte a palavra "(.+)"$/, "the start cuts the word \"$1\""],
  [/^o fim parte a palavra "(.+)"$/, "the end cuts the word \"$1\""],
  [/^começa no meio de uma frase: "(.+)"$/, "it starts in the middle of a sentence: \"$1\""],
  [/^termina no meio de uma frase: "(.+)"$/, "it ends in the middle of a sentence: \"$1\""],
  [/^não se ouve "(.+)" em (\S+)$/, "you can't hear \"$1\" at $2"],
  [/^(\S+) do que se ouve não bate com a legenda$/, "$1 of what you hear doesn't match the captions"],
  [/^a fala só começa em (\S+) s$/, "nobody speaks until $1 s"],
  [/^só (\d+) palavras nos (\S+) primeiros segundos$/, "only $1 words in the first $2 seconds"],
  [/^começa com "(.+)", que não prende ninguém$/, "it starts with \"$1\", which doesn't hook anyone"],
  [/^pausa de (\S+) s \((.+)\)$/, ([s, t]) => `${s} s pause (${trechos(t)})`],
  [/^(\S+) s sem trocar de plano nem mostrar imagem, a partir de (\S+)$/, "$1 s with no change of shot and no image, from $2 on"],
  [/^a foto (\S+) está sem origem ou licença$/, "the photo $1 has no source or license"],
  [/^o texto do post está sem o crédito da música$/, "the post text is missing the music credit"],
  [/^a transcrição ficou na dúvida em: ([\s\S]+)\. Ouça e confira a legenda$/, "the transcript wasn't sure about: $1. Listen and check the captions"],
  [/^a legenda se confunde com o fundo em (\d+) de (\d+) telas; a pior é "(.+)", em (\S+) .+$/, "the captions blend into the background on $1 of $2 screens; the worst is \"$3\", at $4"],
  [/^(\S+) s de fala sem legenda \((.+?)\)(: a imagem esconde a legenda.*)?$/,
    ([s, t, foto]) => `${s} s of speech with no captions (${trechos(t)})${foto ? ": the image hides them, and people watching on mute miss the line" : ""}`],
  [/^(\d+) palavra\(s\) da legenda fora da hora da fala; a pior é "(.+)", (\S+) s, em (\S+)$/, "$1 caption word(s) out of time with the speech; the worst is \"$2\", $3 s off, at $4"],
  [/^(\d+) tela\(s\) de legenda ficam menos de (\S+) s, sem tempo de ler: "(.+)" em (\S+)$/, "$1 caption screen(s) stay for less than $2 s, too short to read: \"$3\" at $4"],
  [/^o gancho escrito não apareceu: .+$/, "the written hook didn't show up: the face is where it would go"],
  [/^o gancho escrito passa por cima do rosto$/, "the written hook covers the face"],

  // --- o resumo do que vai ser programado
  [/^Vídeo: (.+) \(([\d:]+), (\d+x\d+)\)$/, "Video: $1 ($2, $3)"],
  [/^YouTube: vídeo deitado entra como vídeo comum, e não como Short\.$/, "YouTube: a widescreen video goes up as a regular video, not as a Short."],
  [/^(.+): aceita vídeo deitado, mas ele aparece pequeno, com faixas em cima e embaixo\.$/,
    ([r]) => `${redes(r)}: widescreen videos are accepted, but they show up small, with bands above and below.`],
  [/^Data: \S+, (\d\d)\/(\d\d)\/(\d{4}) às (\d\d:\d\d) \((.+?)(, antes de o relógio atrasar)?\)$/,
    ([d, m, a, hora, onde, dobra]) => `Date: ${dataLonga(`${a}-${m}-${d}T${hora}`)} (${onde}${dobra ? ", before the clock goes back" : ""})`],
  [/^Imagens de IA no vídeo: (\d+) \(o aviso está nos textos\)\.$/, "AI images in the video: $1 (the texts say so)."],
  [/^Créditos das fotos no vídeo:$/, "Credits for the photos in the video:"],
  [/^- (.+): crédito não encontrado \(confira o guia\.md\)$/, "- $1: credit not found (check guia.md)"],
  [/^Este corte tem (\d+) image(?:m|ns) de IA geradas?: .+$/, "This clip has $1 AI image(s): check whether the final video uses any and add the notice."],
  [/^Rótulo de conteúdo de IA: enviado ao (.+?)(?:; ligue no app: (.+))?\.$/,
    ([foram, faltam]) => `AI content label: sent to ${redes(foram)}${faltam ? `; turn it on in the app: ${faltam}` : ""}.`],
  [/^Rótulo de conteúdo de IA: ligue no app: (.+)\.$/, "AI content label: turn it on in the app: $1."],
  [/^Capa: (.+)\.$/, ([partes]) => `Cover: ${partes.split("; ").map(doServidor).join("; ")}.`],
  [/^a (\d), quadro em (\d+),(\d) s \(.+\)$/, "number $1, frame at $2.$3 s"],
  [/^vai para (.+)$/, ([r]) => `goes to ${redes(r)}`],
  [/^vai como miniatura para o YouTube$/, "goes to YouTube as the thumbnail"],
  [/^no YouTube vale a Miniatura do post\.md$/, "YouTube uses the thumbnail set in post.md"],
  [/^TikTok: escolha no app, o rascunho não leva capa$/, "TikTok: choose it in the app, drafts don't carry a cover"],
  [/^nenhuma escolhida$/, "none chosen"],
  [/^a capa escolhida era de outra versão do vídeo$/, "the chosen cover was from another version of the video"],
  [/^escolha de novo$/, "choose again"],
  [/^(.+): o primeiro quadro do vídeo$/, ([r]) => `${redes(r)}: the first frame of the video`],
  [/^YouTube: a que ele escolher$/, "YouTube: the one it picks"],
  [/^(YouTube|Instagram|TikTok) \((.+)\)$/, ([rede, modo]) => `${rede} (${doServidor(modo)})`],
  [/^privado: você muda para agendado no Studio$/, "private: you switch it to scheduled in Studio"],
  [/^agendado: o YouTube publica sozinho$/, "scheduled: YouTube publishes it on its own"],
  [/^rascunho: o texto não vai junto; cole no app$/, "draft: the text doesn't go along; paste it in the app"],
  [/^direto: o PC publica no horário$/, "direct: this computer publishes it on time"],
  [/^Título: (.*)$/, "Title: $1"],
  [/^Playlist: (.+) \(o vídeo entra nela depois do envio\)$/, "Playlist: $1 (the video is added after it is sent)"],
  [/^Miniatura: (.+) \(aplicada depois que o YouTube processa o vídeo\)$/, "Thumbnail: $1 (set after YouTube processes the video)"],

  // --- a voz do computador
  [
    /^Falta baixar a voz do computador \((.+), só uma vez\)\. Rode: (.+)$/,
    ([tamanho, comando]) => `The computer voice needs to be downloaded (${tamanho.replace(",", ".")}, just once). Run: ${comando}`,
  ],
  [
    /^Falta o programa que faz a narração\. Para continuar, instale o extra (.+): (.+)$/,
    "The program that makes the narration is missing. To continue, install the $1 extra: $2",
  ],
  [/^O modelo da voz não abriu\. Apague a pasta (.+) e rode: (.+)$/, "The voice model did not open. Delete the folder $1 and run: $2"],
  [/^Não consegui gerar a amostra desta voz: (.*)$/, "I couldn't make a sample of this voice: $1"],

  // --- de onde veio um nome corrigido
  [/^confirmado na Wikipédia: (.+)$/, "confirmed on Wikipedia: $1"],
  [/^confere com o glossário$/, "it matches your glossary"],
  [/^confere com o título do vídeo$/, "it matches the video title"],
  [/^confere com a descrição do vídeo$/, "it matches the video description"],
];

/** A frase do servidor no idioma do painel. O que não está na lista aparece como veio. */
export function doServidor(texto: string): string {
  if (lerIdioma() === "pt") return texto;
  for (const [padrao, troca] of FRASES) {
    const achado = padrao.exec(texto);
    if (achado) return typeof troca === "string" ? texto.replace(padrao, troca) : troca(achado.slice(1).map((p) => p ?? ""));
  }
  return texto;
}

/** Uma frase do servidor que abre um parágrafo: com a letra maiúscula. */
export function abreFrase(texto: string): string {
  const dita = doServidor(texto);
  return dita && dita[0].toUpperCase() + dita.slice(1);
}
