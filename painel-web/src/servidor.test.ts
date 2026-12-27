// Os exemplos são os mesmos do pytest (tests/test_frases_do_painel.py confere que o servidor ainda escreve assim).
import exemplos from "../../tests/dados_servidor.json";
import { ErroApi } from "./api";
import { frase } from "./frase";
import { FRASES, abreFrase, doServidor } from "./servidor";
import { gravarIdioma } from "./textos";

const frases = exemplos.map(([texto]) => texto);

describe("as frases do servidor", () => {
  afterEach(() => gravarIdioma("pt"));

  it.each(frases)("em inglês: %s", (texto) => {
    gravarIdioma("en");
    const dita = doServidor(texto);
    expect(dita).not.toBe(texto);
    // Fora das aspas (a fala é do vídeo, e fica como é), nada em português, nem um pedaço que a troca deixou para trás.
    const nossa = dita.replace(/“[^”]*”|"[^"]*"|\S+\.mp4|Brasília|Nova York/g, "");
    expect(nossa).not.toMatch(/[ãõçáéíóúâêô]|\$\d|undefined|\b(?:do|da|que|não|em|com|para|vídeo|corte|legenda|foto)\b/i);
  });

  it("nenhuma tradução sem exemplo", () => {
    gravarIdioma("en");
    const soltas = FRASES.filter(([padrao]) => !frases.some((f) => padrao.test(f)));
    // As partes da linha da capa e dos modos só aparecem dentro de outra frase; as do painel fora do ar, só no navegador.
    const conhecidas = /^\^(?:a \(\\d\)|vai|no YouTube|TikTok: esc|nenhuma|a capa|escolha|\(\.\+\): o prim|YouTube: a que|privado|agendado|rascunho|direto|Não consegui falar|Erro )/;
    expect(soltas.map(([p]) => p.source).filter((p) => !conhecidas.test(p))).toEqual([]);
  });

  it("em português, e no que não está na lista, a frase fica como veio", () => {
    expect(doServidor("o corte está mudo")).toBe("o corte está mudo");
    gravarIdioma("en");
    expect(doServidor("HTTP 403 na Wikimedia")).toBe("HTTP 403 na Wikimedia");
    expect(abreFrase("o corte está mudo")).toBe("The clip is silent");
    expect(frase(new ErroApi(0, "Não consegui falar com o painel. Ele ainda está aberto?"))).toBe("I couldn't reach the panel. Is it still open?");
    expect(frase(new ErroApi(500, "Erro 500."))).toBe("Error 500.");
  });

  it("os tempos e a data saem no jeito do inglês", () => {
    gravarIdioma("en");
    expect(doServidor("imagem parada em 0:01.0 a 0:04.0, 0:08.0 a 0:12.0 e mais 2")).toBe("frozen picture at 0:01.0 to 0:04.0, 0:08.0 to 0:12.0 and 2 more");
    expect(doServidor("Data: domingo, 08/11/2026 às 18:00 (Brasília)")).toMatch(/^Date: Sunday, November 8, 2026 at 6:00\sPM \(Brasília\)$/);
    expect(doServidor("Capa: a 2, quadro em 6,2 s (capa-2.jpg); vai para Instagram e TikTok; vai como miniatura para o YouTube.")).toBe(
      "Cover: number 2, frame at 6.2 s; goes to Instagram and TikTok; goes to YouTube as the thumbnail.",
    );
  });
});
