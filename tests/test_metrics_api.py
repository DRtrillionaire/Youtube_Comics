from fastapi.testclient import TestClient
from weekly_api import app
from services.publish.publish_queue import PublishItem, enqueue
from pathlib import Path

client = TestClient(app)


def setup_module(module):
    # ensure queue has entries
    enqueue(PublishItem(id='hl_test_m', story='Infinite Crisis', kind='highlight', mp4='/tmp/x.mp4', variant='9x16'))
    enqueue(PublishItem(id='ep_test_m', story='Infinite Crisis', kind='episode', mp4='/tmp/y.mp4'))


def test_metrics_root():
    res = client.get('/api/metrics')
    assert res.status_code == 200
    data = res.json()
    assert 'highlight_total' in data
    assert 'queue_counts' in data


def test_publish_queue_summary():
    res = client.get('/api/publish/queue/summary')
    assert res.status_code == 200
    data = res.json()
    assert 'summary' in data
    assert 'highlight' in data['summary']
