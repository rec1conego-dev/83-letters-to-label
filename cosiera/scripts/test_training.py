import json
import unittest
import hashlib
import shutil
import tempfile
from pathlib import Path
from email import policy
from email.parser import BytesParser

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT/'data/reference/scenario.json'
REFERENCE = ROOT/'data/reference/expected.json'
MANIFEST = ROOT/'data/reference/manifest.json'


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = json.loads(SCENARIO.read_text(encoding='utf8'))
        cls.reference = json.loads(REFERENCE.read_text(encoding='utf8'))

    def test_scenario_has_83_unique_records_and_one_exact_duplicate_link(self):
        messages = self.scenario['messages']
        self.assertEqual(len(messages), 83)
        self.assertEqual([m['id'] for m in messages], list(range(1, 84)))
        copies = [m for m in messages if 'duplicate_of' in m]
        self.assertEqual(len(copies), 1)
        self.assertIn(copies[0]['duplicate_of'], [m['id'] for m in messages])
        self.assertNotEqual(copies[0]['id'], copies[0]['duplicate_of'])

    def test_message_id_edge_cases_are_present_and_adjudicated(self):
        messages = self.scenario['messages']
        self.assertEqual(sum(m.get('message_id') is False for m in messages), 1)
        groups = {}
        for message in messages:
            if message.get('message_id'):
                groups.setdefault(message['message_id'], []).append(message)
        collisions = [group for group in groups.values()
                      if len(group) > 1 and len({(m['from'], m['subject'], m['body'])
                                                for m in group}) > 1]
        self.assertTrue(collisions)
        self.assertTrue(self.reference['duplicate_adjudications'])

    def test_synthetic_mailboxes_and_new_scenario_do_not_reuse_demo(self):
        serialized = json.dumps(self.scenario, ensure_ascii=False)
        self.assertNotRegex(serialized, r'DEMO-47|author@example\.org|42 mm')
        for message in self.scenario['messages']:
            for address in [message['from'], *message['to']]:
                self.assertRegex(address, r'^[^@\s]+@[^@\s]+\.test$')

    def test_reference_has_all_statuses_and_citable_evidence(self):
        statuses = {r['status'] for r in self.reference['requirements']}
        self.assertEqual(statuses, {'Подтверждено', 'Есть расхождение', 'Нет подтверждения'})
        self.assertTrue(self.reference['requirements'])
        for requirement in self.reference['requirements']:
            self.assertTrue(requirement['object'])
            self.assertTrue(requirement['field'])
            self.assertTrue(requirement['reason'])
            self.assertTrue(requirement['values'])
            for value in requirement['values']:
                self.assertIn('value', value)
                self.assertTrue(value['sources'])
                for source in value['sources']:
                    self.assertIn(source['mail_id'], range(1, 84))
                    self.assertTrue(source['locator'])
                    self.assertTrue(source['quote'])

    def test_reference_uses_one_record_per_object_and_field(self):
        keys = [(r['object'], r['field']) for r in self.reference['requirements']]
        self.assertEqual(len(keys), len(set(keys)))

    def test_italy_is_explicitly_confirmed_by_an_authorized_role(self):
        roles = self.scenario['roles']
        matches = [r for r in self.reference['requirements']
                   if r['field'] == 'Страна изготовления'
                   and r['status'] == 'Подтверждено'
                   and any(v['value'] == 'Италия' for v in r['values'])]
        self.assertTrue(matches)
        self.assertTrue(any(roles.get(v.get('authority_role'), {}).get('may_confirm_origin')
                            for r in matches for v in r['values']))


class GeneratorTests(unittest.TestCase):
    def test_build_is_deterministic_and_emits_valid_messages(self):
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            first = Path(temp)/'first'
            second = Path(temp)/'second'
            build_dataset(SCENARIO, first)
            build_dataset(SCENARIO, second)
            names = [f'{n:03}.eml' for n in range(1, 84)]
            self.assertEqual(sorted(p.name for p in first.glob('*.eml')), names)
            digest = lambda folder: [hashlib.sha256((folder/name).read_bytes()).digest()
                                     for name in names]
            self.assertEqual(digest(first), digest(second))

            self.assertEqual((first/'083.eml').read_bytes(), (first/'013.eml').read_bytes())
            messages = [BytesParser(policy=policy.default).parsebytes((first/name).read_bytes())
                        for name in names]
            self.assertIsNone(messages[73]['Message-ID'])
            self.assertEqual(messages[32]['Message-ID'], messages[33]['Message-ID'])
            self.assertNotEqual(messages[32].get_body(('plain',)).get_content(),
                                messages[33].get_body(('plain',)).get_content())
            authored = json.loads(SCENARIO.read_text(encoding='utf8'))
            for record, message in zip(authored['messages'], messages):
                attachments = list(message.iter_attachments())
                self.assertEqual(len(attachments), len(record.get('attachments', [])))
                for actual, name in zip(attachments, record.get('attachments', [])):
                    self.assertEqual(actual.get_filename(), name)
                    self.assertEqual(actual.get_payload(decode=True),
                                     authored['documents'][name]['content'].encode('utf8'))


class CheckerTests(unittest.TestCase):
    def test_checker_validates_references_counts_and_detects_tampering(self):
        from scripts.check_training import validate_dataset
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            build_dataset(SCENARIO, raw)
            result = validate_dataset(raw, SCENARIO, REFERENCE, manifest_path=None)
            self.assertEqual(result['eml_files'], 83)
            self.assertEqual(result['unique_eml'], 82)
            self.assertEqual(result['attachment_parts'], 18)
            self.assertEqual(result['unique_attachments'], 9)

            duplicate = raw/'083.eml'
            duplicate.write_bytes(duplicate.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError, 'byte-identical duplicate'):
                validate_dataset(raw, SCENARIO, REFERENCE, manifest_path=None)

    def test_checker_rejects_missing_mail_file(self):
        from scripts.check_training import validate_dataset
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            build_dataset(SCENARIO, raw)
            (raw/'001.eml').unlink()
            with self.assertRaisesRegex(ValueError, '83 EML'):
                validate_dataset(raw, SCENARIO, REFERENCE, manifest_path=None)

    def test_checker_detects_changed_header_against_scenario(self):
        from scripts.check_training import validate_dataset
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            altered = Path(temp)/'scenario.json'
            build_dataset(SCENARIO, raw)
            shutil.copyfile(SCENARIO, altered)
            scenario = json.loads(altered.read_text(encoding='utf8'))
            scenario['messages'][0]['subject'] = 'Недостоверная тема'
            altered.write_text(json.dumps(scenario, ensure_ascii=False), encoding='utf8')
            with self.assertRaisesRegex(ValueError, 'Subject mismatch'):
                validate_dataset(raw, altered, REFERENCE, manifest_path=None)

    def test_checker_requires_field_specific_confirmation_authority(self):
        from scripts.check_training import validate_dataset
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            altered = Path(temp)/'scenario.json'
            build_dataset(SCENARIO, raw)
            shutil.copyfile(SCENARIO, altered)
            scenario = json.loads(altered.read_text(encoding='utf8'))
            scenario['roles']['product_owner']['may_confirm_component_specs'] = False
            altered.write_text(json.dumps(scenario, ensure_ascii=False), encoding='utf8')
            with self.assertRaisesRegex(ValueError, 'Unqualified confirmation'):
                validate_dataset(raw, altered, REFERENCE, manifest_path=None)

    def test_manifest_freezes_reference_scenario_and_raw_hashes(self):
        from scripts.check_training import validate_dataset
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            build_dataset(SCENARIO, raw)
            result = validate_dataset(raw, SCENARIO, REFERENCE, manifest_path=MANIFEST)
            self.assertEqual(result['manifest_version'], '1.2.0')
            self.assertEqual(result['eml_files'], 83)

    def test_manifest_rejects_changed_raw_file(self):
        from scripts.check_training import validate_dataset
        from scripts.generate_training import build_dataset

        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            build_dataset(SCENARIO, raw)
            (raw/'001.eml').write_bytes((raw/'001.eml').read_bytes()+b'x')
            with self.assertRaisesRegex(ValueError, 'snapshot hash mismatch'):
                validate_dataset(raw, SCENARIO, REFERENCE, manifest_path=MANIFEST)


class ExtractionTests(unittest.TestCase):
    def test_decisions_cover_all_reused_ids_and_confirmations(self):
        from scripts.analyze_training import analyze
        from scripts.verify_training import verify
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            summary = analyze(ROOT/'data/raw', out)
            result = verify(out/'requirements.json', out_path=out/'verification.json')
            self.assertEqual(len(result.get('reviewed_collisions', [])), len(summary['message_id_conflicts']))
            self.assertEqual(result['source_mismatches_count'], 0)
            self.assertEqual(result['missing_count'], 0)
            self.assertEqual(result['value_mismatches_count'], 0)
            self.assertEqual(result['status_mismatches_count'], 0)
            self.assertEqual(result['extra_count'], 0)
            self.assertTrue(all(r['decision'] == 'keep_separate' for r in result['reviewed_collisions']))

    def test_group_only_identical_component_details(self):
        from scripts import analyze_training as analyzer
        self.assertTrue(hasattr(analyzer, 'shared_details'))
        table = 'component,manufacturer,address\nAA-MK-01,Firm,North\nAA-MK-02,Firm,North\n'
        mail = {'group': 'Текущий набор', 'mail_id': 9, 'attachments': [
            {'filename': 'labels.csv', 'text': table, 'sha256': 'digest'}]}
        rows = analyzer.shared_details([mail])
        self.assertEqual(rows[0]['object'], 'AA-MK-01/02')
        self.assertEqual(rows[0]['values'], ['Firm; North'])
        self.assertEqual(len(rows[0]['sources']), 2)
        mail['attachments'][0]['text'] += 'AA-MK-03,Firm,South\n'
        self.assertEqual(analyzer.shared_details([mail]), [])

    def test_unlinked_evidence_is_not_a_print_order(self):
        from scripts.analyze_training import analyze
        from email.message import EmailMessage
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/'raw'
            raw.mkdir()
            msg = EmailMessage()
            msg['Date'] = 'Mon, 05 Jan 2026 09:00:00 +0000'
            msg['From'] = 'print@example.test'
            msg.set_content('Тираж этикеток ещё не рассчитан.')
            (raw/'001.eml').write_bytes(msg.as_bytes())
            analyze(raw, Path(temp))
            path = Path(temp)/'review.json'
            self.assertTrue(path.exists())
            review = json.loads(path.read_bytes())
            self.assertEqual([r['mail_id'] for r in review], [1])
            self.assertTrue(all(r['quote'] and not r.get('object') for r in review))

    def test_decisions_from_raw(self):
        from scripts.analyze_training import analyze
        with tempfile.TemporaryDirectory() as temp:
            analyze(ROOT/'data/raw', Path(temp))
            rows = json.loads((Path(temp)/'requirements.json').read_bytes())
        fields = {(r['object'], r['field']): r for r in rows}
        mark = fields['ORB-SH-11', 'Код маркировки']
        self.assertEqual(set(mark['values']), {'Yes', 'No'})
        self.assertEqual(mark['status'], 'Есть расхождение')
        self.assertEqual({s['attachment'] for s in mark['sources']},
                         {'catalog-v1.csv', 'marking-stock.csv'})
        for field in ('Состав комплекта', 'Штрихкод набора'):
            self.assertEqual(fields['KIT-ORBIT-731', field]['status'], 'Подтверждено')
        volumes = [r for r in rows if r['field'] == 'Номинальный объём']
        self.assertEqual(len(volumes), 5)
        for row in volumes:
            self.assertEqual(row['status'], 'Подтверждено')
            self.assertEqual(row['sources'][0]['mail_id'], 40)
            self.assertEqual(row['authority_mail_id'], 4)
        for field in ('Ширина основной этикетки', 'Высота основной этикетки',
                      'Принтер', 'Формат исходника', 'Тираж', 'Размещение INCI на общей этикетке'):
            matches = [r for r in rows if r['field'] == field]
            self.assertEqual(len(matches), 1, field)
            self.assertEqual(matches[0]['values'], [])
            self.assertEqual(matches[0]['status'], 'Нет подтверждения')
        self.assertEqual({s['mail_id'] for s in fields['Основная этикетка','Тираж']['sources']}, {11,65})
        self.assertEqual({s['mail_id'] for s in fields['KIT-ORBIT-731','Размещение INCI на общей этикетке']['sources']}, {71,72})

    def test_verifier_detects_wrong_citation(self):
        from scripts.verify_training import verify
        ref = json.loads(REFERENCE.read_bytes())['requirements'][0]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'result.json'
            path.write_text(json.dumps([{**ref, 'values': [ref['values'][0]['value']],
                                         'sources': [], 'authority_mail_id': 4}]), encoding='utf8')
            result = verify(path, out_path=Path(temp)/'check.json')
            self.assertEqual(result.get('source_mismatches_count'), 1)

    def test_print_questions_are_separate(self):
        fields = {r['field']: r for r in json.loads(REFERENCE.read_bytes())['requirements']}
        for key in ('Тираж', 'Высота основной этикетки', 'Принтер', 'Формат исходника'):
            self.assertIsNone(fields[key]['values'][0]['value'])


class ReportRendererTests(unittest.TestCase):
    def test_clean_build_produces_only_cosiera_pair(self):
        import subprocess
        import sys
        import re
        with tempfile.TemporaryDirectory() as temp:
            root = shutil.copytree(ROOT, Path(temp)/"project", ignore=shutil.ignore_patterns(
                "reports", "processed", "__pycache__", ".git"))
            subprocess.run([sys.executable, "-B", "-X", "utf8", "scripts/build.py"], cwd=root,
                           check=True, stdout=subprocess.PIPE)
            self.assertEqual({p.relative_to(root).as_posix() for p in root.glob('reports*/**/*')},
                             {'reports/report.html', 'reports/harness.html'})
            for output in [*(root/'reports').glob('*.html'), *(root/'data/processed').glob('*.json')]:
                self.assertNotIn(b'\r\n', output.read_bytes(), output.name)
            for name, peer in (("report", "harness"), ("harness", "report")):
                path = root/'reports'/f'{name}.html'
                page = path.read_text('utf8')
                self.assertIn('font/ttf', page)
                self.assertNotIn('{{', page)
                self.assertEqual(page.count('class="fork-num"'), 4 if name == 'report' else 3)
                if name == "harness":
                    import csv
                    with (root/"data/actions.csv").open(encoding="utf-8-sig") as source:
                        actions = list(csv.DictReader(source))
                    summary = f"<summary>Журнал · {len(actions)} записей</summary>"
                    self.assertTrue(summary in page)
                    log = page.split(summary)[1].split("</details>")[0]
                    self.assertEqual(re.findall(r'href="\.\./([^"]+)"', log),
                                     [a["evidence"] for a in actions])
                self.assertTrue(f'href="{peer}.html"' in page)
                ids = set(re.findall(r'\bid="([^"]+)"', page))
                for href in re.findall(r'href="([^"]+)"', page):
                    if href.startswith("#"):
                        self.assertIn(href[1:], ids)
                    else:
                        self.assertTrue((path.parent/href).is_file(), href)

    def test_reference_style_uses_large_editorial_cover_and_hides_art_on_mobile(self):
        from scripts.build import load_cosiera_style

        style = load_cosiera_style()
        self.assertIn('.cover h1{max-width:13ch;font-size:clamp(54px,7vw,118px)', style)
        self.assertIn('.cover-art{display:none}', style)
        self.assertIn('color-scheme:dark', style)

    def test_renderer_outputs_separate_cover_notes_without_template_links(self):
        from scripts.build import render_journal

        page = render_journal(
            '<style></style>',
            top_label='01 / 02 · Дневник дизайнера',
            nav_link=('#story', 'К путеводителю ↓'),
            cover_label='Дневник дизайнера',
            title='Большой заголовок',
            quote_label='Из письма',
            conclusion='Короткая цитата',
            cover_notes=('Первый абзац.', 'Второй абзац.'),
            dates=['2027-01-01T00:00:00+00:00'],
            source='data/raw/',
            cover_art='<svg aria-hidden="true"></svg>',
            story_left_label='Первый шаг',
            story_title='Разобраться',
            story_text='Текст.',
            story_right_label='Запрос',
            story_prompt='Что делать?',
            story_sub='Подробности.',
            fork_label='Разбор',
            fork_title='Три показателя',
            kpis=[('Письма', 1, 'из 1'), ('Поля', 1, 'всего'), ('Вопросы', 1, 'открыты')],
            strip_items=[('A', 'Заголовок A', 'Текст A'), ('B', 'Заголовок B', 'Текст B'),
                         ('C', 'Заголовок C', 'Текст C')],
            rail_label='Статусы',
            rail_title='Проверка',
            rail_items=[('1', 'A', 'Текст A'), ('2', 'B', 'Текст B'), ('3', 'C', 'Текст C')],
            journey_title='Маршрут',
            journey_steps=['Шаг'],
            chart_title='Распределение',
            counts={'Группа': 1},
            main_heading='Детали',
            main_content='<p>Данные.</p>',
            finish_label='Результат',
            finish_value='1 / 1',
            finish_text='Сверено.',
            method=['Источник.'],
            limits=['Ограничение.'],
        )
        self.assertIn('<p class="cover-note">Первый абзац.</p>', page)
        self.assertIn('<p class="cover-note">Второй абзац.</p>', page)
        self.assertNotIn('Новая папка', page)


if __name__ == '__main__':
    unittest.main()
