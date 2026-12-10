"""Контентыг өгөгдлийн сангаас унших, анхны контентоор дүүргэх (seed)."""
import os
import time

import content as seed
import db

AUDIENCES = ["Залуучууд", "Оюунтан", "Бүх нас"]
STRESS_AUDIENCES = ["Залуучууд", "Оюунтан"]
TIP_SECTIONS = {
    "sleep_hygiene": "Нойрны эрүүл ахуйн дүрэм",
    "sleep_plan": "Нойрны 4 долоо хоногийн хөтөлбөр",
    "stress_quick": "Стресс: хурдан арга",
    "stress_tip": "Стресс: зорилтот бүлгийн арга",
}

DEFAULT_SETTINGS = {
    "emotions": seed.EMOTIONS,
    "crisis": seed.CRISIS,
    "crisis_words": seed.CRISIS_WORDS,
    "stress_intro": {a: seed.STRESS[a]["intro"] for a in STRESS_AUDIENCES},
    "stressors": {
        "Залуучууд": ["Сурлага, шалгалт", "Ирээдүй, мэргэжил", "Сошиал медиа", "Гэр бүл",
                      "Найз нөхөд, хайр дурлал", "Санхүү", "Ганцаардал", "Гадаад төрх"],
        "Оюунтан": ["Ажлын ачаалал", "Хугацааны шахалт", "Удирдлага, хамт олон",
                    "Ажил-амьдралын тэнцвэр", "Мэдээллийн хэт ачаалал", "Санхүү",
                    "Карьерын эргэлзээ", "Гэр бүлийн үүрэг"],
    },
    "daily_goal": 30,
    "xp": {"mood": 10, "exercise": 15, "thought": 15, "test": 20, "sleep": 10},
}


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

def save_exercise(slug, ex, sort=0):
    db.upsert("exercises", "slug", slug=slug, icon=ex.get("icon", "🧘"), title=ex["title"],
              category=ex.get("category", ""), minutes=int(ex.get("minutes") or 5),
              summary=ex.get("summary", ""), steps=db.dumps(ex.get("steps", [])),
              breath=db.dumps(ex["breath"]) if ex.get("breath") else None,
              tool=ex.get("tool") or None, sort=sort, active=int(ex.get("active", 1)))


def save_test(slug, t, sort=0):
    db.upsert("tests", "slug", slug=slug, icon=t.get("icon", "📋"), name=t["name"],
              category=t.get("category", ""), audience=db.dumps(t.get("audience", [])),
              minutes=int(t.get("minutes") or 3), intro=t.get("intro", ""),
              options=db.dumps(t["options"]), questions=db.dumps(t["questions"]),
              reverse_items=db.dumps(t.get("reverse") or []),
              bands=db.dumps([list(b) for b in t["bands"]]),
              multiplier=int(t.get("multiplier") or 1), crisis_item=t.get("crisis_item"),
              sort=sort, active=int(t.get("active", 1)))


def save_level(key, lv, sort=0):
    db.upsert("levels", "key", key=key, name=lv["name"], emoji=lv["emoji"], color=lv["color"],
              description=lv.get("desc", ""), exercises=db.dumps(lv.get("exercises", [])), sort=sort)


def save_setting(key, value):
    db.upsert("settings", "key", key=key, value=db.dumps(value))
    invalidate()


def seed_if_empty():
    """Хүснэгт бүр хоосон бол анхны контентыг хуулна (давхардуулахгүй)."""
    if not db.count("exercises"):
        for i, (k, ex) in enumerate(seed.EXERCISES.items()):
            save_exercise(k, ex, i)
    if not db.count("tests"):
        for i, (k, t) in enumerate(seed.TESTS.items()):
            save_test(k, t, i)
    if not db.count("levels"):
        for i, (k, lv) in enumerate(seed.LEVELS.items()):
            save_level(k, lv, i)
    if not db.count("tips"):
        rows = [("sleep_hygiene", "", t, b) for t, b in seed.SLEEP_HYGIENE]
        rows += [("sleep_plan", "", t, b) for t, b in seed.SLEEP_PLAN]
        rows += [("stress_quick", "", t, b) for t, b in seed.QUICK_STRESS]
        for a in STRESS_AUDIENCES:
            rows += [("stress_tip", a, t, b) for t, b in seed.STRESS[a]["tips"]]
        for i, (sec, aud, title, body) in enumerate(rows):
            db.insert("tips", section=sec, audience=aud, title=title, body=body, sort=i)
    have = {r["key"] for r in db.query("SELECT key FROM settings")}
    for k, v in DEFAULT_SETTINGS.items():
        if k not in have:
            save_setting(k, v)


# ---------------------------------------------------------------------------
# Унших (хүсэлт бүрт нэг удаа кэшлэнэ)
# ---------------------------------------------------------------------------

# Контент ховор өөрчлөгддөг тул процессын санах ойд кэшлэнэ (Supabase руу дахин дахин хандахгүй).
# Админаас хадгалахад invalidate() дуудагдаж шууд шинэчлэгдэнэ. Олон worker-тэй үед
# бусад worker хамгийн ихдээ CACHE_TTL секундын дараа шинэчлэгдэнэ.
CACHE_TTL = int(os.environ.get("CONTENT_CACHE_TTL", 60))
_cache: dict = {}


def _cached(name, loader):
    hit = _cache.get(name)
    if hit and time.monotonic() - hit[0] < CACHE_TTL:
        return hit[1]
    value = loader()
    _cache[name] = (time.monotonic(), value)
    return value


def invalidate():
    _cache.clear()


def _ex_row(r):
    return {
        "slug": r["slug"], "icon": r["icon"] or "🧘", "title": r["title"], "category": r["category"] or "",
        "minutes": r["minutes"] or 0, "summary": r["summary"] or "",
        "steps": db.loads(r["steps"], []), "breath": db.loads(r["breath"]),
        "tool": r["tool"] or None, "sort": r["sort"] or 0, "active": bool(r["active"]),
    }


def _test_row(r):
    return {
        "slug": r["slug"], "icon": r["icon"] or "📋", "name": r["name"], "category": r["category"] or "",
        "audience": db.loads(r["audience"], []), "minutes": r["minutes"] or 0, "intro": r["intro"] or "",
        "options": db.loads(r["options"], []), "questions": db.loads(r["questions"], []),
        "reverse": db.loads(r["reverse_items"], []), "bands": db.loads(r["bands"], []),
        "multiplier": r["multiplier"] or 1, "crisis_item": r["crisis_item"],
        "sort": r["sort"] or 0, "active": bool(r["active"]),
    }


def exercises():
    return _cached("exercises", lambda: {
        r["slug"]: _ex_row(r) for r in db.query("SELECT * FROM exercises ORDER BY sort, slug")})


def tests():
    return _cached("tests", lambda: {
        r["slug"]: _test_row(r) for r in db.query("SELECT * FROM tests ORDER BY sort, slug")})


def levels():
    def load():
        out = {}
        for r in db.query("SELECT * FROM levels ORDER BY sort, key"):
            out[r["key"]] = {"name": r["name"], "emoji": r["emoji"], "color": r["color"],
                             "desc": r["description"] or "", "exercises": db.loads(r["exercises"], [])}
        return out
    return _cached("levels", load)


def tips(section, audience=None):
    def load():
        return db.query("SELECT * FROM tips ORDER BY section, audience, sort, id")
    rows = _cached("tips", load)
    return [(r["title"], r["body"]) for r in rows
            if r["section"] == section and (audience is None or r["audience"] == audience)]


def settings():
    def load():
        s = {k: v for k, v in DEFAULT_SETTINGS.items()}
        for r in db.query("SELECT key, value FROM settings"):
            s[r["key"]] = db.loads(r["value"], s.get(r["key"]))
        return s
    return _cached("settings", load)


def setting(key):
    return settings().get(key, DEFAULT_SETTINGS.get(key))


class _Content:
    """Загварт ашиглах товчлол: C.EXERCISES, C.TESTS, C.LEVELS, C.CRISIS ..."""

    @property
    def EXERCISES(self): return exercises()
    @property
    def TESTS(self): return tests()
    @property
    def LEVELS(self): return levels()
    @property
    def CRISIS(self): return setting("crisis")
    @property
    def EMOTIONS(self): return setting("emotions")
    @property
    def CRISIS_WORDS(self): return setting("crisis_words")
    @property
    def SLEEP_HYGIENE(self): return tips("sleep_hygiene")
    @property
    def SLEEP_PLAN(self): return tips("sleep_plan")
    @property
    def QUICK_STRESS(self): return tips("stress_quick")
    @property
    def STRESSORS(self): return setting("stressors")

    def stress(self, audience):
        return {"intro": setting("stress_intro").get(audience, ""),
                "tips": tips("stress_tip", audience)}


C = _Content()
