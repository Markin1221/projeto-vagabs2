// "1.234,56" → 1234.56 ; "5.313" → 5313 ; "1200.5" → 1200.5 ; vazio → null ; inválido → NaN
export function numeroBR(v) {
  const s = String(v ?? "").trim().replace(/\s|R\$/g, "");
  if (!s) return null;
  if (s.includes(",")) return Number(s.replace(/\./g, "").replace(",", "."));
  if (/^\d{1,3}(\.\d{3})+$/.test(s)) return Number(s.replace(/\./g, ""));
  return Number(s);
}

// Marcas que a pessoa faz na tela: {tipo: "certo" | "erro", valor: texto digitado com o valor certo}
export const chaveMarca = (codigo, c) => `${codigo}|${c.codigo || ""}|${c.item}`;

// Valor certo de um item marcado como erro: o que ela digitou; senão o esperado ou a sugestão do sistema
export function valorCerto(c, m) {
  const digitado = numeroBR(m?.valor);
  if (m?.valor != null && String(m.valor).trim() !== "") return digitado;
  return c.esperado ?? c.sugestao ?? null;
}
