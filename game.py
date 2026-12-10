"""Тоглоомчлол: XP, өдрийн зорилт, streak, түвшин, тэмдэг."""
from datetime import date, datetime, timedelta

from flask import session

import db
import store


def daily_goal() -> int:
    return int(store.setting("daily_goal") or 30)


def xp_for(kind: str) -> int:
    return int((store.setting("xp") or {}).get(kind, 10))

KIND_LABEL = {
    "mood": "Моод бүртгэлээ", "exercise": "Дасгал дуусгалаа", "thought": "Бодлоо цэгцэллээ",
    "test": "Асуулга бөглөлөө", "sleep": "Нойроо бүртгэлээ", "ai": "AI шинжилгээ авлаа",
}
LEAGUES = [
    (0, "Үр", "🌱"), (100, "Найлзуур", "🌿"), (300, "Цэцэг", "🌸"),
    (700, "Мод", "🌳"), (1500, "Ой", "🏞️"), (3000, "Уул", "🏔️"),
]


def award(kind: str, ref: str = "", once_per_day: bool = False, title: str = ""):
    """XP олгоод баяр хүргэх дэлгэцэд зориулж session-д хадгална."""
    today = date.today().isoformat()
    if once_per_day:
        dup = db.recent("events", 1, "WHERE kind = ? AND ref = ? AND created_at LIKE ?",
                        (kind, ref, today + "%"))
        if dup:
            return 0
    before = stats()
    xp = xp_for(kind)
    db.insert("events", kind=kind, ref=ref, xp=xp)
    after = stats()
    session["celebrate"] = {
        "xp": xp,
        "title": title or KIND_LABEL[kind],
        "streak": after["streak"],
        "goal_done": after["today_xp"] >= after["goal"] > before["today_xp"],
        "level_up": after["league"][1] != before["league"][1],
        "league": f"{after['league'][2]} {after['league'][1]}",
    }
    return xp


def done_today(kind: str, ref: str = "") -> bool:
    today = date.today().isoformat()
    where = "WHERE kind = ? AND created_at LIKE ?"
    params = [kind, today + "%"]
    if ref:
        where += " AND ref = ?"
        params.append(ref)
    return bool(db.recent("events", 1, where, params))


def stats():
    today = date.today().isoformat()
    per_day = {r["d"]: int(r["xp"] or 0) for r in db.query(
        "SELECT substr(created_at, 1, 10) AS d, SUM(xp) AS xp FROM events GROUP BY substr(created_at, 1, 10)")}
    total = sum(per_day.values())
    today_xp = per_day.get(today, 0)
    days = set(per_day)
    goal = daily_goal()

    # Streak: өнөөдөр эсвэл өчигдрөөс эхлэн тасралтгүй идэвхтэй өдрүүд
    d = date.today()
    if d.isoformat() not in days:
        d -= timedelta(days=1)
    streak = 0
    while d.isoformat() in days:
        streak += 1
        d -= timedelta(days=1)

    week = []
    names = ["Да", "Мя", "Лх", "Пү", "Ба", "Бя", "Ня"]
    for i in range(6, -1, -1):
        day = date.today() - timedelta(days=i)
        week.append({"name": names[day.weekday()], "on": day.isoformat() in days,
                     "today": i == 0})

    league = LEAGUES[0]
    nxt = None
    for i, lg in enumerate(LEAGUES):
        if total >= lg[0]:
            league = lg
            nxt = LEAGUES[i + 1] if i + 1 < len(LEAGUES) else None
    if nxt:
        span = nxt[0] - league[0]
        progress = round((total - league[0]) / span * 100)
    else:
        progress = 100

    return {
        "total": total, "today_xp": today_xp, "goal": goal,
        "goal_pct": min(100, round(today_xp / max(goal, 1) * 100)),
        "streak": streak, "week": week, "league": league, "next_league": nxt,
        "league_pct": progress,
    }


def pop_celebration():
    return session.pop("celebrate", None)


def greeting():
    h = datetime.now().hour
    if h < 11:
        return "Өглөөний мэнд"
    if h < 18:
        return "Өдрийн мэнд"
    return "Оройн мэнд"
