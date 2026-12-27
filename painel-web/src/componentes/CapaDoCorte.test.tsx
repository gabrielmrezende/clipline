import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { resposta } from "../testes/abrir";
import { CapaDoCorte } from "./CapaDoCorte";

const URL = "/api/episodios/Ep/cortes/2/capas";
const quadro = (numero: number, extra: object = {}) => ({ numero, tempo: numero * 3, nota: 1, rosto: true, olhos: "parecem abertos", imagem: `${URL}/${numero}.jpg`, ...extra });
const PRONTAS = { prontas: true, mudou: false, escolhida: null, capas: [quadro(1), quadro(2, { olhos: "conferir" }), quadro(3)] };
const pedido = { id: "c1", episodio: "Ep", numero: 2, arquivo: "", volume_db: 0, estado: "montando", mensagem: "", avisos: [], anterior: null, criado: 1, terminado: null, tipo: "capas", cortes: [2] };

let capas: object;
let gravar: (corpo: { numero: number | null }) => Response;
let chamadas: { metodo: string; corpo: unknown }[];

beforeEach(() => {
  chamadas = [];
  capas = PRONTAS;
  gravar = ({ numero }) => resposta({ ...PRONTAS, escolhida: numero });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/tarefas/c1") return resposta({ ...pedido, estado: "pronto" });
    if (url !== URL) return resposta({ detail: url }, 404);
    if (!init?.method || init.method === "GET") return resposta(capas);
    const corpo = JSON.parse(String(init.body));
    chamadas.push({ metodo: init.method, corpo });
    if (init.method === "PUT") return gravar(corpo);
    capas = PRONTAS;
    return resposta(pedido, 202);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const mostrar = (ocupado = false) => render(<CapaDoCorte ep="Ep" n="2" sinal={0} ocupado={ocupado} />);

describe("Capa do corte", () => {
  it("três quadros em botões de rádio; escolher grava e diz onde vale", async () => {
    mostrar();
    const segundo = await screen.findByRole("radio", { name: /Quadro 2, em 0:06/ });
    expect(screen.getAllByRole("radio")).toHaveLength(4);
    expect(screen.getByRole("radio", { name: "Cada rede escolhe a dela" })).toHaveProperty("checked", true);
    expect(screen.getAllByText("Confira se os olhos estão abertos")).toHaveLength(1);
    fireEvent.click(segundo);
    await screen.findByText(/pacote para postar à mão/);
    expect(chamadas).toEqual([{ metodo: "PUT", corpo: { numero: 2 } }]);
    expect(segundo).toHaveProperty("checked", true);
    fireEvent.click(screen.getByRole("radio", { name: "Cada rede escolhe a dela" }));
    await waitFor(() => expect(chamadas).toHaveLength(2));
    expect(chamadas[1]).toEqual({ metodo: "PUT", corpo: { numero: null } });
  });

  it("se não gravou, a marca volta e o motivo aparece", async () => {
    gravar = () => resposta({ detail: "O corte mudou." }, 409);
    mostrar();
    fireEvent.click(await screen.findByRole("radio", { name: /Quadro 1/ }));
    expect((await screen.findByRole("alert")).textContent).toBe("O corte mudou.");
    expect(screen.getByRole("radio", { name: "Cada rede escolhe a dela" })).toHaveProperty("checked", true);
  });

  it("sem quadros, um botão separa os três e eles aparecem no fim", async () => {
    capas = { prontas: false, mudou: false, escolhida: null, capas: [] };
    mostrar();
    fireEvent.click(await screen.findByRole("button", { name: "Separar três quadros" }));
    expect(await screen.findAllByRole("radio", {}, { timeout: 4000 })).toHaveLength(4);
    expect(chamadas).toEqual([{ metodo: "POST", corpo: { confirmado: true } }]);
  });

  it("quando o vídeo mudou, diz isso; e não separa durante a montagem", async () => {
    capas = { prontas: false, mudou: true, escolhida: null, capas: [] };
    mostrar(true);
    expect(await screen.findByText(/O vídeo mudou desde que os quadros/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Separar três quadros" })).toHaveProperty("disabled", true);
  });
});
