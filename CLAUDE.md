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
devtracker          — sem parâmetros: executa `list` (projetos cadastrados)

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

## Ativação de projeto — cd automático (sem PyCharm)

Nenhum comando abre mais o PyCharm. Ao ativar um projeto (`devtracker start` ou `devtracker dev`),
o fluxo muda o diretório de trabalho (`cd`) para `project.path` antes de qualquer outra ação —
independentemente de estar rodando de dentro de `~/workspace/<projeto>` ou de qualquer outra pasta.

- **`start-session`** (`commands/start-session`) — após ativar a sessão, se `project.path` existir,
  faz `os.chdir(project.path)` imediatamente. Só depois pergunta se deseja iniciar o Claude Code
  (já dentro da pasta do projeto).
- **`claude-dev`** (`commands/claude-dev`, usado por `devtracker dev`) — como roda como processo bash
  separado do `start-session`, não herda o `chdir` do Python. Por isso resolve o diretório do projeto
  via `commands/project-path <apelido>` (novo comando, só imprime `project.path` ou sai com código 1)
  e faz `cd` no próprio script bash antes de chamar `claude`.
- **`new-project`** não abre mais nada após cadastrar — só imprime o diretório configurado.
- `_lib.py` não tem mais `open_pycharm()` — foi removido, não substituído.

## Dashboard — comportamentos visuais

### Cards de resumo
- Ordem: **Projetos** (1º, clicável → `/projects/`), Hoje, Esta semana, Total
- Hoje / Esta semana / Total também são `card-link` → todos levam para `/tempo/`
- A classe `card-link` está em `base.html`: transforma qualquer `<a class="card card-link">` em card com hover verde

### Seção "Duração por Projeto" + "Linguagens" (layout split 3:2)
- **CSS grid** `grid-template-columns:3fr 2fr` na classe `.dash-split` dentro de uma `.section` com `padding:0;overflow:hidden`
- **Esquerda** — barras horizontais clicáveis por projeto: `.dur-row` (link), `.dur-name` (140px), `.dur-bar-wrap` (flex), `.dur-bar` colorido com `p.color`, `.dur-time` (mono)
  - Barra proporcional ao projeto com mais tempo (`pct = seconds/maxSec*100`)
  - Cada barra usa exatamente a mesma cor do projeto (`p.color`) — consistência visual
- **Direita** — pizza estática de linguagens (sem animação, sem donut hole):
  - Canvas 180×180, `cx=cy=90, r=84`; desenho com `moveTo(cx,cy)` (pizza cheia, não donut)
  - Cores por nome de linguagem via `LANG_COLORS` dict; fallback `LANG_FB[]` para linguagens não mapeadas
  - Legenda abaixo: `.lang-row` (dot + nome + tempo + percentual)
  - Mostra mensagem de placeholder se nenhum projeto tiver `language` cadastrado

### Campo `language` no modelo Project
- `Project.language` (CharField, 100) — linguagem **primária** (uma por projeto, ex: "Python", "TypeScript")
- Usado para agregar tempo por linguagem no dashboard: `language_totals[lang] += p.total_seconds`
- `project_data` e `language_data` são computados em **uma única passagem** sobre `projects` em `views.py`
- `language_data` passado ao template como JSON: `[{"language": "Python", "seconds": 123}, ...]`

### scan-tech e detecção de linguagem
- `commands/_lib.py` — `detect_primary_language_from_techs(techs)` percorre `_LANG_PRIORITY` comparando `backend + frontend` detectados
- `_LANG_PRIORITY` = `[Python, Go, Rust, Ruby, PHP, Java, Kotlin, Elixir, Scala, C#, Swift, Dart, TypeScript, JavaScript, C++, C]`
- `scan-technologies` detecta e salva `project.language` junto com `project.technologies` em **um único `project.save()`**
- Fluxo: detecta → mostra sugestão → prompt de confirmação/edição → salva
- **Bugfix de PATH**: `commands/devtracker` usa `SCRIPT_DIR` + `exec "$SCRIPT_DIR/scan-technologies"` em vez de `exec scan-technologies` — garante que `_lib.py` é encontrado pelo `sys.path.insert(0, dirname(__file__))` do script

### Gráfico de pizza (donut) — REMOVIDO do dashboard principal
O donut animado foi substituído pelas barras horizontais. Lógica original documentada abaixo para referência futura:
- Canvas 240×240, centro cx=cy=120, raio externo r=100, raio interno ri=58
- Cada fatia é um **setor anular** (`arc` externo + `arc` interno invertido) — nunca `moveTo(centro)` no desenho da fatia
- Efeito hover: fatia desliza 14px para fora via `requestAnimationFrame` (ease-out, fator 0.18/frame)
- Bug clássico tratado: última fatia que cruza 0°/360° usa `en>sn ? (norm>=sn&&norm<en) : (norm>=sn||norm<en)`

#### Buraco central (donut hole)
- **Não usar** um único `arc(cx, cy, ri, 0, 2π)` para todas as fatias — quando uma fatia está offset, seu arco interno fica em `(cx+ox, cy+oy, ri)`, mas o buraco estaria em `(cx, cy, ri)`: dois círculos de mesmo raio com centros diferentes criam borda interna distorcida/não-circular
- **Solução correta:** para múltiplas fatias, desenhar um **setor de buraco por fatia** (`moveTo(cx+ox,cy+oy)` + `arc(cx+ox,cy+oy, ri, s.start, s.end)` + `closePath()`), cada um centrado no próprio offset da fatia
- Os setores juntos cobrem o círculo interno inteiro sem gaps (ri=58 >> EXPLODE=14)
- Para fatia única: círculo completo de buraco acompanha o offset normalmente

### Página de projetos (`/projects/`)
- Ordenada por sessão mais recente: `annotate(last_worked=Max("sessions__started_at")).order_by(F("last_worked").desc(nulls_last=True))`
- Projetos sem sessão ficam no final (`nulls_last=True`)

### Página de tempo (`/tempo/`)
- Nav: `◷ Tempo` na sidebar, `{% block nav_tempo %}` em base.html
- 4 cards: Hoje / Esta semana / Este mês / Total (apenas informativos, sem link)
- 3 gráficos de barras clicáveis, todos com `href` embutido no JSON passado ao JS:
  - **Por dia** (últimos 14 dias) → `/tempo/dia/YYYY-MM-DD/`
  - **Por dia da semana** (Seg→Dom) → `/tempo/semana/<slug>/` (slugs: segunda, terca, quarta, quinta, sexta, sabado, domingo)
  - **Por mês** (últimos 12 meses) → `/tempo/mes/YYYY-MM/`
- Helpers em `views.py`: `_fmt(secs)`, `_session_dict(s)`, `_WD_SLUGS`, `_WD_NAMES`, `_WD_SHORT`
- Página de detalhe compartilhada: `tempo_detalhe.html` — recebe `title`, `subtitle`, `sessions` (lista de dicts pré-formatados via `_session_dict`)
- Toda agregação (diária, semanal, mensal, por projeto) é feita em **uma única passagem** sobre `all_sess` em Python, sem queries adicionais

## Detecção de inatividade (sessões órfãs / gap suspeito)

Dois momentos de disparo, limiar de **1 hora**:

1. **`start-session`** — ao encontrar sessão anterior sem encerramento, chama `check_inactivity()`. Se última atividade de arquivo foi há ≥ 1h, pergunta se usa esse horário como `ended_at`.
2. **`end-session`** — antes de encerrar, chama `check_inactivity()`. Mesmo comportamento.

Implementado em `commands/_lib.py`:
- `last_real_activity(path)` — varre o projeto por `os.walk`, pega maior `mtime` de arquivos com extensão em `_SOURCE_EXTENSIONS`, ignora `_IGNORE_DIRS` (`.git`, `node_modules`, `.venv`, `build`, etc.)
- `check_inactivity(session, threshold_hours=1)` — retorna `(suggested_end, last_activity)`. `suggested_end` é `None` se o gap < limiar, se não há sinal, ou se `last_activity <= session.started_at`.

Sem dependência de git log — o sinal é exclusivamente o `mtime` dos arquivos de código.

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
