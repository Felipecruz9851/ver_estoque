---
modulo: "Prazos_Producao_Por_Fabrica"
tipo: "dominio"
data_atualizacao: 2026-12-07
tags: [regras-negocio, prazos, leadtime, producao, fabricas, dias-uteis, feriados]
---

# Regra: Prazos_Producao_Por_Fabrica

**Contexto:** Módulo autônomo em `./backend/prazos_producao.py` responsável por consultar, calcular e validar o **prazo nominal de produção** (em dias úteis) a partir do local de produção (`cod_local_prod`) e do código do item (`cod_item`), calibrado integralmente contra **176.791 ordens** de `relatorio ordens.csv` (`175.865` válidas em `0..60` d.u.) utilizando o calendário fabril em `./backend/feriados.txt`.

## Metodologia: Envelope Inferior Nominal (Eliminação de Ordens Dilatadas por Manutenção)

No histórico do ERP, **38,13%** (`67.063`) das ordens sofreram manutenções/reprogramações e tiveram sua data de entrega dilatada à direita (`du_real > du_nominal`). Em vez de criar "faixas" ou superestimar lead times com base nessas exceções, o módulo captura o **envelope inferior nominal** de cada local/item — retornando apenas regras claras (`status="definida"`) ou sinalizando pendências residuais (`status="pendente"`).

## Classificação das Regras (`REGRAS_PRAZOS_FABRICA` — 43 locais)

1. **Regras Nominais Únicas Definidas (`definida`, 35 locais):**
   - **0 d.u.:** `AT INSUMO`, `AT KIT`, `CORTE AT`
   - **1 d.u.:** `AT SOFA`
   - **3 d.u.:** `AT VIDRO` (regime Jun/2026+), `CORTE`
   - **4 d.u.:** `VIDRACARIA`, `PLASMA`, `CADEIRAS` (15/20 d.u. eliminados como dilatação)
   - **5 d.u.:** `ALMOFADAS`, `COLMEIAS`, `CORTE LE`, `LE FABRI01`, `UL-ALMOX05` (regime Jun/2026+), `METALURGIA`, `ALUMINIO`, `INOX`
   - **7 d.u.:** `TAPA FURO`, `PES ACABA`, `TAMPOS UL`, `ACESSORIOS`, `PORTAS`, `OSSOPAINEL`, `LE FABRI06`, `UL FABRI01`, `UL ACABA01`, `CC ACABA01`, `ATELIE`, `ATELIE2`
   - **9 d.u.:** `ESTOF UL`, `LE FABRI02`, `FIBRA`, `LE FABRI03`
   - **14 d.u.:** `PLAN_ESP`
   - **15 d.u.:** `PLANEJADOS`
2. **Regras Nominais com Sub-regras por `cod_item` (`definida`, 5 locais):**
   - `LE ESPUMA`: `1ESP` → 1, `2ESF` → 11, `2ESP`/`2CAS` → 6.
   - `CAPAS LE`: `2TAPCO`/`9CAPAC` → 4, `9...` → 6.
   - `PEZINHO`: `2LT` → 2, linhas `2PEZIM`/`2PEAPO`/`2PEZMN`/`2STRA`/`2TRBAN`/`2RP1` → 15, padrão geral → 5.
   - `KIT`: `2KIT`/`5KIT` até 12 chars → 3; `5KIT` >= 13 chars (exceto `5KITIN0`) → 8; `2KIT` >= 13 e `1KIT` → 3 (8d eliminado como dilatação); `5KITIN0` (>= 13 chars) sinalizado como pendente (`3` provisório).
   - `AT MOVEIS`: `1CORTE000AMAD` → 0, `1CORTE000ACAB` → 4, `1INSMOV` → 7, `1PROIN` → 7.
3. **Locais com Sub-regras Puras Definidas + Resíduo Pendente (`pendente`, 2 locais):**
   - `CC FABRI03`: 35 prefixos puros em **11 d.u.** e 24 prefixos puros em **4 d.u.** definidos; resíduo (~7.041 ordens) usa piso seguro **4 d.u.** (`pendente=True`).
   - `CC FABRI01`: `4...` e 6 prefixos `2...` em **3 d.u.**, 15 prefixos `2...` puros em **4 d.u.** definidos; resíduo (~5.083 ordens) usa piso seguro **3 d.u.** (`pendente=True`).
4. **Pendência Externa (`pendente`, 1 local):** `REVENDA` (provisório **20 d.u.** — depende de lead time de fornecedor).
5. **Fallback Padrão:** locais não mapeados retornam `PRAZO_FALLBACK_DU = 7` (`status="fallback"`, `pendente=True`).

## Validação no CSV Completo (`validar_contra_csv`)

- **Total:** `176.791` linhas (`175.865` válidas, `926` anomalias descartadas).
- **Exatas:** `107.039` (**60,86%**) | **Dilatadas por manutenção (`du_real > du_pred`):** `67.063` (**38,13%**) | **Abaixo do nominal (`du_real < du_pred`):** `1.763` (**1,00%**).
- **Aderência nominal (`du_real >= du_pred`):** **99,00%** global (`98,98%` sem pendências).
- **Acurácia exata eliminando ordens dilatadas:** **98,38%** global (`98,42%` nas regras sem pendências).
- **Ordens pendentes:** reduzidas para **13.221** (**7,52%** do total).

## Funções Públicas

- `consultar_prazo_producao`, `obter_prazo_producao`, `calcular_data_inicio_producao`, `calcular_data_entrega_producao`, `contar_dias_uteis`, `carregar_feriados`, `listar_regras_prazos`, `listar_pendencias` e `validar_contra_csv`.

## Dependências

- **➡️ Consome:** `[[Configuracao_Settings]]` (`BACKEND_DIR`), `[[Calculo_Dias_Uteis_Feriados]]` (`./backend/feriados.txt`).
- **🔗 Relacionado:** `[[Pendencias_Prazos_Producao]]`, `[[Index_Ver_estoque]]`, `[[Coleta_Feriados_PCP]]`.
