/**
 * Os textos das telas principais, em português e inglês. A edição avançada ainda é só em português.
 * O idioma segue o navegador; a escolha das Configurações fica guardada.
 */

export type Idioma = "pt" | "en";
export const CHAVE_IDIOMA = "clipline.idioma";

const pt = {
  marca: { inicio: "Início", ajustes: "Configurações", naoAchada: "Página não encontrada", voltar: "Voltar ao início" },
  erro: "Erro inesperado. Veja se o painel continua aberto.",
  pedir: {
    titulo: "Cole o link do episódio",
    sub: "Os cortes voltam prontos para você assistir e aprovar. Nada é publicado sozinho.",
    link: "Link do vídeo",
    exemplo: "https://youtube.com/watch?v=…",
    fazer: "Fazer os cortes",
    olhando: "Lendo o vídeo…",
    quantos: "Quantos cortes",
    livre: "Os que valerem a pena",
    ate: (n: number) => `${n} cortes`,
    pasta: "Ou use um vídeo deste computador",
    escolha: "Escolha um vídeo",
    fotos: "Colocar fotos que combinam com a fala.",
    fotosTexto: "Baixadas da internet, só de licença livre e com crédito.",
    canal: (canal: string) => `Este vídeo é do canal ${canal}.`,
    semCanal: "Não sei de que canal é este vídeo.",
    direito: "É seu, ou você tem autorização para usar?",
    meu: "Sim, fazer os cortes",
    naoMeu: "Cancelar",
    lembrar: "Para não ouvir esta pergunta de novo, ponha o canal no clipline.toml:",
    outraPasta: "Este painel está mostrando outra pasta de cortes. Para fazer cortes novos, abra o painel sem --cortes.",
  },
  paraVer: {
    conta: (n: number) => (n === 1 ? "1 corte espera você" : `${n} cortes esperam você`),
    assistir: "Assistir",
  },
  fazendo: {
    titulo: "Fazendo agora",
    fila: "Na fila",
    filaTexto: "Começa quando o anterior terminar.",
    comecando: "Começando",
    parar: "Parar",
    parando: "Parando…",
    tirar: "Tirar da lista",
    continuar: "Continuar",
    parou: "Parou no meio",
    parouTexto: "O que já ficou pronto está guardado.",
    esperando: "O agente está com perguntas abertas. Continue a conversa com ele nesta pasta, ou clique em Continuar.",
    passo: (n: number, total: number) => `Passo ${n} de ${total}`,
    passos: {
      video: "Pegando o vídeo",
      transcricao: "Escrevendo tudo o que foi dito. É a parte mais demorada.",
      vozes: "Separando quem fala",
      cortes: "Escolhendo os melhores trechos",
      preparar: "Enquadrando, tirando as pausas e legendando",
      imagens: "Escolhendo as imagens e escrevendo os textos",
      montar: "Montando os vídeos",
      conferir: "Conferindo cada corte",
    } as Record<string, string>,
    fechar: "Você pode sair desta página. Deixe só o painel aberto no computador.",
  },
  fotos: {
    esperam: (n: number) =>
      n === 1 ? "1 foto escolhida espera o seu ok. Ela tem licença livre e entra com crédito."
        : `${n} fotos escolhidas esperam o seu ok. Elas têm licença livre e entram com crédito.`,
    colocar: "Colocar nos cortes",
    pedido: "Colocando as fotos. Os cortes voltam para você assistir.",
    acompanhar: "Acompanhar na tela inicial",
  },
  episodios: {
    titulo: "Episódios",
    vazio: "A conversa inteira aparece aqui numa fita, com cada corte aceso no ponto de onde saiu.",
    abrir: (nome: string) => `Abrir ${nome}`,
    fita: (n: number, duracao: string) => `${n === 1 ? "1 corte" : `${n} cortes`} em ${duracao} de conversa`,
    ver: (n: number) => (n === 1 ? "1 para ver" : `${n} para ver`),
    aprovados: (n: number) => (n === 1 ? "1 aprovado" : `${n} aprovados`),
    erros: (n: number) => `${n} com erro`,
    semCortes: "Sem cortes ainda",
  },
  estados: { "para ver": "Para ver", aprovado: "Aprovado", fazendo: "Fazendo", erro: "Não saiu" } as Record<string, string>,
  corte: {
    posicao: (n: number, total: number) => `Corte ${n} de ${total}`,
    anterior: "Corte anterior",
    seguinte: "Próximo corte",
    aprovar: "Aprovar",
    aprovando: "Aprovando…",
    aprovado: "Aprovado",
    denovo: "Aprovar de novo",
    mudou: "O corte mudou depois que você aprovou.",
    imagens: "As imagens mudaram desde a última montagem. Refaça antes de aprovar.",
    proximo: "Ver o próximo",
    acabou: "Nenhum outro corte deste episódio espera por você.",
    naoPublica: "Aprovar guarda este vídeo como o final. Publicar é outro passo.",
    refazer: "Refazer",
    baixar: "Baixar o vídeo",
    fechar: "Fechar",
    pergunta: "O que mudar neste corte?",
    exemplo: "Ex.: começa mais tarde, quando ela conta da mudança, e tira a segunda foto",
    enviar: "Refazer com este pedido",
    prontos: "Ou escolha uma mudança pronta",
    botoes: { "outra-musica": "Outra música", "musica-mais-baixa": "Música mais baixa", "sem-imagens": "Tirar as imagens" } as Record<string, string>,
    refazendo: "Refazendo o corte",
    refeito: "Corte refeito. Assista de novo.",
    falhou: "Não deu para refazer. O corte continua como estava.",
    semVideo: "Este corte ainda não tem vídeo.",
    olhar: "Vale olhar antes de aprovar",
    irPara: (t: string) => `Ir para ${t}`,
    porque: "Por que este trecho",
    nota: (n: string) => `Nota ${n} de 10, dada pelo agente que escolheu`,
    textos: "Textos do post",
    copiar: "Copiar",
    copiado: "Copiado",
    naoCopiou: "Não consegui copiar. Selecione o texto.",
    editar: "Editar os textos",
    lerTextos: "Terminar de editar",
    semTextos: "Este corte ainda não tem textos.",
    tituloYoutube: "Título",
    avancada: "Edição avançada",
    avancadaTexto: "Trecho pela transcrição, legenda palavra por palavra, música, imagens e publicação.",
    simples: "Voltar à tela simples",
  },
  preferencias: {
    titulo: "Painel",
    idioma: "Idioma do painel",
    tema: "Tema",
    avancada: "Abrir os cortes na edição avançada",
  },
  vigia: {
    titulo: "Episódio novo",
    ligada: "A vigia está ligada. De hora em hora, este computador procura episódio novo no seu canal e faz os cortes.",
    desligada: "A vigia está desligada. Ligada, ela procura episódio novo no seu canal e faz os cortes sozinha.",
    naoSei: "Não deu para conferir se a vigia está ligada.",
    semCanal: "Antes, ponha o ID do seu canal em [automatico] canais, no clipline.toml.",
    comando: "Para ligar, abra o terminal na pasta do clipline, neste computador, e rode:",
    olhou: (quando: string) => `Olhou por último em ${quando}.`,
    nunca: "Ainda não olhou o canal.",
    fila: (n: number, porDia: number) =>
      `${n === 1 ? "1 episódio espera" : `${n} episódios esperam`} a vez. O limite é de ${porDia} por dia.`,
    feitos: "O que ela fez",
    estados: {
      fazendo: "Fazendo agora",
      pronto: "Cortes prontos",
      escolher: "Falta escolher os trechos",
      parou: "Parou, precisa de você",
      sumiu: "Saiu do ar antes do download",
      seu: "Você já tinha pedido",
    } as Record<string, string>,
  },
};

export type Textos = typeof pt;

const en: Textos = {
  marca: { inicio: "Home", ajustes: "Settings", naoAchada: "Page not found", voltar: "Back to home" },
  erro: "Something went wrong. Check that the panel is still running.",
  pedir: {
    titulo: "Paste the episode link",
    sub: "Your clips come back ready to watch and approve. Nothing is published on its own.",
    link: "Video link",
    exemplo: "https://youtube.com/watch?v=…",
    fazer: "Make the clips",
    olhando: "Reading the video…",
    quantos: "How many clips",
    livre: "As many as are worth it",
    ate: (n) => `${n} clips`,
    pasta: "Or use a video from this computer",
    escolha: "Choose a video",
    fotos: "Add photos that match what is said.",
    fotosTexto: "Downloaded from the web, free licenses only, with credit.",
    canal: (canal) => `This video is from the channel ${canal}.`,
    semCanal: "I can't tell which channel this video is from.",
    direito: "Is it yours, or are you allowed to use it?",
    meu: "Yes, make the clips",
    naoMeu: "Cancel",
    lembrar: "To skip this question next time, add the channel to clipline.toml:",
    outraPasta: "This panel is showing another clips folder. To make new clips, open the panel without --cortes.",
  },
  paraVer: {
    conta: (n) => (n === 1 ? "1 clip is waiting for you" : `${n} clips are waiting for you`),
    assistir: "Watch",
  },
  fazendo: {
    titulo: "Working on it",
    fila: "In line",
    filaTexto: "Starts when the one before it is done.",
    comecando: "Starting",
    parar: "Stop",
    parando: "Stopping…",
    tirar: "Remove from list",
    continuar: "Continue",
    parou: "Stopped halfway",
    parouTexto: "What was already done is saved.",
    esperando: "The agent has open questions. Go on with your conversation in this folder, or click Continue.",
    passo: (n, total) => `Step ${n} of ${total}`,
    passos: {
      video: "Getting the video",
      transcricao: "Writing down everything that was said. This is the longest part.",
      vozes: "Telling the speakers apart",
      cortes: "Choosing the best moments",
      preparar: "Framing, removing pauses and adding captions",
      imagens: "Choosing images and writing the posts",
      montar: "Rendering the videos",
      conferir: "Checking each clip",
    },
    fechar: "You can leave this page. Just keep the panel running on the computer.",
  },
  fotos: {
    esperam: (n) =>
      n === 1 ? "1 chosen photo is waiting for your OK. It has a free license and gets a credit."
        : `${n} chosen photos are waiting for your OK. They have free licenses and get a credit.`,
    colocar: "Add to the clips",
    pedido: "Adding the photos. The clips will come back for you to watch.",
    acompanhar: "Follow it on the home screen",
  },
  episodios: {
    titulo: "Episodes",
    vazio: "The whole conversation shows up here as a tape, with every clip lit at the point it came from.",
    abrir: (nome) => `Open ${nome}`,
    fita: (n, duracao) => `${n === 1 ? "1 clip" : `${n} clips`} in ${duracao} of conversation`,
    ver: (n) => `${n} to watch`,
    aprovados: (n) => `${n} approved`,
    erros: (n) => `${n} failed`,
    semCortes: "No clips yet",
  },
  estados: { "para ver": "To watch", aprovado: "Approved", fazendo: "In progress", erro: "Failed" },
  corte: {
    posicao: (n, total) => `Clip ${n} of ${total}`,
    anterior: "Previous clip",
    seguinte: "Next clip",
    aprovar: "Approve",
    aprovando: "Approving…",
    aprovado: "Approved",
    denovo: "Approve again",
    mudou: "This clip changed after you approved it.",
    imagens: "The images changed since the last render. Redo the clip before approving.",
    proximo: "Watch the next one",
    acabou: "No other clip in this episode is waiting for you.",
    naoPublica: "Approving saves this video as the final one. Publishing is a separate step.",
    refazer: "Redo",
    baixar: "Download the video",
    fechar: "Close",
    pergunta: "What should change in this clip?",
    exemplo: "E.g. start later, when she talks about moving, and drop the second photo",
    enviar: "Redo with this request",
    prontos: "Or pick a ready-made change",
    botoes: { "outra-musica": "Different music", "musica-mais-baixa": "Quieter music", "sem-imagens": "Remove the images" },
    refazendo: "Redoing the clip",
    refeito: "Clip redone. Watch it again.",
    falhou: "That didn't work. The clip is still the way it was.",
    semVideo: "This clip has no video yet.",
    olhar: "Worth a look before you approve",
    irPara: (t) => `Go to ${t}`,
    porque: "Why this moment",
    nota: (n) => `Scored ${n} out of 10 by the agent that picked it`,
    textos: "Post texts",
    copiar: "Copy",
    copiado: "Copied",
    naoCopiou: "Couldn't copy. Select the text instead.",
    editar: "Edit the texts",
    lerTextos: "Done editing",
    semTextos: "This clip has no texts yet.",
    tituloYoutube: "Title",
    avancada: "Advanced editing",
    avancadaTexto: "Trim by transcript, captions word by word, music, images and publishing. In Portuguese for now.",
    simples: "Back to the simple view",
  },
  preferencias: {
    titulo: "Panel",
    idioma: "Panel language",
    tema: "Theme",
    avancada: "Open clips in advanced editing",
  },
  vigia: {
    titulo: "New episodes",
    ligada: "The watcher is on. Every hour, this computer looks for a new episode on your channel and makes the clips.",
    desligada: "The watcher is off. When on, it looks for new episodes on your channel and makes the clips by itself.",
    naoSei: "Could not check whether the watcher is on.",
    semCanal: "First, put your channel ID in [automatico] canais, in clipline.toml.",
    comando: "To turn it on, open the terminal in the clipline folder, on this computer, and run:",
    olhou: (quando: string) => `Last looked on ${quando}.`,
    nunca: "It has not looked at the channel yet.",
    fila: (n: number, porDia: number) => `${n === 1 ? "1 episode is" : `${n} episodes are`} waiting. The limit is ${porDia} per day.`,
    feitos: "What it did",
    estados: {
      fazendo: "Working on it",
      pronto: "Clips ready",
      escolher: "Waiting for someone to pick the clips",
      parou: "Stopped, needs you",
      sumiu: "Taken down before the download",
      seu: "You had already asked for it",
    } as Record<string, string>,
  },
};

const TODOS: Record<Idioma, Textos> = { pt, en };

export function lerIdioma(): Idioma {
  try {
    const salvo = window.localStorage.getItem(CHAVE_IDIOMA);
    if (salvo === "pt" || salvo === "en") return salvo;
  } catch {
    /* sem armazenamento: vale o do navegador */
  }
  return (navigator.language || "pt").toLowerCase().startsWith("pt") ? "pt" : "en";
}

export const numero = (n: number) => n.toLocaleString(lerIdioma() === "pt" ? "pt-BR" : "en", { maximumFractionDigits: 1 });

export function gravarIdioma(idioma: Idioma) {
  try {
    window.localStorage.setItem(CHAVE_IDIOMA, idioma);
  } catch {
    /* sem armazenamento: vale só até recarregar */
  }
}

/** Os textos no idioma de agora. Trocar o idioma recarrega a página, então não precisa de contexto do React. */
export const textos = (): Textos => TODOS[lerIdioma()];
