# DevTracker

Rastreador de tempo de desenvolvimento pessoal. Registra quanto tempo você passa em cada projeto, com histórico visual e dashboard web.

## Como funciona

Os comandos de terminal gravam diretamente no banco de dados SQLite — **sem precisar que o servidor esteja rodando**. O servidor (`run-server`) é usado para visualizar o dashboard no navegador e, enquanto ativo, marca a sessão em "modo teste" (`stop-server` volta ao modo código).

Ao iniciar uma sessão, o terminal muda automaticamente (`cd`) para o diretório do projeto — e é a partir dali que o Claude Code é aberto, se solicitado.

## Interface web

Execute `devtracker web` e acesse `http://localhost:7000`.

| Página | URL |
|--------|-----|
| Dashboard geral | `/` |
| Lista de projetos | `/projects/` |
| Detalhe do projeto | `/projects/<slug>/` |
| Editar projeto | `/projects/<slug>/edit/` |

### Dashboard

- Tempo de hoje, da semana e total acumulado
- Heatmap de atividade dos últimos 12 meses
- Ranking de projetos por tempo
- 10 sessões mais recentes

## Fluxo de uso

```bash
# 1. Cadastra o projeto (uma única vez)
devtracker new --name "Minha API" --nickname minhaapi --dir ~/workspace/minhaapi

# 2. Fluxo completo: inicia sessão + abre Claude Code + encerra ao sair
devtracker dev minhaapi

# Ou manualmente:
devtracker start minhaapi   # inicia sessão + cd no diretório do projeto
# ... trabalha ...
devtracker end              # encerra sessão + backup + resumo via IA
```

## Comandos

| Comando | Descrição |
|---------|-----------|
| `devtracker` | Exibe ajuda com todos os comandos |
| `devtracker dev <apelido>` | Fluxo completo: sessão + Claude Code |
| `devtracker new` | Cadastra novo projeto |
| `devtracker start <apelido>` | Inicia sessão de trabalho |
| `devtracker end [apelido]` | Encerra sessão + backup + resumo IA |
| `devtracker server` | Liga servidor — modo teste |
| `devtracker stop` | Desliga servidor — volta modo código |
| `devtracker list` | Lista projetos cadastrados |
| `devtracker reset [apelido]` | Apaga dados (cuidado!) |
| `devtracker web` | Abre dashboard no browser |

> Cada comando aceita `--help` para detalhes. Os nomes originais (`start-session`, `end-session` etc.) continuam funcionando.

## Stack

- **Backend:** Python 3.10+, Django, SQLite
- **Frontend:** HTML, CSS e JavaScript puro (sem frameworks)
- **Dashboard:** Django dev server, apenas uso local

## Estrutura do projeto

```
devtracker/
├── commands/          # Scripts dos comandos globais
│   ├── _lib.py        # Utilitários compartilhados (Django setup, IA)
│   ├── devtracker     # Hub central com help e aliases
│   ├── claude-dev     # Fluxo completo: sessão + Claude Code
│   ├── new-project
│   ├── start-session
│   ├── end-session
│   ├── project-path   # Resolve o diretório de um projeto pelo apelido
│   ├── run-server
│   ├── stop-server
│   ├── projects
│   └── reset-data
├── tracker/           # App Django principal
│   ├── models.py      # Project, Session, Event
│   ├── views.py       # Views e endpoints da API
│   ├── urls.py        # Roteamento
│   ├── tests.py       # Suite de testes (33 testes)
│   └── templates/     # Interface web
├── devtracker/        # Configurações Django
├── install.sh         # Script de instalação
└── db.sqlite3         # Banco de dados
```

## Testes

```bash
.venv/bin/python manage.py test tracker
```

33 testes cobrindo todos os comandos e cenários de erro.

## Documentação

- [Instalação](docs/INSTALACAO.md)
- [Comandos](docs/COMANDOS.md)
