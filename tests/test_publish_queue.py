from pathlib import Path
from services.publish.publish_queue import PublishItem, enqueue, iter_queue, update_status, filter_items, save_full


def test_publish_queue_roundtrip(tmp_path, monkeypatch):
    # Redirect queue path to temp
    from services.publish import publish_queue as pq
    monkeypatch.setattr(pq, 'QUEUE_PATH', tmp_path / 'queue.jsonl', raising=False)
    pq.QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)

    item = PublishItem(id="hl_x", story="Demo", kind="highlight", mp4=str(tmp_path/"x.mp4"))
    enqueue(item)
    items = iter_queue()
    assert len(items) == 1
    assert items[0]["id"] == "hl_x"

    # Update status
    ok = update_status("hl_x", None, platform="youtube", status="published")
    assert ok
    items2 = iter_queue()
    assert items2[0]["status"] == "published"
    assert items2[0]["platform"] == "youtube"

    # Filter helpers
    only_hl = filter_items(kind="highlight")
    assert len(only_hl) == 1
