"""Claude API ашиглан сэтгэл санааны шинжилгээ хийх модуль.

Нэвтрэх: `ant auth login` эсвэл ANTHROPIC_API_KEY орчны хувьсагч.
Түлхүүр байхгүй үед дүрэмд суурилсан энгийн дүгнэлт буцаана.
"""
import os

import anthropic

MODEL = os.environ.get("SETGEL_MODEL", "claude-opus-5-5")

SYSTEM = """Чи бол "Сэтгэл" апп-ын сэтгэл зүйн туслах. Хэрэглэгчтэй монгол хэлээр, дулаан, \
хүндэтгэлтэй, шүүмжлэлгүй харилцана.

Зарчим:
- Чи эмч биш. Онош тавихгүй, эм санал болгохгүй. Асуулгын оноо бол "шинжүүр" гэдгийг сануул.
- Танин мэдэхүйн зан үйлийн эмчилгээ (CBT), ухамсарт байдал (mindfulness), эерэг сэтгэл зүй, \
нойрны CBT-I зэрэг нотолгоонд суурилсан аргуудыг ашигла.
- Өгөгдөлд тулгуурлан тодорхой хэв маяг, холбоог олж хэл (жишээ нь нойр бага өдрүүдэд моод буурсан).
- Зөвлөмж бүр жижиг, өнөөдрөөс хэрэгжүүлж болохуйц байх.
- Өөрийгөө гэмтээх, амиа хорлох шинж илэрвэл хамгийн эхэнд нь энэрэнгүйгээр хандаж, \
яаралтай 103, хүүхэд гэр бүлийн 108 утас, итгэдэг хүндээ хандахыг зөвлө.
- Хариултаа Markdown форматаар (## гарчиг, жагсаалт, **тод**) товч, цэгцтэй бич. 350 үгээс хэтрүүлэхгүй."""


class AIUnavailable(Exception):
    pass


_client = None


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def ask(prompt: str, effort: str = "medium") -> str:
    """Claude-аас хариулт авч текстийг буцаана."""
    try:
        client = _get_client()
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError as e:
        raise AIUnavailable("Claude API-д нэвтрээгүй байна (ant auth login эсвэл ANTHROPIC_API_KEY).") from e
    except anthropic.RateLimitError as e:
        raise AIUnavailable("Хүсэлтийн хязгаар хэтэрлээ. Түр хүлээгээд дахин оролдоно уу.") from e
    except anthropic.APIStatusError as e:
        raise AIUnavailable(f"Claude API алдаа ({e.status_code}).") from e
    except anthropic.APIConnectionError as e:
        raise AIUnavailable("Claude API-тай холбогдож чадсангүй. Интернэтээ шалгана уу.") from e
    except anthropic.AnthropicError as e:
        raise AIUnavailable(str(e)) from e
    except TypeError as e:
        if "authentication" not in str(e):
            raise
        raise AIUnavailable(
            "Claude API-д нэвтрээгүй байна. Терминалд `ant auth login` ажиллуулах "
            "эсвэл ANTHROPIC_API_KEY тохируулаад апп-аа дахин асаана уу."
        ) from e

    if response.stop_reason == "refusal":
        raise AIUnavailable("AI энэ хүсэлтэд хариулахаас татгалзлаа.")

    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise AIUnavailable("AI хоосон хариу буцаалаа.")
    return text


# ---------------------------------------------------------------------------
# Prompt бэлтгэх функцууд
# ---------------------------------------------------------------------------

def _fmt_moods(moods):
    lines = []
    for m in reversed(moods):
        lines.append(
            f"- {m['created_at']}: моод {m['mood']}/10, эрч хүч {m['energy']}/10, "
            f"түгшүүр {m['anxiety']}/10, нойр {m['sleep_hours']} цаг, индекс {m['score']} "
            f"({m['level']}); мэдрэмж: {m['emotions'] or '-'}; тэмдэглэл: {m['note'] or '-'}"
        )
    return "\n".join(lines) or "(бүртгэл алга)"


def _fmt_tests(results, tests):
    lines = []
    for r in results:
        name = tests.get(r["test_id"], {}).get("name", r["test_id"])
        lines.append(f"- {r['created_at']}: {name} — {r['score']}/{r['max_score']} ({r['severity']})")
    return "\n".join(lines) or "(асуулга бөглөөгүй)"


def mood_analysis(moods, results, tests, exercises):
    ex_list = ", ".join(f"{k} ({v['title']})" for k, v in exercises.items())
    prompt = f"""Миний сүүлийн үеийн сэтгэл санааны бүртгэлийг шинжилж өгнө үү.

Моодын бүртгэл (хуучнаас шинэ рүү):
{_fmt_moods(moods)}

Асуулгын үр дүн:
{_fmt_tests(results, tests)}

Апп-д байгаа дасгалууд: {ex_list}

Дараах бүтэцтэй хариул:
## Ерөнхий дүгнэлт
## Ажиглагдсан хэв маяг (нойр, эрч хүч, мэдрэмж, тэмдэглэлийн сэдвүүд)
## Танд санал болгох 3 дасгал (дээрх жагсаалтаас, яагаад гэдгийг тайлбарла)
## Энэ долоо хоногийн жижиг зорилт
## Анхаарах дохио (мэргэжилтэнд хандах шаардлага байгаа эсэх)"""
    return ask(prompt, effort="medium")


def reframe(situation, thought, emotion, intensity):
    prompt = f"""Танин мэдэхүйн бодлын бүртгэл (CBT):
- Нөхцөл байдал: {situation}
- Автомат бодол: {thought}
- Сэтгэл хөдлөл: {emotion} ({intensity}/100)

Дараах бүтэцтэй хариул:
## Таны мэдрэмжийг ойлгож байна
## Танин мэдэхүйн гажуудал (ямар гажуудал байж болох, жишээ: хэт ерөнхийлөх, сүйрэлжүүлэх, бодол унших)
## Шалгах асуултууд (3-4 сократын асуулт)
## Тэнцвэртэй бодлын хувилбарууд (2-3)
## Одоо хийж болох 1 жижиг алхам"""
    return ask(prompt, effort="medium")


def test_interpretation(test, result, answers):
    qa = "\n".join(
        f"- {q} → {test['options'][a]}" for q, a in zip(test["questions"], answers)
    )
    prompt = f"""Би "{test['name']}" асуулгыг бөглөлөө.
Оноо: {result['score']}/{result['max_score']} — {result['severity']}.
Хариултууд:
{qa}

Энэ үр дүнг надад ойлгомжтой тайлбарлаж өгнө үү:
## Үр дүнгийн утга
## Хамгийн өндөр оноотой хэсгүүд юуг илтгэж болох вэ
## Танд тохирох 3-4 практик зөвлөмж
## Мэргэжилтэнд хэзээ хандах вэ"""
    return ask(prompt, effort="medium")


def sleep_plan(logs, results, tests):
    lines = "\n".join(
        f"- {l['night']}: {l['bedtime']}–{l['waketime']}, унтах хүртэл {l['latency']} мин, "
        f"сэрэлт {l['awakenings']}, чанар {l['quality']}/5, {l['hours']} цаг, үр ашиг {l['efficiency']}%; {l['notes'] or ''}"
        for l in reversed(logs)
    ) or "(бүртгэл алга)"
    sleep_tests = [r for r in results if r["test_id"] == "ais8"]
    prompt = f"""Миний нойрны өдрийн тэмдэглэл:
{lines}

Нойрны асуулгын үр дүн:
{_fmt_tests(sleep_tests, tests)}

CBT-I зарчимд тулгуурлан хувийн нойрны төлөвлөгөө гаргаж өгнө үү:
## Нойрны дүн шинжилгээ (дундаж хугацаа, үр ашиг, тогтмол байдал)
## Гол асуудал
## Санал болгох унтах/босох цаг
## 2 долоо хоногийн төлөвлөгөө (өдөр бүрийн дадал)
## Унтахын өмнөх 30 минутын хэвшил"""
    return ask(prompt, effort="medium")


def stress_plan(audience, stressors, details, results, tests):
    prompt = f"""Би {audience} бүлэгт хамаардаг.
Миний стрессийн эх үүсвэрүүд: {', '.join(stressors) or '(сонгоогүй)'}
Нэмэлт тайлбар: {details or '-'}

Асуулгын үр дүн:
{_fmt_tests(results, tests)}

Надад тохирсон стрессийн менежментийн хувийн төлөвлөгөө гаргаж өгнө үү:
## Стрессийн зураглал (эх үүсвэр бүр юунд нөлөөлж байна)
## Хурдан тайвшрах 2 арга (стресс хүчтэй үед)
## Өдөр тутмын 3 дадал
## Эх үүсвэр бүрийг шийдвэрлэх алхам
## 7 хоногийн хяналтын хуудас"""
    return ask(prompt, effort="medium")


# ---------------------------------------------------------------------------
# AI-гүй үед ашиглах энгийн дүгнэлт
# ---------------------------------------------------------------------------

def offline_mood_summary(moods, levels, exercises):
    if not moods:
        return "## Бүртгэл алга\nЭхлээд өнөөдрийн моодоо бүртгээрэй."
    n = len(moods)
    avg = lambda k: round(sum(m[k] for m in moods) / n, 1)
    latest = moods[0]
    level = levels.get(latest["level"]) or {"emoji": "", "name": latest["level"], "exercises": []}
    low_sleep = [m for m in moods if m["sleep_hours"] < 6]
    out = [
        "## Ерөнхий дүгнэлт (AI-гүй горим)",
        f"Сүүлийн **{n}** бүртгэлээр дундаж моод **{avg('mood')}/10**, эрч хүч **{avg('energy')}/10**, "
        f"түгшүүр **{avg('anxiety')}/10**, нойр **{avg('sleep_hours')} цаг**.",
        f"Сүүлийн түвшин: **{level['emoji']} {level['name']}**.",
        "## Ажиглалт",
    ]
    if low_sleep:
        lm = round(sum(m["mood"] for m in low_sleep) / len(low_sleep), 1)
        out.append(f"- 6-аас бага цаг унтсан {len(low_sleep)} өдөр дундаж моод {lm}/10 байсан.")
    if avg("anxiety") >= 6:
        out.append("- Түгшүүр өндөр түвшинд байна — амьсгалын дасгалыг өдөрт 2 удаа хийгээрэй.")
    if n >= 3 and moods[0]["mood"] < moods[2]["mood"]:
        out.append("- Сүүлийн өдрүүдэд моод буурах хандлагатай байна.")
    out.append("## Санал болгох дасгал")
    for e in level["exercises"]:
        if e in exercises:
            out.append(f"- {exercises[e]['title']} — {exercises[e]['summary']}")
    return "\n".join(out)
