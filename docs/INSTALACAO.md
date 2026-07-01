# Instalação

## Pré-requisitos

- Python 3.10 ou superior
- Git configurado
- `~/.local/bin` no seu `PATH`
- Claude Code instalado (`npm install -g @anthropic-ai/claude-code`) — necessário para `devtracker dev`

## Passo a passo

### 1. Clone o repositório

```bash
git clone git@github.com:jonassonjp/devtracker.git ~/workspace/devtracker
cd ~/workspace/devtracker
```

### 2. Execute o instalador

```bash
./install.sh
```

O script realiza automaticamente:

- Cria um virtualenv em `.venv/`
- Instala Django, anthropic e python-dotenv
- Cria o banco de dados SQLite (`db.sqlite3`)
- Instala todos os comandos globais em `~/.local/bin/`, incluindo o hub `devtracker`

### 3. Adicione `~/.local/bin` ao PATH (se ainda não estiver)

Adicione ao final do seu `~/.bashrc` ou `~/.zshrc`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Depois recarregue o shell:

```bash
source ~/.bashrc
```

### 4. Configure a variável de ambiente

Adicione ao seu `~/.bashrc`:

```bash
export DEVTRACKER_DIR="$HOME/workspace/devtracker"
```

Recarregue:

```bash
source ~/.bashrc
```

### 5. Configure a chave da API Anthropic (opcional)

Necessário para geração de resumos automáticos ao encerrar sessões.

Edite o arquivo `.env` na raiz do projeto:

```bash
# ~/workspace/devtracker/.env
ANTHROPIC_API_KEY=sk-ant-...
```

## Verificação

Confirme que tudo está funcionando:

```bash
devtracker help
```

Deve exibir a lista de comandos disponíveis.

Cadastre um projeto de teste:

```bash
devtracker new --name "Meu Projeto Teste" --nickname teste --dir /tmp
```

Se retornar `✅ Projeto criado`, a instalação está funcionando.

> Os comandos de terminal gravam diretamente no banco de dados — **não é necessário ter o servidor rodando** para usar `devtracker new`, `devtracker start`, `devtracker end` ou `devtracker reset`. O servidor (`devtracker server`) é usado para visualizar o dashboard e, enquanto ativo, marca a sessão em "modo teste" (`devtracker stop` volta ao modo código).

## Abrindo o dashboard

```bash
devtracker server
```

Abre o Django na porta `7000` e o navegador em `http://localhost:7000` automaticamente.

## Desinstalação

Para remover os comandos globais:

```bash
rm ~/.local/bin/devtracker ~/.local/bin/claude-dev \
   ~/.local/bin/new-project ~/.local/bin/start-session \
   ~/.local/bin/end-session ~/.local/bin/run-server \
   ~/.local/bin/stop-server ~/.local/bin/projects \
   ~/.local/bin/reset-data
```

Para remover o repositório e os dados:

```bash
rm -rf ~/workspace/devtracker
```
