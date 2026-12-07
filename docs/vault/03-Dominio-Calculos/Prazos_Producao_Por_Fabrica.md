---
modulo: "Prazos_Producao_Por_Fabrica"
tipo: "dominio"
data_atualizacao: 2026-12-07
tags: [regras-negocio, prazos, leadtime, producao, fabricas, dias-uteis, feriados]
---

# Regra: Prazos_Producao_Por_Fabrica

**Contexto:** Módulo autônomo em `./backend/prazos_producao.py` responsável por consultar, calcular e validar o **prazo nominal de produção** (em dias úteis) a partir do local de produção (`cod_local_prod`), do código do item (`cod_item`), da descrição (`den_item` / `Descrição do Item`), da especificação (`des_espf_item`) e da data de abertura (`dat_abert` / `Data Abertura`), calibrado integralmente contra **177.761 ordens** de `Ordens 2026 (Tipo 5 Com Descrição).csv` (`176.833` válidas em `0..60` d.u.) utilizando o calendário fabril em `./backend/feriados.txt`.

## Metodologia: Envelope Inferior Nominal + Critérios Condicionais

No histórico do ERP, **37,17%** (`65.727`) das ordens sofreram dilatações à direita (`du_real > du_nominal`) por manutenções ou carga mensal. O módulo captura o **envelope inferior nominal** combinando:
- **Código do item (`cod_item`):** prefixos, sufixos (`*S4CC`), comprimentos e exclusões.
- **Descrição / Especificação (`den_item` / `des_espf_item`):** normalização sem acentos (`normalizar_texto_item`), combinação `AND` ou `OR` e exclusões de termos.
- **Período (`dat_abert`):** janelas de vigência para fábricas que mudaram de parâmetro no 2º semestre de 2026 (`UL-ALMOX05` e `AT VIDRO`).

## Classificação das Regras (`REGRAS_PRAZOS_FABRICA` — 43 locais)

1. **Fábricas com Critério Condicional (Código, Descrição, Especificação ou Período):**
   - `LE ESPUMA`: `1ESP` → **1 d.u.**; `2ESF` → **11 d.u.**; `2ESP`/`2CAS` → **6 d.u.**
   - `AT MOVEIS`: `1CORTE000ACAB` → **4 d.u.**; `1CORTE000AMAD` ou `PLANO DE CORTE` sem `ACAB` → **0 d.u.**; `1PROI1` → **15 d.u.**; `1INS` / `1PROIN` → **7 d.u.** (alternância 7 vs 10 d.u. em `1PROIN` sem separador em `PEND-05`).
   - `PEZINHO`: `2LT` → **2 d.u.**; `2STR`/`2PEAPO`/`2PEZIM`/`2PEZMN`/`2TRBAN`/`2RP1` ou descrição com `RIMA`/`TRAY`/`#PE DE APOIO` → **15 d.u.**; demais itens → **5 d.u.**
   - `KIT`: `5KITIN0` (>=13 chars) → **3 d.u.** (`pendente`, `PEND-04`); `5KIT` com termos de ambiente/planejado (`BANHEIRO`, `DORMITORIO`, `COZINHA`, `SALA`, `CLOSET`, `ESCRITORIO`, `AREA`, `GOURMET`, `HOME`, `LAVANDERIA`, `AUTORIZADO`, `COORPORATIVO`/`CORPORATIVO`, `ROUPARIA`, `HOSPEDE`, `DESPENSA`, ou fallback `len>=13` quando chamado sem descrição) → **8 d.u.**; demais `2KIT`/`5KIT` → **3 d.u.**
   - `CAPAS LE`: `2TAPCO` ou `TAPETE INTERNO` na descrição → **4 d.u.**; `9CAPAC` → **4 d.u.**; demais `9...` → **6 d.u.**
   - `CADEIRAS`: `OSSO` em `den_item`/`des_espf_item` (prevalece) → **4 d.u.**; `COMPENSADO`/`ASSENTO`/`*S4CC` sem `OSSO` → **15 d.u.**; `BASE`/`BANCO` sem `COMPENSADO`/`ASSENTO` → **4 d.u.**
   - `UL-ALMOX05`: `dat_abert` em `01/01/2026..31/05/2026` → **15 d.u.**; a partir de `01/06/2026` (ou sem data) → **5 d.u.**
   - `AT VIDRO`: `dat_abert` em `01/01/2026..31/05/2026` → **4 d.u.**; a partir de `01/06/2026` (ou sem data) → **3 d.u.**

2. **Fábricas com Prazo Fixo Único / Base Operacional (`definida`, 32 locais):**
   - **0 d.u.:** `AT INSUMO`, `AT KIT`, `CORTE AT` (faixa 0–1 / 4 d.u.)
   - **1 d.u.:** `AT SOFA`
   - **3 d.u.:** `CORTE`
   - **4 d.u.:** `VIDRACARIA`, `PLASMA` (faixa 4–9 d.u.)
   - **5 d.u.:** `ALMOFADAS`, `COLMEIAS`, `CORTE LE`, `LE FABRI01`, `METALURGIA` (faixa 5–9 d.u.), `ALUMINIO` (faixa 5–9 d.u.), `INOX` (faixa 5–9 d.u.)
   - **7 d.u.:** `TAPA FURO`, `PES ACABA`, `TAMPOS UL`, `ACESSORIOS`, `PORTAS`, `OSSOPAINEL`, `LE FABRI06`, `UL FABRI01`, `UL ACABA01`, `CC ACABA01`, `ATELIE` (faixa 7–11 d.u.), `ATELIE2` (faixa 7–13 d.u.)
   - **9 d.u.:** `ESTOF UL`, `LE FABRI02` (faixa 9–14 d.u.), `FIBRA` (faixa 9–22 d.u.), `LE FABRI03` (faixa 9–20 d.u.)
   - **14 d.u.:** `PLAN_ESP` (faixa 14–22 d.u.)
   - **15 d.u.:** `PLANEJADOS`

3. **Locais com Sub-regras Puras Definidas + Resíduo Pendente (`pendente`, 2 locais):**
   - `CC FABRI03`: **43 prefixos puros em 11 d.u.** e **28 prefixos puros em 4 d.u.** definidos; resíduo (`6.268` ordens) utiliza heurística provisória por descrição (`#`/`AREZZO`/`FILO`/`CAMA`/`FECHAMENTO`/`LATERAIS` → **4 d.u.**; `CADEIRA`/`POLTRONA`/`BANQUETA`/`RACK`/`APARADOR`/`ESTANTE`/`PE TRASEIRO`/`PE FRONTAL` → **11 d.u.**; restante piso **4 d.u.**) marcada com `pendente=True` (`PEND-01`).
   - `CC FABRI01`: `4...` e **7 prefixos `2...`** em **3 d.u.**, **21 prefixos `2...` puros** em **4 d.u.** definidos; resíduo (`4.725` ordens) usa piso seguro **3 d.u.** (`pendente=True`, `PEND-02`).

4. **Pendência Externa (`pendente`, 1 local):** `REVENDA` (provisório **20 d.u.** — faixa 20–31 d.u.; itens `#` em `den_item` sobem para ~25–39 d.u.).
5. **Fallback Padrão:** locais não mapeados retornam `PRAZO_FALLBACK_DU = 7` (`status="fallback"`, `pendente=True`).

## Validação no CSV Completo (`validar_contra_csv` em `Ordens 2026 (Tipo 5 Com Descrição).csv`)

- **Total:** `177.761` linhas (`176.833` válidas, `928` anomalias descartadas).
- **Exatas:** `108.931` (**61,60%**) | **Dilatadas (`du_real > du_pred`):** `65.727` (**37,17%**) | **Abaixo do nominal (`du_real < du_pred`):** `2.175` (**1,23%**).
- **Aderência nominal (`du_real >= du_pred`):** **98,77%** global (`98,83%` sem pendências).
- **Acurácia exata eliminando ordens dilatadas:** **98,04%** global (`98,19%` nas regras sem pendências).
- **Ordens pendentes:** reduzidas para **12.105** (**6,85%** do total).

## Funções Públicas e Integração

- `consultar_prazo_producao`, `obter_prazo_producao`, `calcular_data_inicio_producao`, `calcular_data_entrega_producao`, `contar_dias_uteis`, `carregar_feriados`, `normalizar_texto_item`, `listar_regras_prazos`, `listar_pendencias` e `validar_contra_csv`.
- Consumido por `[[Manutencao_Ordens_Componentes]]` (`./backend/manutencao_ordens.py`), que propaga `o.fabrica`, `o.item`, `o.descricao` e `o.data_abertura` em `avaliar_manutencao_ordens`, e exibido na UI em `[[Tela_Manutencao_Ordens]]`.

## Dependências

- **➡️ Consome:** `[[Configuracao_Settings]]` (`BACKEND_DIR`), `[[Calculo_Dias_Uteis_Feriados]]` (`./backend/feriados.txt`).
- **🔗 Relacionado:** `[[Pendencias_Prazos_Producao]]`, `[[Manutencao_Ordens_Componentes]]`, `[[Tela_Manutencao_Ordens]]`, `[[Index_Ver_estoque]]`.
