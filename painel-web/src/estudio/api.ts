import { ErroApi, enviarJson, pedir, pedirBlob } from "../api";
import { RAIZ } from "./enderecos";
import { textosDoEstudio } from "./textos";
import type { Mudanca, Opcoes, Projeto, Resumo, Skill, Tarefa, Trabalho, Valor, Vozes } from "./tipos";

const do_ = (id: string) => `${RAIZ}/projetos/${encodeURIComponent(id)}`;

export const lerSkills = () => pedir<Skill[]>(`${RAIZ}/skills`);
export const lerOpcoes = () => pedir<Opcoes>(`${RAIZ}/opcoes`);
export const esquecerCostume = (skill: string) =>
  pedir<void>(`${RAIZ}/skills/${encodeURIComponent(skill)}/costume`, { method: "DELETE" });
export const tirarEstilo = (skill: string, estilo: string) =>
  pedir<void>(`${RAIZ}/skills/${encodeURIComponent(skill)}/estilos/${encodeURIComponent(estilo)}`, { method: "DELETE" });
export const guardarEstilo = (id: string, nome: string) => enviarJson<{ id: string }>(`${do_(id)}/estilo/guardar`, "POST", { nome });
export const aprender = (ligado: boolean) => enviarJson<void>(`${RAIZ}/aprender`, "PUT", { ligado });
export { miniatura } from "./enderecos";
export const retratoDoEstilo = (skill: string, estilo: string, idioma: string) =>
  `${RAIZ}/skills/${encodeURIComponent(skill)}/estilos/${encodeURIComponent(estilo)}.webp?idioma=${idioma}`;
export const lerVozes = (idioma: string) => pedir<Vozes>(`${RAIZ}/vozes?${new URLSearchParams({ idioma })}`);
/** Uma frase curta nesta voz, na língua do vídeo. Na primeira vez o computador ainda precisa gerar. */
export const amostraDaVoz = (id: string, idioma: string, parar: AbortSignal) =>
  pedirBlob(`${RAIZ}/vozes/${encodeURIComponent(id)}/amostra?${new URLSearchParams({ idioma })}`, { signal: parar });

/** O som de um arquivo enviado, pelo endereço que o servidor deu. */
export const somDoProjeto = (url: string, parar: AbortSignal) => pedirBlob(url, { signal: parar });

export const lerProjetos = () => pedir<Resumo[]>(`${RAIZ}/projetos`);
export const lerProjeto = (id: string) => pedir<Projeto>(do_(id));
export const lerAndamento = (id: string) => pedir<Trabalho | null>(`${do_(id)}/andamento`);

export interface NovoProjeto {
  skill: string;
  nome: string;
  preset: string;
  formato: string;
  ajustes: Record<string, Valor>;
}

export const criarProjeto = (novo: NovoProjeto) => enviarJson<Projeto>(`${RAIZ}/projetos`, "POST", novo);

export type Preferencias = Partial<Pick<Projeto, "nome" | "preset" | "formato" | "pedido" | "ajustes">>;
export const mudarProjeto = (id: string, campos: Preferencias) => enviarJson<Projeto>(do_(id), "PATCH", campos);

export const apagarProjeto = (id: string) => pedir<{ lixeira: string; voltar: string }>(do_(id), { method: "DELETE" });
export const voltarDaLixeira = (nome: string) =>
  pedir<Resumo>(`${RAIZ}/lixeira/${encodeURIComponent(nome)}/voltar`, { method: "POST" });

export interface Aproveitar {
  skill: string;
  usar: "material" | "video";
  nome: string;
  preset: string;
}
export const aproveitar = (id: string, corpo: Aproveitar) =>
  enviarJson<Projeto & { sobraram: string[] }>(`${do_(id)}/aproveitar`, "POST", corpo);

/** O nome do arquivo dentro do projeto, sem a pasta. */
export const nomeNoProjeto = (arquivo: string) => arquivo.replace(/^midias\//, "");
const midia = (id: string, arquivo: string) => `${do_(id)}/midias/${encodeURIComponent(nomeNoProjeto(arquivo))}`;

export const digitarTexto = (id: string, papel: string, texto: string) =>
  enviarJson<Projeto>(`${do_(id)}/texto`, "PUT", { papel, texto });
export const tirarArquivo = (id: string, arquivo: string) => pedir<Projeto>(midia(id, arquivo), { method: "DELETE" });
export const arrumarArquivo = (id: string, arquivo: string, campos: { papel?: string; posicao?: number }) =>
  enviarJson<Projeto>(midia(id, arquivo), "PATCH", campos);

export interface Envio {
  arquivo: File;
  papel: string;
  noLugarDe?: string;
  /** De 0 a 1, com os bytes que já saíram daqui. */
  aoAndar: (parte: number) => void;
  parar: AbortSignal;
}

/** Envia por XMLHttpRequest: o `fetch` não conta quanto já foi. */
export function enviarArquivo(id: string, { arquivo, papel, noLugarDe, aoAndar, parar }: Envio): Promise<Projeto> {
  const busca = new URLSearchParams({ nome: arquivo.name, papel });
  if (noLugarDe) busca.set("no_lugar_de", nomeNoProjeto(noLugarDe));
  return new Promise((resolver, recusar) => {
    const t = textosDoEstudio().arquivos;
    const pedido = new XMLHttpRequest();
    pedido.open("PUT", `${do_(id)}/midias?${busca}`);
    pedido.responseType = "text";
    pedido.setRequestHeader("Content-Type", "application/octet-stream");
    pedido.upload.onprogress = (e) => e.lengthComputable && e.total > 0 && aoAndar(e.loaded / e.total);
    pedido.onerror = () => recusar(new ErroApi(0, t.caiu));
    pedido.onabort = () => recusar(new DOMException("parado", "AbortError"));
    pedido.onload = () => {
      let corpo: Record<string, unknown> | null = null;
      try {
        corpo = JSON.parse(pedido.responseText);
      } catch {
        /* uma resposta que não é do painel */
      }
      if (pedido.status >= 200 && pedido.status < 300 && corpo) resolver(corpo as unknown as Projeto);
      else recusar(new ErroApi(pedido.status, typeof corpo?.detail === "string" ? corpo.detail : t.falhou, corpo));
    };
    if (parar.aborted) return recusar(new DOMException("parado", "AbortError"));
    parar.addEventListener("abort", () => pedido.abort(), { once: true });
    pedido.send(arquivo);
  });
}

export const mudarLinha = (id: string, mudancas: Mudanca[]) => enviarJson<Projeto>(`${do_(id)}/mudar`, "POST", { mudancas });
export const desfazer = (id: string) => pedir<Projeto>(`${do_(id)}/desfazer`, { method: "POST" });
export const refazer = (id: string) => pedir<Projeto>(`${do_(id)}/refazer`, { method: "POST" });

/** `vez` muda a cada ajuste: o navegador não mostra a imagem de antes. */
export const quadro = (id: string, numero: number, largura: number, vez: string | number) =>
  `${do_(id)}/quadro/${numero}.jpg?largura=${largura}&v=${vez}`;

/** Só para o vídeo final: a qualidade e, se a pessoa pediu, o tamanho máximo de uma cópia menor. */
export interface ComoExportar {
  qualidade: "leve" | "normal" | "maxima";
  ate_mb: number;
}
export const fazer = (id: string, faz: Tarefa, presets: string[] = [], como?: ComoExportar) =>
  enviarJson<Trabalho>(`${do_(id)}/fazer/agora`, "POST", { faz, presets, ...como });
export const parar = (id: string) => pedir<unknown>(`${do_(id)}/fazer/parar`, { method: "POST" });
export const escolherVersao = (id: string, preset: string) =>
  pedir<Trabalho>(`${do_(id)}/escolher/${encodeURIComponent(preset)}`, { method: "POST" });
export const arquivoDoProjeto = (id: string, nome: string) => `${do_(id)}/arquivo/${nome}?baixar=true`;
