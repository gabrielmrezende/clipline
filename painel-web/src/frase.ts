import { ErroApi } from "./api";
import { textos } from "./textos";

/** O que dizer de um erro: a frase do servidor, ou uma geral. */
export const frase = (x: unknown) => (x instanceof ErroApi ? x.detail : textos().erro);
