"""Prepare public result cards from complete COLORS evaluations.

Only a maintainer-reviewed card enters the static leaderboard. Public URLs are
references for people. No third-party models, archives or code are downloaded.
"""

from collections import Counter
from datetime import date, datetime, timezone
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

from .assessment import evaluation_plan, group_name
from .cubes import SUITE as CUBES
from .protocol import require
from .runner import audit_evaluation
from .station import canonical, digest
from .training_protocol import PROTOCOLS, SOURCES, training_plan

PUBLISHED_EDITIONS = ("1.2",)

SCHEMA = "colors-result-1"
FIELDS = frozenset(
    (
        "schema",
        "model",
        "team",
        "parameters",
        "evidence",
        "suite",
        "edition",
        "protocol",
        "plan",
        "policy",
        "results",
        "primary",
        "control",
    )
)
REVIEW = frozenset(("issue", "verified_on", "review_digest"))


@lru_cache(maxsize=len(SOURCES))
def denominators(suite):
    """Return the two canonical groups and their fixed episode counts."""
    require(suite in SOURCES, "Unknown leaderboard suite")
    primary, control = ("main", "swap") if suite == CUBES else ("test", "id")
    counts = Counter(group_name(c) for c in evaluation_plan(suite))
    require(set(counts) == {primary, control}, "Unexpected evaluation groups")
    return ((primary, counts[primary]), (control, counts[control]))


def _text(value, length):
    return (
        isinstance(value, str)
        and 0 < len(value) <= length
        and value.strip() == value
        and value.isprintable()
        and unicodedata.normalize("NFC", value) == value
        and all(
            c.isalnum()
            or unicodedata.category(c).startswith("M")
            or c in " ._+()-&/,、，·'’–"
            for c in value
        )
        and any(c.isalnum() for c in value)
    )


def _evidence(value):
    """Require a public project path without credentials, tokens or redirects."""
    if (
        not isinstance(value, str)
        or len(value) > 240
        or not re.fullmatch(
            r"https://(?:github\.com|huggingface\.co|zenodo\.org)/[A-Za-z0-9_./-]+",
            value,
        )
    ):
        return False
    url = urlsplit(value)
    segments = url.path.strip("/").split("/")
    if url.netloc == "zenodo.org":
        return bool(re.fullmatch(r"/records/[1-9][0-9]*/?", url.path))
    return (
        len(segments) >= 2
        and not url.path.startswith("//")
        and all(s not in ("", ".", "..") for s in segments)
    )


def _positive(n):
    return type(n) is int and 0 < n <= 9_007_199_254_740_991


def validate_submission(row, *, reviewed=False):
    """Check the public allowlist, official plan, fixed denominators and review receipt."""
    fields = FIELDS | REVIEW if reviewed else FIELDS
    if isinstance(row, dict) and "logo_sha256" in row:
        fields = fields | ({"logo_sha256", "logo_png"} if reviewed else {"logo_sha256"})
        require(
            type(row["logo_sha256"]) is str
            and re.fullmatch("[0-9a-f]{64}", row["logo_sha256"]),
            "Invalid logo digest",
        )
        if reviewed:
            from .team_logo import validate_logo

            validate_logo(row.get("logo_png"))
    require(
        isinstance(row, dict) and set(row) == fields and row.get("schema") == SCHEMA,
        "Invalid result fields or schema",
    )
    require(
        _text(row["model"], 64)
        and _text(row["team"], 64)
        and _positive(row["parameters"]),
        "Provide a public model name, team name and positive integer parameter count",
    )
    require(
        _evidence(row["evidence"]),
        "Use a public GitHub, Hugging Face or Zenodo evidence URL without queries",
    )
    require(
        row["suite"] in SOURCES
        and row["edition"] in PUBLISHED_EDITIONS
        and row["protocol"] in PROTOCOLS,
        "Unknown result track",
    )
    require(
        all(
            isinstance(row[k], str) and re.fullmatch("[0-9a-f]{64}", row[k])
            for k in ("plan", "policy", "results")
        ),
        "Expected lowercase SHA-256 digests",
    )
    for k, (_, n) in zip(
        ("primary", "control"), denominators(row["suite"]), strict=True
    ):
        require(
            type(row[k]) is int and 0 <= row[k] <= n,
            "Strict success count outside its roster",
        )
    expected = training_plan(row["suite"], row["protocol"], edition=row["edition"])
    require(
        row["plan"] == expected.checksum,
        "Use the standard training plan for this track",
    )
    if reviewed:
        require(
            _positive(row["issue"])
            and isinstance(row["verified_on"], str)
            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row["verified_on"])
            and date.fromisoformat(row["verified_on"])
            <= datetime.now(timezone.utc).date()
            and row["review_digest"]
            == digest({k: v for k, v in row.items() if k != "review_digest"}),
            "Invalid review receipt",
        )
    return row


def _from_audit(summary, *, model, team, parameters, evidence):
    run = summary["run"]
    require(
        summary.get("complete") is True
        and run["split"] is None
        and run["paraphrases"] is False
        and run["observation"] == "rgb-proprio-language",
        "Submit the complete default roster with the standard observation",
    )
    bind = run.get("training")
    require(isinstance(bind, dict), "Evaluation has no training plan binding")
    suite = run["suite"]
    plan = training_plan(suite, bind["protocol"], edition=bind["edition"])
    require(
        canonical(bind) == canonical(plan.binding()),
        "Use the standard training plan for this track",
    )
    names = denominators(suite)
    require(
        summary["completed"] == summary["planned"] == sum(n for _, n in names)
        and summary["missing"] == 0
        and set(summary["groups"]) == {g for g, _ in names}
        and all(summary["groups"][g]["n"] == n for g, n in names),
        "Incomplete result groups",
    )
    main, control = (summary["groups"][g]["strict"] for g, _ in names)
    return validate_submission(
        dict(
            schema=SCHEMA,
            model=model,
            team=team,
            parameters=parameters,
            evidence=evidence,
            suite=suite,
            edition=plan.edition,
            protocol=plan.protocol,
            plan=plan.checksum,
            policy=run["policy_id"],
            results=summary["results_digest"],
            primary=main,
            control=control,
        )
    )


def prepare_submission(run, *, model, team, parameters, evidence, logo=None):
    """Regrade all logged episodes and export only public metadata and two counts."""
    card = _from_audit(
        audit_evaluation(run, read_only=True),
        model=model,
        team=team,
        parameters=parameters,
        evidence=evidence,
    )
    if logo is not None:
        from .team_logo import read_logo

        card["logo_sha256"] = read_logo(logo)[0]
    return card


def load_card(path, *, reviewed=False):
    path = Path(path)
    require(
        path.is_file()
        and not path.is_symlink()
        and path.stat().st_size <= (73728 if reviewed else 8192),
        "Invalid result card",
    )

    def unique(pairs):
        d = dict(pairs)
        require(len(d) == len(pairs), "Duplicate result field")
        return d

    text = path.read_text(encoding="utf-8-sig").strip()
    # A maintainer can save the issue body as-is. Only its single generated
    # JSON block is consumed. Links and attachment markup are never executed.
    if not reviewed and text.startswith("COLORS Benchmark local evaluation\n"):
        prefix = "COLORS Benchmark local evaluation\n\n~~~json\n"
        require(
            text.startswith(prefix) and text.count("~~~") == 2, "Ambiguous issue report"
        )
        text, end, _ = text[len(prefix) :].partition("\n~~~")
        require(end, "Incomplete issue report")
    return validate_submission(
        json.loads(text, object_pairs_hook=unique), reviewed=reviewed
    )


def review_submission(run, report, *, issue, reviewed=False, logo=None):
    """Regrade local evidence. Approval also requires explicit human provenance review."""
    require(
        reviewed is True and _positive(issue),
        "Confirm human review of training provenance and provide an issue number",
    )
    submitted = load_card(report)
    require(
        ("logo_sha256" in submitted) == (logo is not None),
        "Match the submitted logo attachment",
    )
    if logo is not None:
        from .team_logo import read_logo

        fingerprint, png = read_logo(logo)
        require(
            fingerprint == submitted["logo_sha256"], "Logo differs from the submission"
        )
    checked = prepare_submission(
        run, **{k: submitted[k] for k in ("model", "team", "parameters", "evidence")}
    )
    if logo is not None:
        checked["logo_sha256"] = fingerprint
    require(
        canonical(checked) == canonical(submitted),
        "Submission differs from audited evidence",
    )
    row = dict(
        checked, issue=issue, verified_on=datetime.now(timezone.utc).date().isoformat()
    )
    if logo is not None:
        row["logo_png"] = png
    row["review_digest"] = digest(row)
    return validate_submission(row, reviewed=True)


def write_card(path, card):
    validate_submission(card, reviewed="review_digest" in card)
    with Path(path).open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(card, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
