import { Textos, textos } from "./textos";

export const NOMES: Record<string, string> = { youtube: "YouTube", instagram: "Instagram", tiktok: "TikTok" };

type Frase = (t: Textos["motivos"], partes: string[]) => string;

// Os motivos do `publicar agendar`, escritos para o terminal, em palavras simples. O tests/dados_motivos.json tem um
// exemplo de cada; o pytest confere que são os que o servidor manda, e o motivos.test.ts, que todos têm tradução.
const FRASES: [RegExp, Frase][] = [
  [/^video-final\/ sem vídeo/, (t) => t.semVideo],
  [/^video-final\/ com \d+ vídeos/, (t) => t.muitosVideos],
  [/^vídeo ilegível/, (t) => t.ilegivel],
  [/^vídeo (\d+)x(\d+), esperado (\d+)x(\d+)/, (t, [l, a, largura, altura]) => t.formato(`${l}x${a}`, `${largura}x${altura}`)],
  [/^vídeo final mais antigo/, (t) => t.antigo],
  [/^vídeo com ([\d:]+); o Shorts aceita até ([\d:]+)/, (t, [tem, limite]) => t.longo(tem, limite)],
  [/^post\.md não encontrado/, (t) => t.semTextos],
  [/^post\.md sem a seção ## (.+)/, (t, [rede]) => t.semTexto(rede)],
  [/^post\.md: a seção ## YouTube/, (t) => t.semTituloOuDescricao],
  [/^título vazio/, (t) => t.semTitulo],
  [/^título com mais de (\d+)/, (t, [n]) => t.tituloLongo(n)],
  [/^(?:descrição|texto) com mais de (\d+)/, (t, [n]) => t.textoLongo(n)],
  [/com < ou >/, (t) => t.sinais],
  [/^falta o crédito da música/, (t) => t.creditoMusica],
  [/^texto vazio/, (t) => t.vazio],
  [/^mais de (\d+) hashtags/, (t, [n]) => t.hashtags(n)],
  [/^falta o aviso de IA/, (t) => t.avisoIa],
  [/^falta o crédito da foto \S+ \((.+)\)/, (t, [autor]) => t.creditoFoto(autor)],
  [/^tags com mais de (\d+)/, (t, [n]) => t.tags(n)],
  [/^playlist inválida/, (t) => t.playlist],
  [/miniatura/, (t) => t.miniatura],
  [/^corte \d+ já agendado/, (t) => t.naFila],
  [/^corte \d+ não está no aprovados/, (t) => t.sumiu],
  [/^data no passado/, (t) => t.passou],
  [/^data inválida/, (t) => t.semData],
  [/^data: ([\d:]+) não existe em .+ Use ([\d:]+)/, (t, [hora, use]) => t.naoExiste(hora, use)],
  [/^conta não conectada/, (t) => t.semConta],
  [/^nenhuma rede escolhida/, (t) => t.semRede],
  [/mudaram desde o resumo/, (t) => t.mudou],
];

/** A rede de quem o motivo fala; null quando é do corte inteiro. */
export const redeDoMotivo = (motivo: string) => /^(youtube|instagram|tiktok): /.exec(motivo)?.[1] ?? null;

/** O motivo é a data, que se resolve na própria linha? */
export const motivoDeData = (motivo: string) => /^data\b/.test(motivo);

/** O motivo em palavras simples. O que não está na lista (a resposta de uma rede, por exemplo) aparece como veio. */
export function explicar(motivo: string): string {
  const { rede, frase } = separar(motivo);
  return rede ? depoisDe(NOMES[rede], frase) : frase;
}

/** Os motivos de uma linha, sem repetir a frase que vale para mais de uma das redes marcadas. */
export function explicarTodos(motivos: string[], redes: string[]): string[] {
  const porFrase = new Map<string, string[]>();
  for (const { rede, frase } of motivos.map(separar)) porFrase.set(frase, [...(porFrase.get(frase) ?? []), ...(rede ? [rede] : [])]);
  return [...porFrase].map(([frase, delas]) =>
    delas.length === 0 || delas.length === redes.length ? frase : depoisDe(delas.map((r) => NOMES[r]).join(", "), frase),
  );
}

/** "YouTube: falta o título.", com a minúscula que vem depois dos dois-pontos. */
function depoisDe(redes: string, frase: string): string {
  const nossa = frase.endsWith("."); // a resposta de uma rede fica como veio: pode começar por um nome
  return `${redes}: ${nossa ? frase[0].toLowerCase() + frase.slice(1) : frase}`;
}

function separar(motivo: string): { rede: string | null; frase: string } {
  const rede = redeDoMotivo(motivo);
  const resto = rede ? motivo.replace(/^(?:(?:youtube|instagram|tiktok): )+/, "") : motivo;
  const t = textos().motivos;
  for (const [padrao, escrever] of FRASES) {
    const achado = padrao.exec(resto);
    if (achado) return { rede, frase: escrever(t, achado.slice(1)) };
  }
  return { rede, frase: resto };
}
