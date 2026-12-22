"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Dica from "../ui/Dica";
import Soltar from "../ui/Soltar";
import Modal from "../ui/Modal";
import { Baixar, Ok, Alerta, Engrenagem, Mais, Lixo } from "../ui/Icones";
import Recibo from "./Recibo";
import { chaveMarca, numeroBR, valorCerto } from "./numero";
import Cadastro from "./Cadastro";
import { API, api, autFetch, fmt, mensagemDeErro } from "../lib";
import "./conferencia.css";

const SELO = { ok: "Certo", erro: "Com erro", conferir: "Conferir", sem_cadastro: "Sem cadastro" };
const TIPO = { mensal: "Folha do mês", "13_1": "1ª parcela do 13º", "13_2": "2ª parcela do 13º" };
const fmtValor = (v) => (v == null ? "" : fmt(v));
const FORMAS = [["conta", "Conta"], ["dinheiro", "Dinheiro"], ["pix", "PIX"], ["cheque", "Cheque"], ["transferencia", "Transferência"]];

// Status do funcionário levando em conta o que a pessoa marcou na tela ("está certo" / "é erro").
function statusNaTela(f, marcas) {
  const st = f.checagens.map((c) => {
    const m = marcas[chaveMarca(f.codigo, c)];
    return m?.tipo === "erro" ? "erro" : m?.tipo === "certo" ? "ok" : c.status;
  });
  if (!f.funcionario_id) return "sem_cadastro"; // vem antes do erro, como no servidor: a tela mostra o vincular/criar
  if (st.includes("erro")) return "erro";
  return st.includes("conferir") || st.includes("sem_regra") ? "conferir" : "ok";
}

const ETAPAS = ["Lendo o PDF", "Separando os recibos", "Conferindo cada item com o cadastro", "Montando o resumo"];

// A API não informa o andamento, então as etapas são só uma estimativa pelo tempo; o contador de segundos é real.
export function Carregando({ arquivo, refazendo }) {
  const [seg, setSeg] = useState(0);
  useEffect(() => { const t = setInterval(() => setSeg((s) => s + 1), 1000); return () => clearInterval(t); }, []);
  const etapa = Math.min(ETAPAS.length - 1, Math.floor(seg / 4));
  return (
    <div className="cf-carrega" role="status" aria-live="polite">
      <div className="cf-carrega-topo">
        <span className="giro grande" aria-hidden="true" />
        <div><b>{refazendo ? "Conferindo de novo" : "Conferindo os recibos"}</b>{arquivo && <small>{arquivo}</small>}</div>
        <span className="cf-carrega-tempo">{seg}s</span>
      </div>
      <div className="cf-barra" aria-hidden="true"><i /></div>
      <ol className="cf-etapas">
        {ETAPAS.map((e, i) => <li key={e} className={i < etapa ? "feita" : i === etapa ? "atual" : ""}><span aria-hidden="true" />{e}</li>)}
      </ol>
      {seg >= 20 && <small className="mudo">PDFs grandes demoram mais. Pode deixar esta aba aberta.</small>}
    </div>
  );
}

export default function Conferencia() {
  const [arquivos, setArquivos] = useState([]);
  const [urls, setUrls] = useState([]);
  const [res, setRes] = useState(null);
  const [erro, setErro] = useState("");
  const [lendo, setLendo] = useState(false);
  const [sel, setSel] = useState(null);
  const [visor, setVisor] = useState({ arquivo: 0, pagina: 0, vez: 0 }); // qual PDF e página o visor mostra
  const vindoDoPdf = useRef(false);
  const [filtro, setFiltro] = useState("problema");
  const [marcas, setMarcas] = useState({}); // {codigo|evento|item: {tipo: "certo" | "erro", valor}}
  const [cal, setCal] = useState(null); // dias úteis / dom+fer digitados (só folha do mês)
  const [funcs, setFuncs] = useState([]);
  const [extras, setExtras] = useState([]);
  const [fora, setFora] = useState({}); // {id do funcionário: valor} para quem não tem recibo
  const [texto, setTexto] = useState("");
  const [copiado, setCopiado] = useState(false);
  const [cadastro, setCadastro] = useState(false);
  const [confirmar, setConfirmar] = useState(false);
  const [gerando, setGerando] = useState(false);
  const [erroPlanilha, setErroPlanilha] = useState(""); // aparece ao lado do botão, não no topo da página
  const [criando, setCriando] = useState(false);
  const [erroCriar, setErroCriar] = useState("");

  const carregarFuncs = () => api("/conferencia-folha/funcionarios").then(setFuncs).catch(() => {});
  useEffect(() => { carregarFuncs(); }, []);
  useEffect(() => () => urls.forEach((u) => URL.revokeObjectURL(u)), [urls]);

  const corpo = (lista, extra = {}, c = cal) => {
    const fd = new FormData();
    lista.forEach((a) => fd.append("arquivos", a));
    if (c?.dias_uteis && c?.dom_fer) { fd.append("dias_uteis", c.dias_uteis); fd.append("dom_fer", c.dom_fer); }
    Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
    return fd;
  };

  async function conferir(lista = arquivos, calAtual = cal) {
    if (!lista.length) return;
    setLendo(true); setErro("");
    try {
      const r = await autFetch(API + "/conferencia-folha/conferir", { method: "POST", body: corpo(lista, {}, calAtual) });
      const c = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof c.detail === "string" ? c.detail : "Erro ao conferir os recibos");
      setRes(c);
      setSel((s) => (c.funcionarios.some((f) => f.codigo === s) ? s : (c.funcionarios.find((f) => f.status !== "ok") || c.funcionarios[0])?.codigo));
      carregarFuncs();
    } catch (x) { setErro(mensagemDeErro(x)); }
    setLendo(false);
  }

  function novoPdf(f) {
    urls.forEach((u) => URL.revokeObjectURL(u));
    setArquivos([f]); setUrls([URL.createObjectURL(f)]); setMarcas({}); setExtras([]); setCal(null); setRes(null);
    conferir([f], null);
  }
  function corrigidos(f) {
    const lista = [...arquivos, f];
    setArquivos(lista); setUrls([...urls, URL.createObjectURL(f)]);
    conferir(lista);
  }

  const lista = res?.funcionarios || [];
  const comStatus = useMemo(() => lista.map((f) => ({ ...f, st: statusNaTela(f, marcas) })), [lista, marcas]);
  const totais = comStatus.reduce((t, f) => ({ ...t, [f.st]: (t[f.st] || 0) + 1 }), {});
  const visiveis = filtro === "problema" ? comStatus.filter((f) => f.st !== "ok") : comStatus;
  const atual = comStatus.find((f) => f.codigo === sel);

  // escolheu na lista / Anterior / Próximo: o visor vai até o recibo dele. Rolou o PDF: só troca o funcionário.
  useEffect(() => {
    if (vindoDoPdf.current) { vindoDoPdf.current = false; return; }
    const f = lista.find((x) => x.codigo === sel);
    if (f) setVisor({ arquivo: f.recibo.arquivo ?? 0, pagina: f.recibo.pagina ?? 0, vez: Date.now() });
  }, [sel, res]); // eslint-disable-line react-hooks/exhaustive-deps
  function verPagina(indice) {
    const codigo = res?.paginas?.[visor.arquivo]?.[indice];
    setVisor((v) => ({ ...v, pagina: indice }));
    if (codigo && codigo !== sel) { vindoDoPdf.current = true; setSel(codigo); }
  }
  const posAtual = visiveis.findIndex((f) => f.codigo === sel);

  // texto da contadora: erros + o que ela marcou como erro na tela (com o valor que ela digitou), menos o que marcou como certo
  const todosErros = useMemo(() => lista.flatMap((f) => f.checagens.filter((c) => {
    const m = marcas[chaveMarca(f.codigo, c)];
    return m?.tipo === "erro" || (c.status === "erro" && m?.tipo !== "certo");
  }).map((c) => ({ nome: f.nome, item: c.item, no_pdf: c.no_pdf, esperado: valorCerto(c, marcas[chaveMarca(f.codigo, c)]) }))), [lista, marcas]);
  const itensErro = todosErros.filter((i) => Number.isFinite(i.esperado));
  const semValor = todosErros.length - itensErro.length;
  useEffect(() => {
    if (!res) { setTexto(""); return; }
    api("/conferencia-folha/texto", { method: "POST", body: JSON.stringify({ itens: itensErro, tipo: res.tipo, competencia: res.competencia }) })
      .then((t) => setTexto(t.texto)).catch(() => setTexto(res.texto_contadora));
  }, [itensErro, res]);

  const salariosDoPdf = lista.flatMap((f) => f.checagens.filter((c) => c.campo === "salario" && c.status !== "ok" && f.funcionario_id)
    .map((c) => ({ codigo_folha: f.codigo, salario: c.valor_pdf_cadastro }))).filter((x, i, a) => a.findIndex((y) => y.codigo_folha === x.codigo_folha) === i);

  async function acao(fn) {
    setErro("");
    try { await fn(); await conferir(); } catch (x) { setErro(mensagemDeErro(x)); }
  }
  const usarSalariosDoPdf = (itens) => acao(() => api("/conferencia-folha/funcionarios/atualizar-salarios", { method: "POST", body: JSON.stringify({ itens }) }));
  const atualizarCadastro = (f, c) => acao(async () => {
    if (c.campo === "salario") return usarSalariosDoPdf([{ codigo_folha: f.codigo, salario: c.valor_pdf_cadastro }]);
    const atual = funcs.find((x) => x.id === f.funcionario_id);
    await api(`/conferencia-folha/funcionarios/${atual.id}`, { method: "PUT", body: JSON.stringify({ ...atual, [c.campo]: c.valor_pdf_cadastro }) });
  });
  const marcarAprendiz = (f, aprendiz) => acao(async () => {
    const atual = funcs.find((x) => x.id === f.funcionario_id);
    await api(`/conferencia-folha/funcionarios/${atual.id}`, { method: "PUT", body: JSON.stringify({ ...atual, aprendiz }) });
  });
  const vincular = (f, funcionario_id) => acao(() => api("/conferencia-folha/vincular", { method: "POST", body: JSON.stringify({
    codigo_folha: f.codigo, nome_pdf: f.recibo.nome, funcionario_id, salario: f.recibo.salario_base, cargo: f.recibo.cargo }) }));
  const semCadastro = lista.filter((f) => !f.funcionario_id);
  async function criarTodos() {
    if (!window.confirm(`Criar o cadastro de ${semCadastro.length} funcionário(s) a partir dos recibos? Se algum já está cadastrado com outro nome, vincule esse antes.`)) return;
    setCriando(true); setErroCriar("");
    try {
      await api("/conferencia-folha/criar-todos", { method: "POST", body: JSON.stringify(semCadastro.map((f) => ({
        codigo_folha: f.codigo, nome_pdf: f.recibo.nome, salario: f.recibo.salario_base, cargo: f.recibo.cargo }))) });
      await conferir();
    } catch (x) { setErroCriar(mensagemDeErro(x)); }
    setCriando(false);
  }
  const marcar = (f, c, tipo) => setMarcas((m) => {
    const k = chaveMarca(f.codigo, c); const n = { ...m };
    if (n[k]?.tipo === tipo) delete n[k]; else n[k] = { tipo, valor: tipo === "erro" ? fmtValor(c.esperado ?? c.sugestao) : "" };
    return n;
  });
  const digitarValor = (f, c, valor) => setMarcas((m) => ({ ...m, [chaveMarca(f.codigo, c)]: { tipo: "erro", valor } }));

  async function copiar() {
    try { await navigator.clipboard.writeText(texto); setCopiado(true); setTimeout(() => setCopiado(false), 1800); } catch { setErro("Não consegui copiar. Selecione o texto e copie com Ctrl+C."); }
  }

  async function gerarPlanilha(forcar = false) {
    setErroPlanilha(""); setConfirmar(false);
    const extrasOk = extras.filter((e) => e.nome.trim() || String(e.valor).trim()).map((e) => ({ ...e, valor: numeroBR(e.valor) }));
    const foraOk = Object.fromEntries(Object.entries(fora).map(([k, v]) => [k, numeroBR(v)]).filter(([, v]) => v !== null));
    const ruim = extrasOk.find((e) => !e.nome.trim() || !Number.isFinite(e.valor)) || Object.values(foraOk).some((v) => !Number.isFinite(v));
    if (ruim) { setErroPlanilha("Confira os valores digitados na planilha de pagamento (ex.: 1.234,56) e o nome das linhas avulsas."); return; }
    setGerando(true);
    try {
      const r = await autFetch(API + "/conferencia-folha/planilha", { method: "POST", body: corpo(arquivos, {
        extras: JSON.stringify(extrasOk), fora: JSON.stringify(foraOk), forcar: String(forcar) }) });
      if (r.status === 409 && !forcar) { setConfirmar(true); return; }
      if (!r.ok) { const c = await r.json().catch(() => ({})); setErroPlanilha(typeof c.detail === "string" ? c.detail : "Erro ao gerar a planilha"); return; }
      const cd = r.headers.get("Content-Disposition") || "";
      const nome = decodeURIComponent(/filename\*=UTF-8''([^;]+)/.exec(cd)?.[1] || "folha.xlsx");
      const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob()); a.download = nome; a.click();
    } catch (x) { setErroPlanilha(mensagemDeErro(x)); }
    finally { setGerando(false); }
  }

  function andar(passo) {
    const i = visiveis.findIndex((f) => f.codigo === sel);
    const prox = visiveis[Math.max(0, Math.min(visiveis.length - 1, i + passo))];
    if (prox) setSel(prox.codigo);
  }
  function teclas(e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    andar(e.key === "ArrowDown" ? 1 : -1);
  }

  const semRecibo = funcs.filter((f) => f.fora_da_folha);
  const temErro = itensErro.length > 0; // inclui o que foi marcado como erro na tela

  return (
    <>
      <Dica passos={[
        "Na primeira vez, abra “Funcionários e regras” e importe a planilha FOLHA (quem recebe e como) e depois a CONFERENCIA DE FOLHA (adicionais, passagem e planos).",
        "Envie o PDF dos recibos. Cada funcionário aparece na lista com Certo, Com erro, Conferir ou Sem cadastro.",
        "Clique no funcionário para ver o recibo ao lado da conta. Nos itens “Conferir”, diga se está certo ou se é erro.",
        "Copie o texto pronto e mande para a contadora. Quando ela devolver os recibos corrigidos, envie em “Enviar recibos corrigidos”.",
        "Sem erros, gere a planilha de pagamento."]}
        nota="A passagem (vale-transporte) sempre fica para conferir à mão." />

      <section className="painel">
        <div className="cf-cab">
          <div><h2>Conferência da folha</h2><p>Confira os recibos de cada funcionário e gere a planilha de pagamento.</p></div>
          <button type="button" className="btn" onClick={() => setCadastro(true)}><Engrenagem />Funcionários e regras</button>
        </div>
        {erro && <div className="faixa-erro" role="alert" style={{ marginBottom: 14 }}>{erro}</div>}
        {funcs.length === 0 && <p className="msg ruim" style={{ marginBottom: 12 }}>Nenhum funcionário cadastrado ainda. Importe as planilhas em “Funcionários e regras” antes de conferir.</p>}
        <Soltar rotulo="Escolha o PDF dos recibos" aceita=".pdf" arquivo={arquivos[0]} aoEscolher={novoPdf} />
        {arquivos.length > 1 && <p className="mudo cf-correcoes">+ {arquivos.length - 1} PDF(s) de correção: {arquivos.slice(1).map((a) => a.name).join(", ")}</p>}
        {res?.avisos?.map((a) => <div key={a} className="cf-aviso" role="alert" style={{ marginTop: 12 }}><Alerta /><span>{a}</span></div>)}
        {lendo && <Carregando arquivo={arquivos[arquivos.length - 1]?.name} refazendo={!!res} />}
      </section>

      {res && (
        <div className={"cf-resultado" + (lendo ? " refazendo" : "")} aria-busy={lendo}>
          <div className="cf-resumo">
            <div><span>{TIPO[res.tipo]}</span><b>{res.competencia}</b><small>{lista.length} recibos</small></div>
            <div className={totais.erro ? "ruim" : "ok"}><span>Com erro</span><b>{totais.erro || <Ok />}</b></div>
            <div className={totais.conferir ? "aviso" : ""}><span>Para conferir</span><b>{totais.conferir || 0}</b></div>
            <div className={totais.sem_cadastro ? "aviso" : ""}><span>Sem cadastro</span><b>{totais.sem_cadastro || 0}</b></div>
            {res.calendario && (
              <div className="cf-cal"><span>Repouso: dias úteis / dom. e feriados</span>
                <div><input aria-label="Dias úteis" inputMode="numeric" value={cal?.dias_uteis ?? res.calendario.dias_uteis} onChange={(e) => setCal({ ...(cal || res.calendario), dias_uteis: e.target.value })} />
                  <input aria-label="Domingos e feriados" inputMode="numeric" value={cal?.dom_fer ?? res.calendario.dom_fer} onChange={(e) => setCal({ ...(cal || res.calendario), dom_fer: e.target.value })} />
                  {cal && <button type="button" className="btn" onClick={() => conferir()}>Aplicar</button>}</div>
                <small title={res.calendario.feriados.join(", ")}>{res.calendario.feriados.length} feriado(s) no mês</small></div>)}
          </div>

          {semCadastro.length > 0 && (
            <div className="cf-aviso"><Alerta /><span>{semCadastro.length} funcionário(s) do PDF ainda sem cadastro.</span>
              <button type="button" className="btn primario" disabled={lendo || criando} onClick={criarTodos}>
                {criando ? <><span className="giro" />Criando…</> : <><Mais />Criar todos</>}</button></div>)}

          {erroCriar && <div className="faixa-erro" role="alert">{erroCriar}</div>}

          {salariosDoPdf.length > 1 && (
            <div className="cf-aviso"><Alerta /><span>{salariosDoPdf.length} salários do cadastro não batem com o PDF (ou estão vazios).</span>
              <button type="button" className="btn" onClick={() => usarSalariosDoPdf(salariosDoPdf)}>Usar os salários do PDF</button></div>)}

          <section className="painel cf-area">
            <div className="cf-lista" onKeyDown={teclas}>
              <div className="cf-filtro" role="tablist">
                <button type="button" role="tab" aria-selected={filtro === "problema"} className={filtro === "problema" ? "ativa" : ""} onClick={() => setFiltro("problema")}>Só com pendência</button>
                <button type="button" role="tab" aria-selected={filtro === "todos"} className={filtro === "todos" ? "ativa" : ""} onClick={() => setFiltro("todos")}>Todos ({lista.length})</button>
              </div>
              <ul>
                {visiveis.map((f) => (
                  <li key={f.codigo}><button type="button" className={(f.codigo === sel ? "ativa " : "") + "st-" + f.st} onClick={() => setSel(f.codigo)}>
                    <span className="cf-nome">{f.nome}</span>
                    <span className="cf-sub">{f.situacao !== "ATIVO" && <i>{f.situacao.toLowerCase()} · </i>}R$ {fmt(f.recibo.liquido)}</span>
                    <span className={"selo " + f.st}>{SELO[f.st]}</span></button></li>))}
                {!visiveis.length && <li className="mudo cf-vazio"><Ok /> Nenhuma pendência.</li>}
              </ul>
            </div>
            {atual && <Recibo f={atual} url={urls[visor.arquivo]} alvo={visor} aoVerPagina={verPagina}
              substituido={(atual.recibo.arquivo ?? 0) !== visor.arquivo} funcs={funcs} marcas={marcas} aoMarcar={marcar}
              aoDigitar={digitarValor} aoAtualizarCadastro={atualizarCadastro} aoVincular={vincular} aoMarcarAprendiz={marcarAprendiz}
              aoAndar={(passo) => andar(passo)} posicao={posAtual >= 0 ? `${posAtual + 1} de ${visiveis.length}` : "fora do filtro"} />}
          </section>

          <section className="painel">
            <div className="cf-cab"><div><h2>Texto para a contadora</h2>
              <p>{texto ? `${itensErro.length} ponto(s) para corrigir.` : "Nenhum erro para mandar."}
                {semValor > 0 && <span className="msg ruim"> {semValor} item(ns) marcado(s) como erro sem o valor certo: digite o valor para entrar no texto.</span>}</p></div>
              {texto && <button type="button" className="btn primario" onClick={copiar}>{copiado ? <><Ok />Copiado</> : "Copiar texto"}</button>}</div>
            {texto && <textarea className="cf-texto" readOnly value={texto} rows={Math.min(14, texto.split("\n").length + 1)} />}
            <div className="cf-corrigido">
              <Soltar rotulo="Enviar recibos corrigidos" aceita=".pdf" aoEscolher={corrigidos} />
              <small className="mudo">Pode ser só com os funcionários corrigidos: eles substituem os do PDF anterior.</small>
            </div>
          </section>

          <section className="painel">
            <div className="cf-cab"><div><h2>Planilha de pagamento</h2>
              <p>Líquido de cada recibo, separado por forma de pagamento.</p></div>
              <button type="button" className="btn primario" disabled={gerando || lendo} onClick={() => (temErro ? setConfirmar(true) : gerarPlanilha(true))}>
                {gerando ? <><span className="giro" />Gerando…</> : <><Baixar />Gerar planilha</>}</button></div>
            {erroPlanilha && <div className="faixa-erro" role="alert">{erroPlanilha}</div>}
            {res.tipo === "mensal" && semRecibo.length > 0 && (
              <>
                <h3 className="cf-h3">Quem recebe sem recibo</h3>
                <div className="cf-fora">{semRecibo.map((f) => (
                  <label key={f.id}>{f.nome}<input inputMode="decimal" value={fora[f.id] ?? (f.valor_fixo == null ? "" : fmt(f.valor_fixo))}
                    onChange={(e) => setFora({ ...fora, [f.id]: e.target.value })} /></label>))}</div>
              </>)}
            <h3 className="cf-h3">Linhas avulsas</h3>
            {extras.map((e, i) => (
              <div className="cf-extra" key={i}>
                <input aria-label="Nome" placeholder="Nome" value={e.nome} onChange={(x) => setExtras(extras.map((y, j) => (j === i ? { ...y, nome: x.target.value } : y)))} />
                <select aria-label="Forma" value={e.forma} onChange={(x) => setExtras(extras.map((y, j) => (j === i ? { ...y, forma: x.target.value } : y)))}>
                  {FORMAS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
                <input aria-label="Valor" placeholder="Valor" inputMode="decimal" value={e.valor} onChange={(x) => setExtras(extras.map((y, j) => (j === i ? { ...y, valor: x.target.value } : y)))} />
                <input aria-label="Observação" placeholder="Observação (ex.: cobriu férias)" value={e.obs} onChange={(x) => setExtras(extras.map((y, j) => (j === i ? { ...y, obs: x.target.value } : y)))} />
                <button type="button" className="icone" aria-label="Remover linha" onClick={() => setExtras(extras.filter((_, j) => j !== i))}><Lixo /></button>
              </div>))}
            <button type="button" className="btn leve" onClick={() => setExtras([...extras, { nome: "", forma: "dinheiro", valor: "", obs: "", status: "ATIVO" }])}><Mais />Adicionar linha</button>
          </section>
        </div>)}

      {confirmar && (
        <Modal titulo="A folha ainda tem erros" onClose={() => setConfirmar(false)}
          rodape={<><button type="button" className="btn" onClick={() => setConfirmar(false)}>Voltar</button>
            <button type="button" className="btn primario" onClick={() => gerarPlanilha(true)}>Gerar mesmo assim</button></>}>
          <p>{temErro ? `Ainda há ${itensErro.length} ponto(s) com erro.` : "O servidor encontrou erro na folha."} O ideal é mandar o texto para a contadora e esperar os recibos corrigidos.</p>
        </Modal>)}
      {cadastro && <Cadastro onClose={() => { setCadastro(false); carregarFuncs(); if (arquivos.length) conferir(); }} />}
    </>
  );
}
