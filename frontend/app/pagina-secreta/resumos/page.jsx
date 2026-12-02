"use client";
// Operação Resumos: relatório bruto do sistema (um .xlsx por mês) -> planilha tratada de cada mês + resumo de todos.
// Os custos fixos (motoristas e permissionário) ficam guardados no backend em faixas de meses.
import { useEffect, useState } from "react";
import Soltar from "../../ui/Soltar";
import { Baixar, Fechar, Lapis, Lixo, Mais, Ok } from "../../ui/Icones";
import { API, autFetch, fmt, mensagemDeErro } from "../../lib";
import { CHAVE_TOKEN } from "../operacoes";
import "../../raiox/raiox.css";
import "./resumos.css";

const CATS = [
  ["motorista1", "Motorista 1"],
  ["motorista2", "Motorista 2"],
  ["permissionario", "Permissionário"],
];
const NOME = Object.fromEntries(CATS);
const MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const rot = (m) => (m ? `${MES[+m.slice(5) - 1]}/${m.slice(2, 4)}` : "");
const brl = (v) => (v == null ? "—" : (v < 0 ? "− " : "") + "R$ " + fmt(Math.abs(v)));
const numero = (s) => { const t = String(s).replace(/[R$\s]/g, ""); const n = parseFloat(t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t); return Number.isFinite(n) ? n : null; };
const VAZIO = { motorista1: [], motorista2: [], permissionario: [], motoristasIguais: true, extras: [] };

async function rsApi(caminho, opcoes = {}, comoArquivo = false) {
  let token = "";
  try { token = sessionStorage.getItem(CHAVE_TOKEN) || ""; } catch {}
  const r = await autFetch(API + "/resumos" + caminho, { ...opcoes, headers: { ...(opcoes.headers || {}), "X-Raiox-Token": token } });
  if (r.status === 403) window.dispatchEvent(new Event("raiox-403"));
  if (!r.ok) { const c = await r.json().catch(() => ({})); throw new Error(typeof c.detail === "string" ? c.detail : "Erro no servidor"); }
  return comoArquivo ? r : r.json();
}
const json = (corpo, metodo = "POST") => ({ method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
const comArquivos = (lista, campo = "arquivos", extra = {}) => {
  const f = new FormData();
  lista.forEach((a) => f.append(campo, a));
  Object.entries(extra).forEach(([k, v]) => f.append(k, v));
  return { method: "POST", body: f };
};

// ---------------------------------------------------------------- relatórios
function Relatorios({ custosVersao }) {
  const [arquivos, setArquivos] = useState([]);
  const [previa, setPrevia] = useState(null);
  const [ocupado, setOcupado] = useState("");
  const [erro, setErro] = useState("");
  const [formato, setFormato] = useState(() => { try { return localStorage.getItem("vagabs-resumos-formato") || "xlsx"; } catch { return "xlsx"; } });
  const escolher = (f) => { setFormato(f); try { localStorage.setItem("vagabs-resumos-formato", f); } catch {} };

  async function conferir(lista) {
    if (!lista.length) { setPrevia(null); return; }
    setOcupado("Conferindo…"); setErro("");
    try { setPrevia(await rsApi("/previa", comArquivos(lista))); } catch (x) { setErro(mensagemDeErro(x)); }
    setOcupado("");
  }
  useEffect(() => { conferir(arquivos); }, [arquivos, custosVersao]); // eslint-disable-line react-hooks/exhaustive-deps

  function juntar(novos) {
    setArquivos((a) => [...a.filter((x) => !novos.some((n) => n.name === x.name)), ...novos]);
  }
  async function baixar() {
    setOcupado("Gerando planilhas…"); setErro("");
    try {
      const r = await rsApi("/gerar", comArquivos(arquivos, "arquivos", { formato }), true);
      const nome = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "")?.[1] || "relatorios.zip";
      const url = URL.createObjectURL(await r.blob());
      const a = Object.assign(document.createElement("a"), { href: url, download: nome });
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (x) { setErro(mensagemDeErro(x)); }
    setOcupado("");
  }

  const meses = previa?.meses || [];
  const faltando = meses.filter((m) => CATS.some(([c]) => m[c] == null)).length;
  return (
    <section className="painel">
      <div className="painel-cab"><h2>Relatórios do sistema</h2>
        <p>Envie um ou vários "Relatório geral" (.xlsx, um por mês). Cada um volta tratado, com valores em número e as contas no fim, e junto vem uma planilha de resumo com todos os meses.</p></div>
      <Soltar rotulo="Escolha os relatórios" multiplo aoEscolher={juntar} arquivo={null} />
      {arquivos.length > 0 && (
        <div className="rs-arquivos">
          {arquivos.map((a) => (
            <span key={a.name} className="chip">{a.name}
              <button type="button" aria-label={"Tirar " + a.name} onClick={() => setArquivos((l) => l.filter((x) => x !== a))}>×</button></span>))}
          <button type="button" className="btn leve" onClick={() => setArquivos([])}>Limpar</button>
        </div>)}
      {erro && <div className="faixa-erro" role="alert">{erro}</div>}
      {(previa?.erros || []).map((e) => <div key={e} className="faixa-erro" role="alert">{e}</div>)}

      {meses.length > 0 && (<>
        <div className="rx-kpis rs-kpis">
          <div className="rx-kpi"><span className="rx-kpi-l">Meses</span><span className="rx-kpi-v num">{meses.length}</span><span className="mudo">{rot(meses[0].id)}{meses.length > 1 && " a " + rot(meses.at(-1).id)}</span></div>
          <div className={"rx-kpi " + (previa.saldoTotal < 0 ? "ruim" : "bom")}><span className="rx-kpi-l">Saldo do período</span><span className={"rx-kpi-v num " + (previa.saldoTotal < 0 ? "neg" : "")}>{brl(previa.saldoTotal)}</span><span className="mudo">Soma dos saldos dos meses</span></div>
          <div className={"rx-kpi " + (faltando ? "ruim" : "")}><span className="rx-kpi-l">Custos faltando</span><span className="rx-kpi-v num">{faltando}</span><span className="mudo">{faltando ? "Mês sem valor conta como 0" : "Todos os meses cobertos"}</span></div>
        </div>
        <div className="tabela-rolo"><table className="tabela rs-tabela">
          <thead><tr><th>Mês</th><th className="d">Créditos</th><th className="d">Débitos</th><th className="d">Sub saldo</th>
            {CATS.map(([c, n]) => <th key={c} className="d">{n}</th>)}<th className="d">Outros</th><th className="d">Saldo</th></tr></thead>
          <tbody>{meses.map((m, i) => (
            <tr key={i}>
              <td><b>{m.rotulo}</b><small>{m.arquivo} · {m.lancamentos} lanç.</small>{m.avisos.map((a) => <small key={a} className="obs">{a}</small>)}</td>
              <td className="num">{brl(m.credito)}</td><td className="num">{brl(m.debito)}</td>
              <td className={"num " + (m.subSaldo < 0 ? "rs-neg" : "")}>{brl(m.subSaldo)}</td>
              {CATS.map(([c]) => <td key={c} className={"num " + (m[c] == null ? "rs-falta" : "")}>{m[c] == null ? "faltando" : brl(-m[c])}</td>)}
              <td className="num">{m.extras?.length ? <>{brl(-m.outros)}{m.extras.map((e, k) => <small key={k}>{e.nome}</small>)}</> : "—"}</td>
              <td className={"num rs-saldo " + (m.saldo < 0 ? "rs-neg" : "rs-pos")}>{brl(m.saldo)}</td>
            </tr>))}</tbody>
        </table></div>
      </>)}
      <div className="form-rodape">
        <div className="rs-formato" role="radiogroup" aria-label="Formato da exportação">
          {[["xlsx", "Planilha"], ["pdf", "PDF"], ["ambos", "Os dois"]].map(([f, n]) => (
            <button key={f} type="button" role="radio" aria-checked={formato === f} className={formato === f ? "ativo" : ""} onClick={() => escolher(f)}>{n}</button>))}
        </div>
        <button type="button" className="btn primario grande" disabled={!meses.length || !!ocupado} onClick={baixar}><Baixar />Baixar {meses.length > 1 ? `${meses.length} meses` : "mês"} + resumo (.zip)</button>
        {ocupado && <span className="mudo">{ocupado}</span>}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- custos fixos
// Uma linha da lista (faixa ou outro custo) que vira formulário ao clicar no lápis.
// `campos`: [{ k, rotulo, tipo: "month" | "texto" | "valor", opcional }]
function LinhaEditavel({ item, campos, resumo, aoSalvar, aoApagar }) {
  const [editando, setEditando] = useState(false);
  const [f, setF] = useState({});
  const abrir = () => { setF(Object.fromEntries(campos.map((c) => [c.k, c.tipo === "valor" ? fmt(item[c.k]) : item[c.k] || ""]))); setEditando(true); };
  const valido = campos.every((c) => c.opcional || (c.tipo === "valor" ? numero(f[c.k]) != null : String(f[c.k] || "").trim()));
  function salvar(e) {
    e.preventDefault();
    if (!valido) return;
    const novo = { ...item };
    campos.forEach((c) => { novo[c.k] = c.tipo === "valor" ? numero(f[c.k]) : c.opcional && !f[c.k] ? null : String(f[c.k]).trim(); });
    delete novo.i;
    aoSalvar(novo); setEditando(false);
  }
  if (!editando) return (
    <li>{resumo}
      <span className="rs-acoes">
        <button type="button" className="btn leve" aria-label="Editar" title="Editar" onClick={abrir}><Lapis /></button>
        <button type="button" className="btn leve" aria-label="Apagar" title="Apagar" onClick={aoApagar}><Lixo /></button>
      </span></li>);
  return (
    <li className="rs-editando">
      <form className="rs-edita" onSubmit={salvar} onKeyDown={(e) => e.key === "Escape" && setEditando(false)}>
        {campos.map((c, n) => (
          <label key={c.k}>{c.rotulo}
            <input autoFocus={n === 0} type={c.tipo === "month" ? "month" : "text"} inputMode={c.tipo === "valor" ? "decimal" : undefined}
              value={f[c.k]} onChange={(e) => setF({ ...f, [c.k]: e.target.value })} placeholder={c.opcional ? "em diante" : undefined} /></label>))}
        <span className="rs-acoes">
          <button type="submit" className="btn primario" aria-label="Salvar" title="Salvar" disabled={!valido}><Ok /></button>
          <button type="button" className="btn leve" aria-label="Cancelar" title="Cancelar" onClick={() => setEditando(false)}><Fechar /></button>
        </span>
      </form>
    </li>);
}
const CAMPOS_FAIXA = [{ k: "de", rotulo: "De", tipo: "month" }, { k: "ate", rotulo: "Até", tipo: "month", opcional: true }, { k: "valor", rotulo: "Valor", tipo: "valor" }];
const CAMPOS_EXTRA = [{ k: "nome", rotulo: "Descrição", tipo: "texto" }, { k: "mes", rotulo: "Mês", tipo: "month" }, { k: "valor", rotulo: "Valor", tipo: "valor" }];

function Categoria({ cat, titulo, faixas, aoMudar }) {
  const [de, setDe] = useState("");
  const [ate, setAte] = useState("");
  const [valor, setValor] = useState("");
  const ordem = faixas.map((f, i) => ({ ...f, i })).sort((a, b) => a.de.localeCompare(b.de));
  const v = numero(valor);
  function add(e) {
    e.preventDefault();
    if (!de || v == null) return;
    aoMudar([...faixas, { de, ate: ate || null, valor: v }]);
    setDe(""); setAte(""); setValor("");
  }
  return (
    <div className="rs-cat">
      <h3>{titulo || NOME[cat]}</h3>
      {ordem.length ? (
        <ul className="rs-faixas">{ordem.map((f) => (
          <LinhaEditavel key={f.i} item={f} campos={CAMPOS_FAIXA}
            resumo={<><span>{rot(f.de)}{f.ate !== f.de && <> → {f.ate ? rot(f.ate) : "em diante"}</>}</span><b className="num">{brl(f.valor)}</b></>}
            aoSalvar={(novo) => aoMudar(faixas.map((x, j) => (j === f.i ? novo : x)))} aoApagar={() => aoMudar(faixas.filter((_, j) => j !== f.i))} />))}
        </ul>) : <p className="mudo">Nenhum valor cadastrado.</p>}
      <form className="rs-add" onSubmit={add}>
        <label>De<input type="month" value={de} onChange={(e) => setDe(e.target.value)} required /></label>
        <label>Até<input type="month" value={ate} min={de} onChange={(e) => setAte(e.target.value)} placeholder="em diante" /></label>
        <label>Valor<input inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} placeholder="2.500,50" required /></label>
        <button type="submit" className="btn" disabled={!de || v == null} title="Até vazio = vale daqui em diante"><Mais />Adicionar</button>
      </form>
    </div>
  );
}

function Importar({ aoAplicar }) {
  const [cat, setCat] = useState("auto");
  const [texto, setTexto] = useState("");
  const [lido, setLido] = useState(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  async function ler(promessa) {
    setOcupado(true); setErro(""); setLido(null);
    try { setLido(await promessa); } catch (x) { setErro(mensagemDeErro(x)); }
    setOcupado(false);
  }
  const total = lido ? CATS.reduce((s, [c]) => s + lido.faixas[c].length, 0) : 0;
  return (
    <div className="rs-importar">
      <div className="rx-cab"><div><h3>Importar de uma vez</h3>
        <p className="mudo">Cole as mensagens do WhatsApp (ex.: "Abril 2025 a março 2026 2.200,00") ou envie uma planilha: a de cálculo do motorista (uma aba por período, usa o valor ao lado de "Custo Motorista") ou uma com linhas como "2200,00 - 01/25". Linhas com "Permissionário" ou "Motorista 1" mudam de quem são os valores seguintes.</p></div>
        <label className="rs-de-quem">De quem são os valores?
          <select value={cat} onChange={(e) => setCat(e.target.value)}>
            <option value="auto">Descobrir pelo texto / cabeçalho</option>
            <option value="permissionario">Permissionário</option>
            <option value="motoristas">Os dois motoristas</option>
            <option value="motorista1">Motorista 1</option>
            <option value="motorista2">Motorista 2</option>
          </select></label></div>
      <textarea rows={6} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder={"Permissionário\nJaneiro a março 2.100,00\nAbril 2025 a março 2026 2.200,00\nAbril 2026 a julho 2026 2.300,00\nAgosto e setembro 2026 2.400,00\nA partir de outubro 2026 2.400,00"} />
      <div className="rs-linha">
        <button type="button" className="btn" disabled={!texto.trim() || ocupado} onClick={() => ler(rsApi("/custos/texto", json({ texto, categoria: cat })))}>Ler texto</button>
        <span className="mudo">ou</span>
        <div className="rs-soltar-mini"><Soltar rotulo="Enviar planilha de valores" aoEscolher={(f) => ler(rsApi("/custos/planilha", comArquivos([f], "arquivo", { categoria: cat })))} arquivo={null} /></div>
      </div>
      {erro && <div className="faixa-erro" role="alert">{erro}</div>}
      {lido && (
        <div className="rx-previa rs-lido">
          <div className="rs-lido-corpo">
            <b>{total ? `Encontrei ${total} valor(es):` : "Não encontrei nenhum valor com mês."}</b>
            {CATS.filter(([c]) => lido.faixas[c].length).map(([c, n]) => (
              <p key={c}><b>{n}:</b> {lido.faixas[c].map((f) => `${rot(f.de)}${f.ate !== f.de ? "–" + (f.ate ? rot(f.ate) : "…") : ""} ${brl(f.valor)}`).join(" · ")}</p>))}
            {lido.semCategoria.length > 0 && <p className="rs-falta">Sem dono (escolha "De quem são os valores?"): {lido.semCategoria.join(" | ")}</p>}
            {lido.ignoradas.length > 0 && <p className="mudo">Linhas ignoradas: {lido.ignoradas.join(" | ")}</p>}
          </div>
          {total > 0 && <>
            <button type="button" className="btn primario" onClick={() => { aoAplicar(lido.faixas, false); setLido(null); setTexto(""); }}>Adicionar</button>
            <button type="button" className="btn" title="Apaga o que já existe nas categorias acima e fica só com estes" onClick={() => { aoAplicar(lido.faixas, true); setLido(null); setTexto(""); }}>Substituir</button></>}
          <button type="button" className="btn leve" aria-label="Descartar" onClick={() => setLido(null)}><Fechar /></button>
        </div>)}
    </div>
  );
}

// Outros custos avulsos de um mês (ex.: parcela do CIM/TLF): entram como linha própria antes do Saldo.
function Extras({ extras, aoMudar }) {
  const [nome, setNome] = useState("");
  const [mes, setMes] = useState("");
  const [valor, setValor] = useState("");
  const [texto, setTexto] = useState("");
  const [lido, setLido] = useState(null);
  const [erro, setErro] = useState("");
  const v = numero(valor);
  const ordem = extras.map((e, i) => ({ ...e, i })).sort((a, b) => a.mes.localeCompare(b.mes) || a.nome.localeCompare(b.nome));
  function add(e) {
    e.preventDefault();
    if (!nome.trim() || !mes || v == null) return;
    aoMudar([...extras, { nome: nome.trim(), mes, valor: v }]);
    setMes(""); setValor("");
  }
  async function ler() {
    setErro(""); setLido(null);
    try { setLido(await rsApi("/custos/extras-texto", json({ texto }))); } catch (x) { setErro(mensagemDeErro(x)); }
  }
  return (
    <div className="rs-importar">
      <div><h3>Outros custos do mês</h3>
        <p className="mudo">Pagamentos avulsos, como as parcelas do CIM/TLF da prefeitura. Cada um sai como uma linha própria antes do Saldo, só no mês escolhido.</p></div>
      {ordem.length > 0 && (
        <ul className="rs-faixas">{ordem.map((e) => (
          <LinhaEditavel key={e.i} item={e} campos={CAMPOS_EXTRA}
            resumo={<><span>{rot(e.mes)} · {e.nome}</span><b className="num">{brl(e.valor)}</b></>}
            aoSalvar={(novo) => aoMudar(extras.map((x, j) => (j === e.i ? novo : x)))} aoApagar={() => aoMudar(extras.filter((_, j) => j !== e.i))} />))}
        </ul>)}
      <form className="rs-add rs-add-extra" onSubmit={add}>
        <label>Descrição<input value={nome} onChange={(e) => setNome(e.target.value)} placeholder="CIM 1ª parcela" required /></label>
        <label>Mês<input type="month" value={mes} onChange={(e) => setMes(e.target.value)} required /></label>
        <label>Valor<input inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} placeholder="120,50" required /></label>
        <button type="submit" className="btn" disabled={!nome.trim() || !mes || v == null}><Mais />Adicionar</button>
      </form>
      <textarea rows={3} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder={"Vários de uma vez, um por linha:\nCIM 1ª parcela - 10/02/2026 - 120,50\nCIM 2ª parcela - 10/08/2026 - 120,50"} />
      <div className="rs-linha"><button type="button" className="btn" disabled={!texto.trim()} onClick={ler}>Ler texto</button></div>
      {erro && <div className="faixa-erro" role="alert">{erro}</div>}
      {lido && (
        <div className="rx-previa rs-lido">
          <div className="rs-lido-corpo">
            <b>{lido.extras.length ? `Encontrei ${lido.extras.length} custo(s):` : "Não encontrei nenhum custo com mês e valor."}</b>
            {lido.extras.length > 0 && <p>{lido.extras.map((e) => `${rot(e.mes)} ${e.nome} ${brl(e.valor)}`).join(" · ")}</p>}
            {lido.ignoradas.length > 0 && <p className="mudo">Linhas ignoradas: {lido.ignoradas.join(" | ")}</p>}
          </div>
          {lido.extras.length > 0 && <button type="button" className="btn primario" onClick={() => { aoMudar([...extras, ...lido.extras]); setLido(null); setTexto(""); }}>Adicionar</button>}
          <button type="button" className="btn leve" aria-label="Descartar" onClick={() => setLido(null)}><Fechar /></button>
        </div>)}
    </div>
  );
}

function Custos({ custos, salvar, msg }) {
  function aplicar(novas, substituir) {
    const r = { ...custos };
    CATS.forEach(([c]) => { if (novas[c].length) r[c] = substituir ? novas[c] : [...custos[c], ...novas[c]]; });
    salvar(r);
  }
  return (
    <section className="painel">
      <div className="painel-cab"><h2>Custos fixos: motoristas e permissionário</h2>
        <p>Valores por faixa de meses, guardados no sistema. Se duas faixas cobrem o mesmo mês, vale a última adicionada. "Até" vazio quer dizer "daqui em diante".</p></div>
      <label className="interruptor">
        <input type="checkbox" role="switch" checked={!!custos.motoristasIguais} onChange={(e) => salvar({ ...custos, motoristasIguais: e.target.checked })} />
        <span className="trilho" aria-hidden />
        <span><b>Mesmo valor para os dois motoristas</b><small>O valor cadastrado em "Motoristas" entra como Motorista 1 e Motorista 2.</small></span>
      </label>
      <div className="rs-cats">{CATS.filter(([c]) => !(custos.motoristasIguais && c === "motorista2")).map(([c]) => (
        <Categoria key={c} cat={c} titulo={custos.motoristasIguais && c === "motorista1" ? "Motoristas (vale para os dois)" : null}
          faixas={custos[c]} aoMudar={(l) => salvar({ ...custos, [c]: l })} />))}</div>
      <Importar aoAplicar={aplicar} />
      <Extras extras={custos.extras || []} aoMudar={(l) => salvar({ ...custos, extras: l })} />
      {msg && <p className={"msg " + (msg.ruim ? "ruim" : "ok")} role="status">{msg.t}</p>}
    </section>
  );
}

export default function Resumos() {
  const [custos, setCustos] = useState(VAZIO);
  const [versao, setVersao] = useState(0);
  const [msg, setMsg] = useState(null);
  useEffect(() => { rsApi("/custos").then(setCustos).catch((x) => setMsg({ t: mensagemDeErro(x), ruim: true })); }, []);
  async function salvar(novo) {
    const antes = custos;
    setCustos(novo); setMsg({ t: "Salvando…" });
    try {
      const r = await rsApi("/custos", json(novo, "PUT"));
      if (!("motoristasIguais" in r) || !("extras" in r)) { // backend antigo: não conhece a opção e a resposta viria sem ela (a caixa desmarcava)
        setCustos({ ...r, motoristasIguais: novo.motoristasIguais });
        setMsg({ t: "O servidor está com a versão antiga e não guardou tudo (opção dos motoristas / outros custos). Reinicie o backend (ou faça o deploy) e tente de novo.", ruim: true });
        return;
      }
      setCustos(r); setVersao((v) => v + 1); setMsg({ t: "Custos salvos." });
    }
    catch (x) { setCustos(antes); setMsg({ t: mensagemDeErro(x), ruim: true }); }
  }
  return (
    <div className="rs">
      <Relatorios custosVersao={versao} />
      <Custos custos={custos} salvar={salvar} msg={msg} />
    </div>
  );
}
