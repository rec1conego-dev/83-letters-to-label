"""Rule-based analyzer for the synthetic training corpus in data/raw/.

Reads ONLY data/raw/*.eml. Never reads data/reference/ or local working folders.
Outputs structured registries to data/processed/.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RAW = ROOT / "data" / "raw"
DEFAULT_OUT = ROOT / "data" / "processed"

TARGET_TOKENS = (
    "KIT-ORBIT-731",
    "ORB-SH-11",
    "ORB-CD-12",
    "ORB-MK-21",
    "ORB-MK-22",
    "ORB-MK-23",
    "MARELIAX",
    "ORBIT-731",
)
OTHER_SET_HINTS = (
    "SOLARIS",
    "LUNAR",
    "VELVET",
    "NORDIC",
    "KIT-SOL",
    "KIT-LUN",
    "KIT-VEL",
    "другой набор",
    "другого набора",
    "другой заказ",
    "other order",
)

ROLE_HINTS = {
    "brand": "brand_lead",
    "marketing": "marketing",
    "print": "print_tech",
    "prepress": "print_tech",
    "design": "designer",
    "warehouse": "warehouse",
    "stock": "warehouse",
    "qa": "qa_compliance",
    "quality": "qa_compliance",
    "legal": "qa_compliance",
}


def strip_quotes(text: str) -> str:
    lines = []
    for line in text.replace("\r\n", "\n").splitlines():
        s = line.strip()
        if s.startswith(">"):
            continue
        if re.match(r"^(On .+ wrote:|-----Original Message-----|От:|From:)", s):
            break
        lines.append(line)
    return "\n".join(lines).strip()


def infer_role(sender: str) -> str:
    low = sender.lower()
    for key, role in ROLE_HINTS.items():
        if key in low:
            return role
    return "не установлена"


def extract_attachments(msg) -> list[dict]:
    items = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        disp = (part.get_content_disposition() or "").lower()
        filename = part.get_filename()
        cid = part.get("Content-ID")
        if disp == "inline" or cid:
            continue
        if disp != "attachment" and not filename:
            continue
        payload = part.get_payload(decode=True) or b""
        sha = hashlib.sha256(payload).hexdigest()
        items.append(
            {
                "filename": filename or "unnamed.bin",
                "content_type": part.get_content_type(),
                "size_bytes": len(payload),
                "sha256": sha,
                "text": payload.decode("utf-8", errors="replace")
                if part.get_content_maintype() == "text" or (filename or "").endswith((".txt", ".csv"))
                else "",
            }
        )
    return items


def classify_stage(new_text: str, subject: str) -> str:
    blob = f"{subject}\n{new_text}".lower()
    if any(w in blob for w in ("отпечаток", "цветопроб", "печать тиража", "скан штрихкода на образце", "проверка отпечатка")):
        return "Проверка отпечатка"
    if any(w in blob for w in ("макет", "верстк", "вёрстк", "psd", "figma", "шрифт", "перенос")):
        return "Обсуждение макета"
    if any(w in blob for w in ("подтверждаю", "утверждаю", "уточн", "штрихкод", "страна", "состав", "артикул", "размер", "материал", "маркировк", "этикетк")):
        return "Уточнение ТЗ"
    if any(w in blob for w in ("поруч", "новая задача", "нужно разработать", "старт проекта", "бриф")):
        return "Постановка задачи"
    return "Прочее"


def detect_group_direct(new_text: str, subject: str, attachments: list[dict]) -> tuple[str | None, str]:
    blob = f"{subject}\n{new_text}\n" + "\n".join(a["filename"] + "\n" + a["text"] for a in attachments)
    upper = blob.upper().replace("NOT APPLICABLE TO KIT-ORBIT-731", "")
    if "KIT-MOSS-" in upper and "KIT-ORBIT-" not in upper and "ORB-" not in upper:
        return "Другой набор", "Артикул MOSS; параметры не применяются к ORBIT"
    has_target = any(tok in upper for tok in TARGET_TOKENS) or re.search(r"\bORBIT\b", upper)
    if has_target:
        return "Текущий набор", "упоминание артикула или названия текущего набора"
    low = blob.lower()
    if any(h.lower() in low for h in OTHER_SET_HINTS):
        return "Другой набор", "упоминание другого набора/заказа"
    return None, ""


def extract_requirements(unique_emails: list[dict]) -> list[dict]:
    """Extract candidate requirements from target-set emails and attachments."""
    target_emails = [e for e in unique_emails if e["group"] == "Текущий набор"]
    authorities = {e["mail_id"]: e.get("authority_mail_id") for e in target_emails}
    pending = defaultdict(list)
    candidates: dict[tuple[str, str], list[dict]] = defaultdict(list)

    for e in target_emails:
        mid = e["mail_id"]
        text = e["new_text"]
        role = e["author_role"]
        scope = e.get("authority_scope", "")

        # 1. Body patterns
        for line in text.splitlines():
            s = line.strip()
            if not s:
                continue
            for pattern, obj, field in (
                (r"нужны согласованные ширина", "KIT-ORBIT-731", "Ширина основной этикетки"),
                (r"нужны .*высота наклейки", "KIT-ORBIT-731", "Высота основной этикетки"),
                (r"принтер .*не назначили", "Основная этикетка", "Принтер"),
                (r"подскажите\b.*формат исходника", "Основная этикетка", "Формат исходника"),
                (r"нужны .*носитель", "Основная этикетка", "Материал и клеевой слой"),
                (r"тираж этикеток .*не рассчитан|не равно тиражу основной наклейки", "Основная этикетка", "Тираж"),
                (r"печатать ли .*перечни на общей коробке|не утверждаю .*составов на общей коробке",
                 "KIT-ORBIT-731", "Размещение INCI на общей этикетке"),
            ):
                if re.search(pattern, s, re.I):
                    pending[obj, field].append({"mail_id": mid, "locator": "body", "quote": s})
            if "замера короба" in s.lower() and "у печати нет" in s.lower():
                for key in (("KIT-ORBIT-731", "Ширина основной этикетки"),
                            ("Основная этикетка", "Материал и клеевой слой")):
                    if key in pending:
                        pending[key].append({"mail_id": mid, "locator": "body", "quote": s})
            is_confirmed = role == "product_owner" and bool(re.match(
                r"(?:Отдельно )?(?:подтверждаю|утверждаю)\b", s, re.I))
            components = re.findall(r"\bORB-[A-Z]+-\d+\b", s)
            if "KIT-ORBIT-731" in s and len(components) > 1:
                candidates[("KIT-ORBIT-731", "Состав комплекта")].append(
                    {
                        "value": "; ".join(components),
                        "confirmed": is_confirmed and "состав набора" in scope,
                        "authority_role": role,
                        "source": {"mail_id": mid, "locator": "body", "quote": s},
                    }
                )
            m_bar = re.search(r"\b(SIM-[A-Z0-9]+)\b", s)
            if m_bar and "KIT-ORBIT-731" in s:
                candidates[("KIT-ORBIT-731", "Штрихкод набора")].append(
                    {
                        "value": m_bar.group(1),
                        "confirmed": is_confirmed and "штрихкод набора" in scope,
                        "authority_role": role,
                        "source": {"mail_id": mid, "locator": "body", "quote": s},
                    }
                )
            for clause in s.split(";"):
                volume = re.search(r"—\s*(?:по\s+)?(\d+(?:[.,]\d+)?\s*ml)\b", clause)
                if volume:
                    for sku in re.findall(r"\bORB-[A-Z]+-\d+\b", clause):
                        candidates[(sku, "Номинальный объём")].append({
                            "value": volume[1],
                            "confirmed": "номинальные объёмы" in scope and bool(re.search(
                                r"(?:^|[.!?]\s+)(?:Отдельно )?подтверждаю номинальные объёмы", s, re.I)),
                            "source": {"mail_id": mid, "locator": "body", "quote": s},
                        })
            m_name = re.search(r"учётное название комплекта:\s*[«\"]([^»\"]+)[»\"]", s, re.IGNORECASE)
            if m_name:
                candidates[("KIT-ORBIT-731", "Название на лицевой стороне")].append(
                    {
                        "value": m_name.group(1).strip(),
                        "confirmed": False,
                        "authority_role": role,
                        "source": {"mail_id": mid, "locator": "body", "quote": s},
                    }
                )
            if "итали" in s.lower() and any(m in s for m in ("ORB-MK-21", "ORB-MK-22", "ORB-MK-23", "масок", "маски")):
                for sku in ("ORB-MK-21", "ORB-MK-22", "ORB-MK-23"):
                    if sku in s or "всех трёх масок" in s.lower() or "трёх масок" in s.lower():
                        candidates[(sku, "Страна изготовления")].append(
                            {
                                "value": "Италия",
                                "confirmed": is_confirmed and "страну происхождения" in scope,
                                "authority_role": role,
                                "source": {"mail_id": mid, "locator": "body", "quote": s},
                            }
                        )

        # 2. Attachment patterns (CSV and TXT)
        for att in e["attachments"]:
            fname = att["filename"]
            sha = att["sha256"]
            content = att["text"]
            if fname.endswith(".csv"):
                rows = list(csv.reader(content.splitlines()))
                if len(rows) < 2:
                    continue
                header = [h.strip() for h in rows[0]]
                for idx, row in enumerate(rows[1:], start=2):
                    if len(row) != len(header):
                        continue
                    rec = dict(zip(header, [c.strip() for c in row]))
                    if rec.get("kit") == "KIT-ORBIT-731" and rec.get("material_code") == "not entered":
                        pending["Короб", "Код материала"].append({
                            "mail_id": mid, "attachment": fname, "attachment_sha256": sha,
                            "locator": f"CSV row {idx} column material_code", "quote": rec["material_code"]})
                    sku = rec.get("object") or rec.get("sku") or rec.get("code") or rec.get("component")
                    if sku not in ("KIT-ORBIT-731", "ORB-SH-11", "ORB-CD-12", "ORB-MK-21", "ORB-MK-22", "ORB-MK-23"):
                        continue
                    if sku != "KIT-ORBIT-731":
                        for col, field in (("printed_name", "Название компонента"),
                                           ("name", "Название компонента"), ("barcode", "Штрихкод компонента"),
                                           ("manufacturer", "Изготовитель"), ("address", "Адрес изготовителя"),
                                           ("ingredients", "INCI"), ("origin", "Страна изготовления")):
                            if rec.get(col):
                                candidates[(sku, field)].append({
                                    "value": rec[col], "confirmed": False,
                                    "source": {"mail_id": mid, "attachment": fname, "attachment_sha256": sha,
                                               "locator": f"CSV row {idx} column {col}", "quote": rec[col]},
                                })
                    if "cm" in rec and rec["cm"]:
                        candidates[(sku, "Код маркировки")].append(
                            {
                                "value": rec["cm"],
                                "confirmed": False,
                                "authority_role": role,
                                "source": {
                                    "mail_id": mid,
                                    "attachment": fname,
                                    "attachment_sha256": sha,
                                    "locator": f"CSV row {idx} column cm",
                                    "quote": rec["cm"],
                                },
                            }
                        )
                    if "scan_result" in rec and rec["scan_result"]:
                        candidates[(sku, "Код маркировки")].append(
                            {
                                "value": rec["scan_result"],
                                "confirmed": False,
                                "authority_role": role,
                                "source": {
                                    "mail_id": mid,
                                    "attachment": fname,
                                    "attachment_sha256": sha,
                                    "locator": f"CSV row {idx} column scan_result",
                                    "quote": rec["scan_result"],
                                },
                            }
                        )
                    if "country" in rec and rec["country"]:
                        candidates[(sku, "Страна изготовления")].append(
                            {
                                "value": rec["country"],
                                "confirmed": False,
                                "authority_role": role,
                                "source": {
                                    "mail_id": mid,
                                    "attachment": fname,
                                    "attachment_sha256": sha,
                                    "locator": f"CSV row {idx} column country",
                                    "quote": rec["country"],
                                },
                            }
                        )
                    if "volume" in rec and rec["volume"]:
                        candidates[(sku, "Номинальный объём")].append(
                            {
                                "value": rec["volume"],
                                "confirmed": False,
                                "authority_role": role,
                                "source": {
                                    "mail_id": mid,
                                    "attachment": fname,
                                    "attachment_sha256": sha,
                                    "locator": f"CSV row {idx} column volume",
                                    "quote": rec["volume"],
                                },
                            }
                        )
            elif fname.endswith(".txt"):
                pieces = re.split(r"(?m)^\[([^\]]+)\]\s*$", content)
                for i in range(1, len(pieces) - 1, 2):
                    sec = pieces[i].strip()
                    sec_body = pieces[i + 1].strip()
                    if sec == "other order" and "not applicable" not in sec_body and "stock up to" in sec_body:
                        pending["KIT-ORBIT-731", "Ширина основной этикетки"].append({
                            "mail_id": mid, "attachment": fname, "attachment_sha256": sha,
                            "locator": f"section [{sec}]", "quote": sec_body})
                    if sec == "shared variable-data request" and "lot code" in sec_body:
                        candidates[("Переменные данные", "Применимость шаблона к ORBIT")].append({
                            "value": "общий шаблон партии", "confirmed": False,
                            "source": {"mail_id": mid, "attachment": fname, "attachment_sha256": sha,
                                       "locator": f"section [{sec}]", "quote": sec_body}})
                    if sec == "marketing" and sec_body:
                        first_line = sec_body.splitlines()[0].strip()
                        candidates[("KIT-ORBIT-731", "Название на лицевой стороне")].append(
                            {
                                "value": first_line,
                                "confirmed": False,
                                "authority_role": role,
                                "source": {
                                    "mail_id": mid,
                                    "attachment": fname,
                                    "attachment_sha256": sha,
                                    "locator": f"section [{sec}]",
                                    "quote": first_line,
                                },
                            }
                        )

    requirements = []
    for (obj, field), entries in sorted(candidates.items()):
        confirmed_entries = [x for x in entries if x["confirmed"]]
        unique_vals = []
        seen_vals = set()
        for x in entries:
            v = x["value"]
            if v not in seen_vals:
                seen_vals.add(v)
                unique_vals.append(x)

        if confirmed_entries:
            chosen = confirmed_entries[-1]
            status = "Подтверждено"
            values = [chosen["value"]]
            sources = [chosen["source"]]
            open_q = None
        elif len(unique_vals) > 1:
            status = "Есть расхождение"
            values = [x["value"] for x in unique_vals]
            sources = [x["source"] for x in entries]
            open_q = f"Какое значение утвердить для «{obj} / {field}»: {' или '.join(values)}?"
        else:
            status = "Нет подтверждения"
            values = [unique_vals[0]["value"]]
            sources = [x["source"] for x in entries]
            open_q = f"Требуется подтверждение для «{obj} / {field}»."

        requirements.append(
            {
                "object": obj,
                "field": field,
                "status": status,
                "values": values,
                "sources": sources,
                "authority_mail_id": authorities[chosen["source"]["mail_id"]] if confirmed_entries else None,
                "history": [x for x in unique_vals if confirmed_entries and x["value"] not in values],
                "open_question": open_q,
            }
        )
    for (obj, field), sources in pending.items():
        if (obj, field) not in candidates:
            question = {"Тираж": "Сколько наклеек печатать с учётом пробы и запаса?",
                        "Размещение INCI на общей этикетке": "Печатать полные составы на коробке или сослаться на упаковки?"}
            requirements.append({"object": obj, "field": field, "values": [], "sources": sources,
                                 "status": "Нет подтверждения",
                                 "open_question": question.get(field, f"Уточните поле «{field}» для объекта «{obj}».")})
    return requirements


def shared_details(emails):
    """Provide an optional family view without replacing individual component fields."""
    families = defaultdict(lambda: defaultdict(list))
    for mail in emails:
        if mail["group"] != "Текущий набор":
            continue
        for att in mail["attachments"]:
            if not att["filename"].lower().endswith(".csv"):
                continue
            reader = csv.DictReader(att["text"].splitlines())
            if not {"component", "manufacturer", "address"} <= set(reader.fieldnames or []):
                continue
            for idx, row in enumerate(reader, 2):
                prefix, _, suffix = (row["component"] or "").rpartition("-")
                if not prefix or not suffix.isdigit():
                    continue
                pair = (row["manufacturer"], row["address"])
                families[prefix][suffix].append((pair, {
                    "mail_id": mail["mail_id"], "attachment": att["filename"],
                    "attachment_sha256": att["sha256"],
                    "locator": f"CSV row {idx} column manufacturer/address",
                    "quote": ",".join(v or "" for v in pair),
                }))
    result = []
    for prefix, members in families.items():
        pairs = {pair for entries in members.values() for pair, _ in entries}
        if len(members) < 2 or len(pairs) != 1:
            continue
        pair = pairs.pop()
        if not all(v and v.strip() for v in pair):
            continue
        result.append({"object": prefix + "-" + "/".join(sorted(members)),
                       "field": "Изготовитель и адрес", "values": ["; ".join(pair)],
                       "status": "Нет подтверждения",
                       "sources": [s for entries in members.values() for _, s in entries],
                       "open_question": "Сверьте изготовителя и адрес на упаковке каждого компонента."})
    return result


def analyze(raw_dir: Path = DEFAULT_RAW, out_dir: Path = DEFAULT_OUT, *, grouped=False) -> dict:
    if not raw_dir.exists():
        raise FileNotFoundError(f"Missing input directory: {raw_dir}")
    eml_paths = sorted(raw_dir.glob("*.eml"))
    if not eml_paths:
        raise FileNotFoundError(f"No .eml files found in {raw_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)

    seen_bytes: dict[str, str] = {}
    byte_duplicates: list[dict] = []
    unique_emails: list[dict] = []
    by_message_id: dict[str, list[dict]] = defaultdict(list)
    missing_message_id: list[str] = []

    for path in eml_paths:
        raw_bytes = path.read_bytes()
        file_sha = hashlib.sha256(raw_bytes).hexdigest()
        if file_sha in seen_bytes:
            byte_duplicates.append(
                {"file": path.name, "duplicate_of": seen_bytes[file_sha], "sha256": file_sha}
            )
            continue
        seen_bytes[file_sha] = path.name

        msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
        mail_id = int(path.stem) if path.stem.isdigit() else len(unique_emails) + 1
        mid_header = str(msg["Message-ID"]).strip() if msg["Message-ID"] else None
        if not mid_header:
            missing_message_id.append(path.name)

        dt = parsedate_to_datetime(msg["Date"]) if msg["Date"] else None
        sender = str(msg["From"] or "").strip()
        recipients = [addr for _, addr in getaddresses([str(msg["To"] or "")])]
        subject = str(msg["Subject"] or "").strip()
        body_part = msg.get_body(("plain",))
        raw_body = body_part.get_content() if body_part else ""
        new_text = strip_quotes(raw_body)
        attachments = extract_attachments(msg)

        in_reply_to = str(msg["In-Reply-To"]).strip() if msg["In-Reply-To"] else None
        references = str(msg["References"]).split() if msg["References"] else []

        rec = {
            "mail_id": mail_id,
            "file": path.name,
            "file_sha256": file_sha,
            "message_id": mid_header or f"sha256:{file_sha[:16]}",
            "has_valid_message_id": bool(mid_header),
            "date": dt.isoformat() if dt else None,
            "from": sender,
            "to": recipients,
            "author_role": infer_role(sender),
            "subject": subject,
            "in_reply_to": in_reply_to,
            "references": references,
            "new_text": new_text,
            "attachments": attachments,
            "group": None,
            "group_reason": "",
            "stage": classify_stage(new_text, subject),
        }
        unique_emails.append(rec)
        if mid_header:
            by_message_id[mid_header].append(rec)

    # Detect same Message-ID with different content
    message_id_conflicts = []
    for mid, recs in by_message_id.items():
        if len(recs) > 1:
            message_id_conflicts.append(
                {
                    "message_id": mid,
                    "files": [r["file"] for r in recs],
                    "mail_ids": [r["mail_id"] for r in recs],
                    "status": "requires_manual_adjudication",
                }
            )

    # Group classification: direct first, then inherit from parent
    mid_index = {mid: rows[0] for mid, rows in by_message_id.items() if len(rows) == 1}
    for rec in unique_emails:
        grp, reason = detect_group_direct(rec["new_text"], rec["subject"], rec["attachments"])
        if grp:
            rec["group"] = grp
            rec["group_reason"] = reason

    for rec in unique_emails:
        if rec["group"] is not None:
            continue
        parent = None
        if rec["in_reply_to"] and rec["in_reply_to"] in mid_index:
            parent = mid_index[rec["in_reply_to"]]
        elif rec["references"]:
            for ref in reversed(rec["references"]):
                if ref in mid_index:
                    parent = mid_index[ref]
                    break
        if parent and parent["group"]:
            rec["group"] = parent["group"]
            rec["group_reason"] = f"наследование от родительского письма {parent['file']}"
        else:
            rec["group"] = "Прочее"
            rec["group_reason"] = "нет привязки к набору"

    # Attachment stats
    att_by_sha: dict[str, dict] = {}
    emails_with_att = 0
    total_att_parts = 0
    for rec in unique_emails:
        if rec["attachments"]:
            emails_with_att += 1
        for a in rec["attachments"]:
            total_att_parts += 1
            if a["sha256"] not in att_by_sha:
                att_by_sha[a["sha256"]] = {
                    "filename": a["filename"],
                    "content_type": a["content_type"],
                    "size_bytes": a["size_bytes"],
                    "sha256": a["sha256"],
                    "mail_ids": [rec["mail_id"]],
                }
            else:
                att_by_sha[a["sha256"]]["mail_ids"].append(rec["mail_id"])

    # An address alone does not establish approval rights.
    scopes = {}
    for rec in sorted(unique_emails, key=lambda r: r["date"] or ""):
        declaration = re.search(r"^Я веду спецификацию комплекта и могу подтвердить ([^.]+)",
                                rec["new_text"], re.I)
        if declaration and (rec["group"] == "Текущий набор" or
                            (rec["group"] == "Прочее" and rec["subject"] == "Кто принимает решения")):
            scopes[rec["from"]] = (declaration[1].lower(), rec["mail_id"])
        if rec["from"] in scopes:
            rec["author_role"] = "product_owner"
            rec["authority_scope"], rec["authority_mail_id"] = scopes[rec["from"]]
    requirements = extract_requirements(unique_emails)
    if grouped:
        requirements.extend(shared_details(unique_emails))
    review = []
    for mail in unique_emails:
        if mail["group"] != "Прочее":
            continue
        text = mail["new_text"]
        for field, pattern in (
            ("Тираж", r"тираж\w* (?:основной наклейки|этикеток)"),
            ("Размещение INCI", r"(?:перечни|составов) на общей коробке"),
        ):
            if re.search(pattern, text, re.I):
                review.append({"field": field, "mail_id": mail["mail_id"], "file": mail["file"],
                               "date": mail["date"], "quote": text, "locator": "body",
                               "reason": "Уточнить заказ: нет прямой привязки или однозначного родителя."})
    def save(name, data):
        (out_dir / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

    save("review.json", review)

    group_counts = Counter(r["group"] for r in unique_emails)
    stage_counts = Counter(r["stage"] for r in unique_emails)
    req_status_counts = Counter(r["status"] for r in requirements)
    att_share = round(100.0 * emails_with_att / len(unique_emails), 2) if unique_emails else None

    summary = {
        "dataset": "synthetic_training_v1",
        "grouped": grouped,
        "unlinked_evidence_count": len(review),
        "eml_files_total": len(eml_paths),
        "unique_emails": len(unique_emails),
        "byte_duplicates": byte_duplicates,
        "missing_message_id": missing_message_id,
        "message_id_conflicts": message_id_conflicts,
        "attachment_parts": total_att_parts,
        "unique_attachments": len(att_by_sha),
        "emails_with_attachments": emails_with_att,
        "emails_with_attachments_pct": att_share,
        "groups": dict(group_counts),
        "stages": dict(stage_counts),
        "requirements_total": len(requirements),
        "requirements_by_status": dict(req_status_counts),
        "open_questions_total": sum(1 for r in requirements if r["open_question"]),
    }

    # Strip raw attachment text before saving emails.json
    emails_export = [
        {
            **{k: v for k, v in r.items() if k not in ("new_text", "attachments")},
            "attachments": [
                {"filename": a["filename"], "sha256": a["sha256"], "size_bytes": a["size_bytes"]}
                for a in r["attachments"]
            ],
        }
        for r in unique_emails
    ]

    save("emails.json", emails_export)
    save("attachments.json", list(att_by_sha.values()))
    save("requirements.json", requirements)
    save("summary.json", summary)
    questions = [{k: r[k] for k in ("object", "field", "open_question")}
                 for r in requirements if r["open_question"]]
    save("questions.json", questions)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--grouped", action="store_true", help="Include shared family fields for legacy comparisons")
    args = parser.parse_args()
    summary = analyze(args.raw, args.out, grouped=args.grouped)
    print(
        f"Analyzed {summary['eml_files_total']} EML ({summary['unique_emails']} unique), "
        f"{summary['unique_attachments']} unique attachments ({summary['emails_with_attachments_pct']}% emails), "
        f"{summary['requirements_total']} extracted fields."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
