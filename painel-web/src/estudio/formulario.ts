import type { Ajuste, Entrada, Material, Skill, TipoDeEntrada, Valor } from "./tipos";

const VAZIO: Record<Ajuste["tipo"], Valor> = { numero: 0, escolha: "", sim_nao: false, texto: "", cor: "", lista: [] };

export const padraoDe = (ajuste: Ajuste): Valor => ajuste.padrao ?? VAZIO[ajuste.tipo];

/** Iguais para a pessoa: listas são comparadas por dentro. */
export const iguais = (a: Valor | undefined, b: Valor | undefined) => JSON.stringify(a) === JSON.stringify(b);

/** O valor de um ajuste sem a mão da pessoa: o do estilo pronto, ou o padrão da Skill. */
export function valorDoEstilo(skill: Skill, preset: string, ajuste: Ajuste): Valor {
  const estilo = skill.presets.find((p) => p.id === preset) ?? skill.presets[0];
  return estilo?.valores[ajuste.id] ?? padraoDe(ajuste);
}

/** O que está valendo: o da pessoa, por cima do estilo pronto, por cima do padrão. */
export const valorDe = (skill: Skill, preset: string, ajustes: Record<string, Valor>, ajuste: Ajuste): Valor =>
  ajustes[ajuste.id] ?? valorDoEstilo(skill, preset, ajuste);

/** "fala_na-universidade.mp4" vira "Fala na universidade"; de um texto digitado, a primeira linha. Sem letras, "". */
export function nomePeloMaterial({ tipo, nome, texto }: Pick<Material, "tipo" | "nome" | "texto">): string {
  const cru = tipo === "texto" && texto ? texto.trim().split("\n")[0] : nome.replace(/\.[^.]+$/, "").replace(/[-_\s]+/g, " ");
  const limpo = cru.trim().slice(0, 60).trim();
  return /\p{L}{3}/u.test(limpo) ? limpo.charAt(0).toUpperCase() + limpo.slice(1) : "";
}

/** A letra que se lê por cima da cor: preta ou branca, pela que contrasta mais. */
export function letraSobre(cor: string): string {
  const [r, g, b] = (/^#[0-9a-f]{6}$/i.test(cor) ? cor : "#16213d")
    .slice(1)
    .match(/../g)!
    .map((par) => parseInt(par, 16) / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? "#0a1226" : "#ffffff";
}

/** A cor de cada estilo pronto, quando ela é o que os distingue à primeira vista. */
export function coresDosEstilos(skill: Skill): Record<string, string> | null {
  const ajuste = skill.ajustes.find((a) => a.tipo === "cor");
  if (!ajuste) return null;
  const cores = Object.fromEntries(skill.presets.map((p) => [p.id, String(valorDoEstilo(skill, p.id, ajuste))]));
  return new Set(Object.values(cores)).size > 1 ? cores : null;
}

/** Guarda só o que a pessoa mudou: voltar ao valor do estilo tira o ajuste da lista, e trocar de estilo volta a valer. */
export function comAjuste(skill: Skill, preset: string, ajustes: Record<string, Valor>, ajuste: Ajuste, valor: Valor): Record<string, Valor> {
  const novos = { ...ajustes };
  if (iguais(valor, valorDoEstilo(skill, preset, ajuste))) delete novos[ajuste.id];
  else novos[ajuste.id] = valor;
  return novos;
}

/** A ordem dos grupos conhecidos; um grupo novo vai para o fim. */
const GRUPOS = ["conteudo", "ritmo", "texto", "imagem", "movimento", "som", "estilo"];

export function grupos(skill: Skill): { id: string; ajustes: Ajuste[] }[] {
  const porGrupo = new Map<string, Ajuste[]>();
  for (const ajuste of skill.ajustes) {
    const id = ajuste.grupo || "estilo";
    porGrupo.set(id, [...(porGrupo.get(id) ?? []), ajuste]);
  }
  const lugar = (id: string) => (GRUPOS.includes(id) ? GRUPOS.indexOf(id) : GRUPOS.length);
  return [...porGrupo].map(([id, ajustes]) => ({ id, ajustes })).sort((a, b) => lugar(a.id) - lugar(b.id));
}

/** Um número escrito à mão, dentro dos limites e no passo do ajuste. NaN volta como nulo. */
export function numeroNoLimite(texto: string, ajuste: Pick<Ajuste, "minimo" | "maximo" | "passo">): number | null {
  const lido = Number(texto.replace(",", ".").trim());
  if (texto.trim() === "" || !Number.isFinite(lido)) return null;
  const { minimo = 0, maximo = 100, passo = 1 } = ajuste;
  const preso = Math.max(minimo, Math.min(maximo, minimo + Math.round((lido - minimo) / passo) * passo));
  return Number(preso.toFixed(6));
}

/** Quantas casas depois da vírgula o passo pede. */
export const casas = (passo = 1) => (String(passo).split(".")[1] ?? "").length;

// --- os arquivos ---

const PELA_EXTENSAO: [RegExp, TipoDeEntrada][] = [
  [/\.(mp4|mov|mkv|webm|avi|m4v|mts|m2ts|3gp|wmv|ts)$/i, "video"],
  [/\.(jpe?g|png|webp|bmp|gif|tiff?|heic|heif|avif)$/i, "imagem"],
  [/\.(mp3|wav|m4a|aac|flac|ogg|opus|wma)$/i, "audio"],
  [/\.(txt|md|srt)$/i, "texto"],
];

/** Só um palpite, para sugerir o lugar do arquivo: quem confere de verdade é o servidor, que abre o arquivo. */
export function tipoPeloNome(nome: string, mime = ""): TipoDeEntrada | null {
  for (const [padrao, tipo] of PELA_EXTENSAO) if (padrao.test(nome)) return tipo;
  if (mime.startsWith("video/")) return "video";
  if (mime.startsWith("image/")) return "imagem";
  if (mime.startsWith("audio/")) return "audio";
  return mime.startsWith("text/") ? "texto" : null;
}

const ACEITA: Record<TipoDeEntrada, string> = {
  video: "video/*,.mkv,.mts,.m2ts",
  imagem: "image/*",
  audio: "audio/*",
  texto: ".txt,.md",
};
export const aceita = (tipos: TipoDeEntrada[]) => tipos.map((t) => ACEITA[t]).join(",");

export const doPapel = (materiais: Material[], papel: string) => materiais.filter((m) => m.papel === papel);

/** O lugar de um arquivo solto na tela: a primeira entrada que o aceita e tem vaga, com as que faltam na frente. */
export function lugarPara(
  entradas: Entrada[], ocupados: Record<string, number>, tipo: TipoDeEntrada | null,
): Entrada | null {
  const servem = entradas.filter((e) => (tipo === null || e.tipos.includes(tipo)) && (ocupados[e.papel] ?? 0) < e.maximo);
  return servem.find((e) => (ocupados[e.papel] ?? 0) < e.minimo) ?? servem[0] ?? null;
}

/** Reparte vários arquivos soltos de uma vez, na ordem em que vieram. */
export function repartir(entradas: Entrada[], materiais: Material[], arquivos: File[], papel = ""): { arquivo: File; papel: string | null }[] {
  const ocupados: Record<string, number> = {};
  for (const m of materiais) ocupados[m.papel] = (ocupados[m.papel] ?? 0) + 1;
  return arquivos.map((arquivo) => {
    const tipo = tipoPeloNome(arquivo.name, arquivo.type);
    const lugar = lugarPara(papel ? entradas.filter((e) => e.papel === papel) : entradas, ocupados, tipo);
    if (lugar) ocupados[lugar.papel] = (ocupados[lugar.papel] ?? 0) + 1;
    return { arquivo, papel: lugar?.papel ?? null };
  });
}

/** O que ainda falta enviar, por entrada. */
export const faltando = (skill: Skill, materiais: Material[]) =>
  skill.entradas
    .map((entrada) => ({ entrada, quantos: entrada.minimo - doPapel(materiais, entrada.papel).length }))
    .filter(({ quantos }) => quantos > 0);
