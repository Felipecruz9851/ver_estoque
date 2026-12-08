---
modulo: "Comportamento_Fabricas"
tipo: "dominio"
linguagem: "python"
data_atualizacao: 2026-12-08
tags: [regras-negocio, comportamento-fabricas, manutencao-ordens, paralela, sequencial, 2030]
---

# Regra: Comportamento_Fabricas

**Contexto:** Módulo de domínio e persistência implementado em `./backend/comportamento_fabricas.py` (armazenado em `./backend/data/COMPORTAMENTO_FABRICAS.json` via `settings.COMPORTAMENTO_FABRICAS_FILE`) que define como cada fábrica se comporta na propagação top-down de `[[Manutencao_Ordens_Componentes]]`.

## Modelo de Configuração (`ConfigComportamentoFabrica`)

- `modo_programacao`: `"sequencial"` (padrão; componente precisa ficar pronto antes da abertura teórica do pai) ou `"paralela"` (componente é programado em paralelo com o pai, alinhando a abertura e respeitando o término do pai).
- `fabricas_consumidoras_paralelo`: tupla de locais consumidores para os quais o paralelismo se aplica (`()` = todas as fábricas consumidoras).
- `comportamento_2030`: `"prioridade_urgente"` (padrão) ou `"adotar_abertura_pai"` (quando a OP está em `2030` e o item final não está atrasado, adota a abertura teórica calculada pelo MRP para o pai, classificando normalmente e sem propagar urgência `2030` aos subcomponentes).
- `offset_dias_uteis`: ajuste fino inteiro em `[-30, +30]` dias úteis sobre a data alvo (`> 0` antecipa, `< 0` posterga).
- `observacao`: nota operacional de até `300` caracteres.

## Regra Padrão Pré-Configurada (`CONFIG_PADRAO_FABRICAS`)

- **`PES ACABA`:** `modo_programacao = "paralela"`, `fabricas_consumidoras_paralelo = ()`, `comportamento_2030 = "adotar_abertura_pai"`, `offset_dias_uteis = 0`.
  - No exemplo clássico de sofás (`PEZINHO` → `PES ACABA` → `LE FABRI02`), quando `LE FABRI02` não está atrasado e `PES ACABA` está em `2030`, `PES ACABA` adota a abertura teórica de `LE FABRI02` (classificando normalmente sem `PRIORIDADE_2030`) e `PEZINHO` recebe necessidade ancorada na abertura de `LE FABRI02` sem selo de urgência `2030`.

## Persistência e APIs Internas

- `validar_e_normalizar_regra(fabrica, dados)`
- `carregar_configuracao_fabricas(caminho=None)`
- `salvar_configuracao_fabricas(regras, caminho=None)` (escrita atômica via `tempfile` + `os.replace`, descartando entradas 100% padrão)
- `restaurar_padrao_fabricas(caminho=None)`
- `listar_fabricas_com_configuracao(divisao_fabricas, locais_snapshot=(), caminho=None)`

## Dependências

- **➡️ Consome:** `[[Prazos_Producao_Por_Fabrica]]`, `[[Configuracao_Settings]]`.
- **⬅️ Consumido por:** `[[Manutencao_Ordens_Componentes]]`, `[[Servico_Orquestrador_Service]]`, `[[Tela_Configuracao_Fabricas]]`.
