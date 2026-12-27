import { lerIdioma, textos } from "./textos";

// As datas vêm no relógio do canal ("2026-11-02T18:00"). Lidas como UTC e escritas como UTC, elas não mudam com o
// fuso do navegador de quem abriu o painel.
const comoUtc = (data: string) => new Date(`${data.slice(0, 16)}Z`);
const local = () => (lerIdioma() === "pt" ? "pt-BR" : "en");

/** "segunda-feira, 2 de novembro" */
export const dia = (data: string) =>
  comoUtc(data).toLocaleDateString(local(), { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });

/** "segunda-feira"; vazio se a data está incompleta. */
export const diaDaSemana = (data: string) =>
  Number.isNaN(comoUtc(data).getTime()) ? "" : comoUtc(data).toLocaleDateString(local(), { weekday: "long", timeZone: "UTC" });

/** "2 de nov." */
export const diaCurto = (data: string) => comoUtc(data).toLocaleDateString(local(), { day: "numeric", month: "short", timeZone: "UTC" });

/** "2 de nov., 18:00"; uma data ilegível fica como veio. */
export function quandoCurto(data: string): string {
  const lida = comoUtc(data.replace(" ", "T"));
  if (Number.isNaN(lida.getTime())) return data;
  return lida.toLocaleString(local(), { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: "UTC" });
}

/** "segunda-feira, 2 de novembro às 18:00"; vazio se a data está incompleta. */
export function quando(data: string): string {
  if (Number.isNaN(comoUtc(data).getTime())) return "";
  const hora = comoUtc(data).toLocaleTimeString(local(), { hour: "numeric", minute: "2-digit", timeZone: "UTC" });
  return textos().programar.quando(dia(data), hora.replace(/ /g, "\u00a0"));
}
