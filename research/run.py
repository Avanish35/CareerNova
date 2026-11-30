"""Phase 9 command line. All published results come from supplied inputs."""
import argparse
import sys
from collections import defaultdict
from html import escape
from pathlib import Path
from random import Random
from statistics import mean

from pydantic import ValidationError

from .evaluation import (
    CLAIM_REVIEW, RELEVANCE, USEFULNESS, paired_results, quality_metrics, relevance_labels, stimuli,
)
from .experiment import (
    CONDITIONS, PROMPT, ROOT, canonical, digest, freeze, generation_inputs, load_bundle,
    rank_bundle, request_hash, write_csv, write_json,
)
from .metrics import ranking_metrics
from .schemas import Explanation

STATUS_COLUMNS = ("case_id", "career_id", "condition", "retrieved_passages", "status")


def chart(path, summary, synthetic, metric, *, scale=1):
    bars = [row for row in summary if row["metric"] == metric]
    height = 88 + len(bars) * 29
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="830" height="{height}" '
             f'viewBox="0 0 830 {height}" role="img">',
             f'<title>Mean {escape(metric)} by experiment condition</title>',
             f'<rect width="830" height="{height}" fill="#faf8f0"/>',
             f'<text x="24" y="32" font-family="sans-serif" font-size="20" fill="#19362c">'
             f'{escape(metric.upper())} by condition</text>',
             f'<text x="24" y="55" font-family="sans-serif" font-size="13">'
             f'{"SYNTHETIC PIPELINE TEST — no research findings" if synthetic else f"Descriptive case means · axis 0–{scale}"}</text>']
    for i, row in enumerate(bars):
        y = 79 + 29 * i
        value = row["mean"]
        width = 430 * (value or 0) / scale
        label = "n/a" if value is None else f"{value:.3f} (n={row['n']})"
        lines.extend([f'<text x="24" y="{y + 13}" font-family="sans-serif" font-size="13">{escape(row["condition"])}</text>',
                      f'<rect x="255" y="{y}" width="430" height="16" rx="3" fill="#e9ecdc"/>',
                      f'<rect x="255" y="{y}" width="{width:.2f}" height="16" rx="3" fill="#315643"/>',
                      f'<text x="704" y="{y + 13}" font-family="sans-serif" font-size="13">{label}</text>'])
    path.write_text("\n".join([*lines, "</svg>"]), encoding="utf-8")


def generate(args, config, cases, ranks, normalized, evidence):
    from openai import OpenAI, OpenAIError
    from app.config import Settings

    if config.data_kind == "approved_study" and not args.approve_provider:
        raise ValueError("Approved-study generation requires documented provider authorization and --approve-provider")
    if config.explanation_model == "fixture-no-llm":
        raise ValueError("Fixture explanations come from research.synthetic_fixture")
    if args.output.exists():
        raise ValueError("Generation artifacts are immutable. Use a new output path.")
    key = Settings().openai_api_key
    if not key:
        raise ValueError("Configure the server-side OpenAI API key first")
    client = OpenAI(api_key=key.get_secret_value(), timeout=30, max_retries=0)
    requests = dict(generation_inputs(config, cases, ranks, normalized, evidence))
    records = []
    # Counterbalance which arm is generated first to reduce systematic time effects.
    order = list(requests)
    Random(config.seed).shuffle(order)
    for case, career, arm in order:
        context = requests[case, career, arm]
        record = {"case_id": case, "career_id": career, "condition": arm,
                  "input_sha256": request_hash(config, context), "output": None, "error": None,
                  "provider_model": None}
        try:
            response = client.responses.parse(model=config.explanation_model, instructions=PROMPT,
                                              input=canonical(context), text_format=Explanation,
                                              max_output_tokens=1500, store=False)
            record["provider_model"] = response.model
            if response.output_parsed is None:
                record["error"] = "invalid_output"
            else:
                record["output"] = response.output_parsed.model_dump()
        except ValidationError:
            record["error"] = "invalid_output"
        except OpenAIError:
            record["error"] = "provider_error"
        records.append(record)
    write_json(args.output, {"model": config.explanation_model, "prompt_version": config.prompt_version, "records": records})
    if any(row["error"] for row in records):
        print("Some generations failed. Failures are recorded in the artifact and remain visible in evaluation.", file=sys.stderr)


def aggregate(rows):
    by_case = defaultdict(lambda: defaultdict(list))
    for row in rows:
        cases = by_case[row["condition"], row["metric"]]
        cases.setdefault(row["case_id"], [])
        if row["value"] is not None:
            cases[row["case_id"]].append(row["value"])
    result = []
    for (arm, metric), cases in sorted(by_case.items()):
        values = [mean(scores) for scores in cases.values() if scores]
        result.append({"condition": arm, "metric": metric, "mean": mean(values) if values else None,
                       "n": len(values), "cases_with_rows": len(cases)})
    return result


def prepare(output, public, mapping, config, cases, careers, evidence, statuses):
    output.mkdir(parents=True, exist_ok=False)
    blinded_tasks = [{"case_id": case.case_id, "school_class": case.school_class, "features": case.features,
                      "career_id": career.career_id, "career_title": career.title,
                      "career_description": career.description}
                     for _, case in sorted(cases.items()) for _, career in sorted(careers.items())]
    Random(config.seed).shuffle(blinded_tasks)
    write_json(output / "relevance_packet.json", blinded_tasks)
    write_csv(output / "relevance.template.csv", RELEVANCE, [])
    write_json(output / "review_packet.json", list(public.values()))
    write_json(output / "private_condition_key.json", mapping)
    write_json(output / "common_reference_packet.json",
               [item.model_dump() for _, rows in sorted(evidence.items()) for item in rows])
    write_csv(output / "claim_reviews.template.csv", CLAIM_REVIEW, [])
    write_csv(output / "usefulness.template.csv", USEFULNESS, [])
    write_csv(output / "generation_status.csv", STATUS_COLUMNS, statuses)


def evaluate(args, config, cases, careers, evidence, lock, ranks, weights, public, mapping, statuses):
    consensus, agreement = relevance_labels(args.relevance, cases, careers, config.min_raters)
    ranking_rows, rankings = [], []
    for case, arms in ranks.items():
        for arm in CONDITIONS:
            ordered = arms[arm]
            for row in ordered:
                rankings.append({"case_id": case, "condition": arm,
                                 **{key: row[key] for key in ("career_id", "rank", "compatibility", "coverage")}})
            metrics = ranking_metrics([row["career_id"] for row in ordered], consensus[case],
                                      config.cutoffs, config.relevance_threshold)
            for metric, value in metrics.items():
                ranking_rows.append({"case_id": case, "condition": arm, "metric": metric, "value": value})
    quality = quality_metrics(config, public, mapping, evidence, args.claim_reviews, args.usefulness)
    paired = paired_results(ranking_rows, quality, config)
    ranking_summary = aggregate(ranking_rows)
    explanation_summary = aggregate(quality)
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    tables = {
        "rankings": (("case_id", "condition", "career_id", "rank", "compatibility", "coverage"), rankings),
        "ranking_metrics": (("case_id", "condition", "metric", "value"), ranking_rows),
        "ranking_summary": (("condition", "metric", "mean", "n", "cases_with_rows"), ranking_summary),
        "rater_agreement": (("rater_a", "rater_b", "n", "exact_agreement", "quadratic_kappa"), agreement),
        "explanation_metrics": (("case_id", "career_id", "condition", "metric", "value", "n", "eligible"), quality),
        "explanation_summary": (("condition", "metric", "mean", "n", "cases_with_rows"), explanation_summary),
        "paired_differences": (("family", "baseline", "variant", "metric", "n", "mean_delta", "ci_low", "ci_high"), paired),
        "generation_status": (STATUS_COLUMNS, statuses),
    }
    for name, (columns, rows) in tables.items():
        write_csv(output / f"{name}.csv", ("data_kind", *columns),
                  (dict(row, data_kind=config.data_kind) for row in rows))
    inputs = {name: digest(path.read_bytes()) if path else None for name, path in (
        ("relevance", args.relevance), ("generations", args.generations),
        ("claim_reviews", args.claim_reviews), ("usefulness", args.usefulness),
    )}
    write_json(output / "manifest.json", {
        "protocol": config.model_dump(), "frozen_inputs": lock, "evaluation_inputs": inputs,
        "effective_weights": weights, "cases": len(cases), "candidates": len(careers),
        "ranking_engine_sha256": digest((ROOT / "apps/api/app/recommendation_engine.py").read_bytes()),
        "research_code_sha256": {path.name: digest(path.read_bytes()) for path in sorted(Path(__file__).parent.glob("*.py"))},
        "python_version": sys.version.split()[0], "d_e_f_identical_rankings": True,
        "synthetic_warning": "Pipeline test only; no research findings." if config.data_kind == "synthetic_fixture" else None,
    })
    chart(output / "ranking.svg", ranking_summary, config.data_kind == "synthetic_fixture",
          f"ndcg@{max(config.cutoffs)}")
    if any(row["metric"] == "usefulness" and row["n"] for row in explanation_summary):
        chart(output / "usefulness.svg", explanation_summary, config.data_kind == "synthetic_fixture", "usefulness", scale=5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("freeze", "generate", "prepare", "evaluate"):
        command = commands.add_parser(name)
        command.add_argument("bundle", type=Path)
        if name != "freeze":
            command.add_argument("--output", type=Path, required=True)
        if name == "generate":
            command.add_argument("--approve-provider", action="store_true")
        if name in ("prepare", "evaluate"):
            command.add_argument("--generations", type=Path)
        if name == "evaluate":
            command.add_argument("--relevance", type=Path, required=True)
            command.add_argument("--claim-reviews", type=Path)
            command.add_argument("--usefulness", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            freeze(args.bundle)
            return
        config, cases, careers, evidence, lock = load_bundle(args.bundle)
        ranks, normalized, weights = rank_bundle(config, cases, careers)
        if args.command == "generate":
            generate(args, config, cases, ranks, normalized, evidence)
            return
        public, mapping, statuses = stimuli(config, cases, ranks, normalized, evidence, args.generations)
        if args.command == "prepare":
            prepare(args.output, public, mapping, config, cases, careers, evidence, statuses)
        else:
            evaluate(args, config, cases, careers, evidence, lock, ranks, weights, public, mapping, statuses)
    except ValidationError as error:
        parser.exit(2, f"Invalid study input ({error.error_count()} validation errors). Inspect locally.\n")
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
