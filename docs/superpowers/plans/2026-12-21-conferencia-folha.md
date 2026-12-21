# Conferência da folha (recibos) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nova aba "Conferência da folha" no VAGABS: recebe o PDF de recibos ("Demonstrativo de Pagamento de Salário"), confere funcionário por funcionário, gera o texto pronto para a contadora quando há erro, junta os recibos corrigidos que ela devolve e, com tudo certo, gera a planilha de pagamento no formato das planilhas "FOLHA".

**Architecture:** Backend sem estado por conferência (como as outras abas): os PDFs vão em cada chamada, em ordem (original, depois correções); recibo com o mesmo código substitui o anterior. Três módulos puros — `recibos.py` (lê o PDF), `conferencia_folha.py` (regras → checagens + texto), `folha_pagamento_xlsx.py` (planilha) — e um router. Cadastro de funcionários e parâmetros ficam no banco (Neon), editáveis na tela. Frontend: lista de funcionários com status à esquerda, recibo do funcionário à direita (PDF na página dele + tabela "no PDF × esperado").

**Tech Stack:** FastAPI (rotas `def`), SQLAlchemy 2, pdfplumber, openpyxl, pytest; Next.js 14 + React 18.

**Spec:** pedido do usuário (21/12/2026) + `CONFERENCIA_DE_FOLHA.xlsx` (regras) + exemplos de saída `FOLHA - 2 parcela 13º.xlsx` e `FOLHA - 2 QUINZENA DE NOVEMBRO.xlsx` + recibos reais (13º e folha mensal, original e corrigido). Calibração feita nos PDFs reais: as fórmulas abaixo batem com todos os recibos, exceto os casos marcados como `conferir`.

## Fluxo

1. Ela envia o PDF → o sistema confere cada recibo.
2. Tem erro → texto pronto para a contadora ("Fulano está com <evento> R$ X, o certo é R$ Y"). Itens `conferir` mostram uma sugestão; ela pode marcar "é erro" e o item entra no texto com a sugestão.
3. A contadora devolve só os recibos corrigidos (ex.: PDF de 2 páginas) → ela envia → o sistema substitui esses funcionários e confere de novo.
4. Tudo certo → "Gerar planilha de pagamento".

## Global Constraints

- **Nenhum dado real no repositório, nem nos testes** (repo público): nada de nomes, CPF, conta, PIX ou salário real em código, seed, fixture ou teste. Testes usam nomes inventados (ex.: "Fulano de Teste", "Beltrana Exemplo") e PDFs sintéticos. Cadastro entra só por upload na tela. A checagem com os PDFs reais é manual (Task 7) e não vira teste.
- Rotas `def` com `arquivo.file.read()`. Textos da interface em português simples.
- Status: `ok` | `erro` | `conferir` | `sem_regra`. Só `erro` (e `conferir` que ela marcou como erro) entra no texto da contadora.
- Tolerância R$ 0,01 (inclusiva).
- Referências do PDF: horas no formato `hh:mm` (`102:40` = 102,667 h) na folha mensal; decimal (`057,29`) no adicional noturno e nos avos do 13º.
- Salário mínimo nacional 2026 = R$ 1.621,00 → insalubridade R$ 162,10. Salário de cada pessoa vem do cadastro (o PDF é a referência para atualizar: a aba SALARIO da planilha está desatualizada).
- INSS 2026 progressivo, **truncando cada faixa para centavos**: 1.621,00 (7,5%), 2.902,84 (9%), 4.354,27 (12%), 8.475,55 (14%).
- FGTS = base × 8% **truncado**; aprendiz 2%.
- Quebra de caixa R$ 140,94 (confirmado nos dois PDFs; a planilha está com 134,52).
- IRRF: tabela + redutor 2026 como parâmetros; divergência = `conferir` até a contadora confirmar (parâmetro `irrf_bloqueia` = false).
- Passagem (vale-transporte) nunca dá `erro`: sempre `conferir`, mostrando a sugestão.
- Planilha de saída **não tem coluna INSS** (nem 13º nem mensal).
- Cada página do PDF tem o recibo duas vezes (2 vias): ler só a primeira.

## Regras (calibradas)

`h` = horas do evento 001 (mensal); `a` = avos/12 (13º) ou 1 (mensal); `S` = salário do cadastro.

| Código | Evento | Esperado | Se diferente |
|---|---|---|---|
| — | Salário base (rodapé) | = S | erro |
| 001 | Salário Base | S × h/220 | erro |
| 005 | 2ª parcela 13º | S × a | erro |
| 106 | Insalubridade | 162,10 × h/220 (13º: × a) | erro; `conferir` se férias ou avos < 12 |
| 020 | Periculosidade | S × 30% × h/220 (13º: × a) | erro |
| 108 | Quebra de caixa | 140,94 (13º: × a) | erro |
| 107 | Adicional noturno | ref/52,5 × 60 × S/220 × 20% (13º: × a) | erro |
| 401 | Hora extra 50% | ref(h) × S/220 × 1,5 | erro (13º: `conferir`, é média) |
| 147 | Hora extra noturna | ref(h) × S/220 × 1,2 × 1,5 | erro (13º: `conferir`) |
| 420 | Repouso | (107 + 401 + 147) / dias úteis × (domingos + feriados) | erro; `conferir` se h < 220 ou 13º |
| 460 | Feriado remunerado | n × S/30, n inteiro | erro se não for múltiplo; **faltando** e metade ou mais do mesmo departamento recebeu → `conferir`, sugestão = dias mais comum × S/30 |
| 105 | Vale-transporte | sugestão S × 6% × h/220 | sempre `conferir`; faltando com `tem_passagem` → `conferir` com a sugestão |
| 606 | Adiantamento | S × 40% | erro |
| 629 / 630 | Plano saúde / odonto | cadastro | erro (inclusive faltando) |
| 903 / 899 | INSS | calc_inss(contribuição do rodapé); contribuição = vencimentos | erro; `conferir` se férias no mês |
| 608 | 1ª parcela 13º | — | conferir |
| 626, 639, 599 | Pensão, empréstimo, salário-família | — | conferir |
| — | FGTS | base × 8% (aprendiz 2%) truncado; 13º 2ª parcela: base = vencimentos − 608 | erro |
| — | IRRF | calc_irrf(base) | conferir |
| — | Líquido | vencimentos − descontos | erro |
| outro | — | — | sem_regra |

Calendário do repouso: dias úteis = dias do mês − domingos − feriados em dia de semana; dom+fer = domingos + esses feriados. Feriados = nacionais fixos + Sexta-feira Santa + lista editável `feriados_extras`. Nov/2026 → 23 úteis, 7 dom+fer (confere com o PDF). A tela mostra e deixa ajustar.

## Review Focus

- Recibos corrigidos chegam num PDF só com os funcionários corrigidos → substituem os do original pelo código; o resto fica como estava.
- Funcionário fora do cadastro ou com nome escrito diferente ("RAUL GUSMAO DE PINHO" × "Rauz Gusmao", "TADEU HENRIQUE BARRETO" × "Tadeu Henrique B da Rocha") → casa por nome tolerante e grava o código; se não casar, "sem cadastro" com botão vincular/criar. Nunca some da planilha.
- Afastado (sem eventos, líquido 0) → `ok`, STATUS AFASTADO; linha "Férias de …" → STATUS FÉRIAS.
- Mês incompleto (admissão, férias) → `conferir`, não `erro`.
- PDF que não é de recibos ou escaneado → "Esse PDF não parece ser de recibos." (422).

---

## File Structure

| Arquivo | Responsabilidade |
|---|---|
| `backend/app/nomes.py` (novo) | `nome_pessoa`, `chave_pessoa` (movidas de `routers/estoque.py`) + `casar_nome` |
| `backend/app/recibos.py` (novo) | PDF de recibos → dicts; juntar original + correções |
| `backend/app/conferencia_folha.py` (novo) | cálculos, calendário, checagens, texto da contadora |
| `backend/app/folha_pagamento_xlsx.py` (novo) | planilha de pagamento |
| `backend/app/models.py` | + `Funcionario`, `ParametroFolha` |
| `backend/app/seed/carregar.py` | + parâmetros padrão (sem dados pessoais) |
| `backend/app/routers/conferencia_folha.py` (novo) + `backend/app/main.py` | rotas |
| `backend/tests/recibos_falsos.py` (novo) | PDF sintético no layout real (reportlab), nomes inventados |
| `frontend/app/(sistema)/conferencia/page.jsx` (novo) | rota `/conferencia` |
| `frontend/app/conferencia/Conferencia.jsx`, `Recibo.jsx`, `Cadastro.jsx` (novos) | telas |
| `frontend/app/(sistema)/layout.jsx`, `frontend/app/ui/Icones.jsx` | nova aba + ícone `Lupa` |

---

### Task 1: Nomes compartilhados

**Files:** Create `backend/app/nomes.py`; Modify `backend/app/routers/estoque.py` (importar de `..nomes`); Test `backend/tests/test_nomes.py`

**Interfaces — Produces:** `nome_pessoa(p) -> str`, `chave_pessoa(p) -> str`, `casar_nome(nome: str, candidatos: list[str]) -> str | None`

- [ ] **Step 1: Testes que falham** (nomes inventados, mesmos padrões dos reais)

```python
C = ["Raul Gusmao de Pinho", "Tadeu Henrique B da Rocha", "Odair A de Moura", "Jose Ivo da Costa Lima", "Jose Ivan da Costa"]
def test_letra_trocada(): assert casar_nome("RAUL GUSMAO DE PINHO", C) == "Raul Gusmao de Pinho"
def test_s_z(): assert casar_nome("RAUZ GUSMAO DE PINHO", ["Raul Gusmao de Pinho"]) == "Raul Gusmao de Pinho"
def test_inicial(): assert casar_nome("TADEU HENRIQUE BARRETO DA ROCHA", C) == "Tadeu Henrique B da Rocha"
def test_inicial_2(): assert casar_nome("ODAIR ALVES DE MOURA", C) == "Odair A de Moura"
def test_nao_casa(): assert casar_nome("JOSE CARLOS DA COSTA", C) is None
def test_ambiguo(): assert casar_nome("JOSE DA COSTA", C) is None
```

- [ ] **Step 2:** `cd backend && pytest tests/test_nomes.py -v` → FAIL
- [ ] **Step 3:** Implementar: compara `chave_pessoa`; casa se o 1º nome for igual e cada token do nome mais curto bater com um do mais longo (igual, inicial de 1 letra, ou `difflib` ratio ≥ 0,8); mais de um candidato → `None`.
- [ ] **Step 4:** `pytest tests/test_nomes.py tests/test_estoque.py -v` → PASS
- [ ] **Step 5:** commit

### Task 2: Leitor do PDF de recibos

**Files:** Create `backend/app/recibos.py`, `backend/tests/recibos_falsos.py`; Test `backend/tests/test_recibos.py`

**Interfaces — Produces:**
- `ler_recibos(pdf_path) -> {"competencia": "11/2026", "tipo": "mensal" | "13_1" | "13_2", "recibos": [Recibo]}`
- `Recibo = {"pagina", "codigo": "000999", "nome", "cargo", "departamento", "eventos": [{"codigo", "descricao", "referencia": float|None, "valor", "tipo": "V"|"D"}], "total_vencimentos", "total_descontos", "liquido", "salario_base", "contrib_inss", "base_fgts", "fgts", "base_irrf", "faixa_irrf", "ferias": bool, "obs": str}`
- `juntar(lidos: list[dict]) -> dict` — mesma competência e tipo; recibo de código repetido: o último vence; cada recibo ganha `"arquivo": índice` (para a tela abrir o PDF certo). Competência ou tipo diferente → `ReciboInvalido("Os PDFs são de meses diferentes.")`.
- `ReciboInvalido(Exception)`
- `recibos_falsos.gerar_pdf(recibos: list[dict], caminho)` — mesmo layout (cabeçalho com "Vencimentos"/"Descontos", rodapé "Saldo Base … Faixa IRRF", 2 vias por página).

- [ ] **Step 1: Testes que falham**

```python
def test_mensal(tmp_path):  # Fulano de Teste: 001 ref 102:40 1026,67 V; 105 61,60 D; 903 95,00 D
    r = ler_recibos(gerar(tmp_path, [MENSAL_FULANO]))
    assert r["tipo"] == "mensal" and r["competencia"] == "11/2026"
    e = r["recibos"][0]["eventos"]
    assert [x["codigo"] for x in e] == ["001", "106", "107", "420", "105", "903"]   # só a 1ª via
    assert round(e[0]["referencia"], 3) == 102.667 and e[4]["tipo"] == "D"
    assert r["recibos"][0]["liquido"] == 1148.99 and r["recibos"][0]["contrib_inss"] == 1305.59
def test_13(tmp_path): ...       # tipo "13_2", ref 005 = 12.0
def test_ferias(tmp_path): ...   # linha "Férias de 03/11/2026 até 02/12/2026 ..." → ferias True, obs preenchida
def test_juntar_correcao(tmp_path): ...  # original com A e B + correção com B → B da correção, A do original
def test_nao_e_recibo(tmp_path): ...     # PDF de texto qualquer → ReciboInvalido
```

- [ ] **Step 2:** FAIL
- [ ] **Step 3:** Implementar com `pdfplumber.extract_words`: corta a página no 1º "DECLARO TER RECEBIDO"; V/D pelo `x0` do valor × `x0` do cabeçalho "Descontos"; números com `leitor_pdf.br_para_float`; `hh:mm` → horas; tipo pelos eventos (005 → `13_2`; "1a. Parcela" sem 005 → `13_1`; senão `mensal`); competência do período "01/11/2026 a 30/11/2026".
- [ ] **Step 4:** PASS
- [ ] **Step 5:** commit

### Task 3: Modelos e parâmetros

**Files:** Modify `backend/app/models.py`, `backend/app/seed/carregar.py`; Test `backend/tests/test_seed.py`

**Interfaces — Produces:**
- `Funcionario`: `id`, `nome`, `codigo_folha` (único, opcional), `cargo`, `salario`, `status` (ATIVO/AFASTADO), `forma_pagamento` (conta/dinheiro/pix/cheque/transferencia), `conta`, `cpf`, `chave_pix`, `agencia`, `banco_obs`, `insalubridade`, `periculosidade`, `quebra_caixa`, `tem_passagem`, `aprendiz` (bool), `plano_odonto`, `plano_saude` (float), `fora_da_folha` (bool: diretoria, conselho, assessoria — sem recibo), `valor_fixo` (float|None), `ordem` (int).
- `ParametroFolha(chave pk, valor Text JSON)` (`Configuracao.valor` só tem 200 caracteres).
- `PARAMETROS_FOLHA_PADRAO`: `tolerancia` 0.01, `salario_minimo` 1621.00, `insalubridade_pct` 0.10, `quebra_caixa_valor` 140.94, `periculosidade_pct` 0.30, `adicional_noturno_pct` 0.20, `hora_noturna_min` 52.5, `horas_mes` 220, `passagem_pct` 0.06, `adiantamento_pct` 0.40, `fgts_pct` 0.08, `fgts_aprendiz_pct` 0.02, `inss_faixas` [[1621.00,0.075],[2902.84,0.09],[4354.27,0.12],[8475.55,0.14]], `irrf_faixas` (aba IRF), `irrf_redutor` {"isento_ate":5000,"parcial_ate":7350,"a":978.62,"b":0.133145}, `irrf_bloqueia` false, `feriados_extras` [], `codigos` (mapa código → regra da tabela acima).

- [ ] **Step 1:** teste: `carregar` cria as chaves e não sobrescreve valor editado na 2ª execução
- [ ] **Step 2:** FAIL → **Step 3:** implementar → **Step 4:** `pytest tests/test_seed.py -v` PASS → **Step 5:** commit

### Task 4: Regras e texto da contadora

**Files:** Create `backend/app/conferencia_folha.py`; Test `backend/tests/test_conferencia_folha.py`

**Interfaces:**
- Consumes: `Recibo` (Task 2); parâmetros e funcionário como `dict`.
- Produces:
  - `calc_inss(contrib, faixas) -> float`, `calc_fgts(base, pct) -> float`, `calc_irrf(base, faixas, redutor) -> float`
  - `calendario(competencia: str, feriados_extras: list[str]) -> {"dias_uteis", "dom_fer", "feriados": [str]}`
  - `conferir_recibo(rec, func: dict|None, tipo, p, cal, colegas: list[dict]) -> list[Checagem]`; `Checagem = {"codigo", "item", "no_pdf", "esperado", "sugestao", "status", "como"}` (`colegas` = recibos do mesmo departamento, para a regra do feriado)
  - `conferir(dados, funcs_por_codigo, p, cal=None) -> {"tipo", "competencia", "calendario", "funcionarios": [{"codigo", "nome", "status", "situacao": "ATIVO"|"FÉRIAS"|"AFASTADO", "funcionario_id", "recibo", "checagens"}], "totais": {"ok", "erro", "conferir", "sem_cadastro"}, "texto_contadora"}`
  - `texto_contadora(itens: list[{"nome","item","no_pdf","esperado"}], tipo, competencia) -> str` (`no_pdf` None → "está faltando")

Texto (sem erros → `""`):
```
Oi! Conferi a folha de 11/2026 e encontrei estes pontos:
• Fulano de Teste: Feriado Remunerado está faltando, o certo é R$ 200,00.
• Beltrana Exemplo: Plano Odontológico está faltando, o certo é R$ 30,00.
• Beltrana Exemplo: INSS está R$ 240,00, o certo é R$ 248,58.
Pode corrigir e me mandar de novo? Obrigada!
```
(13º: "a folha da 2ª parcela do 13º de 2026".)

- [ ] **Step 1: Testes que falham** (nomes e valores inventados)

```python
def test_inss(): assert [calc_inss(x, F) for x in (3000.0, 2000.0, 200.0, 4000.0)] == [248.58, 155.68, 15.0, 368.58]
def test_fgts(): assert calc_fgts(2222.22, 0.08) == 177.77 and calc_fgts(812.34, 0.02) == 16.24   # trunca
def test_irrf_isento(): assert calc_irrf(3500.00, IR, RED) == 0
def test_calendario_nov():
    c = calendario("11/2026", []); assert (c["dias_uteis"], c["dom_fer"]) == (23, 7)
def test_salario_horas(): # S 2200,00, 001 ref 102:40, PDF 1026,67 → ok
def test_noturno_e_repouso(): # S 3000,00, 107 ref 50,00 → 155,84; 420 → 47,43 (23/7)
def test_he_noturna(): # S 2500,00, 147 ref 26:58 → 551,59
def test_adiantamento(): # S 3000,00 → 606 = 1200,00
def test_feriado_faltando_conferir(): # colegas do setor com 460 = 2 dias; ele sem 460, S 3000,00 → conferir, sugestao 200.00
def test_plano_faltando_erro(): # cadastro plano_odonto 30, recibo sem 630 → erro, esperado 30.0, no_pdf None
def test_passagem_sempre_conferir(): # sem 105 e tem_passagem → conferir, sugestao 120.00 (S 2000,00)
def test_ferias_inss_conferir(): ...
def test_13_noturno_avos(): # S 3000,00, 5 avos, ref 50,00 → 64,94
def test_13_insalubridade_avos_incompletos(): # 1 avo, PDF 6,75 → conferir
def test_sem_cadastro(): ...   # func None → status "sem_cadastro", cálculos que não dependem de S continuam
def test_afastado(): ...       # sem eventos, líquido 0 → ok, AFASTADO
def test_texto(): ...          # exatamente o modelo acima; lista vazia → ""
```

- [ ] **Step 2:** FAIL → **Step 3:** implementar (funções puras, sem banco; `calc_inss` soma `floor(base_faixa × aliq × 100)/100` por faixa) → **Step 4:** PASS → **Step 5:** commit

### Task 5: Planilha de pagamento

**Files:** Create `backend/app/folha_pagamento_xlsx.py`; Test `backend/tests/test_folha_pagamento_xlsx.py`

**Interfaces — Produces:** `gerar_planilha(conf: dict, funcs: list[dict], extras: list[dict]) -> bytes`; `extras = [{"nome", "status", "cargo", "valor", "forma", "obs"}]` (linhas avulsas digitadas na tela, ex.: pagamento em dinheiro coberto por outra pessoa).

Layout (aba com o nome do mês; colunas a partir de A; título em A1):
- Título: `2º QUINZENA DE NOVEMBRO/2026` (mensal), `2º PARCELA 13º / 2026`, `1º PARCELA 13º / 2026`.
- **Conta** — linha 2: `NOME | STATUS | CARGO | SALÁRIO | CONTA | CPF`; SALÁRIO = líquido; `TOTAL` com `=SUM(...)`.
- Depois, cada bloco só se tiver alguém, separados por 3 linhas em branco, com soma:
  - **Em dinheiro**: `NOME | STATUS | CARGO | SALÁRIO`, coluna E "EM DINHEIRO", G = obs.
  - **PIX funcionários**: `NOME | STATUS | CARGO | SALÁRIO | CHAVE PIX`, G = obs.
  - **PIX** (fora da folha): `NOME | STATUS | CARGO | R$ | CHAVE PIX`.
  - **CHEQUE**: `NOME | STATUS | CARGO | R$ | CPF`.
  - **TRANSFERÊNCIAS**: `DIRETORIA E ASSESSORIAS | CARGO | VALOR | AG | CONTA | CPF`, G = `banco_obs`, `TOTAL`.
- Fora da folha só no mensal, com `valor_fixo` (editável na tela antes de gerar). STATUS vem de `situacao`. Ordem: `ordem`, depois nome. CONTA/CPF/AG/chave como texto. Sem cadastro → bloco conta, célula amarela.

- [ ] **Step 1: Testes que falham**: funcionários inventados em cada forma + um fora da folha + um extra → confere título, cabeçalhos, valores, `=SUM`, CPF `str`, sem coluna INSS, blocos vazios omitidos, 13º sem fora da folha.
- [ ] **Step 2:** FAIL → **Step 3:** implementar → **Step 4:** PASS → **Step 5:** commit

### Task 6: Rotas

**Files:** Create `backend/app/routers/conferencia_folha.py`; Modify `backend/app/main.py`; Test `backend/tests/test_conferencia_api.py`

**Interfaces — Produces** (prefixo `/conferencia-folha`):
- `POST /conferir` (form: `arquivos` 1+ PDFs em ordem; opcionais `dias_uteis`, `dom_fer`) → JSON de `conferir()`; 422 com a mensagem de `ReciboInvalido`. Casa por `codigo_folha`; senão `casar_nome` e grava o código.
- `POST /texto` `{"itens", "tipo", "competencia"}` → `{"texto"}` (para incluir os `conferir` marcados como erro)
- `POST /planilha` (form: `arquivos`, `extras` JSON, `forcar`) → xlsx `FOLHA - <título>.xlsx`; com erro e sem `forcar` → 409 "A folha ainda tem erros. Mande o texto para a contadora ou gere mesmo assim."
- `GET/POST /funcionarios`, `PUT/DELETE /funcionarios/{id}`
- `POST /funcionarios/importar` (xlsx): formato FOLHA (blocos → nome, status, cargo, forma, conta, CPF, chave, AG, banco; transferências e PIX/cheque sem recibo → `fora_da_folha` com `valor_fixo`) e CONFERENCIA (SALARIO → salário, adicionais, passagem; PLANOS → planos). Atualiza quem casar, cria o resto → `{"criados", "atualizados", "nao_casados"}`.
- `POST /funcionarios/atualizar-salarios` `{"itens": [{"codigo_folha", "salario"}]}`
- `POST /vincular` `{"codigo_folha", "nome_pdf", "funcionario_id"|null}` (null cria a partir do recibo)
- `GET/PUT /parametros`

- [ ] **Step 1: Testes que falham** com o `client` do conftest e PDFs sintéticos: conferir 200; dois arquivos (original + correção) → correção vence; meses diferentes → 422; planilha com erro → 409, com `forcar` → xlsx; importar xlsx sintético → contagens; vincular grava o código e a próxima conferência casa direto.
- [ ] **Step 2:** FAIL → **Step 3:** implementar → **Step 4:** `pytest -q` (suíte toda) PASS → **Step 5:** commit

### Task 7: Tela "Conferência da folha"

**Files:** Create `frontend/app/(sistema)/conferencia/page.jsx`, `frontend/app/conferencia/Conferencia.jsx`, `Recibo.jsx`, `Cadastro.jsx`; Modify `frontend/app/(sistema)/layout.jsx` (em `FERRAMENTAS`, depois de Folha: `{ href: "/conferencia", curto: "Conferir", nome: "Conferência da folha", Icone: Lupa, titulo: "Conferência da folha", desc: "Confira os recibos de cada funcionário e gere a planilha de pagamento." }`), `frontend/app/ui/Icones.jsx` (+ `Lupa`)

**Interfaces — Consumes:** rotas da Task 6 via `api()`/`autFetch()`; `Soltar`, `Modal`, `Dica`, `fmt()`, `mensagemDeErro()`.

1. **Topo:** `Soltar` do PDF; mostra competência, tipo e calendário (dias úteis / dom+fer, editáveis no mensal); resumo "28 certos · 2 com erro · 4 para conferir".
2. **Esquerda:** funcionários com selo ✓ / ✗ / ⚠ / "sem cadastro" e situação (férias, afastado); filtro "só com problema"; ↑/↓ navega.
3. **Direita (`Recibo.jsx`):** `Evento | Ref. | No PDF | Esperado | Situação`, erro em vermelho, `Dica` com o "como calculei"; PDF na página do funcionário (`<iframe src={url + "#page=" + pagina}>`; no celular, link "abrir recibo"). Nos `conferir`: "está certo" e "é erro" (usa a sugestão). Erro de salário: "o PDF está certo, atualizar cadastro". Sem cadastro: "vincular/criar".
4. **Rodapé:** texto da contadora + "Copiar texto"; "Enviar recibos corrigidos" (soma o PDF à lista e confere de novo, mantendo as marcações por código); linhas avulsas (nome, forma, valor, obs) e valores dos fora da folha; "Gerar planilha de pagamento" (com erro: `Modal` "gerar mesmo assim?").
5. **`Cadastro.jsx`** ("Funcionários e regras"): tabela editável, importar planilha, parâmetros e feriados extras.

- [ ] **Step 1:** `cd frontend && npm run build` → PASS
- [ ] **Step 2: Verificação manual com os PDFs reais** (backend local, fora do git): importar as duas planilhas, conferir o PDF do mês, enviar o PDF corrigido e comparar a planilha gerada com a feita à mão; repetir com o 13º. Tema escuro e celular (375px).
- [ ] **Step 3:** commit

---

## Fora do escopo (por enquanto)

- Planilha da 1ª quinzena (adiantamento).
- IRRF como `erro` (depende da contadora).
