from server.services import library_ranks


def test_rank_metadata_is_cached_and_scheduled_once(tmp_path, monkeypatch):
    path = tmp_path / "rank.json"
    monkeypatch.setattr(library_ranks, "_path", lambda entry: path)
    monkeypatch.setattr(
        library_ranks, "_extract",
        lambda entry: ({"123": {"type": 12, "new": 18}}, "Competitive", None, None),
    )

    class Jobs:
        work = None

        def submit(self, kind, work):
            assert kind == "library-ranks"
            self.work = work

    jobs = Jobs()
    entries = [{"id": "demo"}]
    assert library_ranks.read_ranks(entries[0]) is None
    assert library_ranks.schedule(jobs, entries)
    assert library_ranks.schedule(jobs, entries)
    jobs.work(lambda *args: None, lambda: False)
    assert library_ranks.read_ranks(entries[0])["123"]["new"] == 18
    assert not library_ranks.schedule(jobs, entries)
