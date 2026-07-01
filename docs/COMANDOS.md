# Comandos

Os comandos gravam diretamente no banco de dados SQLite via Django ORM — **sem precisar que o servidor esteja rodando**.

---

## devtracker (hub central)

Ponto de entrada único para todos os comandos. Sempre que bater dúvida, rode `devtracker` para ver a ajuda.

```bash
devtracker            # exibe ajuda
devtracker help       # idem
devtracker --help     # idem
```

---

## devtracker dev

Fluxo completo de trabalho: inicia a sessão, abre o Claude Code e encerra a sessão automaticamente ao sair.

```bash
devtracker dev <apelido>
```

**Equivalente a:**
1. `devtracker start <apelido>`
2. `cd` para o diretório do projeto
3. `claude` (Claude Code)
4. `devtracker end <apelido>` — executado automaticamente ao fechar o Claude

---

## devtracker new

Cadastra um novo projeto. Executa uma única vez por projeto.

```bash
# Com parâmetros
devtracker new --name "Nome do Projeto" --nickname apelido --dir ~/workspace/pasta

# Sem parâmetros — modo interativo (pergunta tudo)
devtracker new
```

**Parâmetros:**

| Parâmetro | Obrigatório | Descrição |
|-----------|-------------|-----------|
| `--name` | Sim | Nome completo (pode conter espaços, use aspas) |
| `--nickname` | Não | Apelido sem espaços, usado nos demais comandos. Derivado do nome se omitido |
| `--dir` | Não | Diretório do projeto. Usa o diretório atual se omitido |

**Comportamento:**
- Sem nenhum parâmetro: modo interativo — pergunta nome, apelido e diretório
- Com parâmetros: modo direto, sem prompts
- Apelidos duplicados ou com caracteres especiais são rejeitados

**Exemplos:**

```bash
devtracker new --name "Minha API" --nickname minhaapi --dir ~/workspace/minhaapi
devtracker new --name "Site Pessoal"   # apelido derivado: site-pessoal
devtracker new                         # modo interativo
```

---

## devtracker start

Inicia uma sessão de trabalho e muda o diretório de trabalho (`cd`) para a pasta do projeto.

```bash
devtracker start <apelido>
```

**Comportamento:**
- Registra a hora de início no banco de dados
- Muda o diretório de trabalho do processo (`cd`) para a pasta do projeto, se ela existir
- Pergunta se deseja iniciar o Claude Code (já dentro da pasta do projeto)
- Se houver outra sessão aberta, ela é encerrada automaticamente:
  - Sessão do **mesmo dia** → encerrada no momento atual
  - Sessão de **dia anterior** → encerrada às 23:59 daquele dia

**Exemplo:**

```bash
devtracker start minhaapi
```

---

## devtracker end

Encerra a sessão ativa, exibe o resumo, gera resumo via IA e faz backup automático.

```bash
devtracker end                   # encerra o que estiver ativo
devtracker end <apelido>         # encerra e valida que é o projeto esperado
devtracker end --notes "texto"   # adiciona anotação à sessão
devtracker end --summarize       # força geração de resumo via git + IA
devtracker end --no-summarize    # pula o resumo sem perguntar
```

**Comportamento:**
- Sem parâmetro: encerra qualquer sessão ativa
- Com apelido: encerra somente se a sessão ativa for desse projeto; caso contrário, exibe erro
- Sem sessão ativa: exibe informação e sai normalmente (sem erro)
- Ao encerrar: faz `git add db.sqlite3 && git commit && git push` automaticamente
- Se `ANTHROPIC_API_KEY` estiver configurada: gera resumo da sessão via Claude (lê mensagens do Claude Code + commits do período)

**Exemplo de saída:**

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✅  Sessão encerrada — Minha API
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🕐  Horário:     09:15 → 11:42  (2h 27m)
📊  Total acum.: 14h 30m
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## devtracker server

Registra que o servidor de desenvolvimento está rodando — entra em **modo teste**. O tempo a partir daqui é contabilizado como "tempo testando", não "tempo codando".

```bash
devtracker server
```

- Inicia o Django na porta `7000`
- Abre o navegador em `http://localhost:7000` automaticamente
- Encerre com `Ctrl+C`

> Este é o único comando que requer o servidor rodando — os demais funcionam sem ele.

---

## devtracker stop

Encerra o **modo teste** — o tempo volta a ser contabilizado como "tempo codando".

```bash
devtracker stop
```

---

## devtracker list

Exibe todos os projetos cadastrados com um menu interativo.

```bash
devtracker list
```

---

## devtracker reset

Apaga dados do DevTracker. Pede confirmação antes de agir.

```bash
devtracker reset --nickname <apelido>   # apaga projeto específico e suas sessões
devtracker reset                        # apaga todos os dados
devtracker reset -y                     # confirma sem perguntar
```

**Exemplos:**

```bash
devtracker reset --nickname minhaapi        # apaga o projeto "minhaapi"
devtracker reset --nickname minhaapi -y     # sem confirmação
devtracker reset -y                         # apaga tudo sem confirmação
```

---

## devtracker web

Abre o dashboard no browser (`http://localhost:7000`). Requer que `devtracker server` esteja rodando.

```bash
devtracker web
```

---

## Fluxo completo de uma sessão

```bash
# Primeira vez: cadastra o projeto
devtracker new --name "Minha API" --nickname minhaapi --dir ~/workspace/minhaapi

# Fluxo automático (recomendado)
devtracker dev minhaapi        # inicia sessão + Claude Code + encerra ao sair

# Ou manualmente:
devtracker start minhaapi      # inicia sessão + cd no diretório do projeto
# ... trabalha no código ...
devtracker server              # liga servidor para testar
# ... testa ...
devtracker stop                # desliga servidor, volta a codar
# ... continua codando ...
devtracker end --notes "implementei autenticação JWT"   # encerra + backup + resumo IA

# Ver histórico no browser
devtracker web
```

---

## Nomes alternativos

Os comandos originais continuam funcionando normalmente:

| Alias `devtracker` | Comando original |
|--------------------|-----------------|
| `devtracker dev` | `claude-dev` |
| `devtracker new` | `new-project` |
| `devtracker start` | `start-session` |
| `devtracker end` | `end-session` |
| `devtracker server` | `run-server` |
| `devtracker stop` | `stop-server` |
| `devtracker list` | `projects` |
| `devtracker reset` | `reset-data` |
