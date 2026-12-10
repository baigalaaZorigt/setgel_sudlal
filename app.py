"""Сэтгэл — сэтгэл зүйн веб апп (Flask)."""
import json
import os
import secrets
from datetime import datetime, timedelta

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

import markdown
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

import ai
import db
import game
import store
from admin import bp as admin_bp
from content import compute_level, has_crisis_words, score_test
from store import C

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
if not os.environ.get("SECRET_KEY"):
    app.logger.warning("SECRET_KEY тохируулаагүй: санамсаргүй түлхүүр ашиглаж байна, "
                       "дахин асаахад session (админ нэвтрэлт) алга болно.")
app.teardown_appcontext(db.close)
app.register_blueprint(admin_bp)

db.init()
store.seed_if_empty()


@app.context_processor
def inject_globals():
    if request.blueprint == "admin":
        return {"C": C}
    return {"C": C, "CRISIS": C.CRISIS, "LEVELS": C.LEVELS, "EXERCISES": C.EXERCISES,
            "TESTS": C.TESTS, "XP": store.setting("xp"), "G": game.stats(), "celebrate": game.pop_celebration()}


def md(text: str) -> str:
    """AI-ийн Markdown хариуг аюулгүй HTML болгох (raw HTML-г escape хийнэ)."""
    safe = text.replace("&", "&amp;").replace("<", "&lt;")
    return markdown.markdown(safe, extensions=["sane_lists"])


def active(items: dict) -> dict:
    return {k: v for k, v in items.items() if v["active"]}


def ai_response(fn, *args, kind="", offline=None):
    try:
        text = fn(*args)
        db.insert("ai_reports", kind=kind, content=text)
        return jsonify(ok=True, html=md(text))
    except ai.AIUnavailable as e:
        body = f"> ⚠️ {e}\n\n" + (offline() if offline else "")
        return jsonify(ok=False, html=md(body))


# ---------------------------------------------------------------------------
# Нүүр
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    moods = db.recent("moods", 7)
    today = datetime.now().strftime("%Y-%m-%d")
    today_mood = next((m for m in moods if m["created_at"].startswith(today)), None)
    level_key = today_mood["level"] if today_mood else "steady"

    # Өнөөдрийн "зам": дарааллын алхмууд
    path = [{"icon": "😊", "title": "Өнөөдрийн моод", "url": url_for("mood"),
             "done": today_mood is not None, "kind": "mood"}]
    level_key = level_key if level_key in C.LEVELS else next(iter(C.LEVELS), None)
    for ex_id in C.LEVELS[level_key]["exercises"] if level_key else []:
        ex = C.EXERCISES.get(ex_id)
        if not ex or not ex["active"]:
            continue
        path.append({"icon": ex.get("icon", "🧘"), "title": ex["title"],
                     "url": url_for("exercise", ex_id=ex_id),
                     "done": game.done_today("exercise", ex_id), "kind": "exercise"})
    path.append({"icon": "🌙", "title": "Нойрны тэмдэглэл", "url": url_for("sleep"),
                 "done": game.done_today("sleep"), "kind": "sleep"})
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    path.append({"icon": "📋", "title": "7 хоногийн асуулга (WHO-5)",
                 "url": url_for("take_test", test_id="who5"),
                 "done": bool(db.recent("test_results", 1, "WHERE created_at >= ?", (week_ago,))),
                 "kind": "test"})
    path.append({"icon": "🎁", "title": "AI шинжилгээ", "url": url_for("journal"),
                 "done": bool(db.recent("ai_reports", 1, "WHERE kind = ? AND created_at LIKE ?",
                                        ("mood", today + "%"))), "kind": "chest"})
    current = next((i for i, p in enumerate(path) if not p["done"]), None)
    return render_template("index.html", moods=moods, today_mood=today_mood, path=path,
                           current=current, greeting=game.greeting())


# ---------------------------------------------------------------------------
# 1-р хэсэг: Моодын хөтөч
# ---------------------------------------------------------------------------

@app.route("/mood", methods=["GET", "POST"])
def mood():
    if request.method == "POST":
        f = request.form
        try:
            m, e, a = int(f["mood"]), int(f["energy"]), int(f["anxiety"])
            s = float(f.get("sleep_hours") or 7)
        except (KeyError, ValueError):
            flash("Утгуудаа зөв оруулна уу.")
            return redirect(url_for("mood"))
        emotions = ", ".join(f.getlist("emotions"))
        note = f.get("note", "").strip()
        score, level = compute_level(m, e, a, s)
        row_id = db.insert("moods", mood=m, energy=e, anxiety=a, sleep_hours=s,
                           emotions=emotions, note=note, score=score, level=level)
        game.award("mood")
        return redirect(url_for("mood_result", row_id=row_id))
    return render_template("mood.html", emotions=C.EMOTIONS)


@app.route("/mood/<int:row_id>")
def mood_result(row_id):
    entry = db.get("moods", row_id) or abort(404)
    level = C.LEVELS.get(entry["level"]) or abort(404)
    crisis = entry["level"] == "hard" or has_crisis_words(entry["note"], C.CRISIS_WORDS)
    return render_template("mood_result.html", entry=entry, level=level,
                           level_key=entry["level"], crisis=crisis)


@app.route("/journal")
def journal():
    moods = db.recent("moods", 60)
    chart = [
        {"d": m["created_at"][5:10], "mood": m["mood"], "energy": m["energy"],
         "anxiety": m["anxiety"], "score": m["score"]}
        for m in reversed(moods)
    ]
    reports = db.recent("ai_reports", 5, "WHERE kind = ?", ("mood",))
    for r in reports:
        r["html"] = md(r["content"])
    return render_template("journal.html", moods=moods, chart=json.dumps(chart), reports=reports)


@app.post("/journal/<int:row_id>/delete")
def journal_delete(row_id):
    db.delete("moods", row_id)
    return redirect(url_for("journal"))


@app.post("/api/ai/mood")
def api_ai_mood():
    moods = db.recent("moods", 21)
    if not moods:
        return jsonify(ok=False, html=md("Эхлээд моодоо бүртгээрэй."))
    results = db.recent("test_results", 10)
    return ai_response(
        ai.mood_analysis, moods, results, C.TESTS, active(C.EXERCISES), kind="mood",
        offline=lambda: ai.offline_mood_summary(moods, C.LEVELS, C.EXERCISES),
    )


@app.route("/exercises")
def exercises():
    level = request.args.get("level")
    return render_template("exercises.html", level=level if level in C.LEVELS else None,
                           items=active(C.EXERCISES))


@app.route("/exercises/<ex_id>")
def exercise(ex_id):
    ex = C.EXERCISES.get(ex_id)
    if not ex or not ex["active"]:
        abort(404)
    thoughts = db.recent("thoughts", 5) if ex.get("tool") == "thought" else []
    return render_template("exercise.html", ex=ex, ex_id=ex_id, thoughts=thoughts,
                           breath=json.dumps(ex.get("breath")))


@app.post("/exercises/<ex_id>/done")
def exercise_done(ex_id):
    ex = C.EXERCISES.get(ex_id) or abort(404)
    if not game.award("exercise", ref=ex_id, once_per_day=True, title=ex["title"]):
        flash("Энэ дасгалыг өнөөдөр аль хэдийн хийсэн байна. Сайн байна! 👏")
    return redirect(url_for("index"))


@app.post("/api/ai/reframe")
def api_ai_reframe():
    d = request.get_json(force=True)
    situation, thought = d.get("situation", "").strip(), d.get("thought", "").strip()
    emotion, intensity = d.get("emotion", "").strip(), int(d.get("intensity") or 50)
    if not thought:
        return jsonify(ok=False, html=md("Автомат бодлоо бичнэ үү."))
    row_id = db.insert("thoughts", situation=situation, thought=thought,
                       emotion=emotion, intensity=intensity, balanced=d.get("balanced", ""))
    crisis = has_crisis_words(situation + " " + thought, C.CRISIS_WORDS)
    xp = game.award("thought", once_per_day=True)
    game.pop_celebration()
    resp = ai_response(
        ai.reframe, situation, thought, emotion, intensity, kind="reframe",
        offline=lambda: (
            "## Өөрөө шалгах асуултууд\n"
            "- Энэ бодлыг дэмжих ба үгүйсгэх ямар баримт байна вэ?\n"
            "- Найз маань ийм бодолтой байсан бол би түүнд юу гэж хэлэх вэ?\n"
            "- 5 жилийн дараа энэ хэр чухал байх вэ?\n"
            "- Хамгийн муу, хамгийн сайн, хамгийн магадлалтай үр дүн юу вэ?"
        ),
    )
    data = resp.get_json()
    data["crisis"] = crisis
    data["id"] = row_id
    data["xp"] = xp
    return jsonify(data)


# ---------------------------------------------------------------------------
# 2-р хэсэг: Асуулга
# ---------------------------------------------------------------------------

@app.route("/tests")
def tests():
    audience = request.args.get("for")
    items = {
        k: t for k, t in C.TESTS.items()
        if t["active"] and (not audience or audience in t["audience"])
    }
    results = db.recent("test_results", 20)
    return render_template("tests.html", items=items, audience=audience, results=results)


@app.route("/tests/<test_id>", methods=["GET", "POST"])
def take_test(test_id):
    t = C.TESTS.get(test_id)
    if not t or not t["active"]:
        abort(404)
    if request.method == "POST":
        try:
            answers = [int(request.form[f"q{i}"]) for i in range(len(t["questions"]))]
        except (KeyError, ValueError):
            flash("Бүх асуултад хариулна уу.")
            return redirect(url_for("take_test", test_id=test_id))
        if any(a < 0 or a >= len(t["options"]) for a in answers):
            abort(400)
        r = score_test(t, answers)
        row_id = db.insert("test_results", test_id=test_id, score=r["score"],
                           max_score=r["max_score"], severity=r["severity"],
                           answers=db.dumps(answers))
        game.award("test", ref=test_id, title=t["name"].split(" · ")[0] + " бөглөлөө")
        return redirect(url_for("test_result", row_id=row_id))
    return render_template("test.html", t=t, test_id=test_id)


@app.route("/results/<int:row_id>")
def test_result(row_id):
    row = db.get("test_results", row_id) or abort(404)
    t = C.TESTS.get(row["test_id"]) or abort(404)
    answers = json.loads(row["answers"])
    r = score_test(t, answers)
    history = db.recent("test_results", 10, "WHERE test_id = ?", (row["test_id"],))
    return render_template("result.html", row=row, t=t, r=r, history=history)


@app.post("/api/ai/test/<int:row_id>")
def api_ai_test(row_id):
    row = db.get("test_results", row_id) or abort(404)
    t = C.TESTS.get(row["test_id"]) or abort(404)
    answers = json.loads(row["answers"])
    r = score_test(t, answers)
    return ai_response(ai.test_interpretation, t, r, answers, kind="test",
                       offline=lambda: f"## Зөвлөмж\n{r['advice']}")


# ---------------------------------------------------------------------------
# Нойрны менежмент
# ---------------------------------------------------------------------------

def _sleep_metrics(bed: str, wake: str, latency: int, awakenings_min: int):
    b = datetime.strptime(bed, "%H:%M")
    w = datetime.strptime(wake, "%H:%M")
    if w <= b:
        w += timedelta(days=1)
    in_bed = (w - b).total_seconds() / 3600
    asleep = max(0.0, in_bed - (latency + awakenings_min) / 60)
    eff = round(asleep / in_bed * 100, 1) if in_bed else 0
    return round(asleep, 1), eff


@app.route("/sleep", methods=["GET", "POST"])
def sleep():
    if request.method == "POST":
        f = request.form
        try:
            latency = int(f.get("latency") or 0)
            awakenings = int(f.get("awakenings") or 0)
            hours, eff = _sleep_metrics(f["bedtime"], f["waketime"], latency, awakenings * 10)
            quality = int(f.get("quality") or 3)
        except (KeyError, ValueError):
            flash("Цагаа зөв оруулна уу.")
            return redirect(url_for("sleep"))
        db.insert("sleep_logs", night=f.get("night") or datetime.now().strftime("%Y-%m-%d"),
                  bedtime=f["bedtime"], waketime=f["waketime"], latency=latency,
                  awakenings=awakenings, quality=quality, hours=hours, efficiency=eff,
                  notes=f.get("notes", "").strip())
        game.award("sleep", once_per_day=True)
        flash(f"Бүртгэлээ: {hours} цаг унтсан, нойрны үр ашиг {eff}%.")
        return redirect(url_for("sleep"))
    logs = db.recent("sleep_logs", 14)
    stats = None
    if logs:
        n = len(logs)
        stats = {
            "hours": round(sum(l["hours"] for l in logs) / n, 1),
            "eff": round(sum(l["efficiency"] for l in logs) / n, 1),
            "quality": round(sum(l["quality"] for l in logs) / n, 1),
            "n": n,
        }
    chart = json.dumps([{"d": l["night"][5:], "h": l["hours"], "e": l["efficiency"]} for l in reversed(logs)])
    last_ais = db.recent("test_results", 1, "WHERE test_id = ?", ("ais8",))
    return render_template("sleep.html", logs=logs, stats=stats, chart=chart,
                           hygiene=C.SLEEP_HYGIENE, plan=C.SLEEP_PLAN,
                           last_ais=last_ais[0] if last_ais else None,
                           today=datetime.now().strftime("%Y-%m-%d"))


@app.post("/sleep/<int:row_id>/delete")
def sleep_delete(row_id):
    db.delete("sleep_logs", row_id)
    return redirect(url_for("sleep"))


@app.post("/api/ai/sleep")
def api_ai_sleep():
    logs = db.recent("sleep_logs", 14)
    results = db.recent("test_results", 10)
    if not logs and not any(r["test_id"] == "ais8" for r in results):
        return jsonify(ok=False, html=md("Эхлээд нойрны тэмдэглэл хөтлөх эсвэл AIS-8 асуулга бөглөнө үү."))
    return ai_response(
        ai.sleep_plan, logs, results, C.TESTS, kind="sleep",
        offline=lambda: "## Нойрны 4 долоо хоногийн төлөвлөгөө\n" + "\n".join(f"- **{a}**: {b}" for a, b in C.SLEEP_PLAN),
    )


# ---------------------------------------------------------------------------
# Стрессийн менежмент
# ---------------------------------------------------------------------------

@app.route("/stress")
def stress():
    audience = request.args.get("for", "Залуучууд")
    if audience not in store.STRESS_AUDIENCES:
        audience = "Залуучууд"
    results = db.recent("test_results", 10)
    relevant = [r for r in results if r["test_id"] in ("pss10", "youth_stress", "burnout")][:3]
    return render_template("stress.html", audience=audience, data=C.stress(audience),
                           quick=C.QUICK_STRESS, stressors=C.STRESSORS.get(audience, []),
                           relevant=relevant)


@app.post("/api/ai/stress")
def api_ai_stress():
    d = request.get_json(force=True)
    audience = d.get("audience", "Залуучууд")
    stressors = d.get("stressors", [])
    details = d.get("details", "").strip()
    results = db.recent("test_results", 10)
    data = C.stress(audience if audience in store.STRESS_AUDIENCES else "Залуучууд")
    return ai_response(
        ai.stress_plan, audience, stressors, details, results, C.TESTS, kind="stress",
        offline=lambda: "## Зөвлөмж\n" + "\n".join(f"- **{a}**: {b}" for a, b in data["tips"]),
    )


if __name__ == "__main__":
    # Debug горимыг зөвхөн локалд FLASK_DEBUG=1 үед асаана. Сервер дээр хэзээ ч тавихгүй:
    # debug горимын алдааны хуудаснаас дурын Python код ажиллуулах боломжтой.
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", 5050)))
