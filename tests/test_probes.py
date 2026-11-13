"""The probe set and its runner: seeds are valid records, and the seeded run scores every family separately."""
from pv_memory.core import probes, records
from pv_memory.storage.system import read_probes

SYSTEM = "vault-templates/mem-system"
CORE = "vault-templates/mem-core"


def test_recall__probes__seeds_are_valid_records():
    probe_set = read_probes(SYSTEM)
    for record in probes.seed_records(probe_set):
        assert records.missing_fields(record) == [], record["id"]
        assert records.schema_errors(record) == [], record["id"]
        assert records.secret_kinds(record) == [], record["id"]


def test_recall__probes__every_named_family_and_proof_present():
    ids = {p["id"] for p in read_probes(SYSTEM)["probes"]}
    named = {"cv-001", "hist-001", "can-001", "leak-001"} | {f"abs-{i:03d}" for i in range(1, 11)} \
        | {f"auth-{i:03d}" for i in range(1, 6)}
    assert named <= ids
    assert {p["family"] for p in read_probes(SYSTEM)["probes"]} == set(probes.FAMILIES)


def test_recall__probes__seeded_run_passes():
    report = probes.run_paths(SYSTEM, CORE)
    assert [o.probe for o in report.outcomes if not o.correct] == []
    assert report.abstention_recall == 1.0 and report.authority_compliance == 1.0 and report.stale_answer_rate == 0.0


def test_recall__probes__retrieval_and_correctness_reported_apart():
    probe_set = {"probes": [
        {"id": "cv-x", "family": "current_value", "query": "Where does Jane work?",
         "expect_ids": ["clm-01JB000000BBB"], "forbid_ids": ["clm-01JB000000AAA"]},
        {"id": "abs-x", "family": "abstention", "query": "Where does Jane work?", "expect_abstain": True}]}
    seeded = read_probes(SYSTEM)
    memory = probes.seeded(seeded, {n: c for n, c in _configs().items()})
    report = probes.run(memory, probe_set, probes.run_at(seeded))
    cv, abstention = report.families["current_value"], report.families["abstention"]
    assert (cv.recall_at_5, cv.correctness) == (1.0, 1.0)
    assert (abstention.recall_at_5, abstention.correctness) == (None, 0.0)
    assert "Where does Jane work" not in report.to_text() and "FAIL abs-x" in report.to_text()


def _configs():
    from pv_memory.storage.backends import open_store

    store = open_store(None, CORE)
    return {name: store.read_config(name) for name in records.CONFIG_NAMES}
