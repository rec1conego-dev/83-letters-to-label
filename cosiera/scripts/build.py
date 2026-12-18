"""Учебные отчёты 4.3.В в журнальном стиле Cosiera: python -X utf8 scripts/build.py."""
import base64
import csv
import json
import re
import shutil
import subprocess
import sys
import textwrap
from collections import Counter
from datetime import date, datetime
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PROCESSED = DATA / "processed"
COSIERA_DIR = ROOT / ".opencode/skills/cosiera-html"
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


def load_cosiera_style():
    tokens = (COSIERA_DIR / "tokens.css").read_text(encoding="utf-8-sig")
    font = base64.b64encode((COSIERA_DIR / "Inter-variable.ttf").read_bytes()).decode("ascii")
    license_text = (COSIERA_DIR / "OFL.txt").read_text(encoding="utf-8-sig")
    css = f"""
@font-face{{font-family:Inter;src:url(data:font/ttf;base64,{font}) format("truetype");font-weight:100 900;font-display:swap}}
{tokens}
*{{box-sizing:border-box}}
html{{scroll-behavior:smooth}}
body{{margin:0;background:var(--c-bg);color:var(--c-text);font:400 16px/1.6 var(--font);-webkit-font-smoothing:antialiased;overflow-wrap:anywhere;color-scheme:dark}}
a{{color:var(--c-sky);text-decoration:none}}
a:hover{{text-decoration:underline}}
.wrap{{width:min(88%,1400px);max-width:1400px;margin:0 auto;padding:0}}
.label{{font-size:12px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--c-sky)}}
.muted{{color:var(--c-text-3)}}
h2,h3,summary{{text-wrap:balance}}
p,li,td{{text-wrap:pretty}}
#details .wrap>p{{max-width:68ch}}
.scroll:focus-visible{{outline:3px solid var(--c-sky);outline-offset:3px}}
/* Голубая обложка */
.cover{{width:min(88%,1400px);margin:0 auto;background:var(--c-sky);color:#0b0b0d;padding:0 clamp(24px,6%,84px) clamp(48px,6vw,82px)}}
.cover>.wrap{{width:100%;max-width:none}}
.cover-top{{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:20px 0;border-bottom:1px solid #0b0b0d55;font-size:14px;font-weight:700}}
.cover-top a{{color:#0b0b0d;border-bottom:1px solid #0b0b0d66;padding-bottom:2px}}
.cover-grid{{display:grid;grid-template-columns:1.35fr 1fr;gap:6%;align-items:center;padding-top:clamp(36px,6vw,80px)}}
.cover .label{{color:#142533}}
.cover h1{{max-width:13ch;font-size:clamp(54px,7vw,118px);line-height:.98;font-weight:620;letter-spacing:-.06em;margin:20px 0 28px;color:#0b0b0d;text-wrap:initial;white-space:pre-line}}
.cover .finding{{font-size:clamp(18px,1.52vw,25px);line-height:1.35;margin:0;max-width:45ch;text-wrap:pretty}}
.cover-note{{max-width:45ch;margin:0 0 8px;font-size:17px;line-height:1.4;text-wrap:pretty}}
.cover-note + .cover-note{{font-weight:600}}
.cover-meta summary{{cursor:pointer}}
.cover-meta span{{display:block;overflow-wrap:anywhere}}
.cover-meta{{font-size:13px;color:#142533;margin-top:20px}}
.cover-art svg{{width:100%;max-width:460px;height:auto;display:block;margin:0 auto}}
.story-grid{{display:grid;grid-template-columns:1.35fr 1fr;gap:6%;align-items:start}}
.story-grid h2{{font-size:clamp(34px,4vw,70px);line-height:1.06;letter-spacing:-.045em;margin:10px 0 18px;text-wrap:balance}}
.story-quote{{font-size:clamp(20px,2vw,28px);line-height:1.32;margin:10px 0 18px;color:var(--c-text)}}
/* Развилка с крупными цифрами */
.section{{padding:clamp(44px,6vw,92px) 0}}
.section+.section{{border-top:1px solid var(--c-line)}}
.fork{{text-align:center}}
.fork h2{{font-size:clamp(30px,4vw,54px);letter-spacing:-.035em;line-height:1.08;margin:12px 0 36px}}
.fork-line{{max-width:680px;height:24px;margin:0 auto 20px;border-top:1px solid #4a5568;border-left:1px solid #4a5568;border-right:1px solid #4a5568;border-radius:14px 14px 0 0;position:relative}}
.fork-line:before{{content:"";position:absolute;top:-16px;left:50%;width:1px;height:16px;background:#4a5568}}
.fork-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:20px;max-width:1100px;margin:0 auto}}
.fork-grid>div{{container-type:inline-size}}
.fork-num{{font-size:min(28cqi,6vw + 10px,92px);white-space:nowrap;font-weight:500;letter-spacing:-.06em;line-height:1.2;color:var(--c-sky);margin-bottom:8px}}
.fork-cap{{font-size:14px;color:var(--c-text-2);max-width:22ch;margin:0 auto}}
/* Белая плашка на 3 колонки */
.white-strip{{background:#edf1fa;color:#111426;border-radius:0;padding:4%;display:grid;grid-template-columns:repeat(3,1fr);gap:30px;margin-top:36px}}
.white-strip h3{{margin:0 0 8px;font-size:18px;color:#11121a}}
.white-strip p{{margin:0;font-size:14px;line-height:1.5;color:#3d4252}}
.white-strip .tag{{display:inline-block;font-size:12px;font-weight:700;color:#315fcd;margin-bottom:8px;letter-spacing:.06em;text-transform:uppercase}}
/* Горизонтальная линия с 3 точками */
.rail-head h2{{font-size:clamp(30px,3.8vw,54px);letter-spacing:-.035em;margin:10px 0 32px}}
.rail{{display:grid;grid-template-columns:repeat(3,1fr);gap:0;margin:20px 0}}
.rail>div{{border-top:1px solid #4a5568;position:relative;padding:24px 28px 0 0}}
.rail>div:before{{content:"";position:absolute;top:-6px;left:0;width:11px;height:11px;border-radius:50%;background:var(--c-sky)}}
.rail>div:last-child:before{{background:var(--c-lime)}}
.rail small{{color:var(--c-text-3);font-size:13px}}
.rail h3{{margin:10px 0;font-size:clamp(22px,2.2vw,32px);letter-spacing:-.03em}}
.rail>div:last-child h3{{color:var(--c-sky)}}
.rail p{{margin:0;color:var(--c-text-2);font-size:15px}}
/* График-бар */
.bar-list{{display:grid;gap:14px;margin-top:24px;max-width:860px}}
.bar-item{{display:grid;grid-template-columns:minmax(150px,240px) 1fr 48px;gap:14px;align-items:center}}
.bar-track{{height:12px;background:var(--c-surface-2);border-radius:999px;overflow:hidden}}
.bar-fill{{height:100%;background:linear-gradient(90deg,var(--c-sky),var(--c-lime));border-radius:999px}}
.bar-v{{text-align:right;font-variant-numeric:tabular-nums;color:var(--c-lime);font-weight:700;font-size:15px}}
/* Синий блок с хомячком */
.journey{{background:linear-gradient(125deg,#4569de,#303db0 62%,#242879);border-radius:0;padding:40px 5% 0;color:#fff;overflow:hidden}}
.journey .label{{color:var(--c-sky)}}
.journey h2{{font-size:clamp(28px,3.8vw,56px);margin:8px 0 0;color:#fff;letter-spacing:-.035em}}
.map{{position:relative;height:400px;margin:0}}
.map svg{{position:absolute;inset:0;width:100%;height:100%;margin:0;overflow:visible}}
.map ol{{margin:0;padding:0;list-style:none}}
.map li{{position:absolute;font-size:clamp(14px,1.25vw,19px);line-height:1.2;font-weight:600;width:18%;text-align:center;transform:translate(-50%,-50%);margin:0;color:#fff}}
.map li b{{font-size:13px;color:#def757;display:block;margin-bottom:6px}}
/* Блок писем и переключателей */
.switch{{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}}
.switch button,.copy{{border:1px solid #555;background:transparent;color:var(--c-text);padding:10px 18px;border-radius:999px;font-size:14px;cursor:pointer;font-family:inherit}}
.switch [aria-pressed=true]{{color:#0b0b0d;background:var(--c-sky);border-color:transparent;font-weight:600}}
.letters{{display:grid;grid-template-columns:1.15fr 1fr;gap:36px;align-items:start;margin-top:24px}}
.letters[hidden]{{display:none}}
.draft{{background:#f4f3f5;color:#11121a;border-radius:18px;padding:clamp(22px,3vw,38px);font-size:16px;line-height:1.5}}
.draft .label{{color:#315fcd;margin-bottom:8px}}
.field{{border-bottom:1px solid #c2c4cd;padding:12px 0;display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}}
.field small{{color:#535767;display:block;font-size:13px}}
.copy{{color:#11121a;border-color:#9aa0b2;font-size:13px;padding:7px 14px}}
.copy:hover{{background:#dce7ff}}
.copy-main{{background:var(--c-lime);color:#0b0b0d;border:none;font-weight:650;padding:12px 22px;border-radius:999px;font-size:14px;cursor:pointer;font-family:inherit}}
.copy-main:hover{{background:var(--c-lime-hover)}}
.bodytext{{white-space:pre-line;margin:20px 0;color:#11121a}}
.draft output{{display:block;font-size:13px;color:#315fcd;min-height:20px;margin-top:10px}}
.answer{{padding-top:12px}}
.answer blockquote{{font-size:clamp(20px,1.8vw,28px);line-height:1.3;margin:16px 0 28px;color:var(--c-text);padding:0}}
.change{{border-top:1px solid var(--c-line);padding-top:20px}}
.change strong{{color:var(--c-lime);display:block;font-size:clamp(20px,1.8vw,28px);line-height:1.24;margin:8px 0 12px}}
/* Таблицы */
.scroll{{overflow:auto;border:1px solid var(--c-line);border-radius:var(--r-media);margin-top:16px;background:var(--c-surface-1)}}
.scroll table{{width:100%;min-width:720px;border-collapse:collapse;font-size:14px;line-height:1.45;color:var(--c-text)}}
.scroll th,.scroll td{{padding:12px 14px;text-align:left;vertical-align:top;border-bottom:1px solid var(--c-line);overflow-wrap:break-word;word-break:normal}}
.scroll th{{color:var(--c-sky);font-weight:600;background:var(--c-surface-2);white-space:nowrap}}
.scroll td:nth-child(3){{white-space:nowrap}}
/* Учебная этикетка */
.label-wrap{{margin-top:24px}}
.paper{{background:#fff;margin:16px 0 12px;overflow:auto;padding:12px;border-radius:8px;border:1px solid #d4d7df}}
.paper img{{margin:auto;display:block;width:auto;max-width:100%;height:auto}}
.paper img[hidden]{{display:none}}
.paper.full img{{max-width:none}}
.paper.full{{max-height:80vh}}
.paper-note{{font-size:13px;color:var(--c-text-3);margin:0}}
/* Лаймовый финал */
.finish{{background:var(--c-lime);color:#0b0b0d;border-radius:0;padding:clamp(28px,5vw,64px)}}
.finish .label{{color:#18181a}}
.finish-num{{font-size:clamp(50px,9vw,145px);font-weight:650;letter-spacing:-.065em;line-height:1;margin:12px 0 26px;color:#0b0b0d}}
.finish p{{max-width:56ch;margin:0;font-size:17px;color:#18181a}}
/* Основания в 2 колонки */
.two-col{{display:grid;grid-template-columns:.85fr 1.35fr;gap:clamp(24px,4vw,56px);align-items:start}}
.two-col h2{{font-size:clamp(28px,3.4vw,46px);letter-spacing:-.035em;line-height:1.08;margin:10px 0 16px}}
.base-list{{margin:0;padding:0;list-style:none}}
.base-list li{{display:grid;grid-template-columns:86px 1fr;gap:14px;padding:16px 0;border-top:1px solid var(--c-line);font-size:15px;color:var(--c-text-2)}}
.base-list b{{color:var(--c-sky);font-size:14px}}
details.fold{{margin-top:20px;border:1px solid var(--c-line);border-radius:var(--r-media);padding:16px 20px;background:var(--c-surface-1)}}
details.fold summary{{cursor:pointer;font-weight:600;color:var(--c-sky);font-size:15px}}
.footer-nav{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:16px;padding:28px 0 48px;border-top:1px solid var(--c-line);font-size:14px}}
@media(max-width:850px){{
  .wrap,.cover{{width:92%}}
  .cover{{padding:0 6% 40px}}
  .cover-grid,.story-grid,.white-strip,.rail,.letters,.two-col{{grid-template-columns:1fr}}
  .cover-art{{display:none}}
  .cover h1{{font-size:12vw}}
  .rail>div{{padding:18px 0 22px}}
  .map{{height:570px}}
  .map li{{width:60%;text-align:left;font-size:16px}}
  .map li b{{display:inline;margin-right:8px}}
  .base-list li{{grid-template-columns:1fr;gap:6px}}
  .white-strip{{padding:26px}}
}}
@media(max-width:640px){{.bar-item{{grid-template-columns:1fr 40px}}.bar-track{{grid-column:1 / -1}}}}
"""
    return f"<style>\n/* {license_text} */\n{css}\n</style>"


def table(headers, rows):
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (f'<div class="scroll" role="region" aria-label="{esc(headers[0])}" tabindex="0">'
            f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def cover_svg_envelopes(badge):
    return f"""<svg viewBox="0 0 360 260" fill="none" aria-hidden="true">
  <g stroke="#0b0b0d" stroke-width="1.6" stroke-linejoin="round">
    <rect x="24" y="42" width="165" height="106" rx="4" transform="rotate(-14 24 42)" fill="#a8d5ff"/>
    <path d="M24 42l82 54 83-54" transform="rotate(-14 24 42)"/>
    <rect x="132" y="34" width="175" height="110" rx="4" transform="rotate(10 132 34)" fill="#a8d5ff"/>
    <path d="M132 34l87 56 88-56" transform="rotate(10 132 34)"/>
    <rect x="44" y="102" width="175" height="110" rx="4" transform="rotate(-6 44 102)" fill="#a8d5ff"/>
    <path d="M44 102l87 56 88-56" transform="rotate(-6 44 102)"/>
    <rect x="128" y="120" width="175" height="110" rx="4" transform="rotate(8 128 120)" fill="#a8d5ff"/>
    <path d="M128 120l87 56 88-56" transform="rotate(8 128 120)"/>
    <circle cx="268" cy="136" r="34" fill="#d6ef4d"/>
  </g>
  <text x="268" y="145" text-anchor="middle" font-family="Inter,sans-serif" font-size="26" font-weight="700" fill="#0b0b0d">{esc(badge)}</text>
</svg>"""


def cover_svg_harness():
    return f"""<svg viewBox="0 0 360 260" fill="none" aria-hidden="true">
  <g stroke="#0b0b0d" stroke-width="1.6" stroke-linejoin="round">
    <rect x="28" y="36" width="136" height="62" rx="12" fill="#a8d5ff"/>
    <rect x="196" y="36" width="136" height="62" rx="12" fill="#a8d5ff"/>
    <rect x="28" y="156" width="136" height="62" rx="12" fill="#a8d5ff"/>
    <rect x="196" y="156" width="136" height="62" rx="12" fill="#a8d5ff"/>
    <path d="M164 67h32M96 98v58M264 98v58M164 187h32" stroke-dasharray="5 5"/>
    <circle cx="180" cy="127" r="34" fill="#d6ef4d"/>
  </g>
  <g font-family="Inter,sans-serif" font-size="13" font-weight="600" fill="#0b0b0d" text-anchor="middle">
    <text x="96" y="72">AGENTS.md</text>
    <text x="264" y="72">plan-reviewer</text>
    <text x="96" y="192">cosiera-html</text>
    <text x="264" y="192">scripts/build.py</text>
    <text x="180" y="132" font-size="12" font-weight="700">OpenCode</text>
  </g>
</svg>"""


TRAVELLER = '''          <g id="traveller" stroke="#281c31" stroke-width="2" stroke-linejoin="round">
            <ellipse cy="23" rx="28" ry="5" fill="#15145555" stroke="none"/>
            <g fill="#ffc1a8"><ellipse id="paw1" cx="-10" cy="19" rx="8" ry="5"/><ellipse id="paw2" cx="11" cy="19" rx="8" ry="5"/></g>
            <g id="hamster">
              <rect x="-32" y="-13" width="19" height="29" rx="7" fill="#d6ef4d"/><path d="M-31 0h14" fill="none"/>
              <path d="M-21 7Q-24-9-13-20Q2-34 20-20Q30-11 27-1Q33 15 13 19L-5 19Q-20 18-21 7" fill="#f3a955"/>
              <path d="M-11 12Q-10-2 5-2Q19-12 26-3Q33 12 13 18H0Q-8 18-11 12" fill="#fff3d4" stroke="none"/>
              <circle cx="13" cy="-23" r="6" fill="#f3a955"/><circle cx="-10" cy="-21" r="9" fill="#ffc1a8"/>
              <path d="M-20-9Q-9-6-10 14" stroke="#281c31" fill="none" stroke-width="4"/>
              <circle cx="12" cy="-10" r="3" fill="#281c31"/><circle cx="13" cy="-11" r="1" fill="white" stroke="none"/>
              <ellipse cx="26" cy="-5" rx="3.5" ry="2.5" fill="#281c31"/><path d="M25 0q-3 5-7 1" fill="none" stroke-linecap="round"/>
              <ellipse cx="6" cy="-3" rx="5" ry="3" fill="#ff907e" stroke="none"/><ellipse cx="-5" cy="6" rx="7" ry="4" fill="#fbc48b"/>
            </g>
          </g>
'''


def render_journal(style_block, *, top_label, nav_link, cover_label, title, quote_label, conclusion, cover_notes, dates, source,
                   cover_art, story_left_label, story_title, story_text, story_right_label, story_prompt, story_sub,
                   fork_label, fork_title, kpis, strip_items, rail_label, rail_title, rail_items,
                   journey_title, journey_steps, chart_title, counts, main_heading, main_content,
                   finish_label, finish_value, finish_text, method, limits, comparison="", strip=""):
    if not counts or max(counts.values()) <= 0 or not 3 <= len(kpis) <= 4:
        raise ValueError("Недостаточно данных для графика или карточек")
    peak = max(counts.values())
    fork_cards = "".join(
        f'<div><div class="fork-num">{esc(val)}</div><p class="fork-cap"><b>{esc(lbl)}</b><br>{esc(note)}</p></div>'
        for lbl, val, note in kpis)
    strip_html = "".join(
        f'<div><span class="tag">{esc(tag)}</span><h3>{esc(h)}</h3><p>{esc(p)}</p></div>'
        for tag, h, p in strip_items)
    rail_html = "".join(
        f'<div><small>{esc(meta)}</small><h3>{esc(h)}</h3><p>{esc(p)}</p></div>'
        for meta, h, p in rail_items)
    steps_html = "".join(f"<li><b>{i:02d}</b>{inline_text(step)}</li>" for i, step in enumerate(journey_steps, 1))
    bars = "".join(
        f'<div class="bar-item"><span>{esc(label)}</span><div class="bar-track">'
        f'<div class="bar-fill" style="width:{n * 100 / peak:.2f}%"></div></div>'
        f'<span class="bar-v">{n}</span></div>'
        for label, n in sorted(counts.items(), key=lambda p: (-p[1], p[0])))
    method_rows = "".join(f'<li><b>Шаг {i:02d}</b><div>{item}</div></li>' for i, item in enumerate(method, 1))
    limit_rows = "".join(f'<li><b>Важно</b><div>{esc(item)}</div></li>' for item in limits)
    cover_note_html = "".join(f'<p class="cover-note">{esc(note)}</p>' for note in cover_notes)
    nav_href, nav_label = nav_link
    out = f"""<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
{style_block}
</head><body>
<header class="cover opening" id="top">
  <div class="wrap">
    <div class="cover-top"><span>{esc(top_label)}</span><a href="#story">К путеводителю ↓</a></div>
    <div class="cover-grid">
      <div>
        <div class="label">{esc(cover_label)}</div>
        <h1>{esc(title)}</h1>
        {cover_note_html}
        <div class="label" style="margin:24px 0 8px">{esc(quote_label)}</div>
        <p class="finding">{esc(conclusion)}</p>
        <details class="cover-meta"><summary>Источники и даты</summary><span>Период: {esc(period(dates))}</span><span>Источник: {esc(source)}</span><span>Собрано: {date.today():%d.%m.%Y}</span></details>
      </div>
      <div class="cover-art">{cover_art}</div>
    </div>
  </div>
</header>
<main>
<section class="section" id="story">
  <div class="wrap story-grid">
    <div>
      <div class="label">{esc(story_left_label)}</div>
      <h2>{esc(story_title)}</h2>
      <p class="muted">{inline_text(story_text)}</p>
    </div>
    <div>
      <div class="label">{esc(story_right_label)}</div>
      <p class="story-quote">{esc(story_prompt)}</p>
      <p class="muted">{inline_text(story_sub)}</p>
    </div>
  </div>
</section>
<section class="section fork" id="kpi">
  <div class="wrap">
    <div class="label">{esc(fork_label)}</div>
    <h2>{esc(fork_title)}</h2>
    <div class="fork-line" aria-hidden="true"></div>
    <div class="fork-grid">{fork_cards}</div>
    <div class="white-strip">{strip_html}</div>
  </div>
</section>
<section class="section" id="highlights">
  <div class="wrap">
    <div class="rail-head"><div class="label">{esc(rail_label)}</div><h2>{esc(rail_title)}</h2></div>
    {strip}<div class="rail">{rail_html}</div>
  </div>
</section>
<section class="section" id="route">
  <div class="wrap">
    <div class="journey">
      <div class="label">Маршрут · учебный пример</div>
      <h2>{esc(journey_title)}</h2>
      <div class="map">
        <svg aria-hidden="true">
          <path id="road" fill="none" stroke="#ffffff25" stroke-width="56" stroke-linecap="round"/>
          <path id="dashes" fill="none" stroke="#ffffff99" stroke-width="3" stroke-dasharray="9 13"/>
          {TRAVELLER}
        </svg>
        <ol>{steps_html}</ol>
      </div>
    </div>
  </div>
</section>
<section class="section" id="details">
  <div class="wrap">
    <div class="label">Разбор данных</div>
    <h2 style="font-size:clamp(30px,3.8vw,52px);letter-spacing:-.035em;margin:10px 0 20px">{esc(main_heading)}</h2>
    {main_content}
  </div>
</section>
<section class="section" id="chart">
  <div class="wrap">
    <div class="label">Распределение</div>
    <h2 style="font-size:clamp(28px,3.2vw,42px);letter-spacing:-.03em;margin:10px 0 8px">{esc(chart_title)}</h2>
    <div class="bar-list">{bars}</div>
  </div>
</section>
<section class="section" id="finish">
  <div class="wrap">
    <div class="finish">
      <div class="label">{esc(finish_label)}</div>
      <div class="finish-num">{esc(finish_value)}</div>
      <p>{esc(finish_text)}</p>
    </div>
  </div>
</section>
<section class="section" id="method">
  <div class="wrap two-col">
    <div>
      <div class="label">Как считали</div>
      <h2>Методика и ограничения</h2>
      <p class="muted">Команда пересборки: <code>python -B -X utf8 scripts/build.py</code>.<br>Скрипт сохраняет расчёты в <code>data/processed/</code>.</p>
    </div>
    <div>
      <ul class="base-list">{method_rows}{limit_rows}</ul>
    </div>
  </div>
</section>
</main>
<footer class="wrap footer-nav">
  <a href="#top">К началу ↑</a>
  <a href="{esc(nav_href)}">{esc(nav_label)}</a>
</footer>
<script>{report_controls()}
const byId=id=>document.getElementById(id);
{road_script()}
</script></body></html>"""
    if comparison:
        start = out.index('<section class="section" id="chart">')
        end = out.index('<section class="section" id="finish">')
        chart = out[start:end]
        out = out[:start] + out[end:]
        pos = out.index('<section class="section" id="route">')
        out = out[:pos] + chart + f'<section class="section"><div class="wrap">{comparison}</div></section>' + out[pos:]
    return checked_page(title, out)


def report_controls():
    return f"""(()=>{{
const byId=id=>document.getElementById(id);
document.querySelectorAll('.switch button[aria-controls]').forEach(btn=>btn.onclick=()=>{{
  const group=btn.parentElement.querySelectorAll('[aria-controls]');
  for(const item of group){{
    item.setAttribute('aria-pressed',String(item===btn));
    const el=byId(item.getAttribute('aria-controls'));
    if(el) el.hidden=item!==btn;
  }}
}});
document.querySelectorAll('.switch button[data-filter]').forEach(btn=>btn.onclick=()=>{{
  const group=btn.parentElement.querySelectorAll('[data-filter]');
  for(const item of group) item.setAttribute('aria-pressed',String(item===btn));
  const f=btn.dataset.filter;
  document.querySelectorAll('#req-table tbody tr').forEach(tr=>{{
    tr.hidden=(f!=='all' && tr.dataset.status!==f);
  }});
}});
document.querySelectorAll('[data-copy]').forEach(btn=>btn.onclick=async()=>{{
  const text=byId(btn.dataset.copy),status=btn.closest('.draft').querySelector('output');
  try{{await navigator.clipboard.writeText(text.innerText);status.textContent='Скопировано';}}
  catch{{window.getSelection().selectAllChildren(text);status.textContent='Текст выделен — скопируйте вручную';}}
}});
document.querySelectorAll('.switch button[data-paper]').forEach(btn=>btn.onclick=()=>{{
  const group=btn.parentElement.querySelectorAll('[data-paper]');
  const paper=byId('label-paper'),dim=byId('label-dim');
  if(!paper) return;
  const mode=btn.dataset.paper;
  if(mode==='full'){{
    const isFull=paper.classList.toggle('full');
    paper.querySelectorAll('img').forEach(img=>img.style.maxWidth=isFull?'none':'100%');
    btn.setAttribute('aria-pressed',String(isFull));
    btn.textContent=isFull?'Вписать целиком':'Размер 1:1';
    return;
  }}
  for(const item of group) if(item.dataset.paper!=='full') item.setAttribute('aria-pressed',String(item===btn));
  byId('img-horiz').hidden=mode!=='horizontal';
  byId('img-vert').hidden=mode!=='vertical';
  paper.scrollTo(0,0);
  if(dim) dim.textContent=mode==='vertical'
    ?'80 × 100 мм · 945 × 1181 px · 300 dpi (поворот 90° для печати)'
    :'100 × 80 мм · 1181 × 945 px · 300 dpi (для просмотра)';
}});
document.querySelectorAll('a[href^="#"]').forEach(a=>a.addEventListener('click',()=>{{
  const target=document.querySelector(a.getAttribute('href'));
  const fold=target&&target.closest('details');
  if(fold) fold.open=true;
}}));
}})();"""


def road_script():
    return f"""const map=document.querySelector('.map'),road=byId('road'),still=matchMedia('(prefers-reduced-motion: reduce)');
let lengthOfRoad=0;
function walk(){{
  const {{top,height}}=map.getBoundingClientRect();
  const progress=still.matches?0:Math.min(1,Math.max(0,(innerHeight*.82-top)/(innerHeight*.64+height)));
  const distance=progress*lengthOfRoad;
  const {{x,y}}=road.getPointAtLength(distance);
  const step=Math.sin(distance/7);
  byId('traveller').setAttribute('transform',`translate(${{x}} ${{y}})`);
  byId('hamster').setAttribute('transform',`translate(0 ${{-Math.abs(step)*3}})`);
  byId('paw1').setAttribute('cx',-10+step*5);
  byId('paw2').setAttribute('cx',11-step*5);
}}
function layoutRoad(){{
  const narrow=matchMedia('(max-width:850px)').matches;
  const w=map.clientWidth,h=map.clientHeight;
  let d='',prev;
  map.querySelectorAll('li').forEach((label,i)=>{{
    const odd=i%2;
    const x=w*(narrow?(odd?.22:.12):.08+.168*i);
    const y=h*(narrow?.1+.16*i:(odd?.32:.68));
    label.style.left=(narrow?w*.69:x)+'px';
    label.style.top=(narrow?y:y+(odd?-75:75))+'px';
    if(i===0) d=`M${{x}} ${{y}}`;
    else{{
      const mx=(prev.x+x)/2,my=(prev.y+y)/2;
      d+=narrow?` C${{prev.x}} ${{my}} ${{x}} ${{my}} ${{x}} ${{y}}`:` C${{mx}} ${{prev.y}} ${{mx}} ${{y}} ${{x}} ${{y}}`;
    }}
    prev={{x,y}};
  }});
  road.setAttribute('d',d);
  byId('dashes').setAttribute('d',d);
  lengthOfRoad=road.getTotalLength();
  walk();
}}
layoutRoad();
addEventListener('resize',layoutRoad);
still.addEventListener('change',walk);
addEventListener('scroll',walk,{{passive:true}});
"""


def checked_page(title, out):
    targets = set(re.findall(r'id="([^"]+)"', out))
    if "{{" in out or not set(re.findall(r'href="#([^"]+)"', out)) <= targets:
        raise ValueError(f"{title}: незаполненный шаблон или неверный якорь")
    return out


def build_label_svgs(requirements):
    by_obj = {}
    for r in requirements:
        by_obj.setdefault(r["object"], {})[r["field"]] = r
    kit_name = next((obj for obj in by_obj if obj.startswith("KIT-")), "KIT-ORBIT-731")
    kit = by_obj.get(kit_name, {})
    title_str = (kit.get("Название на лицевой стороне", {}).get("values") or [kit_name])[0]
    barcode_str = (kit.get("Штрихкод набора", {}).get("values") or ["SIM-K731"])[0]
    lines = []
    y = 76
    lines.append(f'<text x="48" y="{y}" font-size="25" fill="#962e24" font-weight="700">Не утверждено · {esc(title_str)}</text>')
    y += 32
    lines.append(f'<text x="48" y="{y}" font-size="17" fill="#333">Артикул: {esc(kit_name)}   Штрихкод набора: {esc(barcode_str)}</text>')
    y += 34
    for obj in sorted(o for o in by_obj if o.startswith("ORB-")):
        fields = by_obj[obj]
        title = (fields.get("Название компонента", {}).get("values") or [obj])[0]
        vol = (fields.get("Номинальный объём", {}).get("values") or [""])[0]
        inci = (fields.get("INCI", {}).get("values") or [""])[0]
        country = (fields.get("Страна изготовления", {}).get("values") or [""])[0]
        maker = (fields.get("Изготовитель", {}).get("values") or [""])[0]
        addr = (fields.get("Адрес изготовителя", {}).get("values") or [""])[0]
        code = (fields.get("Штрихкод компонента", {}).get("values") or [""])[0]
        head = f"{title}" + (f" {vol}" if vol else "") + f" ({obj})"
        lines.append(f'<text x="48" y="{y}" font-size="17" font-weight="700">{esc(head)}</text>')
        y += 22
        if inci:
            for row in textwrap.wrap(f"Состав: {inci}", width=108):
                lines.append(f'<text x="48" y="{y}" font-size="14.5" fill="#1a1a1a">{esc(row)}</text>')
                y += 19
        meta = ". ".join(x for x in (
            f"Изготовитель: {maker}" if maker else "",
            addr,
            f"Сделано в: {country}" if country else "",
            f"Код: {code}" if code else "",
        ) if x)
        if meta:
            for row in textwrap.wrap(meta, width=108):
                lines.append(f'<text x="48" y="{y}" font-size="13.5" fill="#333">{esc(row)}</text>')
                y += 18
        y += 12
    y = max(y + 8, 710)
    lines.append(f'<text x="48" y="{y}" font-size="14.5" fill="#222">Учебный черновик · маркировка шампуня требует сверки</text>')
    lines.append('<line x1="48" y1="775" x2="1133" y2="775" stroke="#0b0b0d" stroke-width="3"/>')
    lines.append('<text x="48" y="832" font-size="23" font-weight="700">Номер партии / Batch №: ____</text>')
    lines.append('<text x="48" y="886" font-size="23">Годен до / Best before:</text>')
    lines.append(
        '<g transform="translate(520,802)" fill="#0b0b0d">'
        '<path d="M0 0h34v12H12v28h20v12H12v28h22v12H0z"/>'
        '<path d="M46 0h34v92H68V52H58v40H46zm12 12v28h10V12z"/>'
        '<path d="M92 0h34v12h-22v68h22v12H92z"/>'
        '</g>'
    )
    bars = "".join(
        f'<rect x="{710 + i * 10}" y="794" width="{3 if i % 3 else 6}" height="104" fill="#0b0b0d"/>'
        for i in range(42)
    )
    lines.append(bars)
    lines.append(f'<text x="920" y="922" text-anchor="middle" font-size="18" font-weight="600">{esc(barcode_str)}</text>')
    inner = "\n".join(lines)
    horiz = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1181" height="945" viewBox="0 0 1181 945">'
        '<rect width="1181" height="945" fill="#ffffff"/>'
        '<g font-family="Inter, Arial, sans-serif" fill="#0b0b0d">'
        f"{inner}</g></svg>"
    )
    vert = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="945" height="1181" viewBox="0 0 945 1181">'
        '<rect width="945" height="1181" fill="#ffffff"/>'
        '<g transform="translate(0,1181) rotate(-90)" font-family="Inter, Arial, sans-serif" fill="#0b0b0d">'
        f"{inner}</g></svg>"
    )
    b64 = lambda s: "data:image/svg+xml;base64," + base64.b64encode(s.encode("utf-8")).decode("ascii")
    return kit_name, b64(horiz), b64(vert)


def build_training_label(requirements):
    kit_name, horiz_uri, vert_uri = build_label_svgs(requirements)
    return (
        '<div class="label-wrap" id="label-preview">'
        '<div class="label" style="margin-top:44px">Учебный макет · собран кодом из data/processed/requirements.json</div>'
        '<h3 style="font-size:clamp(26px,3vw,40px);margin:8px 0 12px;letter-spacing:-.03em">Вот что получилось</h3>'
        f'<p class="muted">Для {esc(kit_name)} я взяла подтверждённые состав набора, объёмы, страну изготовления масок и штрихкод коробки. '
        'В первую строку примерила название из каталога. Оно и остальные неподтверждённые данные нужны для оценки вёрстки. В печать макет пока не отдаю.</p>'
        '<div class="switch" role="group" aria-label="Режим просмотра этикетки">'
        '<button aria-pressed="true" data-paper="horizontal">Горизонтально</button>'
        '<button aria-pressed="false" data-paper="vertical">Вертикально</button>'
        '<button aria-pressed="false" data-paper="full">Размер 1:1</button>'
        '</div>'
        '<div class="paper" id="label-paper">'
        f'<img id="img-horiz" src="{horiz_uri}" alt="Учебная этикетка {esc(kit_name)} 100 × 80 мм" width="1181" height="945">'
        f'<img id="img-vert" src="{vert_uri}" alt="Учебная этикетка {esc(kit_name)} 80 × 100 мм" width="945" height="1181" hidden>'
        '</div>'
        '<p class="paper-note" id="label-dim">100 × 80 мм · 1181 × 945 px · 300 dpi (для просмотра)</p>'
        '</div>'
    )


def report_data():
    s, emails, requirements, v, review = [
        read_json(PROCESSED / f"{name}.json")
        for name in ("summary", "emails", "requirements", "verification", "review")]
    version = read_json(DATA / "reference/manifest.json")["version"]
    reference = read_json(DATA / "reference/expected.json")
    expected = {(r["object"], r["field"]): r for r in reference["requirements"]}
    mail = {m["mail_id"]: m for m in emails}
    if (len(mail) != s["unique_emails"] or len(requirements) != s["requirements_total"]
            or len(requirements) != v["extracted_total"] or sum(s["stages"].values()) != len(mail)):
        raise ValueError("Реестры data/processed не согласованы со сводкой")
    excerpts = {}

    def link(src):
        mid = src["mail_id"]
        record = mail[mid]
        key = (mid, src.get("attachment") or "текст письма", src["locator"], src["quote"])
        anchor = excerpts.setdefault(key, f"source-{len(excerpts) + 1}")
        return (f'<a href="#{anchor}">№{esc(mid)} · '
                f'<time style="white-space:nowrap">{esc(record["date"][:10])}</time></a>')

    conflicts = [r for r in requirements if r["status"] == "Есть расхождение"]
    questions = {(q["object"], q["field"]): q["open_question"] for q in read_json(PROCESSED / "questions.json")}
    kit = next(r for r in requirements if r["field"] == "Состав комплекта")
    title = next(r for r in conflicts if r["field"] == "Название на лицевой стороне")

    def body(mid, quote):
        return link(dict(mail_id=mid, locator="body", quote=quote))

    other = body(68, "SIM-M204 относится к KIT-MOSS-204 и в материалах ORBIT не используется.")
    role = body(4, "Финальный заголовок на лицевой стороне должен утвердить руководитель марки.")
    proposal = body(17, "Пока это редакторское предложение, решения руководителя марки нет.")
    repeat = body(41, "Ни один пока не утверждён.")
    catalog = link(next(src for src in title["sources"] if src["mail_id"] == 16))
    comparison = (
        '<h2>Что написать на коробке?</h2>'
        f'<p>Я отложила штрихкод Mossway: он относится к другой коробке ({other}). '
        f'В моём заказе {esc(kit["object"])} — шампунь, кондиционер и три маски ({link(kit["sources"][0])}).</p>'
        '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:24px;margin:24px 0">'
        f'<div>Каталог · {catalog}<h3>{esc(title["values"][0])}</h3></div>'
        f'<div>Предложение маркетинга · {proposal}<h3>{esc(title["values"][1])}</h3></div></div>'
        f'<p>Сначала я нашла учётное название, на следующий день получила идею для лицевой стороны. '
        f'Позже варианты прислали снова ({repeat}). Ни один заголовок не утвердили.</p>')
    content = ""
    if conflicts:
        content += '<p class="muted">Выберите спорное поле, чтобы увидеть черновик письма коллегам, оба варианта из переписки и вопрос для согласования.</p>'
        btns = "".join(
            f'<button aria-pressed="{"true" if i == 0 else "false"}" aria-controls="conflict-{i}">'
            f'{esc(r["object"])}: {esc(r["field"])}</button>'
            for i, r in enumerate(conflicts))
        content += f'<div class="switch" role="group" aria-label="Спорные поля">{btns}</div>'
        for i, r in enumerate(conflicts):
            vals_text = " / ".join(r["values"])
            if questions[r["object"], r["field"]] != r["open_question"]:
                raise ValueError("Вопрос не совпадает с реестром")
            if r is title:
                recipient = mail[17]
                if recipient["author_role"] != "brand_lead":
                    raise ValueError("Проверьте роль автора №17")
                why = f'За заголовок отвечает руководитель марки ({role}). Пишу автору {proposal} с ролью brand_lead.'
                q_text = f'Какой заголовок печатать на коробке {r["object"]}? Пришлите точную строку.'
                effect = 'Учебный пример: если руководитель марки утвердит второй вариант, заменю первую строку и приложу к ТЗ ответ. Пока решения нет.'
            else:
                recipient = mail[50]
                why = 'Прошу автора складской выборки №50 сверить данные. Кто утверждает маркировку, пока неизвестно.'
                q_text = f'Проверьте, пожалуйста, нужен ли код маркировки для шампуня {r["object"]}. Кто может подтвердить требование?'
                effect = 'После сверки добавлю источник. Поле «Код маркировки» закрою только после подтверждения ответственного.'
            address = recipient.get("from")
            to = (f'<div class="field"><div><small>Кому</small><span id="to-{i}">{esc(address)}</span></div>'
                  f'<button class="copy" data-copy="to-{i}">Скопировать адрес</button></div>' if address else '')
            subj = f'Уточнение по ТЗ: {r["object"]} — {r["field"]}'
            body = f'Здравствуйте!\n\nВ переписке по «{r["object"]}» для поля «{r["field"]}» встречаются разные значения: {vals_text}.\n\n{q_text}'
            src_links = " · ".join(map(link, r["sources"]))
            hidden = "" if i == 0 else " hidden"
            content += (
                f'<div class="letters" id="conflict-{i}"{hidden}>'
                f'<div class="draft"><div class="label">Черновик письма</div>{to}'
                f'<div class="field"><div><small>Тема</small><span id="subj-{i}"><b>{inline_text(subj)}</b></span></div>'
                f'<button class="copy" data-copy="subj-{i}">Скопировать тему</button></div>'
                f'<div class="bodytext" style="white-space:pre-line" id="body-{i}">{inline_text(body)}</div>'
                f'<button class="copy-main" data-copy="body-{i}">Скопировать письмо</button><output></output></div>'
                f'<div class="answer"><div class="label">Расхождение в источниках</div>'
                f'<p>{why}</p>'
                f'<div class="change"><div class="label">Что нужно для ТЗ</div>'
                f'<strong>{esc(effect)}</strong>'
                f'<p class="muted">Источники: {src_links}</p></div></div></div>'
            )

    rows_html = []
    sample = []
    for r in sorted(requirements, key=lambda x: (x["status"] != "Есть расхождение", not x["open_question"], x["object"], x["field"])):
        values = "<br>".join(map(inline_text, r["values"])) or "—"
        for prev in r.get("history", []):
            values += f'<br>Ранее: {esc(prev["value"])} · {link(prev["source"])}'
        links = "<br>".join(map(link, r["sources"]))
        if r.get("authority_mail_id") == reference["authority"]["mail_id"]:
            links += '<br><span style="white-space:nowrap">Полномочия:</span> ' + link(reference["authority"])
        st = r["status"]
        if r is kit or st == "Есть расхождение":
            sample.append(f'<tr><td>{inline_text(r["object"])} · {esc(prose(r["field"]))}</td><td style="white-space:nowrap">{esc(st)}</td><td>{links}</td></tr>')
        rows_html.append(
            f'<tr data-status="{esc(st)}">'
            f'<td><b>{inline_text(r["object"])}</b><br>{esc(prose(r["field"]))}</td>'
            f'<td>{values}</td><td style="white-space:nowrap">{esc(st)}</td><td>{links}</td><td>{inline_text(prose(r["open_question"] or "—"))}</td></tr>'
        )
    by_st = s["requirements_by_status"]
    content += (
        '<h3 style="margin-top:42px;font-size:24px">Три строки из моего ТЗ</h3>'
        '<div class="scroll" role="region" aria-label="Три строки из моего ТЗ" tabindex="0"><table style="width:100%"><thead><tr><th>Поле</th><th>Статус</th><th>Источник</th></tr></thead>'
        f'<tbody>{"".join(sample)}</tbody></table></div>'
        f'<details class="fold"><summary>Полный реестр · {len(rows_html)} поля</summary>'
        '<div class="switch" role="group" aria-label="Фильтр по статусу">'
        f'<button aria-pressed="false" data-filter="Есть расхождение">Есть расхождение ({by_st.get("Есть расхождение", 0)})</button>'
        f'<button aria-pressed="false" data-filter="Подтверждено">Подтверждено ({by_st.get("Подтверждено", 0)})</button>'
        f'<button aria-pressed="false" data-filter="Нет подтверждения">Нет подтверждения ({by_st.get("Нет подтверждения", 0)})</button>'
        f'<button aria-pressed="true" data-filter="all">Все поля ({len(rows_html)})</button>'
        '</div>'
        '<div class="scroll" id="req-table" role="region" aria-label="Реестр полей ТЗ" tabindex="0">'
        '<table><thead><tr><th>Объект / поле</th><th>Варианты</th><th>Статус</th><th>Источники</th><th>Что спросить</th></tr></thead>'
        f'<tbody>{"".join(rows_html)}</tbody></table></div>'
    )
    content += "</details>" + build_training_label(requirements)
    content += '<details class="fold"><summary>Сверка с эталоном и коллизии Message-ID</summary>'
    for key, label in [("missing", "Пропуски"), ("extra", "Лишние поля"),
                       ("status_mismatches", "Статус"), ("value_mismatches", "Значения"),
                       ("source_mismatches", "Неполные источники")]:
        content += f"<p><b>{label}: {len(v[key])}</b></p>"
        for item in v[key]:
            pair = item["object"], item["field"]
            sources = item.get("missing_sources")
            if sources is None:
                sources = [src for val in expected.get(pair, {}).get("values", []) for src in val["sources"]]
            detail = []
            for prefix, name in [("expected", "Эталон"), ("actual", "Получено")]:
                vals = [item.get(prefix + "_status"), *item.get(prefix + "_values", [])]
                if any(x is not None for x in vals):
                    detail.append(name + ": " + ", ".join(esc(x) for x in vals if x is not None))
            content += (f'<p>{esc(" / ".join(pair))} · {"; ".join(detail)} '
                        f'{esc(item.get("reason", ""))} {" · ".join(map(link, sources))}</p>')
    if review:
        content += "<h3>Проверить привязку к заказу вручную</h3>"
        for item in review:
            content += f'<p>{esc(item["field"])} · {link(item)} · {esc(item["reason"])}</p>'
    content += "<h3>Проверка совпадающих Message-ID</h3>"
    for decision in v["reviewed_collisions"]:
        content += (f'<p>{" · ".join(map(link, decision["sources"]))}. '
                    f'{inline_text(prose(decision["reason"]))} Обе отправки учтены.</p>')
    content += "</details>"
    content += f'<details class="fold"><summary>Выдержки из учебной переписки ({len(excerpts)})</summary>'
    for (mid, attachment, locator, quote), anchor in excerpts.items():
        m = mail[mid]
        content += (f'<p id="{anchor}"><b>№{esc(mid)} · <time style="white-space:nowrap">{esc(m["date"])}</time> · {inline_text(m["subject"])}</b>'
                    f'<br>{esc(m["file"])} · {esc(attachment)} · {esc(locator)}<br>«{inline_text(quote)}»</p>')
    content += "</details>"
    strip = '<div aria-hidden="true" style="display:flex;height:12px;margin:20px 0">' + ''.join(
        f'<span style="flex:{by_st[key]};background:{color}"></span>' for key, color in
        [("Подтверждено", "#619b48"), ("Нет подтверждения", "#aaa5bd"), ("Есть расхождение", "#ec6849")]) + '</div>'

    def breakdown(counts):
        return "; ".join(f"{esc(k)}: {n}" for k, n in counts.items())

    collisions = "; ".join(", ".join(c["files"]) for c in s["message_id_conflicts"])
    share = str(s["emails_with_attachments_pct"]).replace(".", ",") + "%" if mail else "нет данных"
    return dict(
        top_label="01 / 02 · Погружение в переписку",
        nav_link=("harness.html", "Как я работала с агентом →"),
        cover_label="Дневник дизайнера · учебный проект",
        title=f'Вместо ТЗ —\n{s["eml_files_total"]} письма',
        quote_label="Что выяснилось",
        conclusion=f'Я могу собрать черновик этикетки. Из {len(rows_html)} полей ТЗ подтверждены {by_st.get("Подтверждено", 0)}, '
                   f'по {by_st.get("Есть расхождение", 0)} версии расходятся, ещё по {by_st.get("Нет подтверждения", 0)} нет подтверждения.',
        cover_notes=[
            'Я впервые делаю этикетку для набора. В одной таблице два комплекта. Боюсь взять штрихкод от чужой коробки.',
            'Что уже можно перенести в макет?',
        ],
        dates=[m["date"] for m in emails],
        source="data/raw/ · вымышленные письма",
        cover_art=cover_svg_envelopes(s["eml_files_total"]),
        story_left_label="Мой первый шаг",
        story_title="Я попросила CLI-агента разобрать почту",
        story_text="Мне поручили сделать этикетку KIT-ORBIT-731. В первой же выгрузке я увидела два набора. Чтобы не взять чужой штрихкод, я попросила агента проверить артикулы в письмах и вложениях.",
        comparison=comparison, strip=strip,
        story_right_label="Мой запрос · пересказ",
        story_prompt="Разберись, пожалуйста, что мне поручили. Отдели мой набор от прошлых проектов и покажи с нуля, где коллеги уже договорились, где есть расхождения, а что мне ещё нужно спросить?",
        story_sub="Собери всё в один проверяемый отчёт со ссылками на письма, чтобы я могла начать работу без чтения каждой цепочки целиком.",
        fork_label="Разбор переписки",
        fork_title=f'Что я нашла в {s["eml_files_total"]} файлах переписки?',
        kpis=[
            ("Уникальные письма", len(mail), f'из {s["eml_files_total"]} файлов'),
            ("Письма с вложениями", share, f'{s["emails_with_attachments"]} из {len(mail)} писем. Вложений: {s["attachment_parts"]}, уникальных: {s["unique_attachments"]}'),
            ("Поля ТЗ", len(rows_html), f'Подтверждено: {by_st.get("Подтверждено", 0)}'),
            ("Открытых вопросов", s["open_questions_total"], f'Расхождений: {by_st.get("Есть расхождение", 0)}'),
        ],
        strip_items=[
            ("Мой заказ", "KIT-ORBIT-731",
             f'К веткам и упоминаниям KIT-ORBIT-731 отнесено {s["groups"]["Текущий набор"]} письма '
             '(по артикулу, названию набора или связи ответов). Сюда входят письма 006, 045 и 047 '
             'с оговоркой: их параметры неприменимы к этикетке.'),
            ("Другой набор", "KIT-MOSS-204", f'Писем о другом наборе: {s["groups"]["Другой набор"]}. Его штрихкод не беру.'),
            ("Остальная почта", "Без привязки", f'В группе «Прочее» {s["groups"]["Прочее"]} писем. Они не подтверждают поля ТЗ.'),
        ],
        rail_label="Три статуса требований",
        rail_title="Где уже договорились, а что уточнить?",
        rail_items=[
            (f'{by_st.get("Подтверждено", 0)} полей', "Подтверждено", "Ответственный явно утвердил значение или версию документа для нужного объекта."),
            (f'{by_st.get("Нет подтверждения", 0)} полей', "Нет подтверждения", "Предложение без ответа или неизвестные полномочия — требуется фиксация до печати."),
            (f'{by_st.get("Есть расхождение", 0)} поля', "Есть расхождение", "В переписке и вложениях указаны разные значения — подготовлены черновики писем ниже."),
        ],
        journey_title="Как мы шли от писем к ТЗ",
        journey_steps=["Получить задачу", "Разобрать письма", "Найти расхождения",
                       "Задать вопросы", "Сверить ответы", "Обновить ТЗ"],
        chart_title=f'Уникальные письма по этапам · всего {len(mail)} (по ключевым словам темы и нового текста)',
        counts=s["stages"],
        main_heading="Что спросить и у кого?",
        main_content=content,
        finish_label="Сверка с контрольным эталоном",
        finish_value=f'{v["exact_matches_count"]} / {v["reference_total"]}',
        finish_text=f'Полей ТЗ совпало с контрольным ключом. Пропуски: {len(v["missing"])}, лишние поля: {len(v["extra"])}, ошибки статуса: {len(v["status_mismatches"])}. '
                    "Правила дорабатывались с известным эталоном, поэтому число проверяет корректность логики на учебном наборе.",
        method=[
            f'Снимок от {esc(read_json(DATA / "reference/manifest.json")["snapshot_date"])}. '
            'scripts/analyze_training.py получает в отдельной папке только data/raw/.',
            f'Байтовые дубли по SHA-256: {len(s["byte_duplicates"])}. Без Message-ID: '
            f'{esc(", ".join(s["missing_message_id"]) or "нет")}. Коллизии Message-ID: '
            f'{len(s["message_id_conflicts"])} ({esc(collisions or "нет")}).',
            f'В исходных EML вложений: {read_json(DATA / "reference/manifest.json")["counts"]["attachment_parts"]}. '
            f'После исключения повторных писем осталось {s["attachment_parts"]} вложений. Уникальных файлов: {s["unique_attachments"]}.',
            f'Группы писем: {breakdown(s["groups"])}. Статусы полей: {breakdown(by_st)}.',
            "scripts/verify_training.py сверяет объект, поле, статус и значения с data/reference/expected.json.",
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
    s = read_json(DATA / "processed/summary.json")
    duplicates = ", ".join(f'{d["file"]} и {d["duplicate_of"]}' for d in s["byte_duplicates"])
    review_scope = (
        "17.12 до сбора данных одобрен DEMO-47. "
        "18.12 после анализа методика локального повторения корпуса 1.2.0 получила контрольный APPROVED."
    )
    roles = Counter(a["role"] for a in actions)
    self_references = sum(a["evidence"] == "data/actions.csv" for a in actions)
    dates = [a["date"] for a in actions]
    tools = [
        ("OpenCode", "CLI-агент", "Сессия дизайнера", "Ведёт работу по плану", "Собрать ТЗ",
         "В рамках поручения", "data/actions.csv"),
        ("GPT-6.3 Astra", "Модель", "Финальная сессия OpenCode", "Помогает подготовить сборку",
          "Финальный этап", "Через агента", "data/actions.csv · data/README.md"),
        ("AGENTS.md", "Правила", "AGENTS.md", "Разделяют рабочие и учебные входы", "Защита оригиналов",
         "Не выдают прав", "Изоляция в scripts/build.py"),
        ("plan-reviewer", "Субагент", ".opencode/agents/plan-reviewer.md", "Проверяет план",
         review_scope, "Чтение *.md и .gitignore; webfetch только к https://www.rfc-editor.org/rfc/*; "
         "вызов skill. Без записи и доступа к data/raw/*.eml и *.json.", "PLAN_REVIEW.md"),
        ("cosiera-html", "Скилл", ".opencode/skills/cosiera-html/SKILL.md", "Задаёт журнальный стиль и Inter",
         "Оформление отчётов", "Чтение токенов и шрифта", "reports/"),
        ("Python", "Скрипты", "scripts/build.py", "Разбирает письма и проверяет результат",
         "Воспроизводимый расчёт", "Чтение входов, запись реестров и HTML", "data/processed/verification.json"),
    ]
    for action in actions:
        if action["tool"] == "Basic Memory MCP":
            tools.append((action["tool"], "MCP", "Вне проекта", action["action"], "Подготовка по курсу",
                          "Чтение конспектов вне сборки", action["evidence"]))
        elif action["tool"] == "Субагенты general":
            tools.append((action["tool"], "Субагенты", "Сессия OpenCode", action["action"],
                          action["result"], "В пределах поручений", action["evidence"]))

    content = table(["Инструмент и тип", "Файл или среда", "Назначение", "Права", "Применение и источник"],
                    [[f"<b>{inline_text(name)}</b><br>{esc(kind)}", inline_text(src), inline_text(prose(task)), esc(prose(access)),
                      f"{inline_text(prose(use))}<br>{inline_text(prose(proof))}"] for name, kind, src, task, use, access, proof in tools])
    n = len(actions)
    noun = "записей" if 11 <= n % 100 <= 14 else {1:"запись", 2:"записи", 3:"записи", 4:"записи"}.get(n % 10, "записей")
    content += f'<details class="fold"><summary>Журнал · {n} {noun}</summary>'
    rows = []
    for a in actions:
        path = (ROOT / a["evidence"]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError(f"Нет подтверждения действия: {path}")
        rows.append([f'<time style="white-space:nowrap">{esc(a["date"])}</time>',
                     *(inline_text(prose(a[k])) for k in COLUMNS[1:-1]),
                     f'<a href="../{esc(a["evidence"])}">{inline_text(a["evidence"])}</a>'])
    content += table(["Дата", "Действие", "Роль", "Инструмент", "Результат", "Источник"], rows)
    content += "</details>"

    return dict(
        top_label="02 / 02 · Работа с агентом",
        nav_link=("report.html", "Аналитический отчёт →"),
        cover_label="Дневник дизайнера / Harness · от переписки к этикетке",
        title="Как я работала с ИИ-агентом",
        quote_label="Моё условие",
        conclusion="Для каждого поля ТЗ я попросила указать источник. Если версии расходятся, мне нужны обе и вопрос для согласования.",
        cover_notes=[
            "Мне впервые поручили сделать этикетку. Вместо ТЗ прислали переписку о разных наборах.",
            "Я поручила агенту разделить письма по артикулам и найти, что уже согласовано.",
        ],
        dates=dates,
        source="data/actions.csv · PLAN_REVIEW.md · AGENTS.md · .opencode/",
        cover_art=cover_svg_harness(),
        story_left_label="Как строилась работа",
        story_title="Почему файлов больше, чем писем?",
        story_text="При проверке плана субагент заметил, что дубли можно посчитать по-разному. По замечанию R2 мы уточнили правило: если файлы совпадают байт в байт, учитываем письмо один раз.",
        story_right_label="Принцип проверки",
        story_prompt=f"Я сверила список повторов в summary.json. Совпадающие файлы: {duplicates or 'нет'}.",
        story_sub="Скрипт сравнивает контрольные суммы SHA-256. Так одно письмо и его вложение не попадают в расчёт дважды.",
        fork_label="Проверка расчёта",
        fork_title="Какие письма вошли в разбор?",
        kpis=[
            ("Файлы EML", s["eml_files_total"], "в учебной выгрузке"),
            ("Повторы", len(s["byte_duplicates"]), "исключены из подсчёта"),
            ("Уникальные письма", s["unique_emails"], "основа для анализа"),
        ],
        strip_items=[
            ("Правила", "AGENTS.md", "Разделяют рабочие и учебные входы, запрещают править HTML вручную и коммитить секреты."),
            ("Проверка плана", "plan-reviewer", review_scope),
            ("Оформление", "cosiera-html", "Журнальный стиль, встроенный шрифт Inter и единая пересборка через scripts/build.py."),
        ],
        rail_label="Границы автоматизации",
        rail_title="Что делает агент, а что остаётся за дизайнером?",
        rail_items=[
            ("Источники", "Агент", "Нашёл два варианта заголовка в письмах № 16 и № 17. В письме № 41 нет окончательного выбора."),
            ("Решение", "Я", "По письму № 4 я проверила, кто утверждает текст. Оставила заголовок открытым и подготовила вопрос: какой вариант ставить на этикетку?"),
            ("Сверка", "Python", "Скрипт сначала собирает реестр из писем, затем сравнивает значения и статусы с учебным ключом."),
        ],
        journey_title="Как устроена работа с агентом",
        journey_steps=["Я ставлю задачу", "OpenCode и GPT-6.3 Astra", "Правила, субагент, скиллы и MCP",
                       "Код на Python", "Письма и реестры", "ТЗ и вопросы"],
        chart_title=f"Записи журнала по ролям · всего {n}",
        counts=roles,
        main_heading="Настройки, права и журнал действий",
        main_content=content,
        finish_label="Что я поняла",
        finish_value="Где источник?",
        finish_text="Теперь я начинаю проверку со спорного поля. Открываю оба письма и смотрю, кто вправе утвердить текст. Совпадение с учебным ключом не показывает, справится ли другой дизайнер с новой перепиской.",
        method=[
            "Период — от первой до последней даты в data/actions.csv. Каждая строка учитывается один раз по роли.",
            'Для пересборки: <code>python -X utf8 scripts/build.py</code>. <a href="../PLAN_REVIEW.md">Замечание R2</a> · <a href="../data/processed/summary.json">Повторы</a> · <a href="report.html">Поля ТЗ с источниками</a>.',
        ],
        limits=[
            "Журнал включает разработку двух оформлений до разделения комплектов. Он не измеряет время и не является полной записью вызовов. Модель указана только для финального этапа.",
            f"Самоссылки на data/actions.csv: {self_references}. Эти строки фиксируют запись в журнале, "
            "но не дают отдельного артефакта вызова.",
            "Внешние инструменты сессии: Basic Memory MCP, локальный Playwright, глобальные скиллы humanizer и editorial-design, "
            "а также скилл оформления html-report из исторических строк до разделения комплектов. "
            "Они не входят в .opencode/ этой версии и не нужны для scripts/build.py. Проектного opencode.json нет.",
        ],
    )


def inline_text(text):
    """Сохраняем дефисы и пробелы в копируемых значениях."""
    return re.sub(r'\.opencode/[\w./-]+|\b[A-Za-z0-9]+(?:[-–][A-Za-z0-9]+)+(?:\.\d+)?\b',
                  r'<span style="white-space:nowrap">\g<0></span>', esc(text))


def prose(text):
    """Связываем короткие слова только в редакторском тексте."""
    return re.sub(r"\b(а|и|в|во|к|ко|с|о|об|у|на|по|от|до|из|за|не|для|со|но|под|№) (?=\S)",
                  r"\1 ", text, flags=re.I)


def main():
    try:
        for name in ("AGENTS.md", "PLAN_REVIEW.md", ".opencode/agents/plan-reviewer.md",
                     ".opencode/skills/cosiera-html/SKILL.md",
                     ".opencode/skills/cosiera-html/tokens.css", ".opencode/skills/cosiera-html/Inter-variable.ttf",
                     ".opencode/skills/cosiera-html/OFL.txt", "scripts/verify_training.py",
                     "scripts/check_training.py", "scripts/generate_training.py", "data/reference/expected.json",
                     "data/reference/manifest.json", "data/reference/scenario.json"):
            if not (ROOT / name).is_file():
                raise FileNotFoundError(ROOT / name)
        style_block = load_cosiera_style()
        actions = read_actions()
        analyze()
        for name, data in (("report.html", report_data()), ("harness.html", harness_data(actions))):
            for key in ("conclusion", "story_title", "story_text", "story_prompt", "story_sub",
                        "fork_title", "rail_title", "journey_title", "chart_title", "main_heading", "finish_text"):
                data[key] = prose(data[key])
            for key in ("cover_notes", "limits", "journey_steps"):
                data[key] = list(map(prose, data[key]))
            for key in ("rail_items", "strip_items", "kpis"):
                data[key] = [(tag, label, prose(note)) for tag, label, note in data[key]]
            page = render_journal(style_block, **data)
            target = ROOT / 'reports' / name
            target.parent.mkdir(exist_ok=True)
            target.write_text(page, encoding='utf-8', newline='\n')
            print(f'OK: reports/{name}')
    except (OSError, ValueError, csv.Error, LookupError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"Ошибка сборки: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
