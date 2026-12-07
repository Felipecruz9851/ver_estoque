---
modulo: "Pendencias_Prazos_Producao"
tipo: "dominio"
data_atualizacao: 2026-12-07
tags: [pendencias, prazos, pcp, validacao, relatorio-ordens]
---

# Pendências de Definição de Prazos de Produção

**Contexto:** Lista enxuta das pendências reais remanescentes após a modelagem por **envelope inferior nominal** (que eliminou `67.063` exceções dilatadas por manutenção em `relatorio ordens.csv`, resolvendo integralmente `CADEIRAS`, `FIBRA`, `LE FABRI03`, `ATELIE2`, `PLAN_ESP`, `CORTE AT`, `PEZINHO`, `2KIT >=13`, `1KIT`, `1PROIN`, os 11 locais de carga/reprogramação e 80 prefixos puros em `CC FABRI03` / `CC FABRI01`).

Esta lista também é exposta programaticamente por `listar_pendencias()` em `./backend/prazos_producao.py`.

---

## Lista de Pendências Remanescentes (`PEND-01` a `PEND-06`)

| ID | Prioridade | Local | Volume Afetado | Provisório (d.u.) | Tipo | Descrição Objetiva | Ação Necessária |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- | :--- |
| **PEND-01** | CRITICA | `CC FABRI03` | ~7.041 | 4 | `subgrupo_residual` | 59 prefixos puros já foram definidos (35 em `11 d.u.`, 24 em `4 d.u.`), mas prefixos residuais (ex.: `8MEP`, `8ESC`, `8MCC`, `8APL`) misturam itens nominais de `4` e `11 d.u.`. | Confirmar com o PCP a regra que separa `4` de `11 d.u.` dentro dos prefixos residuais (ou mapear via engenharia). |
| **PEND-02** | MEDIA | `CC FABRI01` | ~5.083 | 3 | `subgrupo_residual` | Prefixos `4...` e 21 prefixos `2...` já foram separados entre `3` e `4 d.u.`, mas o resíduo `2...` (ex.: `2MEP`, `2MEV`, `2MEM`) alterna piso de `3` vs `4 d.u.` (`1 d.u.` de diferença; `<3d = 0,11%`). | Confirmar com o PCP se o padrão nominal para esses itens é `3` ou `4 d.u.`. |
| **PEND-03** | ALTA | `REVENDA` | 458 | 20 | `dependencia_externa` | Ordens variam de `3` a `40+` d.u. conforme o lead time de cada fornecedor externo. | Integrar lead time por item/fornecedor a partir de `apoio_compras` ou cadastro do ERP. |
| **PEND-04** | ALTA | `KIT` | 631 | 3 | `subregra_parcial` | Apenas o subgrupo `5KITIN0` (`>=13` chars) mistura `3 d.u.` (36%) e `8 d.u.` (47%) no envelope inferior sem separador no código. | Obter atributo que diferencia kit linha (`3 d.u.`) de kit planejado (`8 d.u.`) em `5KITIN0`. |
| **PEND-05** | BAIXA | `CAPAS LE` / `AT MOVEIS` | 1.809 | 6 / 7 | `validacao_excecoes` | Em `CAPAS LE`, ~520 ordens `9...` saem em `4 d.u.` (abaixo do piso nominal `6 d.u.`); em `AT MOVEIS`, `1PROIN` tem pico em `7 d.u.` (532) e pico secundário em `10 d.u.` (496). | Validar se as `9...` de `4 d.u.` e os `10 d.u.` em `1PROIN` são regras específicas de urgência/SLA. |
| **PEND-06** | DADOS | `MOSTRUARIO` / `PRODUTO` / Numéricos | 934 | 7 | `anomalia_dados` | No CSV há `29` ordens com `du < 0` (`1969`), `894` com `du > 60` (`2030`/`2060`), `3` locais numéricos (`0`, `181853`, `202489`) e `8` ordens em `MOSTRUARIO`/`PRODUTO`. | Manter descarte das anomalias de data e fallback de `7 d.u.` para locais não fabris. |

## Dependências

- **⬅️ Origem:** `[[Prazos_Producao_Por_Fabrica]]` (`./backend/prazos_producao.py`).
- **🔗 Relacionado:** `[[Index_Ver_estoque]]`.
