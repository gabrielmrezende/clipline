// Os exemplos vêm do pytest (tests/test_motivos.py confere que são os que o servidor manda).
import exemplos from "../../tests/dados_motivos.json";
import { explicar, explicarTodos, redeDoMotivo } from "./motivos";
import { gravarIdioma } from "./textos";

describe("motivos em palavras simples", () => {
  afterEach(() => gravarIdioma("pt"));

  // Os motivos do servidor não terminam em ponto: a frase com ponto é a nossa.
  for (const idioma of ["pt", "en"] as const) {
    it.each(exemplos)(`${idioma}: %s`, (motivo: string) => {
      gravarIdioma(idioma);
      const frase = explicar(motivo);
      expect(frase).not.toMatch(/video-final|post\.md|ffprobe|data:|[—–→]|undefined/);
      expect(frase).toMatch(/^((YouTube|Instagram|TikTok): \p{Ll}|\p{Lu}).*\.$/u);
    });
  }

  it("a resposta de uma rede, que não está na lista, aparece como veio", () => {
    expect(explicar("youtube: cota esgotada (HTTP 403)")).toBe("YouTube: cota esgotada (HTTP 403)");
    expect(redeDoMotivo("tiktok: x")).toBe("tiktok");
    expect(redeDoMotivo("data no passado")).toBeNull();
  });

  it("a mesma frase em várias redes aparece uma vez", () => {
    const falta = ["youtube: falta o crédito da música: X", "tiktok: falta o crédito da música: X"];
    expect(explicarTodos(falta, ["youtube", "tiktok"])).toEqual(["Falta no texto o crédito da música."]);
    expect(explicarTodos(falta, ["youtube", "instagram", "tiktok"])).toEqual(["YouTube, TikTok: falta no texto o crédito da música."]);
  });
});
