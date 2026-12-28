"""COLORS benchmark. Simulator imports are deferred until an environment is made."""

from .benchmark import load, SUITES
from .evaluate import make, evaluate
from .generator import sample
from .cubes import CubeTask, DIFFICULTIES
from .cube_trials import evaluate_cubes
from .catalog import describe, list_suites
from .playback import replay_demo
from .registry_checks import verify_catalog
from .mixture import check_mixture
from .assessment import evaluation_plan
from .runner import audit_evaluation, evaluate_suite
from .task_config import load_task, task_reference
from .fetch import TAG, fetch_demos

__version__ = TAG.removeprefix("v")

__all__ = [
    "load",
    "load_task",
    "task_reference",
    "make",
    "evaluate",
    "evaluate_cubes",
    "describe",
    "list_suites",
    "verify_catalog",
    "check_mixture",
    "replay_demo",
    "fetch_demos",
    "evaluation_plan",
    "evaluate_suite",
    "audit_evaluation",
    "sample",
    "SUITES",
    "CubeTask",
    "DIFFICULTIES",
]
