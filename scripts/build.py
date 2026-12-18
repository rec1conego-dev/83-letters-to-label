"""Учебные отчёты 4.3.В: python -B -X utf8 scripts/build.py."""
import csv
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date, datetime
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PROCESSED = DATA / "processed"
ACTIONS = DATA / "actions.csv"
COLUMNS = "date action role tool result evidence".split()


def esc(value):
    return escape(str(value)).replace("{", "&#123;")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run(script, root=ROOT, isolated=False):
    flags = ["-I"] if isolated else []
    subprocess.run([sys.executable, *flags, "-B", "-X", "utf8", f"scripts/{script}.py"],
                   cwd=root, check=True)


def analyze():
    raw = DATA / "raw"
    if not raw.is_dir() or not any(raw.glob("*.eml")):
        raise ValueError(f"Нет входных писем: {raw}/*.eml")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/analyze_training.py", work / "scripts/analyze_training.py")
        shutil.copytree(raw, work / "data/raw")
        run("analyze_training", work, isolated=True)
        output = work / "data/processed"
        for name in ("summary", "emails", "attachments", "requirements", "questions", "review"):
            read_json(output / f"{name}.json")
        shutil.copytree(output, PROCESSED, dirs_exist_ok=True)
    run("verify_training")
    run("check_training")


def period(dates):
    days = [datetime.fromisoformat(d).date() for d in dates]
    return f"{min(days):%d.%m.%Y} — {max(days):%d.%m.%Y}"


def link(href, label):
    return f'<a href="{quote(href)}">{esc(label)}</a>'


def source(path):
    # Длинные пути в таблице должны переноситься даже без дополнительных стилей.
    href = quote("../" + path)
    label = esc(path).replace("/", "/<wbr>")
    return f'<a href="{href}">{label}</a>'


def report_data():
    s, emails, requirements, verification, questions = [
        read_json(PROCESSED / f"{name}.json")
        for name in ("summary", "emails", "requirements", "verification", "questions")]
    manifest = read_json(DATA / "reference/manifest.json")
    mail = {m["mail_id"]: m for m in emails}
    by_status = s["requirements_by_status"]
    question_by_field = {(q["object"], q["field"]): q["open_question"] for q in questions}
    if (len(mail) != s["unique_emails"] or sum(s["stages"].values()) != len(mail)
            or len(requirements) != s["requirements_total"]
            or len(requirements) != verification["extracted_total"]
            or len(question_by_field) != s["open_questions_total"]
            or Counter(r["status"] for r in requirements) != by_status):
        raise ValueError("Реестры data/processed не согласованы со сводкой")

    def citation(mid, attachment=None):
        record = mail[mid]
        day = record["date"][:10]
        display_date = date.fromisoformat(day).strftime("%d.%m.%Y")
        email = link(f'../data/raw/{record["file"]}', f'№ {mid:03}')
        suffix = f" · {esc(attachment)}" if attachment else ""
        return f'{email} · <time datetime="{esc(day)}">{display_date}</time>{suffix}'

    rows = []
    for r in sorted(requirements, key=lambda x: (
            x["status"] != "Есть расхождение", not x["open_question"], x["object"], x["field"])):
        question = r["open_question"]
        if question_by_field.get((r["object"], r["field"])) != question:
            raise ValueError("Вопрос не совпадает с реестром")
        values = "<br>".join(map(esc, r["values"])) or "—"
        citations = [citation(src["mail_id"], src.get("attachment")) for src in r["sources"]]
        for prev in r.get("history", []):
            values += f'<br>Ранее: {esc(prev["value"])}'
            src = prev["source"]
            citations.append("Ранее: " + citation(src["mail_id"], src.get("attachment")))
        if r.get("authority_mail_id") is not None:
            citations.append("Полномочия: " + citation(r["authority_mail_id"]))
        field = (f'<b>{esc(r["object"])} · {esc(r["field"])}</b><br>'
                 f'{esc(r["status"])}<br>Значения: {values}')
        if question:
            field += f'<br>Открытый вопрос: {esc(question)}'
        rows.append((field, "<br>".join(dict.fromkeys(citations)) or "—"))

    kit = next(r["object"] for r in requirements if r["field"] == "Состав комплекта")
    confirmed = by_status.get("Подтверждено", 0)
    conflicts = by_status.get("Есть расхождение", 0)
    unconfirmed = by_status.get("Нет подтверждения", 0)
    share = f'{s["emails_with_attachments_pct"]:.2f}'.replace(".", ",") + "%"
    duplicate_pairs = ", ".join(
        f'{Path(d["duplicate_of"]).stem}/{Path(d["file"]).stem}' for d in s["byte_duplicates"])
    collision_pairs = ", ".join(
        "/".join(Path(file).stem for file in c["files"]) for c in s["message_id_conflicts"])
    groups = " / ".join(str(s["groups"][name]) for name in ("Текущий набор", "Другой набор", "Прочее"))
    return dict(
        title=f"ТЗ на этикетку {kit}",
        section="01 / 02 · Анализ переписки",
        conclusion=f'Из {len(rows)} полей ТЗ для {kit} подтверждено {confirmed}, по {conflicts} есть расхождения, '
                   f'ещё {unconfirmed} без подтверждения; открытых вопросов — {len(questions)}. '
                   "Этих данных хватит для черновика этикетки, в печать его отдавать рано.",
        dates=[m["date"] for m in emails],
        source="data/raw/ · вымышленные письма",
        source_links=f'{source("data/README.md")} · {source("data/processed/summary.json")} · '
                     f'{source("data/processed/requirements.json")}',
        kpis=[
            ("Уникальные письма", len(mail), f'из {s["eml_files_total"]} файлов'),
            ("Письма с вложениями", share, f'{s["emails_with_attachments"]} из {len(mail)}; '
             f'вложений {s["attachment_parts"]}, уникальных {s["unique_attachments"]}'),
            ("Поля ТЗ", len(rows), f"подтверждено {confirmed}"),
            ("Открытых вопросов", len(questions), f"расхождений {conflicts}"),
        ],
        chart_title=f"Уникальные письма по этапам · всего {len(mail)} (по ключевым словам темы и нового текста)",
        counts=s["stages"],
        table_title=f"Поля ТЗ: значения, статусы и вопросы · {len(rows)}",
        headers=("Объект / поле ТЗ", "Письма, даты и вложения"),
        rows=rows,
        method=[
            f'Снимок {esc(manifest["version"])} от {esc(manifest["snapshot_date"])} · '
            f'{source("data/reference/manifest.json")}.',
            f'Байтовые дубли по SHA-256: {len(s["byte_duplicates"])} ({esc(duplicate_pairs or "нет")}). '
            f'Без Message-ID: {esc(", ".join(s["missing_message_id"]) or "нет")}. '
            f'Коллизии Message-ID: {len(s["message_id_conflicts"])} ({esc(collision_pairs or "нет")}); '
            'после ручной сверки даты и содержания письма в каждой паре учли отдельно.',
            f'Вложения: {manifest["counts"]["attachment_parts"]} → {s["attachment_parts"]} / '
            f'{s["unique_attachments"]} (до исключения дублей писем → после исключения / уникальные '
            'по SHA-256 декодированных файлов). Встроенная графика не учитывается. Доля — число уникальных '
            'писем хотя бы с одним вложением, делённое на число всех уникальных писем.',
            f'Группы писем: {groups} (текущий набор / другой набор / прочее). '
            f'К веткам и упоминаниям KIT-ORBIT-731 отнесено {s["groups"]["Текущий набор"]} письма '
            '(по артикулу, названию набора или связи ответов). Сюда входят письма 006, 045 и 047 '
            'с оговоркой: их параметры неприменимы к этикетке. Чужой набор исключён из ТЗ. '
            'Этап определяли по первому совпадению ключевых слов в теме и новом тексте письма без цитат.',
            f'{source("scripts/analyze_training.py")} анализирует только data/raw/ в изолированной копии. '
            f'Реестры сохраняются до сверки с {source("data/reference/expected.json")}. '
            f'{source("scripts/verify_training.py")} сверяет объект, поле, статус и значения, '
            'покрытие источников проверяет отдельно.',
            f'Сверка: {verification["exact_matches_count"]} из {verification["reference_total"]} полей совпали. '
            f'Пропуски: {verification["missing_count"]}; лишние: {verification["extra_count"]}; '
            f'ошибки статуса: {verification["status_mismatches_count"]}; '
            f'ошибки значений: {verification["value_mismatches_count"]}; '
            f'неполные источники: {verification["source_mismatches_count"]}. '
            f'Подробнее: {source("data/processed/verification.json")}.',
            link("harness.html", "Отчёт о работе с агентом"),
        ],
        limits=[
            "Правила дорабатывали с известным эталоном — совпадения не измеряют качество на новых данных.",
            "Ответ о стране изготовления масок смоделирован. Выводы не относятся к рабочей переписке.",
            "Пользовательский тест, импорт в Figma и физическая печать не подтверждены. Экономия времени не измерена.",
        ],
    )


def read_actions():
    with ACTIONS.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != COLUMNS:
            raise ValueError(f"{ACTIONS}: нужны колонки {','.join(COLUMNS)}")
        actions = []
        for row in reader:
            if None in row or not all((v or "").strip() for v in row.values()):
                raise ValueError(f"{ACTIONS}:{reader.line_num}: неполная или лишняя ячейка")
            actions.append({k: v.strip() for k, v in row.items()})
    if not actions:
        raise ValueError(f"{ACTIONS}: пустой журнал")
    return actions


def harness_data(actions):
    s = read_json(PROCESSED / "summary.json")
    roles = Counter(a["role"] for a in actions)
    self_references = sum(a["evidence"] == "data/actions.csv" for a in actions)
    n = len(actions)
    journal = source("data/actions.csv")
    tools = [
        ("OpenCode", "CLI-сессия дизайнера", "Ведёт работу по плану и запускает пересборку.",
         "В рамках поручения и правил проекта.", f'{journal} · {source("AGENTS.md")}'),
        ("GPT-6.3 Astra", "Финальная сессия OpenCode", "Помогала подготовить учебный комплект.",
         "Доступ опосредован инструментами агента.", f'{journal} · {source("data/README.md")}'),
        ("AGENTS.md", "Файл правил проекта", "Ограничивает учебную сборку вымышленными материалами.",
         "Правила сами не выдают прав.", f'{source("AGENTS.md")} · {source("scripts/build.py")}'),
        ("plan-reviewer", "Субагент OpenCode",
         "Проверяет план. Вердикт от 17.12 относится к DEMO-47; контрольный от 18.12 — к локальному повторению 1.2.0.",
          "Чтение *.md и .gitignore; webfetch только к https://www.rfc-editor.org/rfc/*; "
          "вызов skill. Без записи и доступа к data/raw/*.eml и *.json.",
         f'{source(".opencode/agents/plan-reviewer.md")} · {source("PLAN_REVIEW.md")}'),
        ("html-report", "Локальный скилл", "Задаёт структуру двух учебных отчётов.",
         "Чтение шаблона; скилл не выдаёт прав.",
         f'{source(".opencode/skills/html-report/SKILL.md")} · '
         f'{source(".opencode/skills/html-report/template.html")}'),
        ("scripts/build.py", "Python · локальная сборка", "Запускает изолированное извлечение, сверку и рендеринг.",
         "Чтение учебных входов, запись реестров и HTML.",
         f'{source("scripts/build.py")} · {source("data/processed/verification.json")}'),
    ]
    external = {
        "Basic Memory MCP": ("Внешний MCP", "Чтение конспектов вне сборки."),
        "Субагенты general": ("Внешние субагенты сессии OpenCode", "В пределах поручений сессии."),
    }
    for action in actions:
        path = (ROOT / action["evidence"]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError(f"Нет подтверждения действия: {path}")
        name = action["tool"]
        if name in external:
            environment, access = external[name]
            task = f'{action["action"]}. {action["result"]}.'
            tools.append((name, environment, task, access, source(action["evidence"])))
    tools.append((
        "Неподключённые элементы", "В комплекте нет opencode.json.",
        "Playwright и другие внешние инструменты сессии для пересборки не нужны.",
        "Сборка не обращается к внешним инструментам.", f'{source("README.md")} · {journal}'))
    rows = [
        (f"<b>{esc(name)}</b><br>{esc(environment)}<br>{esc(task)}<br>Права: {esc(access)}", proof)
        for name, environment, task, access, proof in tools
    ]
    return dict(
        title="Как я работала с агентом",
        section="02 / 02 · Харнесс",
        conclusion="Дизайнер → OpenCode (GPT-6.3 Astra) → AGENTS.md → plan-reviewer, html-report, MCP → "
                   "scripts/build.py → data/ → reports/. Дизайнер ставит задачу и проверяет источники, "
                   "а агент следует правилам проекта и запускает воспроизводимую сборку.",
        dates=[a["date"] for a in actions],
        source="data/actions.csv · PLAN_REVIEW.md · AGENTS.md",
        source_links=f'{journal} · {source("PLAN.md")} · {source("PLAN_REVIEW.md")} · '
                     f'{source("AGENTS.md")} · {source("data/processed/summary.json")}',
        kpis=[
            ("Файлы EML", s["eml_files_total"], "в учебной выгрузке"),
            ("Уникальные письма", s["unique_emails"], "после удаления байтового дубля"),
            ("Проверенные поля", s["requirements_total"], "сверены с учебным ключом"),
            ("Записи журнала", n, "по всем ролям"),
        ],
        chart_title=f"Записи журнала по ролям · всего {n}",
        counts=roles,
        table_title="Элементы харнесса, назначение и права",
        headers=("Элемент / файл или среда / назначение / права", "Источники"),
        rows=rows,
        method=[
            f'В {journal} учитываем каждую из {n} строк данных один раз по роли. '
            'Период — от первой до последней даты в журнале.',
            'Файлы, подтверждающие записи журнала: ' +
            ' · '.join(source(path) for path in sorted({a["evidence"] for a in actions})),
            'Для пересборки: <code>python -B -X utf8 scripts/build.py</code>. '
            f'{link("report.html", "Аналитический отчёт: поля ТЗ и письма-источники")}.',
        ],
        limits=[
            "Журнал включает историю подготовки двух версий.",
            f"Самоссылки на data/actions.csv: {self_references}. Эти строки фиксируют запись в журнале, "
            "но не дают отдельного артефакта вызова.",
            "Журнал не измеряет время и не является полной записью вызовов. Модель указана только для финального этапа.",
            "Внешние инструменты сессии: Basic Memory MCP, локальный Playwright, глобальные скиллы humanizer и editorial-design, "
            "а также скилл оформления cosiera-html из исторических строк до разделения комплектов. "
            "Они не входят в .opencode/ этой версии и не нужны для scripts/build.py. Проектного opencode.json нет.",
        ],
    )


def render_course(template, data):
    """Заполнить только поля шаблона и размножить его повторяемые строки."""
    def fill(block, values):
        return re.sub(r"{{([^{}]+)}}", lambda m: str(values[m[1]]), block)

    def repeat(page, marker, rows):
        line = next(line for line in page.splitlines() if marker in line)
        return page.replace(line, "\n".join(fill(line, row) for row in rows), 1)

    template = repeat(template, "{{МЕТРИКА}}", (
        {"МЕТРИКА": esc(label), "ЗНАЧЕНИЕ": esc(value), "up|down": "",
         "ИЗМЕНЕНИЕ или пояснение": esc(note)} for label, value, note in data["kpis"]))
    counts = sorted(data["counts"].items(), key=lambda item: (-item[1], item[0]))
    maximum = max(data["counts"].values(), default=0) or 1
    template = repeat(template, "{{КАТЕГОРИЯ}}", (
        {"КАТЕГОРИЯ": esc(label), "ЗНАЧЕНИЕ": n, "0-100": f"{100 * n / maximum:.2f}"}
        for label, n in counts))
    template = repeat(template, "{{ЧИСЛО}}", (
        {"ЗНАЧЕНИЕ": field, "ЧИСЛО": evidence} for field, evidence in data["rows"]))

    first, second = data["headers"]
    page = fill(template, {
        "ЗАГОЛОВОК": esc(data["title"]), "РАЗДЕЛ / ПРОЕКТ": esc(data["section"]),
        "ГЛАВНЫЙ ВЫВОД: 1-3 предложения — что выяснили и что делать": esc(data["conclusion"]),
        "ПЕРИОД": esc(period(data["dates"])), "ДАТА": date.today().strftime("%d.%m.%Y"),
        "ИСТОЧНИК": esc(data["source"]), "ЗАГОЛОВОК ГРАФИКА": esc(data["chart_title"]),
        "ЗАГОЛОВОК ТАБЛИЦЫ": esc(data["table_title"]), "КОЛОНКА": esc(first),
        "ЧИСЛОВАЯ КОЛОНКА": esc(second), "ФАЙЛ / ТАБЛИЦА / API": data["source_links"],
        "scripts/....py": source("scripts/build.py"),
        "ФИЛЬТРЫ, ПЕРИОД, ОПРЕДЕЛЕНИЯ МЕТРИК": "</li><li>".join(data["method"]),
        "ЧЕГО ДАННЫЕ НЕ ПОКАЗЫВАЮТ / ДОПУЩЕНИЯ": "</li><li>".join(map(esc, data["limits"])),
    })
    if "{{" in page:
        raise ValueError(f'{data["title"]}: незаполненный шаблон')
    return page


def main():
    try:
        for name in ("AGENTS.md", "PLAN_REVIEW.md", ".opencode/agents/plan-reviewer.md",
                     ".opencode/skills/html-report/SKILL.md", "scripts/verify_training.py",
                     "scripts/check_training.py", "scripts/generate_training.py", "data/reference/expected.json",
                     "data/reference/manifest.json", "data/reference/scenario.json"):
            if not (ROOT / name).is_file():
                raise FileNotFoundError(ROOT / name)
        with (ROOT / ".opencode/skills/html-report/template.html").open(encoding="utf-8", newline="") as stream:
            template = stream.read()
        actions = read_actions()
        analyze()
        for name, data in (("report.html", report_data()), ("harness.html", harness_data(actions))):
            output = ROOT / "reports" / name
            output.parent.mkdir(exist_ok=True)
            output.write_text(render_course(template, data), encoding="utf-8", newline="")
            print(f"OK: reports/{name}")
    except (OSError, ValueError, csv.Error, LookupError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"Ошибка сборки: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
