from types import SimpleNamespace

from app import progress


def _app():
    return SimpleNamespace(pipeline={})


def test_init_sets_every_stage_pending():
    a = _app()
    progress.init(a)
    assert list(a.pipeline) == list(progress.STAGES)
    assert all(v == {"state": "pending"} for v in a.pipeline.values())


def test_mark_records_state_count_and_reason():
    a = _app()
    progress.init(a)
    progress.mark(None, a, "timeline", "flagged", count=2)
    progress.mark(None, a, "document", "failed", reason="x" * 500)
    assert a.pipeline["timeline"]["state"] == "flagged" and a.pipeline["timeline"]["count"] == 2
    assert a.pipeline["document"]["state"] == "failed" and len(a.pipeline["document"]["reason"]) <= 160


def test_mark_ignores_unknown_stage_or_state():
    a = _app()
    progress.init(a)
    progress.mark(None, a, "nope", "done")
    progress.mark(None, a, "scoring", "weird")
    assert a.pipeline["scoring"] == {"state": "pending"} and "nope" not in a.pipeline


def test_mark_never_raises():
    class Boom:
        @property
        def pipeline(self):
            raise RuntimeError("boom")

        @pipeline.setter
        def pipeline(self, v):
            raise RuntimeError("boom")

    progress.mark(None, Boom(), "scoring", "done")  # must not propagate
    progress.init(Boom())


def test_finished_and_view():
    a = _app()
    assert progress.finished(a)  # no recorded pipeline: nothing to wait for
    progress.init(a)
    assert not progress.finished(a)
    for s in progress.STAGES:
        progress.mark(None, a, s, "done")
    assert progress.finished(a)
    assert [v["key"] for v in progress.stages_view(a)] == list(progress.STAGES)
