---
modulo: "Pendencias_Prazos_Producao"
tipo: "dominio"
data_atualizacao: 2026-12-07
tags: [pendencias, prazos, pcp, validacao, relatorio-ordens]
---

# Pendências de Definição de Prazos de Produção

**Contexto:** Lista enxuta das pendências reais remanescentes após a revisão das regras condicionais por código, descrição, especificação e período contra `Ordens 2026 (Tipo 5 Com Descrição).csv` (`177.761` linhas, `176.833` válidas), que reduziu o volume de ordens pendentes para **12.105** (**6,85%**).

Esta lista também é exposta programaticamente por `listar_pendencias()` em `./backend/prazos_producao.py`.

---

## Lista de Pendências Remanescentes (`PEND-01` a `PEND-06`)

| ID | Prioridade | Local | Volume Afetado | Provisório (d.u.) | Tipo | Descrição Objetiva | Ação Necessária |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- | :--- |
| **PEND-01** | CRITICA | `CC FABRI03` | 6.268 | 4 | `subgrupo_residual` | 71 prefixos puros já definidos (43 em `11 d.u.`, 28 em `4 d.u.`), restando `6.268` ordens residuais (`2.718` roteadas heuristicamente pela descrição para `4` ou `11 d.u.` e `3.550` sem match no piso `4 d.u.`). | Confirmar com o PCP a regra exata que separa `4` de `11 d.u.` nos prefixos residuais (`8MEP`, `8MEM`, `8ESC`, `8MCC`, `8APL`) para promover a heurística de descrição a regra definitiva. |
| **PEND-02** | MEDIA | `CC FABRI01` | 4.725 | 3 | `subgrupo_residual` | Prefixos `4...` e `28` prefixos `2...` puros já separados entre `3` e `4 d.u.`, restando `4.725` ordens residuais (`2MEP`, `2MEV`, `2MEM`) que oscilam por mês (`3` mar–jul, `4` fev/set–dez, `7` jan/ago). | Confirmar com o PCP se o padrão nominal para esses itens é `3` ou `4 d.u.` |
| **PEND-03** | ALTA | `REVENDA` | 473 | 20 | `dependencia_externa` | `473` ordens variam de `3` a `40+` d.u. conforme o lead time de cada fornecedor externo (itens `#` em `den_item` sobem para ~`25–39 d.u.`). | Integrar lead time por item/fornecedor a partir de `apoio_compras` ou cadastro do ERP. |
| **PEND-04** | ALTA | `KIT` | 631 | 3 | `subregra_parcial` | Apenas o subgrupo `5KITIN0` (`>=13` chars, `631` ordens) mistura `3 d.u.` (36%) e `8 d.u.` (47%) com descrição única `KIT DE MONTAGEM ASSISTENCIA TECNICA (CLIENTE)`. | Obter atributo que diferencia kit linha (`3 d.u.`) de kit planejado (`8 d.u.`) em `5KITIN0`. |
| **PEND-05** | BAIXA | `CAPAS LE` / `AT MOVEIS` | 1.864 | 6 / 7 | `validacao_excecoes` | Em `CAPAS LE`, `573` ordens `9...` (não `9CAPAC`) saem abaixo de `6 d.u.` (`4 d.u.`); em `AT MOVEIS`, `1PROIN` (`1.291` ordens) alterna entre `7 d.u.` (532) e `10 d.u.` (497) sem separador no texto. | Validar se as `9...` abaixo de `6 d.u.` e os `10 d.u.` em `1PROIN` são regras específicas de urgência/SLA. |
| **PEND-06** | DADOS | `MOSTRUARIO` / `PRODUTO` / Numéricos | 936 | 7 | `anomalia_dados` | No CSV completo há `51` ordens com `du < 0`, `874` com `du > 60` (`2030`/`2060`), `3` locais numéricos e `8` ordens em `MOSTRUARIO`/`PRODUTO`. | Manter descarte das anomalias de data e fallback de `7 d.u.` para locais não fabris. |

## Dependências

- **⬅️ Origem:** `[[Prazos_Producao_Por_Fabrica]]` (`./backend/prazos_producao.py`).
- **🔗 Relacionado:** `[[Index_Ver_estoque]]`.
