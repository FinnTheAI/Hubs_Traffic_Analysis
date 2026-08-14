from types import SimpleNamespace

from scripts.preflight import selected_hubs_match_items


def make_task(snapshot_hub_ids: list[int], item_hub_ids: list[int]):
    return SimpleNamespace(
        snapshots=[SimpleNamespace(hub_id=hub_id) for hub_id in snapshot_hub_ids],
        items=[SimpleNamespace(hub_id=hub_id) for hub_id in item_hub_ids],
    )


def test_preflight_accepts_an_eleven_hub_task_when_items_match_snapshots():
    hub_ids = list(range(1, 12))

    assert selected_hubs_match_items(make_task(hub_ids, hub_ids * 96)) is True


def test_preflight_rejects_items_for_a_hub_missing_from_the_task_snapshots():
    assert selected_hubs_match_items(make_task([1, 2], [1, 2, 3])) is False
