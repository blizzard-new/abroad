"""Shared-platform fidelity, synthetic account isolation and conservative CGU data."""
import json
import os
import subprocess
import sys
from pathlib import Path

from bs4 import BeautifulSoup
import pytest
import requests

from cgu_demo_fixture import demo_url
from exchange_info.cgu_demo import CONTENT, STATIC, platform_html, public_origin
from exchange_info.cgu_demo_content import FrozenCatalogue


def visitor(url):
    client = requests.Session()
    client.headers['Origin'] = url
    assert client.get(url + '/').ok
    return client


def create(client, url, revision=0):
    response = client.post(url + '/account/application-paths', json=dict(revision=revision,
        home_school='長庚大學', target_school='林肯大學 Lincoln University', academic_year='116',
        departure_year='2027', semester='fall'))
    assert response.status_code == 201, response.text
    return response.json()


def test_exact_shared_assets_and_main_dom():
    original = BeautifulSoup((STATIC / 'index.html').read_text(), 'html.parser')
    demo = BeautifulSoup(platform_html(), 'html.parser')
    for selector, attribute in [('script[src]', 'src'), ('link[rel=stylesheet]', 'href')]:
        before = [node[attribute] for node in original.select(selector)]
        after = [node[attribute] for node in demo.select(selector) if 'cgu-demo' not in node[attribute] and '/demo/' not in node[attribute]]
        assert before == after
    assert [node.get('id') for node in original.select('main')] == [node.get('id') for node in demo.select('main')]
    assert {item['data-home-school'] for item in demo.select('[data-home-school]')} == {'長庚大學'}
    assert demo.select_one('#school-switcher').has_attr('disabled')
    assert original.select_one('.pr-supported') is None
    assert demo.select_one('.pr-supported') is None
    assert demo.select_one('[data-home-discover]') is not None
    # Hero matches app.uniway cleanly at first paint; CGU reminders live below .pr-hero inside #cgu-home-reminders
    assert '你能去哪些交換學校' in demo.select_one('#home-landing-title').get_text()
    assert demo.select_one('#home-landing .pr-hero #cgu-hero-onepager') is None
    assert demo.select_one('#home-landing .pr-hero #cgu-home-deadline-banner') is None
    reminders = demo.select_one('#cgu-home-reminders')
    assert reminders is not None
    assert reminders.select_one('#cgu-home-deadline-banner') is not None
    onepager = reminders.select_one('#cgu-hero-onepager')
    assert onepager is not None
    onepager_text = onepager.get_text()
    for phrase in (
        '11/02–12/21 17:00',
        '學業平均 70 分、多益 700',
        '線上申請表',
        '家長同意書',
        '語文證明',
        '含班級排名的中文成績單',
        '1 頁讀書計畫',
        '最多 2 個志願',
        '校內甄選',
        '學校提名',
        '合作校申請',
    ):
        assert phrase in onepager_text
    assert demo.select_one('#cgu-dept-finder') is None
    assert onepager.select_one('[data-cgu-scroll="#cgu-dept-finder"]') is None
    assert onepager.select_one('a.cgu-hero-cta.is-primary[href="#partners"]') is not None
    assert demo.select_one('#cgu-navigator-card') is None
    assert '領航者補助' not in demo.select_one('#home-landing').get_text()
    assert demo.select_one('.uniway-public-nav a[data-public-route="scholarships"][href="#scholarships"]') is not None
    assert demo.select_one('#scholarships #cgu-scholarships-deck') is not None
    filter_strip = demo.select_one('#partners #cgu-partner-filter-strip')
    assert filter_strip is not None
    assert filter_strip.select_one('#cgu-program-tabs') is not None
    assert filter_strip.select_one('#cgu-college-quick-bar') is not None
    assert demo.select_one('#partners .pr-explore-head .cgu-explore-head-actions .discovery-open-workspace') is not None
    assert demo.select_one('#partners > .discovery-search-tools > #discovery-criteria') is not None
    assert demo.select_one('#partners .journey-search-layout #discovery-criteria') is None
    assert demo.select_one('#cgu-mgmt-channel-notice') is not None
    assert demo.select_one('#cgu-demo-tools-toggle').get_text(strip=True) == '展示工具'
    tools_panel = demo.select_one('#cgu-demo-tools-panel')
    assert tools_panel is not None and tools_panel.has_attr('hidden')
    for tool_id in (
        'cgu-demo-oia-toggle', 'cgu-demo-seed', 'cgu-demo-fill-files',
        'cgu-demo-fill-report', 'cgu-demo-connector', 'cgu-demo-reset', 'cgu-demo-info',
    ):
        assert tools_panel.select_one(f'#{tool_id}') is not None
    assert '關於此展示' in tools_panel.select_one('#cgu-demo-info').get_text()
    pref_legend = demo.select_one('.application-preference-fields legend')
    assert pref_legend is not None and '最多兩所' in pref_legend.text
    assert '最多五所' not in demo.get_text()
    for rank in (3, 4, 5):
        assert demo.select_one(f'#eligibility-preference-{rank}').find_parent('label').has_attr('hidden')
    assert demo.select_one('#advisor-target-term option[value="2027-fall"]').text == '2027 秋季（116-1）'
    assert demo.select_one('#partner-term-tile option[value="fall"]').text == '2027 秋季（116-1）'


@pytest.mark.parametrize('env', [{'EXCHANGE_ENVIRONMENT':'production'}, {'SUPABASE_URL':'https://invalid.test'}, {'OPENAI_API_KEY':'synthetic-invalid'}])
def test_refuses_service_credentials(env):
    clean = {k:v for k,v in os.environ.items() if not k.startswith(('EXCHANGE_', 'SUPABASE', 'GOOGLE_OAUTH', 'SMTP_', 'OPENAI_API_KEY'))}
    result = subprocess.run([sys.executable, '-c', 'from exchange_info.cgu_demo import create_demo_app; create_demo_app()'],
                            env={**clean, **env}, capture_output=True, text=True)
    assert result.returncode != 0
    assert 'refuses production/service credentials' in result.stderr


def test_frozen_catalogue_stays_offline_and_syncs_platform_partners(tmp_path):
    from exchange_info.cgu_catalogue import CguCatalogue
    catalogue = FrozenCatalogue(tmp_path)
    platform = CguCatalogue(tmp_path / 'unused-platform-cache.json').view(refresh=False)
    view = catalogue.view()
    assert len(view.partners) == 78
    assert view.source.current_cycle_verified is False
    assert not (tmp_path / 'unused-demo-cache.json').exists()
    assert [row.model_dump(mode='json') for row in view.partners] == [row.model_dump(mode='json') for row in platform.partners]
    assert any(row.availability_status == 'open' and row.quota and row.application_deadline for row in view.partners)


def test_missing_snapshot_fails_closed(tmp_path):
    from exchange_info.cgu_catalogue import CguCatalogue
    catalogue = FrozenCatalogue(tmp_path)
    catalogue.store = CguCatalogue(tmp_path / 'missing.json', bundled=None)
    assert catalogue.view().partners == []
    assert catalogue.view().source.status == 'unavailable'


def test_sources_are_explicit_and_tasks_do_not_invent_deadlines():
    data = json.loads(CONTENT.read_text())
    assert len(data['stages']) == 6
    sources = {s['id'] for s in data['sources']}
    for stage in data['stages']:
        for task in stage['tasks']:
            assert task.get('source') is None or task['source'] in sources
            assert 'official_deadline_at' not in task


@pytest.mark.parametrize('value', ['http://demo.example.test', 'https://demo.example.test/path',
    'https://user:secret@demo.example.test', 'https://demo.example.test?query=1',
    'https://demo.example.test#fragment', 'https://demo.example.test:444', 'https://'])
def test_public_origin_rejects_unsafe_or_ambiguous_configuration(value):
    with pytest.raises(ValueError):
        public_origin(value)


def test_public_origin_normalizes_https_default_port():
    assert public_origin(' https://DEMO.example.test:443/ ') == 'https://demo.example.test'
    assert public_origin('') == ''


@pytest.mark.parametrize('demo_url', [{'CGU_DEMO_PUBLIC_ORIGIN':'https://demo.example.test'}], indirect=True)
def test_https_proxy_origin_saves_without_trusting_forwarded_headers(demo_url):
    # The browser sends HTTPS to the edge, which forwards plain HTTP and the
    # original Host to the process. Secure cookies are forwarded by the edge.
    client = requests.Session()
    client.headers.update({'Host':'demo.example.test', 'Origin':'https://demo.example.test'})
    home = client.get(demo_url + '/')
    assert home.ok and 'Secure' in home.headers['set-cookie']
    assert 'Domain=' not in home.headers['set-cookie']
    client.headers['Cookie'] = 'uniway_cgu_demo_session=' + client.cookies.get('uniway_cgu_demo_session')
    plan = create(client, demo_url)
    assert len(plan['stages']) == 6
    for headers in [
        {'Origin':'https://elsewhere.test'},
        {'Host':'elsewhere.test'},
        {'Host':'demo.example.test:444'},
        {'Origin':'http://demo.example.test', 'X-Forwarded-Proto':'https'},
        {'Origin':'https://elsewhere.test', 'X-Forwarded-Host':'demo.example.test'},
    ]:
        assert client.post(demo_url + '/demo/reset', headers=headers).status_code == 403
    assert len(client.get(demo_url + '/account/application-paths').json()['items']) == 1
    up_ok = client.post(
        demo_url + '/demo/connector/files',
        data={'doc_key': 'online_form'},
        files={'file': ('proxy_check.pdf', b'proxy-https-check', 'application/pdf')},
    )
    assert up_ok.status_code == 200 and up_ok.json()['file']['filename'] == 'proxy_check.pdf'
    up_bad = client.post(
        demo_url + '/demo/connector/files',
        data={'doc_key': 'online_form'},
        files={'file': ('proxy_check.pdf', b'proxy-https-check', 'application/pdf')},
        headers={'Origin': 'http://demo.example.test', 'X-Forwarded-Proto': 'https'},
    )
    assert up_bad.status_code == 403
    assert client.post(demo_url + '/demo/reset').ok


def test_isolated_auth_guards_and_shared_assets(demo_url):
    client = visitor(demo_url)
    profile = client.get(demo_url + '/auth/session').json()
    assert profile['display_name'] == '林小程'
    assert not profile.get('email_verified')
    assert 'uniway_cgu_demo_session' in client.cookies
    assert 'exchange_guide_session' not in client.cookies
    assert requests.get(demo_url + '/auth/session', cookies={'exchange_guide_session':'formal-sentinel'}).json() is None
    for path in ['/auth/login', '/account/vault/documents', '/calendar-sync/enable', '/ai/chat', '/community/posts', '/admin/demo', '/account/application-paths/example/workspace/extract']:
        assert client.post(demo_url + path, json={}).status_code == 403
    assert client.post(demo_url + '/demo/reset', headers={'Origin':'https://elsewhere.test'}).status_code == 403
    for name in ['app.js', 'metro.css', 'application-path.js', 'platform-home.js']:
        response = client.get(demo_url + '/static/' + name)
        assert response.content == (STATIC / name).read_bytes()
    response = client.get(demo_url + '/')
    assert 'noindex' in response.headers['x-robots-tag']
    assert 'no-store' in response.headers['cache-control']
    assert 'HttpOnly' in response.headers['set-cookie']
    assert 'Domain=' not in response.headers['set-cookie']


def test_school_scope_dates_and_native_plan_persistence(demo_url):
    alice, bob = visitor(demo_url), visitor(demo_url)
    dashboard = alice.get(demo_url + '/student-dashboard?school=國立臺灣大學').json()
    assert dashboard['school_name'] == '長庚大學'
    assert len(dashboard['partner_universities']) == 78
    assert any(p['academic_year'] == '116' for p in dashboard['application_periods'])
    assert {s['school_name'] for s in alice.get(demo_url + '/universities').json()} == {'長庚大學'}
    a = create(alice, demo_url)
    b = create(bob, demo_url)
    assert len(a['stages']) == 6
    all_levels = [item for stage in a['stages'] for item in stage['levels']]
    term_level = next(item for item in all_levels if item['id'] == 'term')
    assert term_level['prompt'] == '2027 秋季（116-1）'
    submit_level = next(item for item in all_levels if item['id'] == 'cgu-internal-submit')
    assert submit_level['title'] == '送出校內申請（12/21 17:00 截止）'
    assert submit_level['official_deadline_at'] == '2026-12-21T17:00:00+08:00'
    assert submit_level['deadline_confirmed'] is True
    ics = alice.get(demo_url + '/calendar/school-window.ics')
    assert ics.status_code == 200
    assert 'text/calendar' in ics.headers.get('content-type', '')
    assert 'BEGIN:VCALENDAR' in ics.text and '20261221' in ics.text
    path = '/account/application-paths/' + a['plan']['id']
    saved = alice.put(demo_url + path + '/steps/home?home_school=長庚大學',
        json={'revision':a['revision'], 'step':{'confirmed':True}})
    assert saved.ok, saved.text
    assert saved.json()['progress']['value'] == 0
    assert all(lvl['progress'] == {'value': 1, 'total': 1} and lvl['counted'] is False for lvl in a['stages'][0]['levels'][:3])
    assert saved.json()['platform_submitted'] is False
    reloaded = alice.get(demo_url + path + '?home_school=長庚大學').json()
    assert reloaded['plan']['steps']['home']['confirmed']
    assert not bob.get(demo_url + path + '?home_school=長庚大學').json()['plan']['steps']
    assert alice.put(demo_url + path + '/steps/home', json={'revision':1, 'step':{'confirmed':False}}).status_code == 409
    assert alice.post(demo_url + '/demo/reset').ok
    assert alice.get(demo_url + '/account/application-paths').json()['items'] == []
    theirs = bob.get(demo_url + '/account/application-paths').json()
    assert len(theirs['items']) == 1
    # A demo visitor can delete a plan the way a student can.
    gone = bob.delete(demo_url + '/account/application-paths/' + theirs['items'][0]['id'],
        params={'home_school':'長庚大學', 'revision':theirs['revision']})
    assert gone.ok, gone.text
    assert bob.get(demo_url + '/account/application-paths').json()['items'] == []


def test_demo_student_profile_and_navigator_subsidy_sources(demo_url):
    client = visitor(demo_url)
    envelope = client.get(demo_url + '/account/workspace').json()
    assert envelope['exists'] is True
    profile = envelope['workspace']['selection_conditions']['profile']
    assert profile['college'] == '工學院'
    assert profile['department'] == '生物醫學工程學系'
    assert profile['current_year'] == '大三'
    assert profile['degree_level'] == '大學部'
    assert profile['language_test'] == 'toeic'
    assert profile['language_score'] == 750.0
    assert profile['target_term'] == '2027-fall'
    assert profile['academic_year'] == '116'

    dashboard = client.get(demo_url + '/student-dashboard').json()
    doc_titles = [item['title'] for item in dashboard['document_explanations']]
    for reg_code in ('2B00004', '2B00005', '2B00010', '2B00006'):
        assert any(reg_code in title for title in doc_titles), f'missing regulation {reg_code}: {doc_titles}'
    navigator = next(
        (item for item in dashboard['document_explanations'] if '2B00004' in item['title']),
        None,
    )
    assert navigator is not None
    joined_points = ' '.join(navigator['key_points'])
    for expected in ('75,000', '150,000', '60,000', '120,000', '10,000', '30%'):
        assert expected in joined_points
    assert 'b85add3b-7d9e-43ff-b22f-f0657e11765c' in navigator['source']['source_url']
    assert 'e3b68a9a-e820-4614-a799-e88023a40161' in navigator['document_url']
    assert len(dashboard['scholarship_info']) >= 1
    req_docs = ' '.join(detail for group in dashboard['required_documents'] for detail in group['details'])
    for doc_name in ('出國研修申請表', '家長或監護人同意書', '外國語文能力證明', '中文歷年成績單', '在學證明', '讀書計畫'):
        assert doc_name in req_docs


def _valid_report_sections(char_len: int = 310) -> dict[str, str]:
    base = '返國研修心得段落內容，說明選課準備、實作專題、海外日常生活與文化交流收穫。'
    repeats = (char_len // len(base)) + 2
    text = (base * repeats)[:char_len]
    return {
        'preparation': text,
        'academics': text,
        'daily_life': text,
        'extracurricular': text,
    }


def test_school_connector_interface_and_swappability(tmp_path):
    from exchange_info.cgu_demo import MockCguConnector, SchoolConnector

    assert issubclass(MockCguConnector, SchoolConnector)
    for required_method in ('submit_application', 'send_inquiry', 'submit_return_report', 'get_status'):
        assert callable(getattr(SchoolConnector, required_method))

    class IncompleteConnector(SchoolConnector):
        pass

    with pytest.raises(TypeError):
        IncompleteConnector()

    # Verify swapping SchoolConnector implementation requires only replacing the connector class,
    # including UI 6-document precheck uploads, rule-based FAQ lookup, report print, and reset.
    script = """
import os, sys
from fastapi.testclient import TestClient
from exchange_info.cgu_demo import SchoolConnector, create_demo_app

class StubSchoolConnector(SchoolConnector):
    def __init__(self, root):
        self.calls = []
        self.last_docs = []
        self.reports = {}
    def submit_application(self, workspace_id, payload):
        self.calls.append(('submit_application', payload.get('preference_1')))
        self.last_docs = payload.get('documents') or []
        return {'receipt_id': 'CGU-116-1-A9001', 'status': 'submitted', 'status_label': '已送出', 'timeline': []}
    def send_inquiry(self, workspace_id, payload):
        self.calls.append(('send_inquiry', payload.get('question')))
        return {'receipt_id': 'CGU-116-1-Q9001', 'status': 'pending', 'status_label': '待承辦回覆'}
    def submit_return_report(self, workspace_id, payload):
        self.calls.append(('submit_return_report', payload.get('partner_school')))
        rec = {
            'receipt_id': 'CGU-116-1-R9001',
            'status': 'pending_review',
            'status_label': '待承辦審核',
            'student_name': '林小程',
            'student_department': '工學院 生物醫學工程學系（大三）',
            'partner_school': payload.get('partner_school') or '林肯大學 Lincoln University',
            'term': '116-1（2027 秋季）',
            'sections': payload.get('sections') or {},
            'public_consent': True,
            'submitted_at': '2026-11-12T12:00:00+08:00',
        }
        self.reports[rec['receipt_id']] = rec
        return rec
    def get_status(self, workspace_id, receipt_id=None):
        if receipt_id in self.reports:
            return {'found': True, 'kind': 'return_report', 'record': self.reports[receipt_id]}
        return {'stub': True, 'calls': len(self.calls), 'doc_count': len(self.last_docs)}

app = create_demo_app(connector_factory=StubSchoolConnector)
with TestClient(app, base_url='http://testserver') as client:
    headers = {'Origin': 'http://testserver'}
    assert client.get('/').status_code == 200
    for key in ('online_form', 'parent_consent', 'language_proof', 'transcript', 'enrollment_certificate', 'study_plan'):
        up = client.post('/demo/connector/files', data={'doc_key': key},
                         files={'file': (f'{key}.pdf', f'stub-{key}'.encode(), 'application/pdf')}, headers=headers)
        assert up.status_code == 200, up.text
    assert client.get('/demo/connector/status').json()['precheck']['complete'] is True
    assert client.delete('/demo/connector/files/study_plan', headers=headers).status_code == 200
    assert client.get('/demo/connector/status').json()['precheck']['complete'] is False
    assert client.post('/demo/connector/files', data={'doc_key': 'study_plan'},
                       files={'file': ('study_plan.pdf', b'stub-plan', 'application/pdf')}, headers=headers).status_code == 200

    no_plan = client.post('/demo/connector/applications', json={'preference_1': '林肯大學 Lincoln University'}, headers=headers)
    assert no_plan.status_code == 422 and no_plan.json()['code'] == 'missing_application_plan'

    plan_res = client.post('/account/application-paths?home_school=長庚大學', json={
        'revision': 0,
        'home_school': '長庚大學',
        'target_school': '瑞典皇家理工學院 KTH Royal Institute of Technology',
        'academic_year': '116',
        'departure_year': '2027',
        'semester': 'fall',
    }, headers=headers)
    assert plan_res.status_code in (200, 201), plan_res.text
    plan_id = plan_res.json()['plan']['id']

    r1 = client.post('/demo/connector/applications', json={}, headers=headers)
    assert r1.status_code == 201 and r1.json()['application']['receipt_id'] == 'CGU-116-1-A9001'
    assert r1.json()['plan_id'] == plan_id
    reloaded_plan = client.get(f'/account/application-paths/{plan_id}?home_school=長庚大學').json()
    assert reloaded_plan['plan']['steps']['cgu-internal-submit']['confirmed'] is True

    ask_hit = client.post('/demo/connector/ask', json={'question': '請問 116-1 校內申請什麼時候截止？'}, headers=headers)
    assert ask_hit.status_code == 200 and ask_hit.json()['matched'] is True
    ask_miss = client.post('/demo/connector/ask', json={'question': '未收錄的極光觀測選課規定？'}, headers=headers)
    assert ask_miss.status_code == 200 and ask_miss.json()['matched'] is False
    assert ask_miss.json()['inquiry']['receipt_id'] == 'CGU-116-1-Q9001'

    sec_text = '返國研修心得段落內容，說明選課準備、實作專題、海外日常生活與文化交流收穫。' * 12
    r3 = client.post('/demo/connector/return-reports', json={
        'partner_school': '林肯大學 Lincoln University',
        'sections': {'preparation': sec_text, 'academics': sec_text, 'daily_life': sec_text, 'extracurricular': sec_text},
    }, headers=headers)
    assert r3.status_code == 201 and r3.json()['report']['receipt_id'] == 'CGU-116-1-R9001'
    pr = client.get('/demo/connector/return-reports/CGU-116-1-R9001/print')
    assert pr.status_code == 200 and 'CGU-116-1-R9001' in pr.text

    st = client.get('/demo/connector/status').json()
    assert st['stub'] is True and st['calls'] == 3 and st['doc_count'] == 6
    assert client.post('/demo/reset', headers=headers).status_code == 200
    assert client.get('/demo/connector/status').json()['precheck']['complete'] is False
"""
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(('EXCHANGE_', 'SUPABASE', 'GOOGLE_OAUTH', 'SMTP_', 'OPENAI_API_KEY'))}
    res = subprocess.run([sys.executable, '-c', script], env=clean_env, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_html_fixes_hidden_community_fixed_school_and_forbidden_terms():
    demo_raw = platform_html()
    assert '官方合作' not in demo_raw
    assert '模擬・尚未與校方串接' not in demo_raw
    assert '模擬' not in demo_raw
    assert 'SIM-' not in demo_raw
    for forbidden in ('長庚大學官方', '國際處授權', '已與校方系統串接', '校徽'):
        assert forbidden not in demo_raw
    for stale_count in ('75 間', '76 間', '77 間', '75 所', '76 所', '77 所'):
        assert stale_count not in demo_raw
    assert '78 間合作校' in demo_raw

    demo = BeautifulSoup(demo_raw, 'html.parser')
    for hidden_sel in (
        '[data-public-route="feedback"]',
        'a[href="#feedback"]',
        '#detail-tab-community',
        '#feedback',
        '#feedback-thanks',
    ):
        nodes = demo.select(hidden_sel)
        assert nodes, f'expected {hidden_sel} in DOM'
        assert all(n.has_attr('hidden') for n in nodes)

    for visible_forum_sel in (
        '[data-public-route="forum"]',
        'a[href="#forum"]',
        '#community-hub',
        '.pr-forum-preview',
        'a[href="#university-feed"]',
    ):
        nodes = demo.select(visible_forum_sel)
        assert nodes, f'expected {visible_forum_sel} in DOM'
        assert all(not n.has_attr('hidden') for n in nodes)

    switcher = demo.select_one('#school-switcher')
    assert switcher is not None
    assert switcher.has_attr('disabled')
    assert '切換就讀學校' not in switcher.get_text()
    assert '選擇就讀學校' not in switcher.get_text()
    assert demo.select_one('#school-switcher-label').get_text(strip=True) == '長庚大學'
    home_uni_input = demo.select_one('input[name="home_university"]')
    assert home_uni_input is not None and home_uni_input.has_attr('readonly')

    for nav_route in ('forum', 'ask-oia', 'return-report'):
        assert demo.select_one(f'.uniway-public-nav a[data-public-route="{nav_route}"]') is not None
    assert demo.select_one('.uniway-public-nav a[data-public-route="school-connector"]') is None
    assert demo.select_one('#cgu-demo-tools-panel #cgu-demo-connector') is not None
    assert demo.select_one('#cgu-demo-oia-toggle') is not None


def test_demo_forum_preseeds_cgu_exchange_posts_and_comments(demo_url):
    client = visitor(demo_url)
    boards_res = client.get(demo_url + '/community/boards')
    assert boards_res.status_code == 200
    boards = {item['id']: item for item in boards_res.json()}
    assert boards['cgu']['can_read'] is True

    feed_res = client.get(demo_url + '/community/feed?limit=20&sort=latest')
    assert feed_res.status_code == 200
    items = feed_res.json()['items']
    assert len(items) >= 6
    titles = [item['title'] for item in items]
    assert any('慕尼黑工業大學' in title for title in titles)
    assert any('東北大學' in title for title in titles)
    assert any('116-1 出國交換志願填列' in title for title in titles)
    for item in items:
        assert '官方合作' not in item['title']
        assert '校徽' not in item['title']

    cgu_feed = client.get(demo_url + '/community/feed?limit=20&sort=latest&boards=長庚大學').json()['items']
    assert len(cgu_feed) >= 3
    assert all(item['school_name'] == '長庚大學' for item in cgu_feed)

    tum_detail = client.get(demo_url + '/community/posts/cgu-demo-post-tum-exp')
    assert tum_detail.status_code == 200
    assert '一頁讀書計畫' in tum_detail.json()['body']
    tum_comments = client.get(demo_url + '/community/posts/cgu-demo-post-tum-exp/comments?sort=oldest&limit=20')
    assert tum_comments.status_code == 200
    assert tum_comments.json()['discussion_total'] == 2

    bookmark_put = client.put(
        demo_url + '/community/posts/cgu-demo-post-tum-exp/bookmark',
        json={'saved': True},
        headers={'Origin': demo_url},
    )
    assert bookmark_put.status_code == 200
    assert 'cgu-demo-post-tum-exp' in client.get(demo_url + '/community/bookmarks').json()['ids']


def test_upload_hashes_in_memory_never_writes_raw_bytes_to_disk_and_forbids_outbound_network(tmp_path):
    script = """
import hashlib, json, os, pathlib, socket
from fastapi.testclient import TestClient

# Block any non-loopback network or DNS activity
orig_connect = socket.socket.connect
orig_connect_ex = socket.socket.connect_ex
orig_getaddrinfo = socket.getaddrinfo

def _check_addr(address):
    host = address[0] if isinstance(address, tuple) else str(address)
    if host not in ('127.0.0.1', 'localhost', '::1', ''):
        raise AssertionError(f'Forbidden outbound socket connect to {address}')

def guarded_connect(self, address):
    _check_addr(address)
    return orig_connect(self, address)

def guarded_connect_ex(self, address):
    _check_addr(address)
    return orig_connect_ex(self, address)

def guarded_getaddrinfo(host, *args, **kwargs):
    if str(host) not in ('127.0.0.1', 'localhost', '::1', 'testserver'):
        raise AssertionError(f'Forbidden DNS lookup for {host}')
    return orig_getaddrinfo(host, *args, **kwargs)

socket.socket.connect = guarded_connect
socket.socket.connect_ex = guarded_connect_ex
socket.getaddrinfo = guarded_getaddrinfo

from exchange_info.cgu_demo import create_demo_app

sentinel = b'TOP_SECRET_PASSPORT_CONTENT_NEVER_TOUCH_DISK_9f8e7d6c5b4a'
expected_sha = hashlib.sha256(sentinel).hexdigest()
temp_root = pathlib.Path(os.environ['TMP'])

app = create_demo_app()
with TestClient(app, base_url='http://testserver') as client:
    headers = {'Origin': 'http://testserver'}
    home = client.get('/')
    assert home.status_code == 200
    assert '官方合作' not in home.text

    up = client.post(
        '/demo/connector/files',
        data={'doc_key': 'online_form'},
        files={'file': ('secret_passport.pdf', sentinel, 'application/pdf')},
        headers=headers,
    )
    assert up.status_code == 200, up.text
    meta = up.json()['file']
    assert meta['filename'] == 'secret_passport.pdf'
    assert meta['size'] == len(sentinel)
    assert meta['content_type'] == 'application/pdf'
    assert meta['sha256'] == expected_sha
    assert set(meta.keys()) == {'doc_key', 'doc_title', 'filename', 'size', 'content_type', 'sha256', 'uploaded_at'}

    # Exercise remaining connector endpoints under the network guard
    assert client.get('/demo/connector/spec').status_code == 200
    assert client.post('/demo/connector/ask', json={'question': '多益 700 分門檻'}, headers=headers).status_code == 200
    assert client.post('/demo/connector/ask', json={'question': '完全未收錄的北極熊接機問題'}, headers=headers).status_code == 200
    assert client.get('/demo/connector/oia/dashboard').status_code == 200

    # Inspect every single file inside TMP while runtime is still live on disk
    scanned_files = 0
    for file_path in temp_root.rglob('*'):
        if file_path.is_file():
            scanned_files += 1
            raw = file_path.read_bytes()
            assert sentinel not in raw, f'Raw upload bytes leaked onto disk at {file_path}'
    assert scanned_files > 0
"""
    isolated_tmp = tmp_path / 'isolated_tmp'
    isolated_tmp.mkdir()
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(('EXCHANGE_', 'SUPABASE', 'GOOGLE_OAUTH', 'SMTP_', 'OPENAI_API_KEY'))}
    clean_env.update(TMP=str(isolated_tmp), TEMP=str(isolated_tmp), TMPDIR=str(isolated_tmp))
    res = subprocess.run([sys.executable, '-c', script], env=clean_env, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_connector_spec_precheck_submission_ask_report_oia_and_reset(demo_url):
    alice, bob = visitor(demo_url), visitor(demo_url)

    # 1. Integration Spec endpoint
    spec = alice.get(demo_url + '/demo/connector/spec').json()
    assert 'badge' not in spec
    spec_text = json.dumps(spec, ensure_ascii=False)
    assert '模擬' not in spec_text and 'SIM-' not in spec_text
    assert [m['method'] for m in spec['interfaces']] == [
        'submit_application', 'send_inquiry', 'submit_return_report', 'get_status',
    ]
    assert all(m['current_status'] == 'MockCguConnector' for m in spec['interfaces'])
    assert [p['phase'] for p in spec['collaboration_phases']] == [
        '不需校方配合', '小型試辦', '需校方資訊單位',
    ]

    # 2. Cross-Origin CSRF check on new connector endpoints
    for endpoint in ('/demo/connector/applications', '/demo/connector/ask', '/demo/connector/inquiries',
                     '/demo/connector/return-reports', '/demo/connector/oia/actions'):
        bad = alice.post(demo_url + endpoint, json={}, headers={'Origin': 'https://evil.example'})
        assert bad.status_code == 403

    # 3. Precheck blocks missing documents (0 of 5, then 3 of 5)
    initial_status = alice.get(demo_url + '/demo/connector/status').json()
    assert initial_status['precheck']['complete'] is False
    assert len(initial_status['precheck']['missing_documents']) == 6

    no_plan = alice.post(demo_url + '/demo/connector/applications', json={'preference_1': '林肯大學 Lincoln University'})
    assert no_plan.status_code == 422
    assert no_plan.json()['code'] == 'missing_application_plan'

    alice_plan = create(alice, demo_url)['plan']
    plan_id = alice_plan['id']

    blocked = alice.post(demo_url + '/demo/connector/applications', json={'preference_1': '林肯大學 Lincoln University'})
    assert blocked.status_code == 422
    assert len(blocked.json()['missing_documents']) == 6

    # Empty upload & unknown doc_key rejected
    assert alice.post(demo_url + '/demo/connector/files', data={'doc_key': 'online_form'},
                      files={'file': ('empty.pdf', b'', 'application/pdf')}).status_code == 422
    assert alice.post(demo_url + '/demo/connector/files', data={'doc_key': 'unknown_doc'},
                      files={'file': ('x.pdf', b'abc', 'application/pdf')}).status_code == 422

    doc_keys = ['online_form', 'parent_consent', 'language_proof', 'transcript', 'enrollment_certificate', 'study_plan']
    for key in doc_keys[:3]:
        r = alice.post(demo_url + '/demo/connector/files', data={'doc_key': key},
                       files={'file': (f'{key}.pdf', f'sample-{key}'.encode(), 'application/pdf')})
        assert r.status_code == 200
    still_blocked = alice.post(demo_url + '/demo/connector/applications', json={'preference_1': '林肯大學 Lincoln University'})
    assert still_blocked.status_code == 422
    assert {d['key'] for d in still_blocked.json()['missing_documents']} == {'transcript', 'enrollment_certificate', 'study_plan'}

    # Upload remaining 3 documents and submit
    for key in doc_keys[3:]:
        r = alice.post(demo_url + '/demo/connector/files', data={'doc_key': key},
                       files={'file': (f'{key}.pdf', f'sample-{key}'.encode(), 'application/pdf')})
        assert r.status_code == 200

    submitted = alice.post(demo_url + '/demo/connector/applications', json={
        'preference_1': '林肯大學 Lincoln University',
        'preference_2': '嘉泉大學 Gachon University',
    })
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()['plan_id'] == plan_id
    app_rec = submitted.json()['application']
    assert app_rec['plan_id'] == plan_id
    app_id = app_rec['receipt_id']
    assert app_id.startswith('CGU-116-1-A')
    assert app_rec['status'] == 'submitted'
    assert [step['label'] for step in app_rec['timeline']] == ['已送出', '已收件', '要求補件／初審通過']
    synced_plan = alice.get(f'{demo_url}/account/application-paths/{plan_id}?home_school=長庚大學').json()
    assert synced_plan['plan']['steps']['cgu-internal-submit']['confirmed'] is True
    for key in doc_keys:
        assert synced_plan['plan']['steps'][f'cgu-doc-{key}']['confirmed'] is True
    assert synced_plan['progress']['value'] == 14

    # 4. OIA Dashboard preloads 5 fictional records & reflects actions to student + notifications
    oia = alice.get(demo_url + '/demo/connector/oia/dashboard').json()
    assert oia['seed_count'] == 5
    assert any(a['receipt_id'] == app_id for a in oia['inboxes']['applications'])
    assert oia['stats']['school_preferences']

    # Missing reason for request_supplement rejected
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'request_supplement', 'receipt_id': app_id, 'reason': '   ',
    }).status_code == 422

    supp = alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'request_supplement',
        'receipt_id': app_id,
        'reason': '歷年成績單缺少班級排名百分比，請補交教務處核章版。',
    })
    assert supp.status_code == 200
    after_supp = alice.get(demo_url + f'/demo/connector/status?receipt_id={app_id}').json()['record']
    assert after_supp['status'] == 'supplement_requested'
    assert after_supp['status_label'] == '要求補件'
    assert '班級排名' in after_supp['supplement_reason']

    notifs = alice.get(demo_url + '/account/notifications').json()
    assert notifs['unread_count'] >= 1
    assert any(app_id in item['title'] and '補件' in item['title'] for item in notifs['items'])
    assert any(
        f'plan={plan_id}' in (item.get('action_url') or '')
        and 'level=cgu-internal-submit' in (item.get('action_url') or '')
        for item in notifs['items']
    )

    # Confirm receipt & initial approval also work
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'confirm_receipt', 'receipt_id': app_id,
    }).status_code == 200
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'approve_initial', 'receipt_id': app_id,
    }).status_code == 200
    assert alice.get(demo_url + f'/demo/connector/status?receipt_id={app_id}').json()['record']['status_label'] == '初審通過'

    # 5. Ask OIA: rule hit vs miss -> OIA reply & add_to_faq
    hit = alice.post(demo_url + '/demo/connector/ask', json={'question': '請問 116-1 校內申請截止日與領航者補助金額？'}).json()
    assert hit['matched'] is True
    assert hit['mode_label'] == '依國際處公告與常見問題回覆'
    assert hit['inquiry'] is None
    assert any('cgu.edu.tw' in m['source_url'] for m in hit['matches'])

    escalated = alice.post(demo_url + '/demo/connector/inquiries', json={
        'question': '請問 116-1 校內申請截止日與特殊雙重學籍切結？',
        'escalated_from_faq': True,
    })
    assert escalated.status_code == 201
    assert escalated.json()['inquiry']['receipt_id'].startswith('CGU-116-1-Q')

    miss = alice.post(demo_url + '/demo/connector/ask', json={
        'question': '請問紐西蘭基督城冬季無麩質宿舍廚房預約編號怎麼填？',
    }).json()
    assert miss['matched'] is False
    inq_id = miss['inquiry']['receipt_id']
    assert inq_id.startswith('CGU-116-1-Q')

    reply_res = alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'reply_inquiry',
        'receipt_id': inq_id,
        'reply': '無麩質飲食需求可於獲得長庚提名後，在林肯大學住宿申請系統勾選特殊飲食欄位。',
    })
    assert reply_res.status_code == 200
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'add_to_faq',
        'receipt_id': inq_id,
        'keywords': ['無麩質宿舍廚房'],
    }).status_code == 200

    # Asking again now hits the newly added custom FAQ!
    hit_custom = alice.post(demo_url + '/demo/connector/ask', json={'question': '想問無麩質宿舍廚房怎麼申請？'}).json()
    assert hit_custom['matched'] is True
    assert '特殊飲食欄位' in hit_custom['matches'][0]['answer']

    # Also test UI default add_to_faq WITHOUT manual keywords: CJK n-grams match natural follow-ups without generic false positives
    auto_miss = alice.post(demo_url + '/demo/connector/ask', json={
        'question': '請問基督城機場接機預約跟特殊飲食宿舍怎麼登記？',
    }).json()
    assert auto_miss['matched'] is False
    auto_inq_id = auto_miss['inquiry']['receipt_id']
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'reply_inquiry',
        'receipt_id': auto_inq_id,
        'reply': '基督城接機預約連結將於獲得提名後由林肯大學寄發，特殊飲食可於宿舍系統登記。',
    }).status_code == 200
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'add_to_faq',
        'receipt_id': auto_inq_id,
    }).status_code == 200
    auto_hit = alice.post(demo_url + '/demo/connector/ask', json={'question': '請問基督城接機怎麼預約？'}).json()
    assert auto_hit['matched'] is True
    assert '基督城接機預約連結' in auto_hit['matches'][0]['answer']
    unrelated_miss = alice.post(demo_url + '/demo/connector/ask', json={'question': '請問校內體檢諮詢怎麼預約？'}).json()
    assert unrelated_miss['matched'] is False

    # 6. Return Report: >= 300 chars validation, print view, consent gating on public school detail
    short_sections = _valid_report_sections(310)
    short_sections['daily_life'] = '字數不足測試' * 20  # 120 chars < 300
    bad_rpt = alice.post(demo_url + '/demo/connector/return-reports', json={
        'partner_school': '林肯大學 Lincoln University',
        'sections': short_sections,
        'public_consent': True,
    })
    assert bad_rpt.status_code == 422
    assert {s['key'] for s in bad_rpt.json()['short_sections']} == {'daily_life'}

    # Reject unsafe non-http(s) video_url
    bad_video = alice.post(demo_url + '/demo/connector/return-reports', json={
        'partner_school': '林肯大學 Lincoln University',
        'sections': _valid_report_sections(305),
        'video_url': 'javascript:alert(1)',
        'public_consent': True,
    })
    assert bad_video.status_code == 422

    # Private report (public_consent=False) must NOT appear publicly even after OIA approval
    priv_rpt = alice.post(demo_url + '/demo/connector/return-reports', json={
        'partner_school': '嘉泉大學 Gachon University',
        'sections': _valid_report_sections(305),
        'public_consent': False,
    }).json()['report']
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'approve_report', 'receipt_id': priv_rpt['receipt_id'],
    }).status_code == 200
    gachon_public = alice.get(demo_url + '/demo/connector/public-reports?school=嘉泉大學 Gachon University').json()['items']
    assert not any(r['receipt_id'] == priv_rpt['receipt_id'] for r in gachon_public)

    # Consented report (public_consent=True) appears after OIA approval + printable HTML works
    pub_rpt = alice.post(demo_url + '/demo/connector/return-reports', json={
        'partner_school': '林肯大學 Lincoln University',
        'sections': _valid_report_sections(312),
        'video_url': 'https://example.com/cgu-demo-share-video',
        'public_consent': True,
    }).json()['report']
    pub_id = pub_rpt['receipt_id']
    assert pub_id.startswith('CGU-116-1-R')

    print_res = alice.get(demo_url + f'/demo/connector/return-reports/{pub_id}/print')
    assert print_res.status_code == 200
    assert '模擬' not in print_res.text
    assert 'SIM-' not in print_res.text
    assert '展示列印版' not in print_res.text
    assert pub_id in print_res.text

    # Not public before OIA approval
    before_pub = alice.get(demo_url + '/demo/connector/public-reports?school=林肯大學 Lincoln University').json()['items']
    assert not any(r['receipt_id'] == pub_id for r in before_pub)

    # Public after OIA approval
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'approve_report', 'receipt_id': pub_id,
    }).status_code == 200
    after_pub = alice.get(demo_url + '/demo/connector/public-reports?school=林肯大學 Lincoln University').json()['items']
    assert any(r['receipt_id'] == pub_id for r in after_pub)

    # Distinct partner programs sharing a base name must NOT cross-bleed (Minnesota dual degree vs GO Minnesota)
    umn_rpt = alice.post(demo_url + '/demo/connector/return-reports', json={
        'partner_school': '明尼蘇達大學 University of Minnesota',
        'sections': _valid_report_sections(306),
        'public_consent': True,
    }).json()['report']
    assert alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'approve_report', 'receipt_id': umn_rpt['receipt_id'],
    }).status_code == 200
    umn_exact = alice.get(demo_url + '/demo/connector/public-reports', params={'school': '明尼蘇達大學 University of Minnesota'}).json()['items']
    umn_short = alice.get(demo_url + '/demo/connector/public-reports', params={'school': '明尼蘇達大學'}).json()['items']
    go_umn = alice.get(demo_url + '/demo/connector/public-reports', params={'school': '美國明尼蘇達大學 University of Minnesota (GO Minnesota方案)'}).json()['items']
    assert any(r['receipt_id'] == umn_rpt['receipt_id'] for r in umn_exact)
    assert any(r['receipt_id'] == umn_rpt['receipt_id'] for r in umn_short)
    assert not any(r['receipt_id'] == umn_rpt['receipt_id'] for r in go_umn)

    # Mutating preloaded seed records works and is restored cleanly on reset
    mut_seed_1 = alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'approve_initial', 'receipt_id': 'CGU-116-1-A0001',
    })
    assert mut_seed_1.status_code == 200 and mut_seed_1.json()['record']['status'] == 'passed_initial'
    mut_seed_3 = alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'reply_inquiry', 'receipt_id': 'CGU-116-1-Q0001', 'reply': '回覆種子詢問單。',
    })
    assert mut_seed_3.status_code == 200 and mut_seed_3.json()['record']['status'] == 'replied'

    # 7. Visitor isolation: Bob sees none of Alice's records or notifications
    bob_status = bob.get(demo_url + '/demo/connector/status').json()
    assert bob_status['applications'] == []
    assert bob_status['inquiries'] == []
    assert bob_status['return_reports'] == []
    assert bob.get(demo_url + '/account/notifications').json()['unread_count'] == 0

    # 8. Reset wipes ALL newly added data AND restores mutated seed records for Alice
    assert alice.post(demo_url + '/demo/reset').ok
    reset_status = alice.get(demo_url + '/demo/connector/status').json()
    assert reset_status['draft_files'] == {}
    assert reset_status['applications'] == []
    assert reset_status['inquiries'] == []
    assert reset_status['return_reports'] == []
    assert alice.get(demo_url + '/account/notifications').json()['items'] == []
    assert alice.post(demo_url + '/demo/connector/ask', json={'question': '想問無麩質宿舍廚房怎麼申請？'}).json()['matched'] is False
    reset_oia = alice.get(demo_url + '/demo/connector/oia/dashboard').json()
    seed_app_1 = next(a for a in reset_oia['inboxes']['applications'] if a['receipt_id'] == 'CGU-116-1-A0001')
    seed_inq_3 = next(i for i in reset_oia['inboxes']['inquiries'] if i['receipt_id'] == 'CGU-116-1-Q0001')
    assert seed_app_1['status'] == 'submitted'
    assert seed_inq_3['status'] == 'pending'
    for payload in (reset_status, reset_oia, bob.get(demo_url + '/community/feed?limit=20&sort=latest').json()):
        dumped = json.dumps(payload, ensure_ascii=False)
        assert '模擬' not in dumped and 'SIM-' not in dumped and '虛構' not in dumped and '示範資料' not in dumped


def test_phase2_stage_order_and_bidirectional_doc_step_sync(demo_url):
    alice = visitor(demo_url)
    plan = create(alice, demo_url)
    plan_id = plan['plan']['id']
    stages = plan['stages']
    stage0_ids = [lvl['id'] for lvl in stages[0]['levels']]
    stage1_ids = [lvl['id'] for lvl in stages[1]['levels']]
    assert stage0_ids == [
        'home', 'term', 'target', 'cgu-read-guide',
        'check-availability', 'check-college', 'check-degree_level',
        'check-academic_score', 'check-language_score', 'check-workflow',
        'cgu-shortlist',
    ]
    assert 'cgu-check-language' not in stage0_ids
    assert 'check-academic_year' not in stage0_ids
    assert 'check-application_round' not in stage0_ids
    assert stage1_ids == [
        'cgu-doc-online_form', 'cgu-doc-parent_consent',
        'cgu-doc-language_proof', 'cgu-doc-transcript',
        'cgu-doc-enrollment_certificate', 'cgu-doc-study_plan', 'cgu-internal-submit',
    ]
    assert plan['progress'] == {'value': 0, 'total': 34}

    up = alice.post(
        f'{demo_url}/demo/connector/files',
        data={'doc_key': 'online_form'},
        files={'file': ('online_form.pdf', b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n', 'application/pdf')},
    )
    assert up.status_code == 200, up.text
    after_up = alice.get(f'{demo_url}/account/application-paths/{plan_id}?home_school=長庚大學').json()
    assert after_up['plan']['steps']['cgu-doc-online_form']['confirmed'] is True
    assert after_up['progress'] == {'value': 2, 'total': 34}

    rm = alice.delete(f'{demo_url}/demo/connector/files/online_form')
    assert rm.status_code == 200, rm.text
    after_rm = alice.get(f'{demo_url}/account/application-paths/{plan_id}?home_school=長庚大學').json()
    assert after_rm['plan']['steps']['cgu-doc-online_form']['confirmed'] is False
    assert after_rm['progress'] == {'value': 0, 'total': 34}


def test_cgu_level_types_non_116_1_deadlines_and_oia_notice_sync(demo_url):
    alice = visitor(demo_url)
    p116 = create(alice, demo_url)
    lvl116 = {lvl['id']: lvl for stage in p116['stages'] for lvl in stage['levels']}

    assert lvl116['cgu-read-guide']['kind'] == 'confirm'
    assert lvl116['cgu-read-guide']['cgu_level_type'] == 'reading'
    assert lvl116['cgu-read-guide']['no_draft_input'] is True
    guide_sum = lvl116['cgu-read-guide']['guide_summary']
    assert '2026/11/02' in guide_sum['application_period']
    assert '2026/12/21' in guide_sum['deadline']
    assert len(guide_sum['required_documents']) == 6

    assert lvl116['cgu-shortlist']['kind'] == 'note'
    assert lvl116['cgu-shortlist']['cgu_level_type'] == 'select'
    assert lvl116['cgu-shortlist']['no_draft_input'] is True

    for key in ('online_form', 'parent_consent', 'language_proof', 'transcript', 'enrollment_certificate', 'study_plan'):
        doc_lvl = lvl116[f'cgu-doc-{key}']
        assert doc_lvl['kind'] == 'file'
        assert doc_lvl['cgu_level_type'] == 'document'
        assert doc_lvl['no_draft_input'] is (key != 'study_plan')
    assert lvl116['cgu-doc-study_plan'].get('templates') == ['study-plan']
    assert not lvl116['cgu-doc-parent_consent'].get('templates')

    sub116 = lvl116['cgu-internal-submit']
    assert sub116['kind'] == 'submission'
    assert sub116['cgu_level_type'] == 'submission'
    assert sub116['official_deadline_at'] == '2026-12-21T17:00:00+08:00'

    for notice_id, ntype in (('cgu-internal-result', 'oia_notice'), ('cgu-offer', 'partner_notice')):
        nlvl = lvl116[notice_id]
        assert nlvl['kind'] == 'notice'
        assert nlvl['cgu_level_type'] == ntype
        assert nlvl['no_draft_input'] is True
        assert nlvl['external'] is True
        assert nlvl['counted'] is False

    # Non-116-1 plan must never leak 116-1 / 2026/12/21 deadline claims
    p117_res = alice.post(demo_url + '/account/application-paths', json=dict(
        revision=p116['revision'],
        home_school='長庚大學',
        target_school='林肯大學 Lincoln University',
        academic_year='117',
        departure_year='2028',
        semester='fall',
        application_round='117-1（2028 秋季出國）',
    ))
    assert p117_res.status_code == 201, p117_res.text
    p117 = p117_res.json()
    lvl117 = {lvl['id']: lvl for stage in p117['stages'] for lvl in stage['levels']}
    assert '117-1' in lvl117['term']['prompt']
    assert '116-1' not in lvl117['term']['prompt']

    r117 = lvl117['cgu-read-guide']
    assert r117['guide_summary']['application_period'] == '依國際處公告'
    assert r117['guide_summary']['deadline'] == '依國際處公告'
    assert '116-1' not in json.dumps(r117, ensure_ascii=False)
    assert '2026/12/21' not in json.dumps(r117, ensure_ascii=False)

    s117 = lvl117['cgu-internal-submit']
    assert s117['official_deadline_at'] is None
    assert s117['deadline_confirmed'] is False
    assert '依國際處公告' in s117['prompt']
    assert '116-1' not in s117['title'] + s117['prompt']
    assert '2026/12/21' not in s117['title'] + s117['prompt']

    # Custom written study_plan draft must survive precheck file upload & deletion
    draft_text = '一、赴外研修動機：深入生物醫學工程實驗室課程。\n二、返國抵免規劃：對應三年級選修 6 學分。'
    saved_draft = alice.put(
        f"{demo_url}/account/application-paths/{p116['plan']['id']}/steps/cgu-doc-study_plan",
        params={'home_school': '長庚大學'},
        json={'revision': p117['revision'], 'step': {'value': draft_text, 'confirmed': False}},
    )
    assert saved_draft.status_code == 200, saved_draft.text
    up_sp = alice.post(
        demo_url + '/demo/connector/files',
        data={'doc_key': 'study_plan'},
        files={'file': ('cgu-study-plan.txt', draft_text.encode('utf-8'), 'text/plain')},
    )
    assert up_sp.status_code == 200, up_sp.text
    after_up_sp = alice.get(f"{demo_url}/account/application-paths/{p116['plan']['id']}?home_school=長庚大學").json()
    assert after_up_sp['plan']['steps']['cgu-doc-study_plan']['value'] == draft_text
    assert after_up_sp['plan']['steps']['cgu-doc-study_plan']['confirmed'] is True
    assert alice.delete(demo_url + '/demo/connector/files/study_plan').status_code == 200
    after_rm_sp = alice.get(f"{demo_url}/account/application-paths/{p116['plan']['id']}?home_school=長庚大學").json()
    assert after_rm_sp['plan']['steps']['cgu-doc-study_plan']['value'] == draft_text
    assert after_rm_sp['plan']['steps']['cgu-doc-study_plan']['confirmed'] is False

    # OIA workbench actions sync cgu-internal-result without marking confirmed=True
    for k in ('online_form', 'parent_consent', 'language_proof', 'transcript', 'enrollment_certificate', 'study_plan'):
        assert alice.post(
            demo_url + '/demo/connector/files',
            data={'doc_key': k},
            files={'file': (f'{k}.pdf', b'%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n', 'application/pdf')},
        ).status_code == 200
    sub_app = alice.post(demo_url + '/demo/connector/applications', json={
        'plan_id': p116['plan']['id'],
        'preference_1': '林肯大學 Lincoln University',
    })
    assert sub_app.status_code == 201, sub_app.text
    rid = sub_app.json()['application']['receipt_id']

    supp = alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'request_supplement',
        'receipt_id': rid,
        'reason': '請補成績單排名頁',
    })
    assert supp.status_code == 200
    plan_after_supp = alice.get(f"{demo_url}/account/application-paths/{p116['plan']['id']}?home_school=長庚大學").json()
    res_step = plan_after_supp['plan']['steps']['cgu-internal-result']
    assert res_step['confirmed'] is False
    assert rid in res_step['value'] and '請補成績單排名頁' in res_step['value']

    appr = alice.post(demo_url + '/demo/connector/oia/actions', json={
        'action': 'approve_initial',
        'receipt_id': rid,
    })
    assert appr.status_code == 200
    plan_after_appr = alice.get(f"{demo_url}/account/application-paths/{p116['plan']['id']}?home_school=長庚大學").json()
    res_step2 = plan_after_appr['plan']['steps']['cgu-internal-result']
    assert res_step2['confirmed'] is False
    assert '初審通過' in res_step2['value']

