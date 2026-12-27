import { lerIdioma } from "./textos";

export interface Resumo {
  nome: string;
  total: number;
  prontos: number;
  proxima_data: string | null;
  aviso: string | null;
}

export type SeloValor =
  | "erro"
  | "com alerta"
  | "sem vídeo final"
  | "vídeo final desatualizado"
  | "pronto";

/** O tamanho do vídeo de um corte, em pixels, e o nome do formato ("16:9"). Sem elas, é o 9:16 de sempre. */
export interface Medidas {
  formato?: string;
  largura?: number;
  altura?: number;
}

/** Um dos formatos que dá para pedir. */
export interface FormatoDoVideo extends Medidas {
  descricao: string;
}

export interface Bloco extends Medidas {
  numero: number;
  titulo: string;
  pasta: string;
  clima: string;
  instagram: boolean;
  redes: string[];
  data: string;
  musica: string | null;
  antes: string;
  depois: string;
  alertas: string[];
  video_final: string[];
  tem_guia: boolean;
  erro: string | null;
  avisos_post: string[];
  video_final_desatualizado: boolean;
  montando: boolean;
  selo: SeloValor;
}

export interface EpisodioDetalhe {
  resumo: Resumo;
  cortes: Bloco[];
}

export interface ItemCalendario {
  numero: number;
  titulo: string;
  data: string;
  redes: string[];
}

export interface Calendario {
  itens: ItemCalendario[];
  texto: string;
}

export interface Aprovacao {
  estado: "aprovar" | "aprovar de novo" | "aprovado" | "bloqueado";
  motivo: string | null;
}

export interface CorteDetalhe extends Medidas {
  bloco: Bloco;
  guia: string | null;
  imagens: string[];
  aprovacao?: Aprovacao;
  /** As imagens previstas agora diferem das que estão no corte.mp4. */
  montagem_desatualizada?: boolean;
  correcoes?: Correcao[];
}

/** Uma palavra que a transcrição ouviu de um jeito e a legenda traz de outro. */
export interface Correcao {
  /** Segundo do vídeo pronto; null quando não se sabe. */
  tempo: number | null;
  antes: string;
  depois: string;
  motivo: string;
}

export interface CamposPost {
  youtube_titulo: string;
  youtube_descricao: string;
  instagram: string;
  tiktok: string;
}

export interface Post {
  campos: CamposPost | null;
  somente_leitura: Record<string, string> | null;
  credito: string | null;
  redes: string[] | null;
  versao: string | null;
  avisos: string[] | null;
  erro: string | null;
}

export class ErroApi extends Error {
  status: number;
  detail: string;
  /** O corpo JSON da resposta de erro, quando há (por exemplo, a lista de problemas do agendar). */
  corpo: Record<string, unknown> | null;
  constructor(status: number, detail: string, corpo: Record<string, unknown> | null = null) {
    super(detail);
    this.name = "ErroApi";
    this.status = status;
    this.detail = detail;
    this.corpo = corpo;
  }
}

export function caminhoEpisodio(ep: string): string {
  return `/api/episodios/${encodeURIComponent(ep)}`;
}

export function caminhoCorte(ep: string, n: number | string): string {
  return `${caminhoEpisodio(ep)}/cortes/${encodeURIComponent(String(n))}`;
}

async function buscar(caminho: string, init?: RequestInit): Promise<Response> {
  let resposta: Response;
  try {
    resposta = await fetch(caminho, { credentials: "same-origin", ...init });
  } catch {
    throw new ErroApi(0, "Não consegui falar com o painel. Ele ainda está aberto?");
  }
  if (!resposta.ok) {
    let detail = `Erro ${resposta.status}.`;
    let corpoDoErro: Record<string, unknown> | null = null;
    try {
      const corpo = await resposta.json();
      if (corpo && typeof corpo === "object") corpoDoErro = corpo as Record<string, unknown>;
      if (corpo && typeof corpo.detail === "string") detail = corpo.detail;
    } catch {
      /* corpo sem JSON */
    }
    if (resposta.status === 401 && caminho !== "/api/entrar" && location.pathname !== "/entrar") {
      const volta = location.pathname === "/" ? "" : `?volta=${encodeURIComponent(location.pathname)}`;
      location.assign(`/entrar${volta}`);
    }
    throw new ErroApi(resposta.status, detail, corpoDoErro);
  }
  return resposta;
}

export async function pedir<T>(caminho: string, init?: RequestInit): Promise<T> {
  const resposta = await buscar(caminho, init);
  if (resposta.status === 204) return undefined as T;
  return (await resposta.json()) as T;
}

export async function pedirBlob(caminho: string, init?: RequestInit): Promise<Blob> {
  return (await buscar(caminho, init)).blob();
}

export function enviarJson<T>(caminho: string, metodo: string, corpo: unknown): Promise<T> {
  return pedir<T>(caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
}

export interface FaixaEpisodio {
  arquivo: string;
  titulo: string;
  clima: string;
  duracao: number;
  motivo: string;
}

export interface FaixaBiblioteca {
  arquivo: string;
  titulo: string;
  duracao: number;
}

export interface ListaMusicas {
  do_episodio: FaixaEpisodio[];
  biblioteca: Record<string, FaixaBiblioteca[]>;
  avisos: string[];
}

export interface MusicaResumo {
  arquivo: string;
  titulo: string;
  volume_db: number;
}

/** "interrompido": o painel fechou antes do fim; nada roda sozinho, o dono tenta de novo ou descarta. */
export type EstadoPedido = "na fila" | "montando" | "pronto" | "erro" | "interrompido" | "cancelado";

export interface Pedido {
  id: string;
  episodio: string;
  numero: number;
  arquivo: string;
  volume_db: number;
  estado: EstadoPedido;
  mensagem: string;
  avisos: string[];
  anterior: MusicaResumo | null;
  /** Segundos desde 1970 (time.time() do painel). */
  criado: number;
  terminado: number | null;
  /** "musica", "montar", "fotos" ou "ia". */
  tipo?: string;
  cortes?: number[];
  progresso?: string;
  /** O dono pediu para parar: a IA para antes da próxima imagem. */
  cancelando?: boolean;
}

export interface MusicaDoCorte {
  atual: MusicaResumo | null;
  anterior: MusicaResumo | null;
  pedido: Pedido | null;
}

export interface Candidata {
  titulo: string | null;
  miniatura: string;
  autor: string | null;
  licenca: string | null;
  pagina: string | null;
  largura: number | null;
  altura: number | null;
}

export interface VersaoIa {
  arquivo: string;
  versao: number | null;
  provedor: string;
  data: string;
}

export interface Momento {
  chave: string;
  inicio: number;
  fim: number;
  fala: string;
  tipo: "foto" | "ia" | "noticia" | string;
  nome: string;
  busca: string;
  titulo: string;
  veiculo: string;
  data: string;
  prompt: string;
  aprovado: boolean;
  descartar: boolean;
  motivo: string;
  candidatas: Candidata[];
  escolhas: number[];
  fotos_prontas: string[];
  ia: VersaoIa[];
  pessoa_citada: string | null;
  /** O arquivo que entra no corte.mp4 (o marcado ou o padrão); null = fora do vídeo. */
  no_video?: string | null;
  /** Os arquivos prontos do momento, em ordem de preferência. */
  prontas?: string[];
  /** O que o agente viu na foto escolhida e por que ela combina com a fala; vazio numa escolha da pessoa. */
  vejo?: string;
  combina?: string;
  /** Tempos de tela (depois do ajuste de 2 a 5 s); null = descartado pelo ajuste. */
  inicio_tela?: number | null;
  fim_tela?: number | null;
}

export interface ListaMomentos {
  versao: string;
  momentos: Momento[];
  /** Glossário ilegível: o painel não aprova nem gera, e a pessoa citada fica desconhecida. */
  aviso_glossario?: string | null;
  no_corte?: unknown[];
  montagem_desatualizada?: boolean;
}

export interface RespostaMomento {
  momento: Momento;
  versao: string;
  montagem_desatualizada?: boolean;
}

export interface AlteracaoMomento {
  tipo?: string;
  escolhas?: number[];
  prompt?: string;
  aprovado?: boolean;
  descartar?: boolean;
  /** Arquivo pronto que vai para o vídeo; "" volta ao padrão. */
  no_video?: string;
}

export interface ResumoFotos {
  fotos: number;
  megabytes: number;
  origem: string;
  avisos: string[];
}

export interface ItemIa {
  corte: number;
  chave: string;
}

export interface OrcamentoIa {
  imagens: number;
  provedor: string;
  modelo: string;
  custo_usd: number;
  /** As imagens contadas: o POST de gerar manda exatamente esta lista, a que o dono confirmou. */
  itens: ItemIa[];
}

export interface ConfigImagens {
  provedor: string;
  provedores: Record<string, { modelo?: string; qualidade?: string; preco_usd?: number }>;
  chaves: Record<string, boolean>;
}

/** Texto do detail do 409 do PUT quando o Claude regravou o pedidos.json. */
export const PEDIDOS_MUDOU = "O pedidos.json mudou desde que você abriu.";

export const urlImagem = (ep: string, n: number | string, arquivo: string): string =>
  `${caminhoCorte(ep, n)}/imagens/${encodeURIComponent(arquivo)}`;

const caminhoMomento = (ep: string, n: number | string, chave: string): string =>
  `${caminhoCorte(ep, n)}/momentos/${encodeURIComponent(chave)}`;

export const lerMomentos = (ep: string, n: number | string) =>
  pedir<ListaMomentos>(`${caminhoCorte(ep, n)}/momentos`);

export const alterarMomento = (
  ep: string,
  n: number | string,
  chave: string,
  versao: string,
  alteracao: AlteracaoMomento,
) => enviarJson<RespostaMomento>(caminhoMomento(ep, n, chave), "PUT", { versao, ...alteracao });

export const buscarOutras = (ep: string, n: number | string, chave: string, versao: string, busca: string) =>
  enviarJson<RespostaMomento>(`${caminhoMomento(ep, n, chave)}/buscar`, "POST", { versao, busca });

/** Corpo dos POSTs que baixam ou custam: sem JSON, o servidor recusa (uma página qualquer não dispara o pedido). */
const CONFIRMADO = { confirmado: true };

export const resumoDeFotos = (ep: string, n: number | string) =>
  pedir<ResumoFotos>(`${caminhoCorte(ep, n)}/fotos/resumo`);

export const baixarFotos = (ep: string, n: number | string) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/fotos`, "POST", CONFIRMADO);

export const orcamentoDeIa = (ep: string, n: number | string) =>
  pedir<OrcamentoIa>(`${caminhoCorte(ep, n)}/ia/orcamento`);

export const gerarImagensIa = (ep: string, n: number | string, itens: ItemIa[]) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/ia`, "POST", { itens });

export const gerarDeNovoIa = (ep: string, n: number | string, chave: string) =>
  enviarJson<Pedido>(`${caminhoMomento(ep, n, chave)}/ia`, "POST", CONFIRMADO);

export const montarCorte = (ep: string, n: number | string) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/montar`, "POST", CONFIRMADO);

export const aprovarCorte = (ep: string, n: number | string) =>
  enviarJson<Aprovacao>(`${caminhoCorte(ep, n)}/aprovar`, "POST", CONFIRMADO);

export interface VideoDaVigia {
  titulo: string;
  estado: "fazendo" | "pronto" | "escolher" | "parou" | "sumiu" | "seu";
  motivo: string;
  quando: string;
  pasta: string;
  prontos: number;
  precisam: number;
}

export interface Vigia {
  /** null: não deu para perguntar ao agendador do computador. */
  ligada: boolean | null;
  olhou: string;
  mensagem: string;
  canais: number;
  por_dia: number;
  na_fila: number;
  videos: VideoDaVigia[];
  comando: string;
}

export const verVigia = () => pedir<Vigia>("/api/vigia");

export const configuracaoDeImagens = () => pedir<ConfigImagens>("/api/configuracoes/imagens");

export const resumoDeFotosDoEpisodio = (ep: string) => pedir<ResumoFotos>(`${caminhoEpisodio(ep)}/fotos/resumo`);

export const baixarFotosDoEpisodio = (ep: string) =>
  enviarJson<Pedido>(`${caminhoEpisodio(ep)}/fotos`, "POST", CONFIRMADO);

export const orcamentoDeIaDoEpisodio = (ep: string) => pedir<OrcamentoIa>(`${caminhoEpisodio(ep)}/ia/orcamento`);

export const gerarImagensIaDoEpisodio = (ep: string, itens: ItemIa[]) =>
  enviarJson<Pedido>(`${caminhoEpisodio(ep)}/ia`, "POST", { itens });

export const gravarConfiguracaoDeImagens = (provedor: string, provedores: ConfigImagens["provedores"]) =>
  enviarJson<ConfigImagens>("/api/configuracoes/imagens", "PUT", { provedor, provedores });

export const listarTarefas = () => pedir<Pedido[]>("/api/tarefas");

export const consultarTarefa = (id: string) => pedir<Pedido>(`/api/tarefas/${encodeURIComponent(id)}`);

/** Na fila: sai sem rodar. Interrompido: descartado. Gerando imagens de IA: para antes da próxima. */
export const cancelarTarefa = (id: string) =>
  enviarJson<Pedido>(`/api/tarefas/${encodeURIComponent(id)}/cancelar`, "POST", CONFIRMADO);

export function plural(n: number, singular: string, pluralTexto: string): string {
  return `${n} ${n === 1 ? singular : pluralTexto}`;
}

const comCasas = (n: number, casas: number) => (lerIdioma() === "pt" ? n.toFixed(casas).replace(".", ",") : n.toFixed(casas));

/** 12,3 MB; em inglês, 12.3 MB. */
export const formatarMb = (mb: number) => `${comCasas(mb, 1)} MB`;

/** ~US$ 0,10; em inglês, ~US$ 0.10. */
export const formatarDolar = (usd: number) => `~US$ ${comCasas(usd, 2)}`;

export function tempoTexto(segundos: number): string {
  const total = Math.max(0, Math.floor(segundos));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

// --- publicação pelo painel ---------------------------------------------------------------------

export interface ItemPublicacao {
  rede: string;
  data: string;
  estado: string;
  link: string;
  erro: string;
  tentativas: number;
}

export interface Publicacao {
  itens: ItemPublicacao[];
  redes: string[];
  data: string;
  modos: Record<string, string>;
  fuso: string; // a cidade do fuso do canal: "Brasília", "Nova York"
}

export interface ResumoPublicacao {
  resumo: string;
  /** Marca do texto exato do resumo: a confirmação só vale para ele. */
  marca: string;
  ia: boolean;
}

export const lerPublicacao = (ep: string, n: number | string) => pedir<Publicacao>(`${caminhoCorte(ep, n)}/publicacao`);

export const resumoDaPublicacao = (ep: string, n: number | string, data: string, redes: string[]) =>
  enviarJson<ResumoPublicacao>(`${caminhoCorte(ep, n)}/publicacao/resumo`, "POST", { data, redes });

export const confirmarPublicacao = (ep: string, n: number | string, data: string, redes: string[], marca: string) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/publicacao`, "POST", { data, redes, marca, confirmado: true });

export const cancelarPublicacao = (ep: string, n: number | string, redes: string[]) =>
  enviarJson<{ mensagens: string[]; itens: ItemPublicacao[] }>(`${caminhoCorte(ep, n)}/publicacao/cancelar`, "POST", {
    redes,
    confirmado: true,
  });

// --- programar todos os aprovados de uma vez ------------------------------------------------------------------------

export interface Ritmo {
  /** "2026-11-02" */
  inicio: string;
  /** "18:00" */
  hora: string;
  /** Dias entre um corte e o seguinte. */
  intervalo: number;
  /** Respeitar a data que o corte já tem no calendário. */
  calendario: boolean;
}

export interface CorteAProgramar extends Medidas {
  numero: number;
  titulo: string;
  video: string | null;
  /** "2026-11-02T18:00", no relógio do canal. */
  data: string;
  do_calendario: boolean;
  redes: string[];
  /** As redes que dá para marcar. */
  livres: string[];
  /** As que o corte pede e não têm conta neste computador. */
  sem_conta: string[];
  problemas: string[];
  falhas: { rede: string; erro: string }[];
}

export interface CorteProgramado extends Medidas {
  numero: number;
  titulo: string;
  video: string | null;
  itens: ItemPublicacao[];
}

export interface Programacao extends Omit<Ritmo, "calendario"> {
  /** A cidade em português ("Nova York") e o nome da base de fusos ("America/New_York"). */
  fuso: string;
  fuso_id: string;
  hoje: string;
  contas: string[];
  modos: Record<string, string>;
  itens: CorteAProgramar[];
  programados: CorteProgramado[];
}

export interface EscolhaDoLote {
  numero: number;
  data: string;
  redes: string[];
}

export interface ResumoDoLote {
  marca: string;
  modos: Record<string, string>;
  itens: (EscolhaDoLote & { titulo: string; resumo: string })[];
}

export function lerProgramacao(ep: string, ritmo?: Ritmo, fora: number[] = []): Promise<Programacao> {
  const parametros = new URLSearchParams(
    ritmo ? { inicio: ritmo.inicio, hora: ritmo.hora, intervalo: String(ritmo.intervalo), calendario: String(ritmo.calendario) } : {},
  );
  if (fora.length) parametros.set("fora", fora.join(","));
  const busca = parametros.toString();
  return pedir<Programacao>(`${caminhoEpisodio(ep)}/programar${busca ? `?${busca}` : ""}`);
}

export const resumoDoLote = (ep: string, itens: EscolhaDoLote[]) =>
  enviarJson<ResumoDoLote>(`${caminhoEpisodio(ep)}/programar/resumo`, "POST", { itens });

export const confirmarLote = (ep: string, itens: EscolhaDoLote[], marca: string) =>
  enviarJson<Pedido>(`${caminhoEpisodio(ep)}/programar`, "POST", { itens, marca, confirmado: true });

// --- legenda ------------------------------------------------------------------------------------

export interface TelaLegenda {
  indice: number;
  inicio: number;
  fim: number;
  linhas: string[];
}

export interface Legenda {
  versao: string;
  telas: TelaLegenda[];
  max_caracteres: number;
}

export const lerLegenda = (ep: string, n: number | string) => pedir<Legenda>(`${caminhoCorte(ep, n)}/legenda`);

export const gravarLegenda = (
  ep: string,
  n: number | string,
  versao: string,
  telas: { indice: number; linhas: string[] }[],
) => enviarJson<{ versao: string; remontar: boolean }>(`${caminhoCorte(ep, n)}/legenda`, "PUT", { versao, telas });

// --- trecho do corte (editor pela transcrição) ---------------------------------------------------

export interface PalavraTrecho {
  texto: string;
  /** Segundos do episódio. */
  inicio: number;
  fim: number;
  /** A voz do vozes.json (null sem ele) e o rótulo com o nome, como no `esteira trecho`. */
  voz: string | null;
  falante: string | null;
  /** Pela regra do `validar`: o corte pode começar (ou terminar) nesta palavra sem cortar uma frase. */
  pode_iniciar: boolean;
  pode_terminar: boolean;
}

export interface OutroCorte {
  numero: number;
  titulo: string;
  inicio: number;
  fim: number;
}

export interface Trecho {
  /** Versão do aprovados.json: a troca só vale para ela. */
  versao: string;
  inicio: number;
  fim: number;
  duracao_episodio: number;
  /** Limites de duração do corte (clipline.toml; padrão 60 e 120 s). */
  minima: number;
  maxima: number;
  /** A janela de transcrição trazida (segundos do episódio). */
  de: number;
  ate: number;
  palavras: PalavraTrecho[];
  /** Outros cortes que aparecem na janela. */
  outros: OutroCorte[];
  preparado: boolean;
  montado: boolean;
  /** O que o `validar` diz do trecho de agora. */
  problemas: string[];
  /** A troca de trecho em andamento (ou a última) deste corte. */
  pedido: Pedido | null;
}

export interface ConferenciaTrecho {
  /** O trecho pedido, já nas fronteiras das palavras. */
  inicio: number;
  fim: number;
  duracao: number;
  mudou: boolean;
  /** Impedem a troca. */
  problemas: string[];
  avisos: string[];
  /** O que muda no corte. */
  resumo: string[];
  /** O que se perde com a troca. */
  perdas: string[];
}

export const lerTrecho = (ep: string, n: number | string, antes = 30, depois = 30) =>
  pedir<Trecho>(`${caminhoCorte(ep, n)}/trecho?antes=${antes}&depois=${depois}`);

export const conferirTrecho = (ep: string, n: number | string, inicio: number, fim: number) =>
  enviarJson<ConferenciaTrecho>(`${caminhoCorte(ep, n)}/trecho/conferir`, "POST", { inicio, fim });

export const trocarTrecho = (ep: string, n: number | string, inicio: number, fim: number, versao: string) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/trecho`, "POST", { inicio, fim, versao, confirmado: true });

/** 724,06 -> "12:04,1"; com hora, "1:02:03,4" (o mesmo texto das mensagens do painel sobre o trecho). */
export function tempoComDecimo(segundos: number): string {
  const decimos = Math.round(Math.max(0, segundos) * 10);
  const total = Math.floor(decimos / 10);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  const resto = `${s},${decimos % 10}`;
  return h ? `${h}:${String(m).padStart(2, "0")}:${resto}` : `${m}:${resto}`;
}

/** 80,94 -> "80,9 s". */
export function segundosTexto(segundos: number): string {
  return `${segundos.toFixed(1).replace(".", ",")} s`;
}

// --- telas principais: colar o link, acompanhar e refazer ---------------------------------------------------------

/** "revisar": há vídeo, mas a esteira não confia nele e diz o motivo. */
export type EstadoDoCorte = "para ver" | "revisar" | "aprovado" | "fazendo" | "erro";

export interface CorteDaFita extends Medidas {
  numero: number;
  titulo: string;
  inicio: number;
  fim: number;
  data: string;
  estado: EstadoDoCorte;
  /** Por que o corte precisa de revisão, em uma frase; vazio nos outros estados. */
  motivo?: string;
  /** Muda quando o corte.mp4 é refeito; null sem vídeo. */
  video: string | null;
  /** De 0 a 10, a média das notas que o agente deu ao escolher o trecho; null num corte escolhido à mão. */
  nota: number | null;
  porque: string;
}

export type EstadoDoFazer = "na fila" | "fazendo" | "parando" | "esperando" | "pronto" | "parado" | "erro" | "interrompido";

export interface EpisodioDaTela {
  nome: string;
  duracao: number;
  /** O formato dos cortes novos deste episódio. */
  formato?: string;
  cortes: CorteDaFita[];
  aviso: string | null;
  /** O assunto pedido, e o que dele não apareceu na conversa. */
  sobre: string;
  sem_assunto: string[];
  /** Fotos já escolhidas pelo agente que ainda não foram baixadas: falta o ok do dono. */
  fotos_esperando: number;
  /** Cortes aprovados que esperam uma data, e cortes que já têm algo na fila de publicação. */
  para_programar: number;
  programados: number;
  andamento: {
    estado: EstadoDoFazer;
    passo: string;
    mensagem: string;
    avisos: string[];
    /** O id do pedido feito no painel, se foi ele que começou. */
    pedido: string;
    vivo: boolean;
  } | null;
}

export interface PedidoFazer {
  id: string;
  alvo: string;
  titulo: string;
  estado: EstadoDoFazer;
  mensagem: string;
  episodio: string;
  fotos: boolean;
  quantos: number | null;
  /** O assunto pedido; vazio sem assunto. */
  sobre: string | null;
  /** Quantos cortes a mais, num episódio que já tinha os dele. */
  mais?: number | null;
  /** A aparência escolhida na página Criar; vazia, a do canal. */
  estilo?: string;
  /** O formato pedido; vazio, o do canal. */
  formato?: string;
}

export interface Inicio {
  passos: string[];
  pedidos: PedidoFazer[];
  episodios: EpisodioDaTela[];
  pode_fazer: boolean;
  videos: string[];
  /** Os formatos que dá para pedir e o que o canal usa. */
  formatos?: FormatoDoVideo[];
  formato_do_canal?: string;
}

export interface VideoLido {
  titulo: string;
  canal: string;
  canal_id: string;
  duracao: number | null;
  autorizado: boolean;
}

export interface Conferencia {
  feita: boolean;
  itens: { grave: boolean; mensagem: string; conserto: string; em: number | null }[];
}

export const lerInicio = () => pedir<Inicio>("/api/inicio");
export const consultarVideo = (alvo: string) => enviarJson<VideoLido>("/api/fazer/consultar", "POST", { alvo });
export const pedirCortes = (alvo: string, quantos: number | null, direito: boolean, fotos: boolean, sobre: string, estilo = "", formato = "") =>
  enviarJson<PedidoFazer>("/api/fazer", "POST", { alvo, quantos, direito, fotos, sobre, ...(estilo ? { estilo } : {}), ...(formato ? { formato } : {}) });
export const pararFazer = (id: string) =>
  enviarJson<PedidoFazer>(`/api/fazer/${encodeURIComponent(id)}/parar`, "POST", { confirmado: true });
export const continuarEpisodio = (ep: string, fotos = false) =>
  enviarJson<PedidoFazer>(`${caminhoEpisodio(ep)}/continuar`, "POST", { confirmado: true, fotos });
/** Mais cortes num episódio que já tem os dele; os que existem ficam como estão. */
export const pedirMaisCortes = (ep: string, quantos: number, fotos: boolean) =>
  enviarJson<PedidoFazer>(`${caminhoEpisodio(ep)}/mais`, "POST", { confirmado: true, quantos, fotos });
export const lerConferencia = (ep: string, n: number | string) =>
  pedir<Conferencia>(`${caminhoCorte(ep, n)}/conferencia`);
/** `botoes`: vários da aparência de uma vez, numa montagem só. */
export const refazerCorte = (ep: string, n: number | string, pedido: { botao: string } | { botoes: string[] } | { texto: string }) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/refazer`, "POST", pedido);
export const urlDoPacote = (ep: string, n: number | string, versao: string) =>
  `${caminhoCorte(ep, n)}/pacote.zip?v=${encodeURIComponent(versao)}`;

/** Uma legenda já traduzida: o .srt sempre, e o segundo vídeo quando foi pedido. */
export interface TraducaoPronta {
  /** "en" */
  idioma: string;
  video: boolean;
  /** O corte mudou depois dela. */
  antiga: boolean;
}
export interface Traducoes {
  /** O idioma falado no episódio. */
  de: string;
  /** Os que dá para pedir. */
  idiomas: string[];
  /** Só os cortes que já têm vídeo. */
  cortes: { numero: number; titulo: string; prontas: TraducaoPronta[] }[];
}
/** Sem `n`, o episódio inteiro. */
const caminhoDaTraducao = (ep: string, n?: number | string) => (n === undefined ? caminhoEpisodio(ep) : caminhoCorte(ep, n));
export const lerTraducoes = (ep: string, n?: number | string) => pedir<Traducoes>(`${caminhoDaTraducao(ep, n)}/traducoes`);
export const pedirTraducao = (ep: string, n: number | string | undefined, para: string, video: boolean) =>
  enviarJson<Pedido>(`${caminhoDaTraducao(ep, n)}/traduzir`, "POST", { confirmado: true, para, video });
export const urlDaTraducao = (ep: string, n: number | string, idioma: string, tipo: "srt" | "mp4") =>
  `${caminhoCorte(ep, n)}/traducoes/${idioma}.${tipo}`;

/** Um quadro separado para servir de capa. */
export interface QuadroDaCapa {
  numero: number;
  /** Segundo do vídeo pronto. */
  tempo: number;
  nota: number;
  rosto: boolean;
  olhos: "parecem abertos" | "conferir" | "não medidos";
  imagem: string;
}
export interface Capas {
  prontas: boolean;
  /** Havia quadros separados, e o vídeo mudou depois deles. */
  mudou: boolean;
  /** null: cada rede usa a capa dela. */
  escolhida: number | null;
  capas: QuadroDaCapa[];
}
export const lerCapas = (ep: string, n: number | string) => pedir<Capas>(`${caminhoCorte(ep, n)}/capas`);
export const separarCapas = (ep: string, n: number | string) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/capas`, "POST", CONFIRMADO);
export const escolherCapa = (ep: string, n: number | string, numero: number | null) =>
  enviarJson<Capas>(`${caminhoCorte(ep, n)}/capas`, "PUT", { numero });

export interface EstiloDoCorte {
  nome: string;
  /** Com os ajustes pedidos, fica igual ao corte de agora. */
  igual: boolean;
  /** O gancho está ligado. */
  gancho: boolean;
  /** Há lugar para ele no começo do corte, sem cobrir o rosto. */
  cabe?: boolean;
  /** Os ajustes de legenda que ainda mudam alguma coisa. */
  pode: string[];
  imagem: string;
}
export interface Aparencia {
  em_uso: string;
  /** A frase do gancho; vazia num corte sem gancho. */
  gancho: string;
  /** false: o vídeo do episódio não está aqui, e a amostra sai num fundo liso. */
  tem_video: boolean;
  estilos: EstiloDoCorte[];
}
export const lerAparencia = (ep: string, n: number | string, ajustes: string[] = []) =>
  pedir<Aparencia>(`${caminhoCorte(ep, n)}/aparencia${ajustes.length ? `?${ajustes.map((a) => `ajuste=${encodeURIComponent(a)}`).join("&")}` : ""}`);

/** Uma parte do quadro original: o centro e o zoom, em frações dele. */
export interface JanelaDoQuadro {
  x: number;
  y: number;
  /** 1 usa a altura inteira do quadro; 2, a metade. */
  zoom: number;
  /** Largura dividida pela altura da janela, em frações do quadro original. */
  proporcao: number;
  /** Onde ela aparece no vídeo pronto, em frações da altura e da largura dele. Sem as duas últimas, a largura toda. */
  topo: number;
  altura: number;
  esquerda?: number;
  largura?: number;
}
export interface CenaDoCorte {
  numero: number;
  /** Segundo do vídeo pronto em que ela começa e quanto dura. */
  em: number;
  dura: number;
  tela: "cheio" | "medio" | "faixa" | "dupla" | "dividida" | "inteiro" | "conteudo" | "cartao";
  /** A janela acompanha a pessoa. */
  segue: boolean;
  janelas: JanelaDoQuadro[];
  imagem: string;
}
export interface Cenas extends Medidas {
  disponivel: boolean;
  motivo: string;
  versao: string;
  /** A altura da legenda na tela, em fração. */
  legenda: number;
  /** Largura dividida pela altura do vídeo original. */
  forma: number;
  cenas: CenaDoCorte[];
}
export interface MudancaDeCena {
  numero: number;
  /** "cheio" ou "inteiro" troca o jeito de mostrar; "" mantém. */
  tela: "cheio" | "inteiro" | "";
  janelas: { x: number; y: number; zoom: number }[];
}
export const lerCenas = (ep: string, n: number | string) => pedir<Cenas>(`${caminhoCorte(ep, n)}/cenas`);
export const reenquadrar = (ep: string, n: number | string, versao: string, cenas: MudancaDeCena[]) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/cenas`, "POST", { confirmado: true, versao, cenas });

/** Uma frase do corte; os tempos são do episódio, menos `em`, que é do vídeo pronto. */
export interface FraseDoCorte {
  inicio: number;
  fim: number;
  texto: string;
  /** Já foi tirada do corte e pode voltar. */
  fora: boolean;
  em: number | null;
  /** Por que ela não pode sair; vazio quando pode. */
  porque_fica: string;
  /** O começo que a pessoa repetiu e que pode sair sozinho. */
  recomeco: { inicio: number; fim: number; texto: string } | null;
  palavras?: { texto: string; inicio: number; fim: number }[];
  /** As palavras que podem sair sem levar a frase: [primeira, última], nas posições de `palavras`. */
  soltas?: [number, number][];
}
export type PedidoFrases = { tirar: [number, number][] } | { devolver: [number, number][] };
export const lerFrases = (ep: string, n: number | string) =>
  pedir<{ frases: FraseDoCorte[] }>(`${caminhoCorte(ep, n)}/frases`).then((r) => r.frases);
export const mudarFrases = (ep: string, n: number | string, corpo: PedidoFrases) =>
  enviarJson<Pedido>(`${caminhoCorte(ep, n)}/frases`, "POST", { confirmado: true, ...corpo });
export const urlDaCapa = (ep: string, n: number | string, versao: string) =>
  `${caminhoCorte(ep, n)}/capa?v=${encodeURIComponent(versao)}`;
/** 1:32:10, ou 4:05 quando não chega a uma hora. */
export function relogio(segundos: number): string {
  const s = Math.max(0, Math.round(segundos));
  const [h, m, r] = [Math.floor(s / 3600), Math.floor((s % 3600) / 60), String(s % 60).padStart(2, "0")];
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${r}` : `${m}:${r}`;
}
