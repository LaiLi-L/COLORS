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
from .task_config import load_task, load_task_set, task_reference
from .fetch import fetch_demos
from .training import load_training
from .training_fetch import fetch_training, training_files
from .training_protocol import read_training_plan, training_plan

__version__ = "1.2.0"


def compare(task, axis):
    """Switch one matched cue or change the scene layout at constant wording."""
    from .matched import compare as counterpart

    return counterpart(task, axis)


__all__ = [
    "load",
    "load_training",
    "fetch_training",
    "training_files",
    "training_plan",
    "read_training_plan",
    "compare",
    "load_task",
    "load_task_set",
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
