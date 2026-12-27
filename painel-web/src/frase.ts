import { ErroApi } from "./api";
import { doServidor } from "./servidor";
import { textos } from "./textos";

/** O que dizer de um erro: a frase do servidor, ou uma geral. */
export const frase = (x: unknown) => (x instanceof ErroApi ? doServidor(x.detail) : textos().erro);
