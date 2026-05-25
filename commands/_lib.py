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
