from django.db import migrations, models

BACKEND = {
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
}

FRONTEND = {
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
}

QUALITY = {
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
    "coverage",
    "docker",
    "github actions",
    "ci",
    "cd",
}


def categorize_flat_list(tech_list):
    backend, frontend, quality = [], [], []
    for tech in tech_list:
        key = tech.lower().strip()
        if key in QUALITY:
            quality.append(tech)
        elif key in FRONTEND:
            frontend.append(tech)
        else:
            backend.append(tech)
    return {"backend": backend, "frontend": frontend, "quality": quality}


def migrate_forward(apps, schema_editor):
    Project = apps.get_model("tracker", "Project")
    for project in Project.objects.all():
        t = project.technologies
        if isinstance(t, list):
            project.technologies = categorize_flat_list(t)
            project.save()
        elif not isinstance(t, dict) or "backend" not in t:
            project.technologies = {"backend": [], "frontend": [], "quality": []}
            project.save()


def migrate_backward(apps, schema_editor):
    Project = apps.get_model("tracker", "Project")
    for project in Project.objects.all():
        t = project.technologies
        if isinstance(t, dict):
            flat = t.get("backend", []) + t.get("frontend", []) + t.get("quality", [])
            project.technologies = flat
            project.save()


class Migration(migrations.Migration):
    dependencies = [
        ("tracker", "0004_project_technologies"),
    ]

    operations = [
        migrations.AlterField(
            model_name="project",
            name="technologies",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text='{"backend": [], "frontend": [], "quality": []}',
            ),
        ),
        migrations.RunPython(migrate_forward, migrate_backward),
    ]
