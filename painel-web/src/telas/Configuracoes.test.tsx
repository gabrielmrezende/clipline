import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, vi } from "vitest";
import { Configuracoes } from "./Configuracoes";

function resposta(corpo: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } }),
  );
}

const CONFIG = () => ({
  provedor: "openai",
  provedores: {
    openai: { modelo: "gpt-image-1", qualidade: "low", preco_usd: 0.05 },
    google: { modelo: "imagen-4", qualidade: "standard", preco_usd: 0.04 },
  },
  chaves: { openai: true, google: false },
});

const VIGIA = () => ({
  ligada: true as boolean | null,
  olhou: "2026-12-27T14:17:00-03:00",
  mensagem: "Nada novo.",
  canais: 1,
  por_dia: 1,
  na_fila: 0,
  videos: [] as unknown[],
  comando: ".venv\\Scripts\\python.exe -m esteira vigiar --ligar",
});

let vigia: ReturnType<typeof VIGIA> | null;
let puts: any[];
let getResp: () => Promise<Response>;
let putResp: (corpo: any) => Promise<Response>;

beforeEach(() => {
  puts = [];
  vigia = null;
  getResp = () => resposta(CONFIG());
  putResp = (corpo) => resposta({ ...CONFIG(), ...corpo });
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      if (url === "/api/vigia" && vigia) return resposta(vigia);
      if (url !== "/api/configuracoes/imagens") return resposta({ detail: "?" }, 404);
      if (init?.method === "PUT") {
        const corpo = JSON.parse(String(init.body));
        puts.push(corpo);
        return putResp(corpo);
      }
      return getResp();
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function montar() {
  const r = render(
    <MemoryRouter>
      <Configuracoes />
    </MemoryRouter>,
  );
  await act(async () => {});
  return r;
}

describe("Configuracoes", () => {
  it("mostra Conectado ou o comando conforme as chaves", async () => {
    await montar();
    expect(screen.getByText("Conectado")).toBeTruthy();
    expect(screen.getByText("Rode python -m esteira imagens conectar google")).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "Provedor" })).toHaveProperty("value", "openai");
    expect(screen.getByLabelText("Modelo (openai)")).toHaveProperty("value", "gpt-image-1");
    expect(screen.getByLabelText("Preço por imagem em US$ (google)")).toHaveProperty("value", "0.04");
  });

  it("nenhum campo pede a chave", async () => {
    const { container } = await montar();
    expect(container.querySelector('input[type="password"]')).toBeNull();
    expect(screen.queryByLabelText(/chave/i)).toBeNull();
  });

  it("Salvar manda o PUT com o corpo certo e confirma", async () => {
    await montar();
    fireEvent.change(screen.getByRole("combobox", { name: "Provedor" }), { target: { value: "google" } });
    fireEvent.change(screen.getByLabelText("Modelo (google)"), { target: { value: "imagen-5" } });
    fireEvent.change(screen.getByLabelText("Qualidade (google)"), { target: { value: "high" } });
    fireEvent.change(screen.getByLabelText("Preço por imagem em US$ (google)"), { target: { value: "0.06" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await act(async () => {});
    expect(puts).toEqual([
      {
        provedor: "google",
        provedores: {
          openai: { modelo: "gpt-image-1", qualidade: "low", preco_usd: 0.05 },
          google: { modelo: "imagen-5", qualidade: "high", preco_usd: 0.06 },
        },
      },
    ]);
    expect(screen.getByText("Configurações salvas.")).toBeTruthy();
  });

  it("mostra o detail do 422 do PUT", async () => {
    putResp = () => resposta({ detail: "Preço fora do limite." }, 422);
    await montar();
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await act(async () => {});
    expect(screen.getByRole("alert").textContent).toBe("Preço fora do limite.");
    expect(screen.queryByText("Configurações salvas.")).toBeNull();
  });

  it("preço vazio ou negativo é bloqueado antes do PUT", async () => {
    await montar();
    const preco = screen.getByLabelText("Preço por imagem em US$ (openai)");
    fireEvent.change(preco, { target: { value: "-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await act(async () => {});
    expect(puts).toEqual([]);
    expect(screen.getByRole("alert").textContent).toContain("preço");
    fireEvent.change(preco, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await act(async () => {});
    expect(puts).toEqual([]);
    expect(screen.getByRole("alert").textContent).toContain("preço");
  });

  it("se o GET falha, mostra a mensagem sem derrubar a tela", async () => {
    getResp = () => resposta({ detail: "Provedor desconhecido: xyz." }, 422);
    await montar();
    expect(screen.getByRole("alert").textContent).toBe("Provedor desconhecido: xyz.");
    expect(screen.getByRole("heading", { name: "Configurações" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Voltar ao início" })).toBeTruthy();
  });
});

describe("Episódio novo", () => {
  const secao = () => screen.getByRole("region", { name: "Episódio novo" });

  it("ligada: diz quando olhou, o que fez, e não mostra o comando", async () => {
    vigia = {
      ...VIGIA(),
      na_fila: 2,
      videos: [
        { titulo: "Meu Podcast #12", estado: "pronto", motivo: "3 cortes", quando: "2026-12-27T10:00:00-03:00", pasta: "Ep 12 - Ana", prontos: 3, precisam: 0 },
        { titulo: "Meu Podcast #11", estado: "parou", motivo: "o Claude não respondeu", quando: "2026-12-26T10:00:00-03:00", pasta: "", prontos: 0, precisam: 0 },
      ],
    };
    await montar();
    expect(secao().textContent).toContain("A vigia está ligada.");
    expect(secao().textContent).toMatch(/Olhou por último em \d{2}\/\d{2}\/\d{4}, \d{2}:\d{2}\. Nada novo\./);
    expect(secao().textContent).toContain("2 episódios esperam a vez. O limite é de 1 por dia.");
    expect(screen.getByRole("link", { name: "Meu Podcast #12" }).getAttribute("href")).toBe("/episodios/Ep%2012%20-%20Ana");
    expect(screen.queryByRole("link", { name: "Meu Podcast #11" })).toBeNull();
    expect(secao().textContent).toContain("o Claude não respondeu");
    expect(secao().textContent).not.toContain("--ligar");
  });

  it("desligada e sem canal: mostra o que falta e o comando", async () => {
    vigia = { ...VIGIA(), ligada: false, olhou: "", mensagem: "", canais: 0 };
    await montar();
    expect(secao().textContent).toContain("A vigia está desligada.");
    expect(secao().textContent).toContain("[automatico] canais");
    expect(secao().textContent).toContain("esteira vigiar --ligar");
    expect(secao().textContent).not.toContain("Olhou por último");
  });

  it("agendador sem resposta não vira desligada, e sem a rota a tela continua", async () => {
    vigia = { ...VIGIA(), ligada: null };
    const { unmount } = await montar();
    expect(secao().textContent).toContain("Não deu para conferir");
    unmount();
    vigia = null;
    await montar();
    expect(screen.queryByRole("region", { name: "Episódio novo" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("button", { name: "Salvar" })).toBeTruthy();
  });
});
