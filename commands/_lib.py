import json
import os
import subprocess
import sys
from datetime import datetime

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
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ℹ️   ANTHROPIC_API_KEY não definida — resumo pulado.")
        return None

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
                from django.utils import timezone as tz

                after = tz.localtime(started_at).strftime("%Y-%m-%dT%H:%M:%S")
                before = tz.localtime(ended_at).strftime("%Y-%m-%dT%H:%M:%S")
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

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=300,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Resuma em 2-3 linhas em português o que foi feito nesta "
                        "sessão de desenvolvimento. Seja objetivo e direto.\n\n"
                        + context
                    ),
                }
            ],
        )
        return response.content[0].text.strip()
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


def _heuristic_detect_techs(key_files: dict, ext_counts: dict) -> list:
    """Detecção heurística de tecnologias baseada em arquivos de configuração."""
    techs: set = set()
    content_all = " ".join(key_files.values()).lower()

    # Python
    if any(
        f in key_files for f in ("requirements.txt", "Pipfile", "setup.py", "setup.cfg")
    ):
        techs.add("Python")
    if "pyproject.toml" in key_files:
        techs.add("Python")
    if "django" in content_all:
        techs.add("Django")
    if "fastapi" in content_all:
        techs.add("FastAPI")
    if "flask" in content_all:
        techs.add("Flask")
    if "sqlalchemy" in content_all:
        techs.add("SQLAlchemy")
    if "celery" in content_all:
        techs.add("Celery")
    if "sqlite" in content_all or "sqlite3" in content_all:
        techs.add("SQLite")
    if "postgresql" in content_all or "psycopg" in content_all:
        techs.add("PostgreSQL")
    if "redis" in content_all:
        techs.add("Redis")

    # JS/TS
    if "package.json" in key_files:
        techs.add("Node.js")
        pkg = key_files["package.json"].lower()
        if '"react"' in pkg:
            techs.add("React")
        if '"next"' in pkg:
            techs.add("Next.js")
        if '"vue"' in pkg:
            techs.add("Vue.js")
        if '"@angular' in pkg or '"angular"' in pkg:
            techs.add("Angular")
        if '"svelte"' in pkg:
            techs.add("Svelte")
        if '"typescript"' in pkg or '"ts-node"' in pkg:
            techs.add("TypeScript")
        if '"express"' in pkg:
            techs.add("Express")
        if '"tailwindcss"' in pkg:
            techs.add("Tailwind CSS")
        if '"vite"' in pkg:
            techs.add("Vite")

    # Outras linguagens
    if "Cargo.toml" in key_files:
        techs.add("Rust")
    if "go.mod" in key_files:
        techs.add("Go")
    if "Gemfile" in key_files:
        techs.add("Ruby")
        if "rails" in content_all:
            techs.add("Ruby on Rails")
    if "composer.json" in key_files:
        techs.add("PHP")
        if "laravel" in content_all:
            techs.add("Laravel")
    if "pubspec.yaml" in key_files:
        techs.add("Flutter")
        techs.add("Dart")
    if "pom.xml" in key_files or "build.gradle" in key_files:
        techs.add("Java")
    if "mix.exs" in key_files:
        techs.add("Elixir")

    # Infra
    if any(
        f in key_files
        for f in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml")
    ):
        techs.add("Docker")

    # Extensões
    ext_map = {
        ".py": "Python",
        ".js": "JavaScript",
        ".ts": "TypeScript",
        ".jsx": "React",
        ".tsx": "React",
        ".go": "Go",
        ".rs": "Rust",
        ".rb": "Ruby",
        ".java": "Java",
        ".kt": "Kotlin",
        ".swift": "Swift",
        ".dart": "Flutter",
        ".vue": "Vue.js",
        ".svelte": "Svelte",
        ".php": "PHP",
    }
    for ext, tech in ext_map.items():
        if ext_counts.get(ext, 0) >= 3:
            techs.add(tech)

    return sorted(techs)


def detect_project_technologies(directory: str) -> list:
    """Varre o diretório do projeto e detecta tecnologias usadas.

    Informa ao usuário o que está fazendo em cada etapa.
    Usa Claude (Haiku) para padronizar; cai em heurística se não houver API key.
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
        return []

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("  ℹ️  ANTHROPIC_API_KEY não definida — usando detecção heurística.")
        return _heuristic_detect_techs(key_files, ext_counts)

    print("  🤖 Consultando Claude para identificar e padronizar tecnologias...")

    parts = []
    for fname, content in list(key_files.items())[:8]:
        parts.append(f"[{fname}]\n{content[:800]}")
    if top_exts:
        exts_str = ", ".join(
            f"{e}({c}x)" for e, c in sorted(top_exts.items(), key=lambda x: -x[1])[:15]
        )
        parts.append(f"[extensões de arquivo]\n{exts_str}")

    context = "\n\n".join(parts)

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=150,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Com base nos arquivos de configuração abaixo, liste as tecnologias "
                        "do projeto em formato padronizado (ex: Python, Django, React, Node.js, "
                        "PostgreSQL, Docker). Retorne APENAS uma lista separada por vírgula, "
                        "máximo 10 itens, do mais importante ao menos importante. Sem explicações.\n\n"
                        + context
                    ),
                }
            ],
        )
        raw = response.content[0].text.strip()
        techs = [t.strip() for t in raw.split(",") if t.strip()]
        return techs[:10]
    except Exception as e:
        print(f"  ⚠️  Erro ao consultar Claude: {e}")
        return _heuristic_detect_techs(key_files, ext_counts)
