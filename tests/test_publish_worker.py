from services.publish.publish_queue import PublishItem, enqueue, iter_queue
from services.publish.worker import process_once


def test_worker_process_once(tmp_path, monkeypatch):
    # Redirect queue file to temp for isolated test
    from services.publish import publish_queue as pq
    monkeypatch.setattr(pq, 'QUEUE_PATH', tmp_path / 'queue.jsonl', raising=False)
    pq.QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)

    enqueue(PublishItem(id='hl_w1', story='Demo', kind='highlight', mp4=str(tmp_path/'a.mp4')))
    enqueue(PublishItem(id='hl_w2', story='Demo', kind='highlight', mp4=str(tmp_path/'b.mp4')))

    changed = process_once(kind='highlight')
    assert changed == 2
    items = iter_queue()
    assert all(i['status']=='published' for i in items)
