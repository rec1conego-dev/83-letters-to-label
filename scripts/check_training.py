"""Validate the fictional corpus and reference without analyzing the raw emails."""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path

if __package__:
    from .generate_training import RAW, SCENARIO, _message_id, _validate
else:
    from generate_training import RAW, SCENARIO, _message_id, _validate

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT/'data/reference/expected.json'
MANIFEST = ROOT/'data/reference/manifest.json'
STATUSES = {'Подтверждено', 'Есть расхождение', 'Нет подтверждения'}


def _fail(message):
    raise ValueError(message)


def _read_messages(raw_dir):
    raw_dir = Path(raw_dir)
    if not raw_dir.is_dir():
        _fail(f'Raw directory does not exist: {raw_dir}')
    entries = list(raw_dir.iterdir())
    if any(not p.is_file() or p.suffix.lower() != '.eml' for p in entries):
        _fail('data/raw must contain only top-level EML files')
    paths = sorted(raw_dir.glob('*.eml'))
    if len(paths) != 83 or [p.name for p in paths] != [f'{i:03}.eml' for i in range(1, 84)]:
        _fail(f'Expected 83 EML files named 001.eml through 083.eml; found {len(paths)}')
    return [BytesParser(policy=policy.default).parsebytes(p.read_bytes()) for p in paths], paths


def _attachments(message):
    return {part.get_filename(): part.get_payload(decode=True)
            for part in message.iter_attachments()}


def _verify_locator(source, messages, scenario, actual_attachments):
    mail_id = source.get('mail_id')
    if not isinstance(mail_id, int) or not 1 <= mail_id <= len(messages):
        _fail(f'Invalid source mail_id: {mail_id!r}')
    quote, locator = source.get('quote'), source.get('locator')
    if not quote or not locator:
        _fail(f'Incomplete source citation in mail {mail_id}')
    if 'attachment' not in source:
        body = messages[mail_id-1].get_body(('plain',))
        if body is None or quote not in body.get_content():
            _fail(f'Body quote not found in mail {mail_id}: {quote!r}')
        if locator != 'body':
            _fail(f'Unsupported body locator in mail {mail_id}: {locator!r}')
        return
    name = source['attachment']
    payloads = actual_attachments[mail_id-1]
    if name not in payloads:
        _fail(f'Attachment {name!r} is absent from mail {mail_id}')
    payload = payloads[name]
    digest = hashlib.sha256(payload).hexdigest()
    if source.get('attachment_sha256') != digest:
        _fail(f'Attachment hash mismatch for {name!r} in mail {mail_id}')
    text = payload.decode('utf-8')
    if name.endswith('.csv'):
        match = re.fullmatch(r'CSV row (\d+) column (.+)', locator)
        if not match:
            _fail(f'Invalid CSV locator: {locator!r}')
        row_number, column = int(match.group(1)), match.group(2)
        table = list(csv.reader(text.splitlines()))
        if not table or row_number < 2 or row_number > len(table):
            _fail(f'CSV row missing in {name}: {row_number}')
        try:
            column_index = table[0].index(column)
            value = table[row_number-1][column_index]
        except (ValueError, IndexError):
            if '/' not in column:
                _fail(f'CSV column missing in {name}: {column}')
            left, right = column.split('/', 1)
            try:
                value = ','.join(table[row_number-1][table[0].index(c)]
                                 for c in (left, right))
            except (ValueError, IndexError):
                _fail(f'CSV columns missing in {name}: {column}')
        if value != quote:
            _fail(f'CSV quote does not match {locator} in {name}: {quote!r}')
    else:
        if not locator.startswith('section [') or locator not in (
                f'section [{line[1:-1]}]' for line in text.splitlines()
                if line.startswith('[') and line.endswith(']')):
            _fail(f'Text section missing in {name}: {locator}')
        section = locator[9:-1]
        pieces = re.split(r'(?m)^\[([^\]]+)\]\s*$', text)
        content = next((pieces[i+1] for i in range(1, len(pieces)-1, 2)
                        if pieces[i] == section), '')
        if quote not in content:
            _fail(f'Text quote not found in {name} {locator}: {quote!r}')


def validate_dataset(raw_dir=RAW, scenario_path=SCENARIO, reference_path=REFERENCE,
                     manifest_path=MANIFEST):
    scenario = json.loads(Path(scenario_path).read_text(encoding='utf8'))
    reference = json.loads(Path(reference_path).read_text(encoding='utf8'))
    records, documents, start, interval = _validate(scenario)
    messages, paths = _read_messages(raw_dir)
    manifest = None
    hashes = None
    if manifest_path is not None:
        manifest = json.loads(Path(manifest_path).read_text(encoding='utf8'))
        if manifest.get('version') != '1.2.0' or manifest.get('snapshot_date') != '2026-12-17':
            _fail('Unsupported snapshot version or date')
        hashes = manifest.get('sha256', {})
        actual_raw = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        if (hashes.get('scenario') != hashlib.sha256(Path(scenario_path).read_bytes()).hexdigest()
                or hashes.get('reference') != hashlib.sha256(Path(reference_path).read_bytes()).hexdigest()
                or hashes.get('raw') != actual_raw):
            _fail('Training snapshot hash mismatch; freeze a new reference version before analysis')
    roles = scenario.get('roles', {})
    ids_by_record = {r['id']: _message_id(r) for r in records}
    for record in records:
        if 'duplicate_of' in record:
            ids_by_record[record['id']] = ids_by_record[record['duplicate_of']]
    attachment_payloads = []
    attachment_digests = set()
    attached_names = set()
    byte_digests = set()
    for record, message, path in zip(records, messages, paths):
        ident = record['id']
        date_id = record.get('duplicate_of', ident)
        expected_date = start + timedelta(hours=(date_id-1)*interval)
        try:
            actual_date = parsedate_to_datetime(message['Date']).astimezone(start.tzinfo)
        except (TypeError, ValueError, AttributeError):
            _fail(f'Invalid Date header in mail {ident}')
        if actual_date != expected_date:
            _fail(f'Date mismatch in mail {ident}')
        if message['From'] != record['from']:
            _fail(f'From mismatch in mail {ident}')
        if str(message['Subject']) != record['subject']:
            _fail(f'Subject mismatch in mail {ident}')
        recipients = [address for _, address in getaddresses([str(message['To'])])]
        if recipients != record['to']:
            _fail(f'To mismatch in mail {ident}')
        actual_id = str(message['Message-ID']) if message['Message-ID'] else None
        if actual_id != ids_by_record[ident]:
            _fail(f'Message-ID mismatch in mail {ident}')
        expected_parent = ids_by_record.get(record.get('in_reply_to'))
        actual_parent = str(message['In-Reply-To']) if message['In-Reply-To'] else None
        if actual_parent != expected_parent:
            _fail(f'In-Reply-To mismatch in mail {ident}')
        expected_references = ' '.join(ids_by_record[i] for i in record.get('references', []))
        actual_references = str(message['References']) if message['References'] else ''
        if actual_references != expected_references:
            _fail(f'References mismatch in mail {ident}')
        if not message.get_body(('plain',)):
            _fail(f'Plain-text body missing in mail {ident}')
        actual_body = message.get_body(('plain',)).get_content().replace('\r\n', '\n')
        if actual_body != record['body']+'\n':
            _fail(f'Body mismatch in mail {ident}')
        actual = _attachments(message)
        expected_names = record.get('attachments', [])
        if list(actual) != expected_names:
            _fail(f'Attachment names mismatch in mail {ident}')
        for name, payload in actual.items():
            attached_names.add(name)
            if payload != documents[name]['content'].encode('utf-8'):
                _fail(f'Attachment content mismatch in mail {ident}: {name}')
            attachment_digests.add(hashlib.sha256(payload).hexdigest())
        attachment_payloads.append(actual)
        byte_digests.add(hashlib.sha256(path.read_bytes()).hexdigest())
    if len(byte_digests) != 82:
        _fail(f'Expected one byte-identical duplicate and 82 unique EML; found {len(byte_digests)}')
    for record in records:
        if 'duplicate_of' in record:
            duplicate = paths[record['id']-1].read_bytes()
            original = paths[record['duplicate_of']-1].read_bytes()
            if duplicate != original:
                _fail('Expected byte-identical duplicate does not match its source')
    if messages[73]['Message-ID'] is not None:
        _fail('Expected mail 074 to have no Message-ID')

    for adjudication in reference.get('duplicate_adjudications', []):
        left, right = (messages[i-1] for i in adjudication['mail_ids'])
        if (left['Message-ID'] != right['Message-ID']
                or not left['Message-ID']
                or left.get_body(('plain',)).get_content() == right.get_body(('plain',)).get_content()
                or parsedate_to_datetime(left['Date']) == parsedate_to_datetime(right['Date'])
                or adjudication.get('decision') != 'keep_separate'
                or adjudication.get('reviewer_role') not in roles):
            _fail(f"Invalid manual Message-ID adjudication: {adjudication['mail_ids']}")
        for source in adjudication.get('sources', []):
            _verify_locator(source, messages, scenario, attachment_payloads)

    authority = reference['authority']
    _verify_locator(authority, messages, scenario, attachment_payloads)
    if messages[authority['mail_id']-1]['From'] != roles['product_owner']['address']:
        _fail('Wrong author of authority statement')
    statuses = {r.get('status') for r in reference.get('requirements', [])}
    if statuses != STATUSES:
        _fail(f'Reference statuses must be exactly {sorted(STATUSES)}')
    requirement_keys = [(r.get('object'), r.get('field')) for r in reference['requirements']]
    if len(requirement_keys) != len(set(requirement_keys)):
        _fail('Reference contains duplicate object + field records')
    for requirement in reference['requirements']:
        if not requirement.get('object') or not requirement.get('field') or not requirement.get('reason'):
            _fail('A requirement is missing its object, field, or rationale')
        for value in requirement.get('values', []):
            if requirement['status'] == 'Подтверждено':
                capability = {
                    'Страна изготовления': 'may_confirm_origin',
                    'Состав комплекта': 'may_confirm_assortment',
                    'Штрихкод набора': 'may_confirm_barcode',
                    'Номинальный объём': 'may_confirm_component_specs'
                }.get(requirement['field'])
                role = roles.get(value.get('authority_role'), {})
                if not capability or not role.get(capability):
                    _fail(f"Unqualified confirmation: {requirement['object']} / {requirement['field']}")
                if not value.get('sources') or any(
                        messages[s['mail_id']-1]['From'] != role.get('address')
                        for s in value['sources']):
                    _fail(f"Confirmation source is not from its authority: "
                          f"{requirement['object']} / {requirement['field']}")
            for source in value.get('sources', []):
                _verify_locator(source, messages, scenario, attachment_payloads)
        for history in requirement.get('history', []):
            if history.get('state') != 'superseded':
                _fail(f"Unresolved history state in {requirement['object']} / {requirement['field']}")
            for source in history.get('sources', []):
                _verify_locator(source, messages, scenario, attachment_payloads)
    if attached_names != set(documents):
        _fail(f'Unattached or undeclared documents: {sorted(set(documents) ^ attached_names)}')
    for path in paths:
        content = path.read_bytes()
        if any(token in content for token in (b'DEMO-47', b'author@example.org', b'42 mm')):
            _fail(f'Unrelated earlier demo content found in {path.name}')
    if len(attachment_payloads) != 83:
        _fail('Internal attachment accounting error')
    attachment_count = sum(map(len, attachment_payloads))
    result = {
        'eml_files': len(messages),
        'unique_eml': len(byte_digests),
        'attachment_parts': attachment_count,
        'unique_attachments': len(attachment_digests),
        'requirements': len(reference['requirements']),
        'statuses': Counter(r['status'] for r in reference['requirements'])
    }
    if manifest is not None:
        actual_docs = {name: hashlib.sha256(doc['content'].encode('utf-8')).hexdigest()
                       for name, doc in documents.items()}
        if hashes.get('attachments') != actual_docs:
            _fail('Training snapshot hash mismatch; freeze a new reference version before analysis')
        expected_counts = {
            'eml_files': result['eml_files'],
            'unique_eml': result['unique_eml'],
            'attachment_parts': result['attachment_parts'],
            'unique_attachments': result['unique_attachments'],
            'requirements': result['requirements']
        }
        if manifest.get('counts') != expected_counts:
            _fail('Training snapshot count mismatch')
        result['manifest_version'] = manifest['version']
    else:
        result['manifest_version'] = None
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', type=Path, default=RAW)
    parser.add_argument('--scenario', type=Path, default=SCENARIO)
    parser.add_argument('--reference', type=Path, default=REFERENCE)
    parser.add_argument('--manifest', type=Path, default=MANIFEST)
    args = parser.parse_args(argv)
    try:
        result = validate_dataset(args.raw_dir, args.scenario, args.reference, args.manifest)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    print(f"OK: snapshot {result['manifest_version']}; "
          f"{result['eml_files']} EML; {result['unique_eml']} unique; "
          f"{result['attachment_parts']} attachments / {result['unique_attachments']} unique; "
          f"{result['requirements']} reference fields")
    for status, count in sorted(result['statuses'].items()):
        print(f'{status}: {count}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
