import csv
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from research.evaluation import CLAIM_REVIEW, RELEVANCE, quality_metrics, relevance_labels, stimuli
from research.experiment import CONDITIONS, generation_inputs, load_bundle, rank_bundle, read_json, write_csv, write_json
from research.metrics import agreement, paired_difference, ranking_metrics
from research.run import generate, main
from research.schemas import Explanation
from research.synthetic_fixture import create


def test_ranking_metric_definitions_and_empty_denominators():
    result = ranking_metrics(["low", "high", "medium"], {"low": 0, "high": 3, "medium": 2}, [1, 3], 2)
    assert result["precision@1"] == 0
    assert result["precision@3"] == pytest.approx(2 / 3)
    assert result["recall@3"] == 1
    assert result["mrr"] == .5
    assert 0 < result["ndcg@3"] < 1
    assert ranking_metrics(["only"], {"only": 0}, [1], 2) == {
        "precision@1": 0, "recall@1": None, "mrr": None, "ndcg@1": None,
    }
    assert ranking_metrics(["high", "medium"], {"high": 3, "medium": 2}, [3], 2)["ndcg@3"] == 1


def test_agreement_and_paired_resampling():
    assert agreement([(0, 0), (3, 3)], 3)["quadratic_kappa"] == 1
    assert agreement([(0, 3), (3, 0)], 3)["quadratic_kappa"] == -1
    assert agreement([(2, 2)], 3)["quadratic_kappa"] is None
    args = ({"a": .5, "b": 0, "excluded": None}, {"a": 1, "b": .1, "excluded": 1}, 42, 500)
    actual = paired_difference(*args, synthetic=False)
    assert actual == paired_difference(*args, synthetic=False)
    assert actual["n"] == 2 and actual["mean_delta"] == .3
    assert actual["ci_low"] == .1 and actual["ci_high"] == .5
    assert paired_difference(*args, synthetic=True)["ci_low"] is None


@pytest.fixture
def fixture_bundle(tmp_path):
    directory = tmp_path / "bundle"
    create(directory)
    return directory


def test_frozen_rankers_masks_and_controlled_context(fixture_bundle):
    config, cases, careers, evidence, _ = load_bundle(fixture_bundle)
    ranks, features, weights = rank_bundle(config, cases, careers)
    assert len(CONDITIONS) == 11
    for condition, active in CONDITIONS.items():
        assert {key for key, value in weights[condition].items() if value} == set(active)
    assert all(arms["D"] is arms["E"] is arms["F"] for arms in ranks.values())
    inputs = dict(generation_inputs(config, cases, ranks, features, evidence))
    for (case, career, arm), context in inputs.items():
        if arm == "E":
            with_evidence = inputs[case, career, "F"]
            assert not context["sources"] and with_evidence["sources"]
            assert context == dict(with_evidence, sources=[])
            assert case not in json.dumps(context)
    (fixture_bundle / "cases.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="Frozen inputs changed"):
        load_bundle(fixture_bundle)


def test_independent_labels_reject_duplicate_and_missing_ratings(fixture_bundle, tmp_path):
    _, cases, careers, _, _ = load_bundle(fixture_bundle)
    ratings = list(csv.DictReader((fixture_bundle / "relevance.csv").read_text().splitlines()))
    path = tmp_path / "ratings.csv"
    write_csv(path, RELEVANCE, [*ratings, ratings[0]])
    with pytest.raises(ValueError, match="duplicated"):
        relevance_labels(path, cases, careers, 2)
    write_csv(path, RELEVANCE, ratings[1:])
    with pytest.raises(ValueError, match="independent labels"):
        relevance_labels(path, cases, careers, 2)


def test_unknown_citation_fails_and_unreviewed_claim_stays_blank(fixture_bundle):
    config, cases, careers, evidence, _ = load_bundle(fixture_bundle)
    ranks, features, _ = rank_bundle(config, cases, careers)
    path = fixture_bundle / "generations.json"
    generations = read_json(path)
    row = next(row for row in generations["records"] if row["condition"] == "F")
    row["output"]["claims"][0]["citation_ids"] = ["unknown"]
    write_json(path, generations)
    public, mapping, _ = stimuli(config, cases, ranks, features, evidence, path)
    quality = quality_metrics(config, public, mapping, evidence)
    corrupt, = [result for result in quality if result["case_id"] == row["case_id"] and
                result["condition"] == "F" and result["metric"] == "citations_correct"]
    assert corrupt["value"] == 0
    assert all(result["value"] is None for result in quality if result["metric"] == "factual")
    row["input_sha256"] = "0" * 64
    write_json(path, generations)
    with pytest.raises(ValueError, match="frozen ranking"):
        stimuli(config, cases, ranks, features, evidence, path)


def test_cli_reproducible_exports(fixture_bundle, tmp_path, monkeypatch):
    root = fixture_bundle
    packet = tmp_path / "packet"
    shared = [str(root), "--generations", str(root / "generations.json")]
    main(["prepare", *shared, "--output", str(packet)])
    assert all("condition" not in row for row in read_json(packet / "review_packet.json"))
    assert all("rank" not in row for row in read_json(packet / "relevance_packet.json"))
    assert tuple(next(csv.reader((packet / "claim_reviews.template.csv").read_text().splitlines()))) == CLAIM_REVIEW
    dirs = [tmp_path / "first", tmp_path / "second"]
    for directory in dirs:
        main(["evaluate", *shared, "--relevance", str(root / "relevance.csv"),
              "--claim-reviews", str(root / "claim_reviews.csv"),
              "--usefulness", str(root / "usefulness.csv"), "--output", str(directory)])
    for file in dirs[0].iterdir():
        assert file.read_bytes() == (dirs[1] / file.name).read_bytes()
    assert "SYNTHETIC PIPELINE TEST" in (dirs[0] / "ranking.svg").read_text(encoding="utf-8")
    assert "SYNTHETIC PIPELINE TEST" in (dirs[0] / "usefulness.svg").read_text(encoding="utf-8")
    with (dirs[0] / "paired_differences.csv").open() as stream:
        results = list(csv.DictReader(stream))
    assert all(not row["ci_low"] and not row["ci_high"] for row in results)
    assert all(row["data_kind"] == "synthetic_fixture" for row in results)
    assert Path(dirs[0] / "rater_agreement.csv").is_file()
    monkeypatch.setenv("CAREERNOVA_RESEARCH_OUTPUT", str(dirs[0]))
    # Execute notebook analysis cells without requiring the optional Jupyter renderer.
    display = ModuleType("IPython.display")
    display.display = lambda value: None
    display.SVG = lambda *, filename: Path(filename).read_text(encoding="utf-8")
    monkeypatch.setitem(sys.modules, "IPython.display", display)
    for notebook in (Path(__file__).parent / "notebooks").glob("*.ipynb"):
        namespace = {}
        for cell in read_json(notebook)["cells"]:
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), str(notebook), "exec"), namespace)


def test_live_generation_contract_with_mocked_provider(fixture_bundle, tmp_path, monkeypatch):
    import openai
    from app.config import Settings

    config, cases, careers, evidence, _ = load_bundle(fixture_bundle)
    config = config.model_copy(update={"explanation_model": "mock-model-snapshot"})
    ranks, features, _ = rank_bundle(config, cases, careers)
    requests = []

    def response(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(model="mock-model-snapshot",
                               output_parsed=Explanation(summary="Pipeline test", claims=[]))

    monkeypatch.setenv("OPENAI_API_KEY", "fake-fixture-key")
    assert Settings().openai_api_key
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(parse=response)))
    output = tmp_path / "generated.json"
    generate(SimpleNamespace(output=output, approve_provider=False), config, cases, ranks, features, evidence)
    public, mapping, status = stimuli(config, cases, ranks, features, evidence, output)
    assert len(requests) == 6 and len(public) == 9
    assert all(item["status"] == "ready" for item in status)
    assert set(mapping.values()) == {"D", "E", "F"}
    assert {request["model"] for request in requests} == {"mock-model-snapshot"}
    assert all(not request["store"] for request in requests)
    assert sum(bool(json.loads(request["input"])["sources"]) for request in requests) == 3
