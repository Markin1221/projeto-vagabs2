export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const SECOES = ["adicional", "desconto", "total", "gps", "pis", "fgts", "calculado"];
export const VAZIO = { codigo_pdf: "", nome_pdf: "", descricao: "", secao: "adicional", tipo_lancamento: "DEBITO", centro_custo_fixo: "", item_despesa: "", gera_lancamento: true, calculo: "", grupo: "folha", observacao: "", ativo: true };

const CHAVE_TOKEN = "vagabs-token";
export const lerToken = () => { try { return localStorage.getItem(CHAVE_TOKEN) || ""; } catch { return ""; } };
export const guardarToken = (t) => { try { t ? localStorage.setItem(CHAVE_TOKEN, t) : localStorage.removeItem(CHAVE_TOKEN); } catch {} };

// Quantas chamadas ao servidor estão em andamento: o mascote (ui/Mascote.jsx) escuta "vagabs-trabalho".
let emAndamento = 0;
function sinalizar(delta, erro) {
  if (typeof window === "undefined") return;
  emAndamento = Math.max(0, emAndamento + delta);
  window.dispatchEvent(new CustomEvent("vagabs-trabalho", { detail: { n: emAndamento, erro: !!erro } }));
}

// fetch que leva a senha de acesso; se a API responder 401, avisa a tela para pedir a senha de novo
export async function autFetch(url, opcoes = {}) {
  const t = lerToken();
  sinalizar(1);
  let r;
  try {
    r = await fetch(url, { ...opcoes, headers: { ...(opcoes.headers || {}), ...(t ? { Authorization: `Bearer ${t}` } : {}) } });
  } catch (x) { sinalizar(-1, true); throw x; }
  sinalizar(-1, !r.ok && r.status !== 401);
  if (r.status === 401 && typeof window !== "undefined") { guardarToken(""); window.dispatchEvent(new Event("vagabs-401")); }
  if (r.status === 503 && typeof window !== "undefined") { const c = await r.clone().json().catch(() => ({})); if (c.licenca === "expirada") window.dispatchEvent(new CustomEvent("vagabs-licenca", { detail: c.contato })); }
  return r;
}

export async function api(caminho, opcoes) {
  const r = await autFetch(API + caminho, { ...opcoes, headers: { "Content-Type": "application/json" } });
  const corpo = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof corpo.detail === "string" ? corpo.detail : JSON.stringify(corpo.detail || corpo));
  return corpo;
}

export const fmt = (v) => (v ?? 0).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const data = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
export const ORIGEM = {
  resumo: "Resumo Geral · adicionais e descontos",
  gps: "Quadro GPS",
  fgts: "Quadro FGTS",
  darf: "Quadro DARF e PIS",
};

// Guarda uma cópia do arquivo na memória. O navegador lê o arquivo do disco a cada envio; se ele for trocado ou
// salvo de novo depois de escolhido, o envio falha ("Failed to fetch"). Com a cópia, isso não acontece.
export async function emMemoria(lista) {
  return Promise.all(Array.from(lista).map(async (f) => new File([await f.arrayBuffer()], f.name, { type: f.type, lastModified: f.lastModified })));
}

export function mensagemDeErro(x) {
  return /failed to fetch|networkerror|load failed/i.test(x?.message || "")
    ? `Não consegui falar com o servidor (${API}). Ele pode estar reiniciando; tente de novo em alguns segundos.`
    : x?.message || "Erro inesperado";
}
