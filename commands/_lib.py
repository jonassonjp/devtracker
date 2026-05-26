import json
import os
import subprocess
import sys
from datetime import datetime

# ---------------------------------------------------------------------------
# Detecção de última atividade real por mtime de arquivos de código
# ---------------------------------------------------------------------------

_SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".html",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".java",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".kt",
    ".swift",
    ".dart",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".sql",
    ".sh",
    ".bash",
    ".vue",
    ".svelte",
    ".md",
}

_IGNORE_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "target",
    "out",
    ".idea",
    ".vscode",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


def last_real_activity(project_path):
    """Retorna datetime da última modificação de arquivo de código no projeto.
    Exclui dirs de dependências/build. Retorna None se não encontrar nada.
    """
    if not project_path or not os.path.isdir(project_path):
        return None

    latest_mtime = None

    for root, dirs, files in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in _IGNORE_DIRS and not d.startswith(".")]
        for fname in files:
            if fname.endswith((".pyc", ".lock", ".log")):
                continue
            ext = os.path.splitext(fname)[1].lower()
            if ext not in _SOURCE_EXTENSIONS:
                continue
            try:
                mtime = os.path.getmtime(os.path.join(root, fname))
                if latest_mtime is None or mtime > latest_mtime:
                    latest_mtime = mtime
            except OSError:
                pass

    return datetime.fromtimestamp(latest_mtime) if latest_mtime else None


def check_inactivity(session, threshold_hours=1):
    """Verifica se há gap suspeito entre a última atividade e agora.

    Retorna (suggested_end, last_activity) onde suggested_end é None
    se não há necessidade de correção (gap < threshold ou sem sinal).
    """
    now = datetime.now()
    last_activity = last_real_activity(
        session.project.path if session.project.path else None
    )

    if last_activity is None:
        return None, None

    # Ignora atividade anterior ao início da sessão (arquivos antigos)
    if last_activity <= session.started_at:
        return None, None

    # Atividade futura = problema de relógio, ignora
    if last_activity > now:
        return None, None

    gap_hours = (now - last_activity).total_seconds() / 3600
    if gap_hours >= threshold_hours:
        return last_activity, last_activity

    return None, last_activity


_COMMANDS_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_COMMANDS_DIR)

try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(_BASE_DIR, ".env"))
except ImportError:
    pass


def django_setup():
    if _BASE_DIR not in sys.path:
        sys.path.insert(0, _BASE_DIR)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "devtracker.settings")
    import django

    django.setup()


def open_pycharm(directory):
    candidates = ["charm", "pycharm", "pycharm-professional", "pycharm-community"]

    toolbox_scripts = os.path.expanduser("~/.local/share/JetBrains/Toolbox/scripts")
    if os.path.isdir(toolbox_scripts):
        for name in sorted(os.listdir(toolbox_scripts)):
            if "pycharm" in name.lower():
                candidates.append(os.path.join(toolbox_scripts, name))

    for cmd in candidates:
        try:
            subprocess.Popen(
                [cmd, directory],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except (FileNotFoundError, PermissionError):
            continue
    return False


def _extract_text_content(content):
    if isinstance(content, str):
        return [content.strip()] if content.strip() else []
    if isinstance(content, list):
        texts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                t = block.get("text", "").strip()
                if t:
                    texts.append(t)
        return texts
    return []


def _parse_jsonl_messages(fpath, start_ts, end_ts):
    messages = []
    try:
        with open(fpath) as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("type") != "user":
                    continue
                ts_str = obj.get("timestamp")
                if not ts_str:
                    continue
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).timestamp()
                if not (start_ts <= ts <= end_ts):
                    continue
                content = obj.get("message", {}).get("content", "")
                messages.extend(_extract_text_content(content))
    except OSError:
        pass
    return messages


def _get_claude_conversations(project_path, start_ts, end_ts):
    """Extract user messages from Claude Code conversations in the session window."""
    if not project_path:
        return []

    normalized = project_path.replace("/", "-")
    conv_dir = os.path.expanduser(f"~/.claude/projects/{normalized}")
    if not os.path.isdir(conv_dir):
        return []

    messages = []
    for fname in os.listdir(conv_dir):
        if not fname.endswith(".jsonl"):
            continue
        fpath = os.path.join(conv_dir, fname)
        if os.path.getmtime(fpath) < start_ts:
            continue
        messages.extend(_parse_jsonl_messages(fpath, start_ts, end_ts))

    return messages


def generate_session_summary(project_path, started_at, ended_at):
    start_ts = started_at.timestamp()
    end_ts = ended_at.timestamp()

    conversations = _get_claude_conversations(project_path, start_ts, end_ts)

    commits = None
    if project_path and os.path.isdir(project_path):
        try:
            check = subprocess.run(
                ["git", "rev-parse", "--is-inside-work-tree"],
                cwd=project_path,
                capture_output=True,
                text=True,
            )
            if check.returncode == 0:
                after = started_at.strftime("%Y-%m-%dT%H:%M:%S")
                before = ended_at.strftime("%Y-%m-%dT%H:%M:%S")
                result = subprocess.run(
                    [
                        "git",
                        "log",
                        "--oneline",
                        f"--after={after}",
                        f"--before={before}",
                    ],
                    cwd=project_path,
                    capture_output=True,
                    text=True,
                )
                if result.stdout.strip():
                    commits = result.stdout.strip()
        except (FileNotFoundError, OSError):
            pass

    if not conversations and not commits:
        print("ℹ️   Sem conversa ou commits no período — resumo pulado.")
        return None

    parts = []
    if conversations:
        msgs = "\n".join(f"- {m}" for m in conversations[:30])
        parts.append(f"Mensagens do desenvolvedor durante a sessão:\n{msgs}")
    if commits:
        parts.append(f"Commits realizados:\n{commits}")

    context = "\n\n".join(parts)

    prompt = (
        "Resuma em 2-3 linhas em português o que foi feito nesta "
        "sessão de desenvolvimento. Seja objetivo e direto.\n\n" + context
    )

    try:
        result = subprocess.run(
            ["claude", "-p", "--model", "haiku", "--no-session-persistence"],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        print(f"⚠️   Erro ao gerar resumo: {result.stderr.strip() or 'sem saída'}")
        return None
    except FileNotFoundError:
        print("⚠️   claude CLI não encontrado — resumo pulado.")
        return None
    except Exception as e:
        print(f"⚠️   Erro ao gerar resumo: {e}")
        return None


def fmt_time(seconds):
    if not seconds:
        return "0m"
    h, rem = divmod(int(seconds), 3600)
    m = rem // 60
    if h:
        return f"{h}h {m}m" if m else f"{h}h"
    return f"{m}m"


# ---------------------------------------------------------------------------
# Detecção de tecnologias
# ---------------------------------------------------------------------------

_CONFIG_FILES = [
    "package.json",
    "requirements.txt",
    "Pipfile",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "Cargo.toml",
    "go.mod",
    "Gemfile",
    "composer.json",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "pubspec.yaml",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "angular.json",
    "next.config.js",
    "next.config.ts",
    "vite.config.js",
    "vite.config.ts",
    "tailwind.config.js",
    "tailwind.config.ts",
    "nuxt.config.js",
    "svelte.config.js",
    ".flutter-plugins",
    "mix.exs",
]


_BACKEND_TECHS = {
    "python",
    "django",
    "fastapi",
    "flask",
    "sqlalchemy",
    "celery",
    "node.js",
    "nodejs",
    "express",
    "go",
    "rust",
    "ruby",
    "ruby on rails",
    "rails",
    "php",
    "laravel",
    "java",
    "kotlin",
    "elixir",
    "phoenix",
    "postgresql",
    "postgres",
    "sqlite",
    "mysql",
    "mongodb",
    "redis",
    "rest framework",
    "drf",
    "django rest framework",
    "simplejwt",
    "jwt",
    "whitenoise",
    "gunicorn",
    "uvicorn",
    "asgi",
    "wsgi",
    "anthropic",
    "openai",
    "gemini",
    "langchain",
    "c#",
    ".net",
    "asp.net",
    "spring",
    "hibernate",
}

_FRONTEND_TECHS = {
    "react",
    "vue",
    "vue.js",
    "angular",
    "svelte",
    "typescript",
    "javascript",
    "html",
    "css",
    "html/css",
    "tailwind",
    "tailwind css",
    "bootstrap",
    "next.js",
    "nextjs",
    "nuxt.js",
    "nuxt",
    "vite",
    "webpack",
    "jquery",
    "htmx",
    "alpine.js",
    "alpinejs",
    "dart",
    "flutter",
    "swift",
    "kotlin multiplatform",
    "react native",
    "expo",
}

_QUALITY_TECHS = {
    "ruff",
    "vulture",
    "pre-commit",
    "precommit",
    "pytest",
    "black",
    "isort",
    "flake8",
    "mypy",
    "pylint",
    "eslint",
    "prettier",
    "jest",
    "playwright",
    "cypress",
    "vitest",
    "coverage",
    "docker",
    "github actions",
    "ci",
    "cd",
    "sonarqube",
    "factory_boy",
    "faker",
}


# Ordem de prioridade para detecção da linguagem principal
_LANG_PRIORITY = [
    "Python",
    "Go",
    "Rust",
    "Ruby",
    "PHP",
    "Java",
    "Kotlin",
    "Elixir",
    "Scala",
    "C#",
    "Swift",
    "Dart",
    "TypeScript",
    "JavaScript",
    "C++",
    "C",
]


def detect_primary_language_from_techs(techs: dict) -> str:
    """Deriva a linguagem primária a partir das tecnologias detectadas.

    Percorre backend + frontend na ordem de _LANG_PRIORITY e retorna o
    primeiro match. Retorna string vazia se nenhuma linguagem for encontrada.
    """
    if not isinstance(techs, dict):
        return ""
    all_techs = techs.get("backend", []) + techs.get("frontend", [])
    all_lower = {t.lower() for t in all_techs}
    for lang in _LANG_PRIORITY:
        if lang.lower() in all_lower:
            return lang
    return ""


def categorize_technologies(techs: list) -> dict:
    """Classifica uma lista plana de tecnologias em backend/frontend/quality."""
    backend, frontend, quality = [], [], []
    for tech in techs:
        key = tech.lower().strip()
        if key in _QUALITY_TECHS:
            quality.append(tech)
        elif key in _FRONTEND_TECHS:
            frontend.append(tech)
        else:
            backend.append(tech)
    return {"backend": backend, "frontend": frontend, "quality": quality}


def _heuristic_detect_techs(key_files: dict, ext_counts: dict) -> dict:
    """Detecção heurística de tecnologias — retorna dict categorizado."""
    backend: set = set()
    frontend: set = set()
    quality: set = set()
    content_all = " ".join(key_files.values()).lower()

    # --- Backend ---
    if any(
        f in key_files for f in ("requirements.txt", "Pipfile", "setup.py", "setup.cfg")
    ):
        backend.add("Python")
    if "pyproject.toml" in key_files:
        backend.add("Python")
    if "django" in content_all:
        backend.add("Django")
    if "fastapi" in content_all:
        backend.add("FastAPI")
    if "flask" in content_all:
        backend.add("Flask")
    if "sqlalchemy" in content_all:
        backend.add("SQLAlchemy")
    if "celery" in content_all:
        backend.add("Celery")
    if "sqlite" in content_all or "sqlite3" in content_all:
        backend.add("SQLite")
    if "postgresql" in content_all or "psycopg" in content_all:
        backend.add("PostgreSQL")
    if "redis" in content_all:
        backend.add("Redis")
    if "Cargo.toml" in key_files:
        backend.add("Rust")
    if "go.mod" in key_files:
        backend.add("Go")
    if "Gemfile" in key_files:
        backend.add("Ruby")
        if "rails" in content_all:
            backend.add("Ruby on Rails")
    if "composer.json" in key_files:
        backend.add("PHP")
        if "laravel" in content_all:
            backend.add("Laravel")
    if "pom.xml" in key_files or "build.gradle" in key_files:
        backend.add("Java")
    if "mix.exs" in key_files:
        backend.add("Elixir")

    # --- Frontend ---
    if "package.json" in key_files:
        pkg = key_files["package.json"].lower()
        if '"react"' in pkg:
            frontend.add("React")
        if '"next"' in pkg:
            frontend.add("Next.js")
        if '"vue"' in pkg:
            frontend.add("Vue.js")
        if '"@angular' in pkg or '"angular"' in pkg:
            frontend.add("Angular")
        if '"svelte"' in pkg:
            frontend.add("Svelte")
        if '"typescript"' in pkg or '"ts-node"' in pkg:
            frontend.add("TypeScript")
        if '"express"' in pkg:
            backend.add("Express")
            backend.add("Node.js")
        if '"tailwindcss"' in pkg:
            frontend.add("Tailwind CSS")
        if '"vite"' in pkg:
            frontend.add("Vite")
        if not any(x in pkg for x in ('"express"', '"fastify"')):
            if '"react"' in pkg or '"vue"' in pkg or '"angular"' in pkg:
                pass  # frontend only
            else:
                backend.add("Node.js")
    if "pubspec.yaml" in key_files:
        frontend.add("Flutter")
    if any(f in key_files for f in ("angular.json",)):
        frontend.add("Angular")
    if any(f in key_files for f in ("next.config.js", "next.config.ts")):
        frontend.add("Next.js")
    if any(f in key_files for f in ("vite.config.js", "vite.config.ts")):
        frontend.add("Vite")
    if any(f in key_files for f in ("tailwind.config.js", "tailwind.config.ts")):
        frontend.add("Tailwind CSS")
    if any(f in key_files for f in ("nuxt.config.js",)):
        frontend.add("Nuxt.js")
    if "svelte.config.js" in key_files:
        frontend.add("Svelte")

    # Extensões → frontend ou backend
    ext_map = {
        ".py": ("backend", "Python"),
        ".go": ("backend", "Go"),
        ".rs": ("backend", "Rust"),
        ".rb": ("backend", "Ruby"),
        ".java": ("backend", "Java"),
        ".kt": ("backend", "Kotlin"),
        ".php": ("backend", "PHP"),
        ".js": ("frontend", "JavaScript"),
        ".ts": ("frontend", "TypeScript"),
        ".jsx": ("frontend", "React"),
        ".tsx": ("frontend", "React"),
        ".vue": ("frontend", "Vue.js"),
        ".svelte": ("frontend", "Svelte"),
        ".dart": ("frontend", "Flutter"),
        ".swift": ("frontend", "Swift"),
    }
    for ext, (cat, tech) in ext_map.items():
        if ext_counts.get(ext, 0) >= 3:
            (backend if cat == "backend" else frontend).add(tech)

    # --- Quality ---
    if any(
        f in key_files
        for f in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml")
    ):
        quality.add("Docker")
    if ".pre-commit-config.yaml" in key_files or os.path.isfile(
        os.path.join(next(iter(key_files.values()), ""), ".pre-commit-config.yaml")
    ):
        quality.add("pre-commit")
    if "pytest" in content_all:
        quality.add("pytest")
    if "ruff" in content_all:
        quality.add("ruff")
    if "playwright" in content_all:
        quality.add("playwright")

    return {
        "backend": sorted(backend),
        "frontend": sorted(frontend),
        "quality": sorted(quality),
    }


def detect_project_technologies(directory: str) -> dict:
    """Varre o diretório e detecta tecnologias categorizadas (backend/frontend/quality).

    Usa Claude Haiku para padronizar; cai em heurística se não houver API key.
    """
    print("  📂 Coletando arquivos de configuração...")
    key_files: dict = {}
    for fname in _CONFIG_FILES:
        fpath = os.path.join(directory, fname)
        if os.path.isfile(fpath):
            try:
                with open(fpath, errors="replace") as f:
                    content = f.read(2000)
                key_files[fname] = content
                print(f"     ✓ {fname}")
            except OSError:
                pass

    # Verifica pre-commit diretamente no diretório
    if os.path.isfile(os.path.join(directory, ".pre-commit-config.yaml")):
        key_files[".pre-commit-config.yaml"] = "(present)"

    print("  🔍 Analisando extensões de arquivos...")
    ext_counts: dict = {}
    dirs_to_scan = [directory]
    for sub in ("src", "app", "lib", "backend", "frontend", "api", "core", "main"):
        p = os.path.join(directory, sub)
        if os.path.isdir(p):
            dirs_to_scan.append(p)

    for scan_dir in dirs_to_scan:
        try:
            for entry in os.scandir(scan_dir):
                if entry.is_file() and not entry.name.startswith("."):
                    ext = os.path.splitext(entry.name)[1].lower()
                    if ext and len(ext) <= 5:
                        ext_counts[ext] = ext_counts.get(ext, 0) + 1
        except (PermissionError, OSError):
            pass

    top_exts = {k: v for k, v in ext_counts.items() if v >= 2}

    if not key_files and not top_exts:
        print("  ⚠️  Nenhum arquivo encontrado para análise.")
        return {"backend": [], "frontend": [], "quality": []}

    print("  🤖 Consultando Claude para identificar e categorizar tecnologias...")

    parts = []
    for fname, content in list(key_files.items())[:8]:
        parts.append(f"[{fname}]\n{content[:800]}")
    if top_exts:
        exts_str = ", ".join(
            f"{e}({c}x)" for e, c in sorted(top_exts.items(), key=lambda x: -x[1])[:15]
        )
        parts.append(f"[extensões de arquivo]\n{exts_str}")

    context = "\n\n".join(parts)

    prompt = (
        "Analise os arquivos abaixo e categorize as tecnologias do projeto "
        "em três grupos. Retorne SOMENTE JSON neste formato exato, sem "
        "explicações:\n"
        '{"backend":["Python","Django"],"frontend":["React"],'
        '"quality":["ruff","pytest"]}\n\n'
        "Regras: backend=linguagens de servidor, frameworks, bancos de dados; "
        "frontend=UI, CSS, JS frameworks; quality=linting, testes, CI/CD, Docker. "
        "Máximo 6 itens por categoria.\n\n" + context
    )

    try:
        import json as _json

        result = subprocess.run(
            ["claude", "-p", "--model", "haiku", "--no-session-persistence"],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0 or not result.stdout.strip():
            raise RuntimeError(result.stderr.strip() or "sem saída")
        raw = result.stdout.strip()
        parsed = _json.loads(raw)
        return {
            "backend": [str(t) for t in parsed.get("backend", [])][:6],
            "frontend": [str(t) for t in parsed.get("frontend", [])][:6],
            "quality": [str(t) for t in parsed.get("quality", [])][:6],
        }
    except (FileNotFoundError, OSError):
        print("  ⚠️  claude CLI não encontrado — usando detecção heurística.")
        return _heuristic_detect_techs(key_files, ext_counts)
    except Exception as e:
        print(f"  ⚠️  Erro ao consultar Claude: {e}")
        return _heuristic_detect_techs(key_files, ext_counts)
