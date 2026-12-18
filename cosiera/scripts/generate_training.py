"""Build the fictional Grade Analytica mail corpus; never reads working archives."""
import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT/'data/reference/scenario.json'
RAW = ROOT/'data/raw'


def _validate(scenario):
    messages = scenario.get('messages')
    if not isinstance(messages, list) or [m.get('id') for m in messages] != list(range(1, 84)):
        raise ValueError('Scenario must contain message IDs 1 through 83 in order')
    docs = scenario.get('documents', {})
    ids = {m['id'] for m in messages}
    for message in messages:
        for key in ('from', 'to', 'subject', 'body'):
            if not message.get(key):
                raise ValueError(f"Message {message['id']} needs {key}")
        if not isinstance(message['to'], list) or not all('@' in x for x in message['to']):
            raise ValueError(f"Message {message['id']} has invalid recipients")
        for parent in message.get('references', []):
            if parent not in ids or parent >= message['id']:
                raise ValueError(f"Message {message['id']} has invalid reference {parent}")
        parent = message.get('in_reply_to')
        if parent is not None and (parent not in ids or parent >= message['id']):
            raise ValueError(f"Message {message['id']} has invalid parent {parent}")
        for name in message.get('attachments', []):
            if name not in docs:
                raise ValueError(f"Message {message['id']} references unknown attachment {name}")
            if (not name or name in ('.', '..') or '/' in name or '\\' in name
                    or '..' in name):
                raise ValueError(f"Unsafe attachment name: {name!r}")
    timeline = scenario.get('timeline', {})
    try:
        start = datetime.fromisoformat(timeline['start'])
        interval = int(timeline['interval_hours'])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Timeline needs an ISO start and positive interval_hours') from exc
    if start.tzinfo is None or interval < 1:
        raise ValueError('Timeline must be timezone-aware with a positive interval')
    return messages, docs, start.astimezone(timezone.utc), interval


def _message_id(record):
    if record.get('message_id') is False:
        return None
    return record.get('message_id') or (
        f"<fiction-{record['id']:03d}@letters.orbitworks.test>")


def render_message(record, documents, sent_at, message_ids):
    msg = EmailMessage(policy=SMTP)
    msg['From'] = record['from']
    msg['To'] = ', '.join(record['to'])
    msg['Date'] = format_datetime(sent_at)
    mid = message_ids[record['id']]
    if mid:
        msg['Message-ID'] = mid
    msg['Subject'] = record['subject']
    if record.get('in_reply_to') is not None:
        parent_id = message_ids[record['in_reply_to']]
        if not parent_id:
            raise ValueError(f"Reply {record['id']} refers to a message without Message-ID")
        msg['In-Reply-To'] = parent_id
    if record.get('references'):
        chain = [message_ids[i] for i in record['references']]
        if not all(chain):
            raise ValueError(f"Message {record['id']} has a reference without Message-ID")
        msg['References'] = ' '.join(chain)
    msg.set_content(record['body'], charset='utf-8', cte='base64')
    for name in record.get('attachments', []):
        doc = documents[name]
        maintype, subtype = doc['media_type'].split('/', 1)
        msg.add_attachment(doc['content'].encode('utf-8'), maintype=maintype,
                           subtype=subtype, filename=name, cte='base64')
    if msg.is_multipart():
        seed = json.dumps(record, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')).encode('utf-8')
        boundary = '=_fiction_' + hashlib.sha256(seed).hexdigest()[:32]
        msg.set_boundary(boundary)
    return msg.as_bytes(policy=SMTP)


def build_dataset(scenario_path=SCENARIO, output_dir=RAW):
    scenario_path, output_dir = Path(scenario_path), Path(output_dir)
    scenario = json.loads(scenario_path.read_text(encoding='utf8'))
    records, documents, start, interval = _validate(scenario)
    message_ids = {m['id']: _message_id(m) for m in records}
    output_dir.mkdir(parents=True, exist_ok=True)
    rendered = {}
    for record in records:
        ident = record['id']
        if 'duplicate_of' in record:
            parent_id = record['duplicate_of']
            if parent_id not in rendered or parent_id >= ident:
                raise ValueError(f"Message {ident} has an invalid duplicate_of")
            source = next(m for m in records if m['id'] == parent_id)
            if ({k: v for k, v in record.items() if k not in ('id', 'duplicate_of')}
                    != {k: v for k, v in source.items() if k != 'id'}):
                raise ValueError(f"Message {ident} must exactly describe its duplicate source")
            raw = rendered[parent_id]
        else:
            raw = render_message(record, documents,
                                 start + timedelta(hours=(ident-1)*interval), message_ids)
        rendered[ident] = raw
        (output_dir/f'{ident:03}.eml').write_bytes(raw)
    return rendered


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', type=Path, default=SCENARIO)
    parser.add_argument('--output-dir', type=Path, default=RAW)
    args = parser.parse_args(argv)
    build_dataset(args.scenario, args.output_dir)
    print(f'Generated 83 fictional EML files in {args.output_dir}')


if __name__ == '__main__':
    main()
