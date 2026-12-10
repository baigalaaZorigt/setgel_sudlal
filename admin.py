"""Админ панел: контент удирдах (/admin)."""
import functools
import hmac
import os
import re
import secrets

from flask import (Blueprint, abort, flash, redirect, render_template, request, session,
                   url_for)

import db
import store
from content import score_test

bp = Blueprint("admin", __name__, url_prefix="/admin", template_folder="templates")

SLUG_RE = re.compile(r"^[a-z0-9_]{2,40}$")
USER_TABLES = {
    "moods": "Моодын бүртгэл", "test_results": "Асуулгын үр дүн", "sleep_logs": "Нойрны тэмдэглэл",
    "thoughts": "Бодлын бүртгэл", "ai_reports": "AI шинжилгээ", "events": "XP үйл явдал",
}


# ---------------------------------------------------------------------------
# Нэвтрэлт ба CSRF
# ---------------------------------------------------------------------------

def _password():
    return os.environ.get("ADMIN_PASSWORD", "")


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("is_admin"):
            return redirect(url_for("admin.login", next=request.path))
        return fn(*a, **kw)
    return wrapper


@bp.before_request
def csrf_protect():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST":
        token = request.form.get("csrf", "")
        if not hmac.compare_digest(token, session["csrf"]):
            abort(400, "CSRF token буруу байна. Хуудсаа дахин ачаална уу.")


@bp.app_context_processor
def csrf_ctx():
    return {"csrf_token": lambda: session.get("csrf", "")}


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not _password():
        return render_template("admin/login.html", disabled=True)
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", ""), _password()):
            session["is_admin"] = True
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/admin") else url_for("admin.dashboard"))
        flash("Нууц үг буруу байна.")
    return render_template("admin/login.html", disabled=False)


@bp.post("/logout")
def logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin.login"))


# ---------------------------------------------------------------------------
# Маягтын туслахууд
# ---------------------------------------------------------------------------

def lines(name):
    return [l.strip() for l in request.form.get(name, "").splitlines() if l.strip()]


def to_int(name, default=0):
    try:
        return int(request.form.get(name, default))
    except (TypeError, ValueError):
        return default


def parse_pairs(name, n, label):
    """'a | b | c' мөрүүдийг задлах."""
    out = []
    for i, l in enumerate(lines(name), 1):
        parts = [p.strip() for p in l.split("|")]
        if len(parts) < n:
            raise ValueError(f"{label}: {i}-р мөрөнд '|' тэмдгээр тусгаарласан {n} хэсэг байх ёстой.")
        out.append(parts[:n - 1] + [" | ".join(parts[n - 1:])])
    return out


def done(msg, endpoint, **kw):
    store.invalidate()
    flash(msg)
    return redirect(url_for(endpoint, **kw))


# ---------------------------------------------------------------------------
# Хяналтын самбар
# ---------------------------------------------------------------------------

@bp.route("/")
@login_required
def dashboard():
    counts = {t: db.count(t) for t in USER_TABLES}
    content = {"Дасгал": db.count("exercises"), "Асуулга": db.count("tests"),
               "Зөвлөмж": db.count("tips"), "Түвшин": db.count("levels")}
    moods = db.recent("moods", 8)
    results = db.recent("test_results", 8)
    popular = db.query("SELECT test_id, COUNT(*) AS n FROM test_results GROUP BY test_id ORDER BY n DESC LIMIT 5")
    ex_pop = db.query("SELECT ref, COUNT(*) AS n FROM events WHERE kind = ? "
                      "GROUP BY ref ORDER BY n DESC LIMIT 5", ("exercise",))
    return render_template("admin/dashboard.html", counts=counts, content=content, moods=moods,
                           results=results, popular=popular, ex_pop=ex_pop,
                           tables=USER_TABLES, backend="Supabase (Postgres)" if db.IS_PG else "SQLite (локал)")


# ---------------------------------------------------------------------------
# Дасгал
# ---------------------------------------------------------------------------

@bp.route("/exercises")
@login_required
def exercises():
    return render_template("admin/exercises.html", items=store.exercises(), levels=store.levels())


@bp.route("/exercises/new", methods=["GET", "POST"])
@bp.route("/exercises/<slug>", methods=["GET", "POST"])
@login_required
def exercise_edit(slug=None):
    items = store.exercises()
    ex = items.get(slug) if slug else None
    if slug and not ex:
        abort(404)
    if request.method == "POST":
        new_slug = slug or request.form.get("slug", "").strip()
        try:
            if not SLUG_RE.match(new_slug):
                raise ValueError("ID зөвхөн жижиг латин үсэг, тоо, _ (2-40 тэмдэгт) байна.")
            if not slug and new_slug in items:
                raise ValueError("Ийм ID-тай дасгал аль хэдийн байна.")
            title = request.form.get("title", "").strip()
            steps = lines("steps")
            if not title or not steps:
                raise ValueError("Нэр ба дор хаяж нэг алхам заавал байна.")
            breath = [[a, int(b)] for a, b in parse_pairs("breath", 2, "Амьсгалын хэмнэл")]
        except ValueError as e:
            flash(str(e))
            return render_template("admin/exercise_form.html", ex=_ex_from_form(new_slug), slug=slug)
        store.save_exercise(new_slug, {
            "icon": request.form.get("icon", "🧘").strip() or "🧘", "title": title,
            "category": request.form.get("category", "").strip(), "minutes": to_int("minutes", 5),
            "summary": request.form.get("summary", "").strip(), "steps": steps,
            "breath": breath or None, "tool": request.form.get("tool") or None,
            "active": 1 if request.form.get("active") else 0,
        }, sort=to_int("sort"))
        return done("Дасгал хадгалагдлаа.", "admin.exercises")
    return render_template("admin/exercise_form.html", ex=ex, slug=slug)


def _ex_from_form(slug):
    return {"slug": slug, "icon": request.form.get("icon"), "title": request.form.get("title"),
            "category": request.form.get("category"), "minutes": request.form.get("minutes"),
            "summary": request.form.get("summary"), "steps": lines("steps"),
            "breath": [l.split("|") for l in lines("breath")], "tool": request.form.get("tool"),
            "sort": request.form.get("sort"), "active": bool(request.form.get("active"))}


@bp.post("/exercises/<slug>/delete")
@login_required
def exercise_delete(slug):
    used = [lv["name"] for lv in store.levels().values() if slug in lv["exercises"]]
    if used:
        flash(f"Энэ дасгал дараах түвшинд санал болгогдож байна: {', '.join(used)}. "
              "Эхлээд түвшнээс хасах эсвэл 'Идэвхгүй' болгоно уу.")
        return redirect(url_for("admin.exercises"))
    db.delete("exercises", slug, "slug")
    return done("Дасгал устгагдлаа.", "admin.exercises")


# ---------------------------------------------------------------------------
# Асуулга
# ---------------------------------------------------------------------------

@bp.route("/tests")
@login_required
def tests():
    used = {r["test_id"]: r["n"] for r in
            db.query("SELECT test_id, COUNT(*) AS n FROM test_results GROUP BY test_id")}
    return render_template("admin/tests.html", items=store.tests(), used=used)


@bp.route("/tests/new", methods=["GET", "POST"])
@bp.route("/tests/<slug>", methods=["GET", "POST"])
@login_required
def test_edit(slug=None):
    items = store.tests()
    t = items.get(slug) if slug else None
    if slug and not t:
        abort(404)
    if request.method == "POST":
        new_slug = slug or request.form.get("slug", "").strip()
        try:
            if not SLUG_RE.match(new_slug):
                raise ValueError("ID зөвхөн жижиг латин үсэг, тоо, _ (2-40 тэмдэгт) байна.")
            if not slug and new_slug in items:
                raise ValueError("Ийм ID-тай асуулга аль хэдийн байна.")
            data = _test_from_form()
            if not data["name"]:
                raise ValueError("Нэр заавал байна.")
            if not data["questions"]:
                raise ValueError("Дор хаяж нэг асуулт оруулна уу.")
            if len(data["options"]) < 2:
                raise ValueError("Дор хаяж 2 хариултын сонголт оруулна уу.")
            if not data["bands"]:
                raise ValueError("Дор хаяж нэг онооны хүрээ оруулна уу.")
            bad = [i + 1 for i in data["reverse"] if i >= len(data["questions"])]
            if bad:
                raise ValueError(f"Урвуу асуултын дугаар буруу: {bad}")
            ci = data["crisis_item"]
            if ci is not None and ci >= len(data["questions"]):
                raise ValueError("Хямралын асуултын дугаар асуултын тооноос их байна.")
            mx = score_test(data, [len(data["options"]) - 1] * len(data["questions"]))["max_score"]
            if data["bands"][-1][0] < mx:
                flash(f"Анхаар: сүүлийн хүрээний дээд оноо ({data['bands'][-1][0]}) "
                      f"боломжит дээд онооноос ({mx}) бага байна.")
        except ValueError as e:
            flash(str(e))
            return render_template("admin/test_form.html", t=_test_preview(new_slug), slug=slug,
                                   audiences=store.AUDIENCES)
        store.save_test(new_slug, data, sort=to_int("sort"))
        return done("Асуулга хадгалагдлаа.", "admin.tests")
    return render_template("admin/test_form.html", t=t, slug=slug, audiences=store.AUDIENCES)


def _test_from_form():
    bands = []
    for mx, label, color, advice in parse_pairs("bands", 4, "Онооны хүрээ"):
        try:
            mx = int(mx)
        except ValueError:
            raise ValueError(f"Онооны хүрээ: '{mx}' тоо биш байна.")
        if not re.match(r"^#[0-9a-fA-F]{6}$", color):
            raise ValueError(f"Онооны хүрээ: '{color}' өнгө #RRGGBB хэлбэртэй байна.")
        bands.append([mx, label, color, advice])
    bands.sort(key=lambda b: b[0])
    rev = []
    for x in request.form.get("reverse", "").replace(" ", "").split(","):
        if x:
            if not x.isdigit() or int(x) < 1:
                raise ValueError("Урвуу асуултууд: 1-ээс эхэлсэн дугааруудыг таслалаар бичнэ үү.")
            rev.append(int(x) - 1)
    ci = request.form.get("crisis_item", "").strip()
    if ci and (not ci.isdigit() or int(ci) < 1):
        raise ValueError("Хямралын асуулт: 1-ээс эхэлсэн дугаар бичнэ үү.")
    return {
        "icon": request.form.get("icon", "📋").strip() or "📋",
        "name": request.form.get("name", "").strip(),
        "category": request.form.get("category", "").strip(),
        "audience": request.form.getlist("audience"),
        "minutes": to_int("minutes", 3), "intro": request.form.get("intro", "").strip(),
        "options": lines("options"), "questions": lines("questions"), "reverse": rev,
        "bands": bands, "multiplier": max(1, to_int("multiplier", 1)),
        "crisis_item": int(ci) - 1 if ci else None,
        "active": 1 if request.form.get("active") else 0,
    }


def _test_preview(slug):
    return {"slug": slug, "icon": request.form.get("icon"), "name": request.form.get("name"),
            "category": request.form.get("category"), "audience": request.form.getlist("audience"),
            "minutes": request.form.get("minutes"), "intro": request.form.get("intro"),
            "options": lines("options"), "questions": lines("questions"),
            "reverse_raw": request.form.get("reverse", ""), "bands_raw": request.form.get("bands", ""),
            "multiplier": request.form.get("multiplier"), "crisis_raw": request.form.get("crisis_item", ""),
            "sort": request.form.get("sort"), "active": bool(request.form.get("active"))}


@bp.post("/tests/<slug>/delete")
@login_required
def test_delete(slug):
    n = db.count("test_results", "WHERE test_id = ?", (slug,))
    if n:
        flash(f"Энэ асуулгаар {n} үр дүн хадгалагдсан тул устгах боломжгүй. 'Идэвхгүй' болгоно уу.")
        return redirect(url_for("admin.tests"))
    db.delete("tests", slug, "slug")
    return done("Асуулга устгагдлаа.", "admin.tests")


# ---------------------------------------------------------------------------
# Түвшин
# ---------------------------------------------------------------------------

@bp.route("/levels", methods=["GET", "POST"])
@login_required
def levels():
    lvls = store.levels()
    if request.method == "POST":
        for i, key in enumerate(lvls):
            color = request.form.get(f"{key}_color", "").strip()
            if not re.match(r"^#[0-9a-fA-F]{6}$", color):
                flash(f"{key}: өнгө #RRGGBB хэлбэртэй байна.")
                return redirect(url_for("admin.levels"))
            store.save_level(key, {
                "name": request.form.get(f"{key}_name", "").strip() or lvls[key]["name"],
                "emoji": request.form.get(f"{key}_emoji", "").strip(),
                "color": color,
                "desc": request.form.get(f"{key}_desc", "").strip(),
                "exercises": request.form.getlist(f"{key}_exercises"),
            }, sort=i)
        return done("Түвшнүүд хадгалагдлаа.", "admin.levels")
    return render_template("admin/levels.html", levels=lvls, exercises=store.exercises())


# ---------------------------------------------------------------------------
# Зөвлөмж
# ---------------------------------------------------------------------------

@bp.route("/tips")
@login_required
def tips():
    rows = db.query("SELECT * FROM tips ORDER BY section, audience, sort, id")
    return render_template("admin/tips.html", rows=rows, sections=store.TIP_SECTIONS)


@bp.route("/tips/new", methods=["GET", "POST"])
@bp.route("/tips/<int:tip_id>", methods=["GET", "POST"])
@login_required
def tip_edit(tip_id=None):
    tip = db.get("tips", tip_id) if tip_id else None
    if tip_id and not tip:
        abort(404)
    if request.method == "POST":
        section = request.form.get("section")
        audience = request.form.get("audience", "")
        if section not in store.TIP_SECTIONS:
            abort(400)
        if section == "stress_tip" and audience not in store.STRESS_AUDIENCES:
            flash("Стрессийн аргад зорилтот бүлэг сонгоно уу.")
            return render_template("admin/tip_form.html", tip=dict(request.form), sections=store.TIP_SECTIONS,
                                   audiences=store.STRESS_AUDIENCES)
        if section != "stress_tip":
            audience = ""
        fields = {"section": section, "audience": audience,
                  "title": request.form.get("title", "").strip(),
                  "body": request.form.get("body", "").strip(), "sort": to_int("sort")}
        if not fields["title"]:
            flash("Гарчиг заавал байна.")
            return render_template("admin/tip_form.html", tip=fields, sections=store.TIP_SECTIONS,
                                   audiences=store.STRESS_AUDIENCES)
        if tip:
            db.update("tips", tip_id, **fields)
        else:
            db.insert("tips", **fields)
        return done("Зөвлөмж хадгалагдлаа.", "admin.tips")
    return render_template("admin/tip_form.html", tip=tip or {"section": request.args.get("section", "")},
                           sections=store.TIP_SECTIONS, audiences=store.STRESS_AUDIENCES)


@bp.post("/tips/<int:tip_id>/delete")
@login_required
def tip_delete(tip_id):
    db.delete("tips", tip_id)
    return done("Зөвлөмж устгагдлаа.", "admin.tips")


# ---------------------------------------------------------------------------
# Тохиргоо
# ---------------------------------------------------------------------------

@bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    s = store.settings()
    if request.method == "POST":
        try:
            crisis_lines = parse_pairs("crisis_lines", 2, "Тусламжийн утас")
        except ValueError as e:
            flash(str(e))
            return redirect(url_for("admin.settings"))
        store.save_setting("crisis", {"text": request.form.get("crisis_text", "").strip(),
                                      "lines": crisis_lines})
        store.save_setting("crisis_words", lines("crisis_words"))
        store.save_setting("emotions", lines("emotions"))
        store.save_setting("stress_intro", {a: request.form.get(f"intro_{a}", "").strip()
                                            for a in store.STRESS_AUDIENCES})
        store.save_setting("stressors", {a: lines(f"stressors_{a}") for a in store.STRESS_AUDIENCES})
        store.save_setting("daily_goal", max(1, to_int("daily_goal", 30)))
        store.save_setting("xp", {k: max(0, to_int(f"xp_{k}", v))
                                  for k, v in store.DEFAULT_SETTINGS["xp"].items()})
        return done("Тохиргоо хадгалагдлаа.", "admin.settings")
    return render_template("admin/settings.html", s=s, audiences=store.STRESS_AUDIENCES,
                           xp_labels={"mood": "Моод бүртгэл", "exercise": "Дасгал", "thought": "Бодлын бүртгэл",
                                      "test": "Асуулга", "sleep": "Нойрны тэмдэглэл"})


# ---------------------------------------------------------------------------
# Хэрэглэгчийн өгөгдөл
# ---------------------------------------------------------------------------

@bp.route("/data/<table>")
@login_required
def data(table):
    if table not in USER_TABLES:
        abort(404)
    rows = db.recent(table, 200)
    cols = list(rows[0].keys()) if rows else []
    return render_template("admin/data.html", table=table, title=USER_TABLES[table], rows=rows,
                           cols=cols, tables=USER_TABLES, total=db.count(table))


@bp.post("/data/<table>/<int:row_id>/delete")
@login_required
def data_delete(table, row_id):
    if table not in USER_TABLES:
        abort(404)
    db.delete(table, row_id)
    flash("Мөр устгагдлаа.")
    return redirect(url_for("admin.data", table=table))
