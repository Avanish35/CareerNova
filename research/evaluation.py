"""Evaluate frozen rankings and separately collected blinded annotations."""
import csv
from collections import defaultdict
from itertools import combinations
from statistics import mean, median

from .experiment import (
    CONDITIONS, fingerprint, generation_inputs, indexed, rank_bundle, read_json, request_hash, write_csv, write_json,
)
from .metrics import agreement, paired_difference, ranking_metrics
from .schemas import Generation, ID
from pydantic import TypeAdapter

IDENTIFIER = TypeAdapter(ID)
RELEVANCE = ("case_id", "career_id", "rater_id", "relevance")
CLAIM_REVIEW = ("review_id", "claim_id", "rater_id", "grounded", "factual", "citations_correct")
USEFULNESS = ("review_id", "rater_id", "usefulness", "clarity_before", "clarity_after",
              "confidence_before", "confidence_after")


def csv_rows(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != columns:
            raise ValueError(f"Unexpected columns in {path.name}")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed row in {path.name}")
            IDENTIFIER.validate_python(row["rater_id"])
            yield row


def score(text, minimum, maximum, *, optional=False):
    if optional and text == "":
        return None
    allowed = {str(value) for value in range(minimum, maximum + 1)}
    if text not in allowed:
        raise ValueError(f"Expected an integer from {minimum} through {maximum}")
    return int(text)


def relevance_labels(path, cases, careers, minimum_raters):
    by_item, by_rater = defaultdict(list), defaultdict(dict)
    for row in csv_rows(path, RELEVANCE):
        case, career, rater = (row[key] for key in RELEVANCE[:3])
        if case not in cases or career not in careers or (case, career) in by_rater[rater]:
            raise ValueError("Relevance row is duplicated or outside the frozen candidate pool")
        grade = score(row["relevance"], 0, 3)
        by_item[case, career].append(grade)
        by_rater[rater][case, career] = grade
    if any(len(by_item[case, career]) < minimum_raters for case in cases for career in careers):
        raise ValueError("Every case–career pair needs the configured number of independent labels")
    consensus = {case: {career: median(by_item[case, career]) for career in careers} for case in cases}
    pairs = []
    for left, right in combinations(sorted(by_rater), 2):
        first, second = by_rater[left], by_rater[right]
        ratings = [(first[key], second[key]) for key in sorted(first.keys() & second.keys())]
        pairs.append({"rater_a": left, "rater_b": right, **agreement(ratings, 3)})
    return consensus, pairs


def stimuli(config, cases, ranks, normalized, evidence, generations_path=None):
    expected = dict(generation_inputs(config, cases, ranks, normalized, evidence))
    generated = {}
    if generations_path:
        document = read_json(generations_path)
        if document["model"] != config.explanation_model or document["prompt_version"] != config.prompt_version:
            raise ValueError("Generation manifest does not match the configured model and prompt")
        generated = indexed([Generation.model_validate(row) for row in document["records"]],
                            lambda row: (row.case_id, row.career_id, row.condition))
        resolved_models = {row.provider_model for row in generated.values() if row.output is not None}
        if config.data_kind == "approved_study" and (None in resolved_models or len(resolved_models) > 1):
            raise ValueError("Successful study generations must use one recorded provider model snapshot")
        for key, row in generated.items():
            if key not in expected or row.input_sha256 != request_hash(config, expected[key]):
                raise ValueError("Generation does not match its frozen ranking and evidence input")
            if (row.output is None) == (row.error is None):
                raise ValueError("A generation must have exactly one of output or error")
    public, mapping = {}, {}
    statuses = []
    for case, variants in sorted(ranks.items()):
        for match in variants["D"][:config.explanation_top_k]:
            career = match["career_id"]
            for arm in ("D", "E", "F"):
                result = generated.get((case, career, arm))
                status = {"case_id": case, "career_id": career, "condition": arm,
                          "retrieved_passages": len(evidence.get((case, career), [])) if arm == "F" else 0}
                if arm == "D":
                    summary = f"This career ranked {match['rank']} with {match['compatibility']:.1%} compatibility."
                    contributions = [(key, dim["contribution"]) for key, dim in match["dimensions"].items()
                                     if dim["contribution"] is not None]
                    if contributions:
                        strongest = max(contributions, key=lambda pair: pair[1])[0].replace("_", " ")
                        summary += f" The largest score contribution came from {strongest}."
                    claims = []
                elif result and result.output:
                    summary = result.output.summary
                    claims = [claim.model_dump() for claim in result.output.claims]
                else:
                    statuses.append(dict(status, status=result.error if result else "missing_generation"))
                    continue
                claims = [dict(claim, claim_id=f"c{i}") for i, claim in enumerate(claims, 1)]
                body = {"case_id": case, "career_id": career, "career_title": match["title"], "rank": match["rank"],
                        "summary": summary, "claims": claims}
                review_id = fingerprint([config.seed, arm, body])[:24]
                if review_id in public:
                    raise ValueError("Review identifier collision")
                public[review_id] = dict(body, review_id=review_id)
                mapping[review_id] = arm
                statuses.append(dict(status, status="ready"))
    return dict(sorted(public.items())), mapping, statuses


def quality_metrics(config, public, mapping, evidence, claim_path=None, usefulness_path=None):
    votes = defaultdict(list)
    seen = set()
    for row in csv_rows(claim_path, CLAIM_REVIEW) if claim_path else ():
        review, claim_id, rater = (row[name] for name in CLAIM_REVIEW[:3])
        stimulus = public.get(review)
        claims = {claim["claim_id"]: claim for claim in stimulus["claims"]} if stimulus else {}
        if claim_id not in claims or (review, claim_id, rater) in seen:
            raise ValueError("Duplicate or unknown claim review")
        seen.add((review, claim_id, rater))
        claims_have_cites = bool(claims[claim_id]["citation_ids"])
        citation_vote = score(row["citations_correct"], 0, 1, optional=True)
        if not claims_have_cites and citation_vote is not None:
            raise ValueError("Citation correctness is undefined for uncited claims")
        for metric in ("grounded", "factual"):
            value = score(row[metric], 0, 1, optional=True)
            if value is not None:
                votes[review, claim_id, metric].append(value)
        if citation_vote is not None:
            votes[review, claim_id, "citations_correct"].append(citation_vote)
    usefulness = defaultdict(list)
    seen = set()
    for row in csv_rows(usefulness_path, USEFULNESS) if usefulness_path else ():
        review, rater = row["review_id"], row["rater_id"]
        if review not in public or (review, rater) in seen:
            raise ValueError("Duplicate or unknown usefulness review")
        seen.add((review, rater))
        usefulness[review, "usefulness"].append(score(row["usefulness"], 1, 5))
        for concept in ("clarity", "confidence"):
            before = score(row[f"{concept}_before"], 1, 5, optional=True)
            after = score(row[f"{concept}_after"], 1, 5, optional=True)
            if (before is None) != (after is None):
                raise ValueError("Both pre/post values are required for a change score")
            if before is not None:
                usefulness[review, f"{concept}_change"].append(after - before)

    rows = []
    for review, stimulus in public.items():
        arm = mapping[review]
        case, career = stimulus["case_id"], stimulus["career_id"]
        allowed = {source.source_id for source in evidence.get((case, career), [])} if arm == "F" else set()
        metrics = defaultdict(list)
        counts = defaultdict(int)
        for claim in stimulus["claims"]:
            ids = claim["citation_ids"]
            for metric in ("grounded", "factual", "citations_correct"):
                if metric == "citations_correct" and not ids:
                    continue
                counts[metric] += 1
                ratings = votes[review, claim["claim_id"], metric]
                if metric == "citations_correct" and (len(set(ids)) != len(ids) or set(ids) - allowed):
                    metrics[metric].append(0)
                elif len(ratings) >= config.min_raters:
                    metrics[metric].append(mean(ratings))
        for metric in ("grounded", "factual", "citations_correct", "citation_coverage"):
            values = metrics[metric] if metric != "citation_coverage" else [
                int(bool(claim["citation_ids"])) for claim in stimulus["claims"]
            ]
            eligible = counts[metric] if metric != "citation_coverage" else len(stimulus["claims"])
            rows.append({"case_id": case, "career_id": career, "condition": arm, "metric": metric,
                         "value": mean(values) if values else None, "n": len(values), "eligible": eligible})
        for metric in ("usefulness", "clarity_change", "confidence_change"):
            values = usefulness[review, metric]
            rows.append({"case_id": case, "career_id": career, "condition": arm, "metric": metric,
                         "value": mean(values) if values else None, "n": len(values), "eligible": None})
    return rows


def paired_results(ranking_rows, quality_rows, config):
    ranking = defaultdict(dict)
    for row in ranking_rows:
        ranking[row["condition"], row["metric"]][row["case_id"]] = row["value"]
    quality = defaultdict(lambda: defaultdict(list))
    for row in quality_rows:
        if row["value"] is not None:
            quality[row["condition"], row["metric"]][row["case_id"], row["career_id"]].append(row["value"])
    result = []
    for baseline in ("A", "B", "C", *(arm for arm in CONDITIONS if arm.startswith("D-minus-"))):
        for condition, metric in sorted(ranking):
            if condition == "D":
                result.append(comparison(config, "ranking", baseline, "D", metric,
                                         ranking[baseline, metric], ranking["D", metric]))
    for left, right in (("D", "E"), ("D", "F"), ("E", "F")):
        for metric in sorted({metric for _, metric in quality}):
            first, second = quality[left, metric], quality[right, metric]
            matched = sorted(first.keys() & second.keys())
            by_case = defaultdict(lambda: ([], []))
            for case, career in matched:
                by_case[case][0].extend(first[case, career])
                by_case[case][1].extend(second[case, career])
            result.append(comparison(config, "explanation", left, right, metric,
                                     {case: mean(values[0]) for case, values in by_case.items()},
                                     {case: mean(values[1]) for case, values in by_case.items()}))
    return result


def comparison(config, family, baseline, variant, metric, left, right):
    return {"family": family, "baseline": baseline, "variant": variant, "metric": metric,
            **paired_difference(left, right, config.seed, config.bootstrap_replicates,
                                synthetic=config.data_kind == "synthetic_fixture")}
