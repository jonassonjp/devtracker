import json
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db.models import F, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.csrf import csrf_exempt

from .models import Event, Project, Session


def _unique_slug(name, exclude_id=None):
    base = slugify(name)
    slug, counter = base, 1
    qs = Project.objects.exclude(id=exclude_id) if exclude_id else Project.objects
    while qs.filter(slug=slug).exists():
        slug = f"{base}-{counter}"
        counter += 1
    return slug


def dashboard(request):
    projects = Project.objects.all()
    today = date.today()
    heatmap_data = {}
    for i in range(365):
        heatmap_data[str(today - timedelta(days=i))] = 0
    sessions = Session.objects.filter(ended_at__isnull=False)
    for s in sessions:
        d = str(s.started_at.date())
        if d in heatmap_data:
            heatmap_data[d] += s.useful_seconds
    day_start = datetime.combine(today, time.min)
    today_sessions = sessions.filter(
        started_at__gte=day_start, started_at__lt=day_start + timedelta(days=1)
    )
    week_sessions = sessions.filter(started_at__gte=day_start - timedelta(days=6))
    # Computa project_data e language_data numa única passagem
    project_data_list = []
    language_totals: dict = {}
    for p in projects:
        secs = p.total_seconds
        if secs > 0:
            project_data_list.append(
                {
                    "name": p.name,
                    "slug": p.slug,
                    "seconds": secs,
                    "color": p.color,
                    "sessions": p.total_sessions,
                    "technologies": p.technologies
                    if isinstance(p.technologies, dict)
                    else {},
                }
            )
            lang = (p.language or "").strip()
            if lang:
                language_totals[lang] = language_totals.get(lang, 0) + secs

    language_data = sorted(
        [{"language": k, "seconds": v} for k, v in language_totals.items()],
        key=lambda x: -x["seconds"],
    )

    return render(
        request,
        "tracker/dashboard.html",
        {
            "projects": projects,
            "heatmap_data": json.dumps(heatmap_data),
            "today_seconds": sum(s.useful_seconds for s in today_sessions),
            "week_seconds": sum(s.useful_seconds for s in week_sessions),
            "all_seconds": sum(s.useful_seconds for s in sessions),
            "active_session": Session.objects.filter(ended_at__isnull=True).first(),
            "project_data": json.dumps(project_data_list),
            "language_data": json.dumps(language_data),
            "recent_sessions": sessions.order_by("-started_at")[:10],
        },
    )


def project_detail(request, slug):
    project = get_object_or_404(Project, slug=slug)
    sessions = project.sessions.filter(ended_at__isnull=False).order_by("-started_at")
    today = date.today()
    heatmap_data = {}
    for i in range(365):
        heatmap_data[str(today - timedelta(days=i))] = 0
    for s in sessions:
        d = str(s.started_at.date())
        if d in heatmap_data:
            heatmap_data[d] += s.useful_seconds
    return render(
        request,
        "tracker/project_detail.html",
        {
            "project": project,
            "sessions": sessions[:20],
            "heatmap_data": json.dumps(heatmap_data),
            "total_coding": sum(s.coding_seconds for s in sessions),
            "total_testing": sum(s.testing_seconds for s in sessions),
        },
    )


def project_edit(request, slug):
    project = get_object_or_404(Project, slug=slug)
    errors = {}
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        nickname = request.POST.get("nickname", "").strip()
        description = request.POST.get("description", project.description)
        language = request.POST.get("language", project.language)
        color = request.POST.get("color", project.color)
        path = request.POST.get("path", project.path)

        if not name:
            errors["name"] = "Nome é obrigatório."
        elif Project.objects.exclude(id=project.id).filter(name=name).exists():
            errors["name"] = f'Já existe um projeto com o nome "{name}".'

        if nickname:
            if not re.match(r"^[a-zA-Z0-9_-]+$", nickname):
                errors["nickname"] = (
                    "Apelido não pode conter espaços ou caracteres especiais."
                )
            elif (
                Project.objects.exclude(id=project.id)
                .filter(nickname=nickname)
                .exists()
            ):
                errors["nickname"] = f'Apelido "{nickname}" já está em uso.'

        backend_raw = request.POST.get("tech_backend", "")
        frontend_raw = request.POST.get("tech_frontend", "")
        quality_raw = request.POST.get("tech_quality", "")
        technologies = {
            "backend": [t.strip() for t in backend_raw.split(",") if t.strip()],
            "frontend": [t.strip() for t in frontend_raw.split(",") if t.strip()],
            "quality": [t.strip() for t in quality_raw.split(",") if t.strip()],
        }

        if not errors:
            if name != project.name:
                project.slug = _unique_slug(name, exclude_id=project.id)
            project.name = name
            project.nickname = nickname or None
            project.description = description
            project.language = language
            project.color = color
            project.path = path
            project.technologies = technologies
            project.save()
            return redirect("project_detail", slug=project.slug)

        # re-render with submitted values and errors
        project.name = name
        project.nickname = nickname
        project.description = description
        project.language = language
        project.color = color
        project.path = path
        project.technologies = technologies

    return render(
        request, "tracker/project_edit.html", {"project": project, "errors": errors}
    )


@csrf_exempt
def api_save_technologies(request, slug):
    """Salva a lista de tecnologias de um projeto via AJAX (POST JSON)."""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Method not allowed"}, status=405)
    project = get_object_or_404(Project, slug=slug)
    try:
        data = json.loads(request.body)
        raw = data.get("technologies", {})
        if isinstance(raw, dict):
            techs = {
                "backend": [
                    str(t).strip() for t in raw.get("backend", []) if str(t).strip()
                ],
                "frontend": [
                    str(t).strip() for t in raw.get("frontend", []) if str(t).strip()
                ],
                "quality": [
                    str(t).strip() for t in raw.get("quality", []) if str(t).strip()
                ],
            }
        else:
            techs = {"backend": [], "frontend": [], "quality": []}
        project.technologies = techs
        project.save()
        return JsonResponse({"ok": True, "technologies": techs})
    except Exception as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=400)


def projects_list(request):
    # Ordena pelo started_at da sessão mais recente; sem sessão vai para o fim
    projects = Project.objects.annotate(
        last_worked=Max("sessions__started_at")
    ).order_by(F("last_worked").desc(nulls_last=True))
    data = [
        {
            "name": p.name,
            "slug": p.slug,
            "description": p.description,
            "language": p.language,
            "color": p.color,
            "seconds": p.total_seconds,
            "sessions": p.total_sessions,
        }
        for p in projects
    ]
    return render(
        request,
        "tracker/projects.html",
        {"projects": projects, "project_data": json.dumps(data)},
    )


_WD_SLUGS = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
_WD_NAMES = [
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
]
_WD_SHORT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def _fmt(secs):
    if not secs:
        return "0m"
    h, m = secs // 3600, (secs % 3600) // 60
    return f"{h}h {m}m" if h and m else (f"{h}h" if h else f"{m}m")


def _session_dict(s):
    return {
        "project": s.project.name,
        "slug": s.project.slug,
        "color": s.project.color,
        "date": s.started_at.strftime("%d/%m/%Y"),
        "weekday": _WD_SHORT[s.started_at.weekday()],
        "time": s.started_at.strftime("%H:%M"),
        "useful": _fmt(s.useful_seconds),
        "coding": _fmt(s.coding_seconds) if s.coding_seconds else "",
        "testing": _fmt(s.testing_seconds) if s.testing_seconds else "",
        "notes": s.notes,
    }


def time_stats(request):
    today = date.today()
    all_sess = list(
        Session.objects.filter(ended_at__isnull=False)
        .select_related("project")
        .order_by("-started_at")
    )

    week_start = today - timedelta(days=6)

    today_secs = sum(s.useful_seconds for s in all_sess if s.started_at.date() == today)
    week_secs = sum(
        s.useful_seconds for s in all_sess if s.started_at.date() >= week_start
    )
    month_secs = sum(
        s.useful_seconds
        for s in all_sess
        if s.started_at.year == today.year and s.started_at.month == today.month
    )
    all_secs = sum(s.useful_seconds for s in all_sess)

    # Agregações em Python (uma só passagem)
    daily_map: dict = defaultdict(int)
    monthly_map: dict = defaultdict(int)
    wd_map: dict = defaultdict(int)
    proj_totals: dict = {}
    for s in all_sess:
        daily_map[str(s.started_at.date())] += s.useful_seconds
        monthly_map[s.started_at.strftime("%Y-%m")] += s.useful_seconds
        wd_map[s.started_at.weekday()] += s.useful_seconds
        slug = s.project.slug
        if slug not in proj_totals:
            proj_totals[slug] = {
                "name": s.project.name,
                "color": s.project.color,
                "seconds": 0,
            }
        proj_totals[slug]["seconds"] += s.useful_seconds

    # Por dia — últimos 14 dias
    daily = [
        {
            "label": (today - timedelta(days=i)).strftime("%d/%m"),
            "href": f"/tempo/dia/{today - timedelta(days=i)}/",
            "seconds": daily_map.get(str(today - timedelta(days=i)), 0),
        }
        for i in range(13, -1, -1)
    ]

    # Por dia da semana
    weekdays = [
        {
            "name": _WD_SHORT[i],
            "href": f"/tempo/semana/{_WD_SLUGS[i]}/",
            "seconds": wd_map.get(i, 0),
        }
        for i in range(7)
    ]

    # Por mês — últimos 12 meses
    monthly = []
    for i in range(11, -1, -1):
        total_m = today.year * 12 + today.month - 1 - i
        y, m = total_m // 12, total_m % 12 + 1
        ym = f"{y:04d}-{m:02d}"
        monthly.append(
            {
                "label": date(y, m, 1).strftime("%b/%y"),
                "href": f"/tempo/mes/{ym}/",
                "seconds": monthly_map.get(ym, 0),
            }
        )

    by_project = sorted(proj_totals.values(), key=lambda x: -x["seconds"])

    sessions_json = json.dumps(
        [
            {
                "project": s.project.name,
                "slug": s.project.slug,
                "color": s.project.color,
                "date": s.started_at.strftime("%d/%m %H:%M"),
                "useful": s.useful_seconds,
                "coding": s.coding_seconds,
                "testing": s.testing_seconds,
            }
            for s in all_sess[:30]
        ]
    )

    return render(
        request,
        "tracker/tempo.html",
        {
            "today_seconds": today_secs,
            "week_seconds": week_secs,
            "month_seconds": month_secs,
            "all_seconds": all_secs,
            "daily_data": json.dumps(daily),
            "weekday_data": json.dumps(weekdays),
            "monthly_data": json.dumps(monthly),
            "by_project": json.dumps(by_project),
            "sessions_json": sessions_json,
        },
    )


def time_weekday_detail(request, wd_slug):
    try:
        wd_num = _WD_SLUGS.index(wd_slug)
    except ValueError:
        from django.http import Http404

        raise Http404
    matching = [
        s
        for s in Session.objects.filter(ended_at__isnull=False)
        .select_related("project")
        .order_by("-started_at")
        if s.started_at.weekday() == wd_num
    ]
    total = sum(s.useful_seconds for s in matching)
    return render(
        request,
        "tracker/tempo_detalhe.html",
        {
            "title": _WD_NAMES[wd_num],
            "subtitle": f"{len(matching)} sessões · {_fmt(total)} no total",
            "sessions": [_session_dict(s) for s in matching],
        },
    )


def time_day_detail(request, date_str):
    try:
        day = date.fromisoformat(date_str)
    except ValueError:
        from django.http import Http404

        raise Http404
    matching = [
        s
        for s in Session.objects.filter(ended_at__isnull=False)
        .select_related("project")
        .order_by("-started_at")
        if s.started_at.date() == day
    ]
    total = sum(s.useful_seconds for s in matching)
    return render(
        request,
        "tracker/tempo_detalhe.html",
        {
            "title": day.strftime("%d/%m/%Y"),
            "subtitle": (
                f"{_WD_NAMES[day.weekday()]} · {len(matching)} sessões · {_fmt(total)}"
            ),
            "sessions": [_session_dict(s) for s in matching],
        },
    )


def time_month_detail(request, ym):
    try:
        y, m = int(ym[:4]), int(ym[5:7])
        month_date = date(y, m, 1)
    except (ValueError, IndexError):
        from django.http import Http404

        raise Http404
    matching = [
        s
        for s in Session.objects.filter(ended_at__isnull=False)
        .select_related("project")
        .order_by("-started_at")
        if s.started_at.year == y and s.started_at.month == m
    ]
    total = sum(s.useful_seconds for s in matching)
    return render(
        request,
        "tracker/tempo_detalhe.html",
        {
            "title": month_date.strftime("%B %Y").title(),
            "subtitle": f"{len(matching)} sessões · {_fmt(total)} no total",
            "sessions": [_session_dict(s) for s in matching],
        },
    )


@csrf_exempt
def api_new_project(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    data = json.loads(request.body)
    name = data.get("name", "").strip()
    if not name:
        return JsonResponse({"error": "name required"}, status=400)
    from django.utils.text import slugify

    slug = slugify(name)
    project, created = Project.objects.get_or_create(
        slug=slug, defaults={"name": name, "path": data.get("path", "")}
    )
    return JsonResponse(
        {
            "id": project.id,
            "name": project.name,
            "slug": project.slug,
            "created": created,
        }
    )


@csrf_exempt
def api_start_session(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    data = json.loads(request.body)
    slug = data.get("slug", "").strip()
    try:
        project = Project.objects.get(slug=slug)
    except Project.DoesNotExist:
        return JsonResponse(
            {"error": f'Projeto "{slug}" não encontrado. Rode: new-project {slug}'},
            status=404,
        )
    if data.get("path"):
        project.path = data["path"]
        project.save()
    auto_closed = []
    for s in Session.objects.filter(project=project, ended_at__isnull=True):
        s.ended_at = datetime.now()
        s.auto_closed = True
        s.save()
        Event.objects.create(
            session=s, event_type="session_end", metadata={"auto_closed": True}
        )
        auto_closed.append(s.project.name)
    session = Session.objects.create(project=project)
    Event.objects.create(session=session, event_type="session_start")
    return JsonResponse(
        {
            "session_id": session.id,
            "project": project.name,
            "started_at": session.started_at.isoformat(),
            "auto_closed": auto_closed,
        }
    )


@csrf_exempt
def api_run_server(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}
    slug = (data.get("slug") or data.get("nickname") or "").strip()
    if slug:
        session = (
            Session.objects.filter(ended_at__isnull=True)
            .filter(Q(project__slug=slug) | Q(project__nickname=slug))
            .first()
        )
    else:
        session = Session.objects.filter(ended_at__isnull=True).first()

    if not session:
        msg = (
            f"Nenhuma sessão ativa para o projeto '{slug}'."
            if slug
            else "Nenhuma sessão ativa. Rode: start-session"
        )
        return JsonResponse({"error": msg}, status=400)
    Event.objects.create(session=session, event_type="server_start")
    return JsonResponse(
        {"ok": True, "session_id": session.id, "project": session.project.name}
    )


@csrf_exempt
def api_stop_server(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}
    slug = (data.get("slug") or data.get("nickname") or "").strip()
    if slug:
        session = (
            Session.objects.filter(ended_at__isnull=True)
            .filter(Q(project__slug=slug) | Q(project__nickname=slug))
            .first()
        )
    else:
        session = Session.objects.filter(ended_at__isnull=True).first()

    if not session:
        msg = (
            f"Nenhuma sessão ativa para o projeto '{slug}'."
            if slug
            else "Nenhuma sessão ativa."
        )
        return JsonResponse({"error": msg}, status=400)
    Event.objects.create(session=session, event_type="server_stop")
    return JsonResponse({"ok": True, "session_id": session.id})


@csrf_exempt
def api_end_session(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}
    slug = (data.get("slug") or data.get("nickname") or "").strip()
    if slug:
        session = (
            Session.objects.filter(ended_at__isnull=True)
            .filter(Q(project__slug=slug) | Q(project__nickname=slug))
            .first()
        )
    else:
        session = Session.objects.filter(ended_at__isnull=True).first()

    if not session:
        msg = (
            f"Nenhuma sessão ativa para o projeto '{slug}'."
            if slug
            else "Nenhuma sessão ativa."
        )
        return JsonResponse({"error": msg}, status=400)
    session.ended_at = datetime.now()
    notes = data.get("notes", "")
    if notes:
        session.notes = notes
    session.save()
    Event.objects.create(session=session, event_type="session_end")
    return JsonResponse(
        {
            "ok": True,
            "project": session.project.name,
            "started_at": session.started_at.isoformat(),
            "ended_at": session.ended_at.isoformat(),
            "total_seconds": session.total_seconds,
            "coding_seconds": session.coding_seconds,
            "testing_seconds": session.testing_seconds,
            "useful_seconds": session.useful_seconds,
        }
    )


def api_day(request):
    date_str = request.GET.get("date", "")
    try:
        date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse({"error": "date param required (YYYY-MM-DD)"}, status=400)
    day_start = datetime.combine(date, time.min)
    day_end = day_start + timedelta(days=1)
    sessions = (
        Session.objects.filter(
            ended_at__isnull=False, started_at__gte=day_start, started_at__lt=day_end
        )
        .select_related("project")
        .order_by("started_at")
    )
    data = []
    for s in sessions:
        local_start = s.started_at
        local_end = s.ended_at
        data.append(
            {
                "id": s.id,
                "project": s.project.name,
                "project_slug": s.project.slug,
                "project_color": s.project.color,
                "started_at": local_start.strftime("%H:%M"),
                "ended_at": local_end.strftime("%H:%M"),
                "coding_seconds": s.coding_seconds,
                "testing_seconds": s.testing_seconds,
                "useful_seconds": s.useful_seconds,
                "notes": s.notes,
            }
        )
    total_useful = sum(s.useful_seconds for s in sessions)
    return JsonResponse(
        {"date": date_str, "total_useful": total_useful, "sessions": data}
    )


def api_status(request):
    active_sessions = Session.objects.filter(ended_at__isnull=True).order_by(
        "-started_at"
    )
    if not active_sessions.exists():
        return JsonResponse({"active": False, "sessions": []})

    sessions_data = []
    for session in active_sessions:
        last_event = session.events.last()
        sessions_data.append(
            {
                "session_id": session.id,
                "project": session.project.name,
                "project_slug": session.project.slug,
                "started_at": session.started_at.isoformat(),
                "elapsed_seconds": session.total_seconds,
                "in_test_mode": last_event and last_event.event_type == "server_start"
                if last_event
                else False,
            }
        )

    first_session = active_sessions.first()
    first_last_event = first_session.events.last()
    return JsonResponse(
        {
            "active": True,
            "session_id": first_session.id,
            "project": first_session.project.name,
            "started_at": first_session.started_at.isoformat(),
            "elapsed_seconds": first_session.total_seconds,
            "in_test_mode": first_last_event
            and first_last_event.event_type == "server_start"
            if first_last_event
            else False,
            "sessions": sessions_data,
        }
    )
