/** O que o servidor manda para a página Criar. Os nomes são os dele. */

export type DoisIdiomas = { pt?: string; en?: string };
export type TipoDeEntrada = "video" | "imagem" | "audio" | "texto";
export type Valor = string | number | boolean | string[];

export interface Entrada {
  papel: string;
  tipos: TipoDeEntrada[];
  minimo: number;
  maximo: number;
  nome: DoisIdiomas;
  ajuda: DoisIdiomas;
}

export interface Ajuste {
  id: string;
  tipo: "numero" | "escolha" | "sim_nao" | "texto" | "cor" | "lista";
  /** Falta no JSON quando é vazio (texto, cor ou lista sem nada). */
  padrao?: Valor;
  minimo?: number;
  maximo?: number;
  passo?: number;
  unidade?: string;
  grupo?: string;
  nome: DoisIdiomas;
  ajuda?: DoisIdiomas;
  opcoes?: { id: string; nome: DoisIdiomas }[];
}

export interface EstiloPronto {
  id: string;
  nome: DoisIdiomas;
  descricao: DoisIdiomas;
  valores: Record<string, Valor>;
}

export interface Costume {
  videos?: number;
  preset?: string;
  formato?: string;
  ajustes?: Record<string, Valor>;
}

export interface Skill {
  id: string;
  versao: number;
  categoria: string;
  nome: DoisIdiomas;
  descricao: DoisIdiomas;
  resultado: DoisIdiomas;
  formatos: string[];
  entradas: Entrada[];
  ajustes: Ajuste[];
  presets: EstiloPronto[];
  combina_com: string[];
  /** "cortes": quem faz é o motor dos cortes de vídeo longo, na tela inicial. */
  porta?: string;
  /** Só com porta "cortes": o estilo dos cortes que cada estilo pronto usa. */
  estilos_dos_cortes?: Record<string, string>;
  miniatura: boolean;
  /** Os estilos prontos que têm uma imagem de como ficam. */
  retratos?: string[];
  /** Quantas cenas o retrato tem: mais de uma, elas passam quando a pessoa aponta para ele. */
  momentos?: number;
  costume: Costume;
  /** Falso: a pessoa pediu para o Estúdio não aprender com os vídeos dela. */
  aprende?: boolean;
}

export interface Voz {
  id: string;
  nome: DoisIdiomas;
  tom: DoisIdiomas;
  idioma: string;
}

export interface Vozes {
  vozes: Voz[];
  /** O que a licença do modelo pede de quem usa. */
  regras: DoisIdiomas;
  /** O comando que instala as vozes naturais; vazio: já estão aqui. */
  instalar?: string;
}

export interface Trabalho {
  faz: string;
  estado: "na fila" | "fazendo" | "parando" | "pronto" | "erro" | "parado";
  etapa: string;
  quanto: number;
  mensagem: string;
}

export interface Resumo {
  id: string;
  nome: string;
  skill: string;
  preset: string;
  formato: string;
  criado: string;
  capa: string | null;
  video: string | null;
  amostra: string | null;
  etapa: "arquivos" | "montar" | "proposta" | "exportado" | "sem skill";
  trabalho: Trabalho | null;
}

export interface Material {
  papel: string;
  arquivo: string;
  nome: string;
  tipo: TipoDeEntrada;
  url: string;
  texto: string | null;
}

export interface Caixa {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Um item como vem no JSON: o que falta vale o padrão (ver `completo`, em linha.ts). */
export interface ItemCru {
  id: string;
  inicio: number;
  duracao: number;
  [campo: string]: unknown;
}

export type MarcaDaTrilha = "calada" | "escondida" | "trancada";

export type TipoDeTrilha = "visual" | "texto" | "som";

export interface Trilha {
  id: string;
  tipo: TipoDeTrilha;
  papel: string;
  nome?: string;
  calada?: boolean;
  escondida?: boolean;
  trancada?: boolean;
  itens: ItemCru[];
}

export interface Linha {
  largura: number;
  altura: number;
  fps: number;
  duracao: number;
  fundo?: string;
  lufs?: number;
  trilhas: Trilha[];
}

export interface Decisao {
  id: string;
  tipo: string;
  de: number;
  ate: number;
  motivo: string;
  quem: string;
  origem: { arquivo: string; de: number; ate: number; trecho: string } | null;
}

export interface Achado {
  nivel: string;
  mensagem: string;
  /** Onde, no vídeo pronto. */
  segundo?: number | null;
}

export interface Pronto {
  largura: number;
  altura: number;
  fps: number;
  segundos: number;
  lufs: number | null;
  pico: number | null;
  certo: boolean;
  achados: Achado[];
  atual: boolean;
  copia?: { arquivo: string; bytes: number; ate_mb: number } | null;
}

export interface Projeto extends Resumo {
  idioma: string;
  pedido: string;
  ajustes: Record<string, Valor>;
  faltas: string[];
  materiais: Material[];
  em_dia: boolean;
  origem: string;
  avisos: string[];
  creditos: string[];
  linha: Linha | null;
  decisoes: Decisao[];
  problemas: Achado[];
  perdidas: string[];
  pode_desfazer: boolean;
  pode_refazer: boolean;
  previa: { url: string; atual: boolean } | null;
  pronto: Pronto | null;
  versoes: { preset: string; url: string }[];
}

export interface Opcoes {
  /** O agente que decide as propostas; vazio: regras simples. */
  agente: string;
  estilos: { id: string; descricao: string }[];
  cores: { id: string; descricao: string }[];
  movimentos: string[];
  encaixes: string[];
  modos: string[];
  animacoes: string[];
  transicoes: string[];
  areas_livres: Record<string, [number, number, number, number]>;
  versoes: number;
}

export type Campos = Record<string, unknown>;

export type Mudanca =
  | { faz: "mudar"; id: string; campos: Campos }
  | { faz: "por"; id: string; trilha: string; campos: Campos }
  | { faz: "tirar"; id: string }
  | { faz: "dividir"; id: string; quadro: number }
  | { faz: "tirar_trecho"; de: number; ate: number }
  | { faz: "trilha"; trilha: string; campos: Partial<Record<MarcaDaTrilha, boolean>> }
  | { faz: "video"; campos: Campos };

export type Tarefa = "proposta" | "outra" | "previa" | "video" | "versoes";
