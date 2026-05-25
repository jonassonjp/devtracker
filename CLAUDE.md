# DevTracker — Contexto para Claude Code

## O que é
Rastreador de tempo de desenvolvimento. Django + SQLite + HTML/CSS puro.

## Stack
Backend: Django, SQLite | Frontend: HTML/CSS/JS puro | Python 3.10+, virtualenv em .venv/

## Modelos
- Project: name, slug, nickname, description, path, language, color, technologies (JSONField)
- Session: project FK, started_at, ended_at, notes, auto_closed
- Event: session FK, event_type (session_start/end, server_start/stop), timestamp

## Lógica de tempo
Tempo codando = intervalos sem server ativo | Tempo testando = intervalos com server ativo
Calculado nas properties do modelo Session, não armazenado.

## API
POST /api/new-project/ | POST /api/start-session/ | POST /api/run-server/
POST /api/stop-server/ | POST /api/end-session/ | GET /api/status/

## Comandos globais (em ~/.local/bin/)

### Hub central
devtracker          — help + aliases para todos os comandos

### Fluxo principal
devtracker dev <ap> — sessão + Claude Code + encerra ao sair (= claude-dev)

### Comandos individuais
devtracker new      — new-project
devtracker start    — start-session
devtracker end      — end-session
devtracker server   — run-server
devtracker stop     — stop-server
devtracker list     — projects
devtracker reset    — reset-data
devtracker web      — verifica se servidor está ativo, inicia se necessário, e abre dashboard no browser

## Dashboard — comportamentos visuais

### Cards de resumo
- Ordem: **Projetos** (1º, clicável → `/projects/`), Hoje, Esta semana, Total
- O card Projetos usa a classe `card-link` no base.html: é um `<a>` com hover de borda verde

### Gráfico de pizza (donut)
- Canvas 240×240, centro cx=cy=120, raio externo r=100, raio interno ri=58
- Cada fatia é um **setor anular** (`arc` externo + `arc` interno invertido) — nunca `moveTo(centro)`
- Efeito hover: fatia desliza 14px para fora via `requestAnimationFrame` (ease-out, fator 0.18/frame)
- Bug clássico tratado: última fatia que cruza 0°/360° usa `en>sn ? (norm>=sn&&norm<en) : (norm>=sn||norm<en)`
- Não usar `moveTo(cx, cy)` — causa o bug visual de "centro preso" na animação

### Página de projetos (`/projects/`)
- Ordenada por sessão mais recente: `annotate(last_worked=Max("sessions__started_at")).order_by(F("last_worked").desc(nulls_last=True))`
- Projetos sem sessão ficam no final (`nulls_last=True`)

## Fuso horário
`USE_TZ = False` em `settings.py` — datetimes salvos no horário local do sistema (America/Fortaleza, UTC-3).
Não usar `timezone.localtime()`, `timezone.localdate()` ou `timezone.make_aware()` — usar `datetime.now()`, `date.today()` e `datetime.combine()` diretamente.

## Backup
end-session faz git add db.sqlite3 && git commit && git push automaticamente.

## Qualidade de código

### Ferramentas
- **ruff** — lint + formatação automática (substitui black, isort, flake8)
- **vulture** — detecta código morto/não utilizado
- **pre-commit** — executa as verificações antes de cada commit

### Arquivos de configuração
- `.pre-commit-config.yaml` — hooks ativos no projeto
- `pyproject.toml` — regras do ruff em `[tool.ruff]`, pytest e build system

### Comandos úteis
```bash
# Rodar todos os hooks manualmente
pre-commit run --all-files

# Rodar apenas o lint
ruff check .

# Formatar código
ruff format .

# Detectar código morto
vulture tracker commands

# Atualizar versões dos hooks
pre-commit autoupdate
```

### devtracker new — comportamento ao criar projeto
O comando `devtracker new` verifica e instala o padrão de qualidade automaticamente:
1. Cria `.pre-commit-config.yaml` se não existir
2. Cria/atualiza `pyproject.toml` com `[tool.ruff]` se não existir
3. Gera `setup-quality.sh` no diretório do projeto (auto-removível após instalação)
4. Detecta tecnologias via Claude Haiku (ou heurística sem API key)
5. Cria `CLAUDE.md` se não existir, ou adiciona seção de qualidade se faltar
