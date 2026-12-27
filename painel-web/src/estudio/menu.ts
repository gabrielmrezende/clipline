import { lerIdioma } from "../textos";

/** O que o topo e o Início mostram desta página. À parte dos outros textos, que só chegam com ela. */
const TEXTOS = {
  pt: {
    menu: "Criar",
    noInicio: { frase: "Tem uma gravação, fotos ou só um texto?", link: "Crie um vídeo com os seus arquivos" },
  },
  en: {
    menu: "Create",
    noInicio: { frase: "Have a recording, photos or just a text?", link: "Make a video from your own files" },
  },
};

export const chamadaDoEstudio = () => TEXTOS[lerIdioma()];
