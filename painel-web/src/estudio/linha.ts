import { textosDoEstudio } from "./textos";
import type { Caixa, Campos, ItemCru, Linha, Mudanca, TipoDeTrilha, Trilha } from "./tipos";

export const nomeDaTrilha = (trilha: Trilha) => textosDoEstudio().fita.trilhas[trilha.papel] ?? trilha.nome ?? trilha.papel;

/** O menor pedaço que o servidor aceita, em quadros. */
export const MINIMO_DE_QUADROS = 3;

/** O JSON não traz o campo que está no padrão. Estes são os de esteira/estudio/linha.py. */
const COMUNS = { quem: "esteira", trava: false, motivo: "" };
const CORTE = { tipo: "corte", duracao: 0, curva: "suave" };
const PADROES: Record<TipoDeTrilha, Record<string, unknown>> = {
  visual: {
    ...COMUNS,
    arquivo: "",
    cor_lisa: "",
    entrada_us: 0,
    velocidade: 1,
    repetir: false,
    caixa: { x: 0, y: 0, w: 1, h: 1 },
    encaixe: "cobrir",
    foco: [[0, 0.5, 0.5]],
    zoom: 1,
    giro: 0,
    movimento: { tipo: "parado", forca: 0.08, curva: "suave" },
    cor: "",
    forca_da_cor: 1,
    opacidade: 1,
    raio: 0,
    sombra: 0,
    entrada: CORTE,
    saida: CORTE,
    volume_db: null,
  },
  texto: {
    ...COMUNS,
    texto: "",
    estilo: "impacto",
    caixa: { x: 0.08, y: 0.62, w: 0.84, h: 0.16 },
    alinhar: "centro",
    tamanho: 0,
    cor: "",
    cor_de_destaque: "",
    fundo: "",
    modo: "fixo",
    entrada: "fusao",
    saida: "fusao",
    giro: 0,
  },
  som: { ...COMUNS, arquivo: "", entrada_us: 0, velocidade: 1, volume_db: 0, sobe: 0, desce: 0, repetir: false, abaixa_na_fala: 0 },
};

const eObjeto = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

/** O lugar na tela. Sem `caixa` no JSON vale a do tipo; com ela, a medida que falta é a da tela inteira. */
export const caixaDe = (tipo: TipoDeTrilha, item: ItemCru): Caixa =>
  eObjeto(item.caixa)
    ? { x: 0, y: 0, w: 1, h: 1, ...(item.caixa as Partial<Caixa>) }
    : ((PADROES[tipo].caixa as Caixa | undefined) ?? { x: 0, y: 0, w: 1, h: 1 });

/** O valor de um campo do item, ou o padrão dele. "movimento.forca" entra no movimento. */
export function campo<T = unknown>(tipo: TipoDeTrilha, item: ItemCru, nome: string): T {
  let achado: unknown = item;
  let padrao: unknown = PADROES[tipo];
  for (const parte of nome.split(".")) {
    achado = eObjeto(achado) ? achado[parte] : undefined;
    padrao = eObjeto(padrao) ? padrao[parte] : undefined;
  }
  return (achado === undefined ? padrao : achado) as T;
}

/** O item com `campos` por cima, do jeito que o servidor junta: "movimento.forca" muda só a força. É a tela enquanto ele não responde. */
export function comCampos(tipo: TipoDeTrilha, item: ItemCru, campos: Campos): ItemCru {
  const novo: Record<string, unknown> = { ...item };
  for (const [nome, valor] of Object.entries(campos)) {
    const partes = nome.split(".");
    let alvo = novo;
    partes.slice(0, -1).forEach((parte, i) => {
      const inteiro = campo(tipo, novo as ItemCru, partes.slice(0, i + 1).join("."));
      alvo[parte] = { ...(eObjeto(inteiro) ? inteiro : {}) };
      alvo = alvo[parte] as Record<string, unknown>;
    });
    alvo[partes[partes.length - 1]] = valor;
  }
  return novo as ItemCru;
}

export const fimDe = (item: { inicio: number; duracao: number }) => item.inicio + item.duracao;

export interface Achado {
  trilha: Trilha;
  item: ItemCru;
}

export function achar(linha: Linha | null, id: string | null): Achado | null {
  for (const trilha of linha?.trilhas ?? []) {
    const item = trilha.itens.find((i) => i.id === id);
    if (item) return { trilha, item };
  }
  return null;
}

/** Na tela, o que está por cima fica em cima, e o som embaixo de tudo. */
export function naOrdemDaTela(linha: Linha): Trilha[] {
  const cheias = linha.trilhas.filter((t) => t.itens.length > 0);
  return [...cheias.filter((t) => t.tipo !== "som").reverse(), ...cheias.filter((t) => t.tipo === "som")];
}

/** O item que a agulha está atravessando numa trilha, ou o último antes dela. */
export function noQuadro(trilha: Trilha, quadro: number): ItemCru | null {
  return trilha.itens.find((i) => i.inicio <= quadro && quadro < fimDe(i)) ?? null;
}

// --- mudar pela linha do tempo ---

const entre = (valor: number, minimo: number, maximo: number) => Math.max(minimo, Math.min(maximo, valor));

/** Onde o item pode ficar sem passar por cima dos vizinhos da mesma trilha. */
export function espaco({ trilha, item }: Achado, duracao: number): [number, number] {
  let de = 0;
  let ate = duracao;
  for (const outro of trilha.itens) {
    if (outro.id === item.id) continue;
    if (fimDe(outro) <= item.inicio) de = Math.max(de, fimDe(outro));
    else if (outro.inicio >= fimDe(item)) ate = Math.min(ate, outro.inicio);
  }
  return [de, ate];
}

/** O vídeo principal não tem buraco nem sobra: ele muda dividindo e tirando trecho, e não arrastando. */
export const presoNaTrilha = (trilha: Trilha) => trilha.papel === "principal" || trilha.papel === "fundo";

export function mover(achado: Achado, inicio: number, duracao: number): Campos {
  const [de, ate] = espaco(achado, duracao);
  return { inicio: entre(Math.round(inicio), de, ate - achado.item.duracao) };
}

/** Puxa uma ponta até `quadro`. No começo de um arquivo, a gravação começa a tocar mais adiante junto com o corte. */
export function esticar(achado: Achado, ponta: "inicio" | "fim", quadro: number, linha: Pick<Linha, "duracao" | "fps">): Campos {
  const { trilha, item } = achado;
  const [de, ate] = espaco(achado, linha.duracao);
  if (ponta === "fim") {
    return { duracao: entre(Math.round(quadro), item.inicio + MINIMO_DE_QUADROS, ate) - item.inicio };
  }
  let menor = de;
  const arquivo = trilha.tipo !== "texto" && campo<string>(trilha.tipo, item, "arquivo");
  const porQuadro = arquivo ? (campo<number>(trilha.tipo, item, "velocidade") * 1_000_000) / linha.fps : 0;
  const entrada = arquivo ? campo<number>(trilha.tipo, item, "entrada_us") : 0;
  if (arquivo) menor = Math.max(menor, item.inicio - Math.floor(entrada / porQuadro));
  const inicio = entre(Math.round(quadro), menor, fimDe(item) - MINIMO_DE_QUADROS);
  const andou = inicio - item.inicio;
  return {
    inicio,
    duracao: item.duracao - andou,
    ...(arquivo ? { entrada_us: Math.max(0, Math.round(entrada + andou * porQuadro)) } : {}),
  };
}

/** Tirar um pedaço do vídeo principal fecha o espaço; tirar um texto ou um som, não. */
export function tirar({ trilha, item }: Achado): Mudanca {
  return presoNaTrilha(trilha) ? { faz: "tirar_trecho", de: item.inicio, ate: fimDe(item) } : { faz: "tirar", id: item.id };
}

export const podeDividir = (item: ItemCru, quadro: number) =>
  quadro - item.inicio >= MINIMO_DE_QUADROS && fimDe(item) - quadro >= MINIMO_DE_QUADROS;

/** Encosta no ponto mais perto, se houver algum a menos de `folga` quadros. */
export function encostar(quadro: number, pontos: number[], folga: number): number {
  let melhor = quadro;
  let perto = folga;
  for (const ponto of pontos) {
    const distancia = Math.abs(ponto - quadro);
    if (distancia <= perto) [melhor, perto] = [ponto, distancia];
  }
  return melhor;
}

/** As pontas de todos os itens, menos as de `fora`, e as do vídeo. */
export function pontas(linha: Linha, fora: string | null = null): number[] {
  const todas = linha.trilhas.flatMap((t) => t.itens).filter((i) => i.id !== fora);
  return [...new Set([0, linha.duracao, ...todas.flatMap((i) => [i.inicio, fimDe(i)])])].sort((a, b) => a - b);
}

// --- a escala ---

export const MAIOR_ZOOM = 24; // pixels por quadro

/** Pixels por quadro para o vídeo inteiro caber na largura. */
export const escalaInteira = (largura: number, duracao: number) => Math.max(0.01, largura / Math.max(1, duracao));

/** O controle de zoom vai de 0 a 1, e cada passo multiplica: do vídeo inteiro ao quadro. */
export const doControle = (posicao: number, inteira: number) => inteira * Math.pow(Math.max(1, MAIOR_ZOOM / inteira), posicao);
export const paraControle = (escala: number, inteira: number) =>
  MAIOR_ZOOM <= inteira ? 0 : entre(Math.log(escala / inteira) / Math.log(MAIOR_ZOOM / inteira), 0, 1);

/** Onde rolar para o quadro que estava em `ancora` pixels da janela continuar lá depois do zoom. */
export const rolagemDepoisDoZoom = (rolagem: number, ancora: number, antes: number, depois: number) =>
  Math.max(0, ((rolagem + ancora) / antes) * depois - ancora);

const PASSOS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];

/** As marcas da régua: a cada quantos segundos vai um número, sem um encostar no outro. */
export function regua(duracao: number, fps: number, escala: number, folga = 68): { quadro: number; segundos: number }[] {
  const passo = PASSOS.find((s) => s * fps * escala >= folga) ?? PASSOS[PASSOS.length - 1];
  const marcas = [];
  for (let n = 0; n * passo * fps <= duracao; n += 1) {
    marcas.push({ quadro: Math.round(n * passo * fps), segundos: Math.round(n * passo * 10) / 10 });
  }
  return marcas;
}

/** "0:07,6": minuto, segundo e décimo. */
export function tempo(segundos: number, virgula = ","): string {
  const decimos = Math.max(0, Math.round(segundos * 10));
  const [m, s] = [Math.floor(decimos / 600), Math.floor((decimos % 600) / 10)];
  return `${m}:${String(s).padStart(2, "0")}${virgula}${decimos % 10}`;
}

export const maisPerto = (item: ItemCru, quadro: number) => entre(quadro, item.inicio, fimDe(item) - 1);
