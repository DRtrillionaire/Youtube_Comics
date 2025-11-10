from fastapi.testclient import TestClient
from pathlib import Path
import json

from weekly_api import app
from services.publish.publish_queue import PublishItem, enqueue

client = TestClient(app)


def setup_module(module):
    # Prepare queue entries
    ws = Path.cwd()
    # ensure queue file resets
    qpath = ws / 'data' / 'publish' / 'queue.jsonl'
    if qpath.exists():
        qpath.unlink()
    enqueue(PublishItem(id='hl_a', story='Infinite Crisis', kind='highlight', mp4='/tmp/a.mp4', variant='9x16'))
    enqueue(PublishItem(id='hl_b', story='Infinite Crisis', kind='highlight', mp4='/tmp/b.mp4', variant='16x9'))
    enqueue(PublishItem(id='ep_001', story='Infinite Crisis', kind='episode', mp4='/tmp/ep001.mp4'))


def test_queue_filter_highlights_only():
    res = client.get('/api/publish/queue', params={'kind': 'highlight'})
    assert res.status_code == 200
    data = res.json()
    assert data['count'] == 2
    ids = {i['id'] for i in data['items']}
    assert 'hl_a' in ids and 'hl_b' in ids


def test_queue_filter_story():
    res = client.get('/api/publish/queue', params={'story': 'Infinite Crisis'})
    assert res.status_code == 200
    data = res.json()
    assert data['count'] >= 3


def test_queue_filter_kind_episode():
    res = client.get('/api/publish/queue', params={'kind': 'episode'})
    assert res.status_code == 200
    data = res.json()
    assert data['count'] == 1
    assert data['items'][0]['id'] == 'ep_001'
