"""Run the inbox browser fixtures against an explicitly selected test cluster."""
import json
import os
from pathlib import Path
import sys

from sqlalchemy import text


def main():
    required = ('POSTGRES_HOST', 'POSTGRES_PORT', 'POSTGRES_DB', 'POSTGRES_USER', 'POSTGRES_PASSWORD',
                'UPLOAD_ROOT', 'CORS_ORIGINS', 'LOOPMATE_TEST_CLUSTER', 'LOOPMATE_TEST_DATABASE')
    if any(not os.environ.get(key) for key in required):
        sys.exit('Set all test connection, upload, origin and identity variables before starting.')
    if (os.environ['POSTGRES_HOST'] != '127.0.0.1' or int(os.environ['POSTGRES_PORT']) == 5432
            or os.environ['POSTGRES_DB'] != os.environ['LOOPMATE_TEST_DATABASE']):
        sys.exit('Expected the mapped loopback port and dedicated test database.')
    # Override .env before importing the application or constructing its engine.
    os.environ.update(AI_API_KEY='', AI_MODEL='offline-fixture', AI_CHAT_URL='http://127.0.0.1:1/disabled')
    api = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(api))
    from app.core.database import engine
    from app.services import extraction
    from fastapi import HTTPException
    import uvicorn

    with engine.connect() as db:
        identity = db.execute(text('SELECT system_identifier::text, current_database(), current_user, rolsuper '
                                   'FROM pg_control_system(), pg_roles WHERE rolname=current_user')).one()
        if tuple(identity) != (os.environ['LOOPMATE_TEST_CLUSTER'], os.environ['POSTGRES_DB'],
                               os.environ['POSTGRES_USER'], False):
            sys.exit('Database identity mismatch.')
        if db.scalar(text('SELECT version_num FROM alembic_version')) not in ('d39f0c4d812b', 'a4d18c930b72'):
            sys.exit('Unexpected schema version.')

    cases = json.loads((api / 'tests/fixtures/inbox_v2_cases.json').read_text('utf8'))
    responses = {case['raw']: case['proposal'] for case in cases}
    task = '请整理一份产品访谈提纲'
    constraint = '不得在提纲中包含客户姓名'
    responses[f'{task}。{constraint}。'] = {
        'items': [{'id': 't', 'kind': 'task', 'text': '整理产品访谈提纲', 'evidence': [task]},
                  {'id': 'c', 'kind': 'constraint', 'strength': 'mandatory', 'text': constraint,
                   'evidence': [constraint]}],
        'links': [{'from': 'c', 'to': 't', 'relation': 'applies_to', 'evidence': [constraint]}],
    }

    def extract_fixture(raw):
        if raw not in responses:
            raise HTTPException(502, '离线演示未配置此样本')
        return json.dumps(responses[raw], ensure_ascii=False)

    extraction.extract_v2 = extract_fixture
    if '--growth' in sys.argv[1:]:
        examples = json.loads((api / 'tests/fixtures/growth_demo.json').read_text('utf8'))

        def growth_fixture(raw, instructions):
            data = json.loads(raw)
            for key, field in [('feedback', '反馈原文'), ('report', '要求原文')]:
                if data.get(field) == examples[key]['raw']:
                    return json.dumps(examples[key]['response'], ensure_ascii=False)
            raise HTTPException(502, '离线演示未配置此成长样本')

        extraction.chat_json = growth_fixture
    uvicorn.run('app.main:app', host='127.0.0.1', port=8147, access_log=False)


if __name__ == '__main__':
    main()
