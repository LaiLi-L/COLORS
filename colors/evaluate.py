"""Public policy wrapper. Only terminal scoring may expose a verdict to the caller."""

from .benchmark import Suite, load
from .station import VERSION, HORIZON
from .cubes import CubeTask


def horizon(task):
    if task.protocol == VERSION:
        return HORIZON * len(task.steps)
    if task.protocol == "tiny-0.1":
        return 183 * len(task.steps)
    raise ValueError("Unsupported task protocol")


def score(task, frames):
    if isinstance(task, CubeTask):
        from .cubes import grade

        return grade(task, frames)
    from .sequence import Sequence, grade_sequence
    from .packs import Twins, grade_twins
    from .program import TaskProgram

    if isinstance(task, TaskProgram):
        from .program_score import grade_program

        return grade_program(task, frames)

    if isinstance(task, Twins):
        return grade_twins(task.record(), frames)

    if isinstance(task, Sequence):
        return grade_sequence(task.record(), frames)
    if task.protocol == VERSION:
        from .judge import grade

        return grade(task.record(), frames)
    from .scoring import judge

    return judge(task.record(), frames)


def observe(env):
    if env.task.protocol == VERSION:
        from .vision import observation

        return observation(env)
    return dict(rgb=env.render(), proprio=env.proprio(), language=env.task.language)


class Environment:
    """Fixed-horizon Gym-style calls without requiring gymnasium."""

    def __init__(self, task):
        self._task = task
        self._world = task.make_env()
        self._frames = []
        self.horizon = horizon(task)
        self.action_dim = 7
        if isinstance(task, CubeTask):
            self._next_seed = task.seed

    def reset(self, *, options=None, seed=None):
        if self._world is None:
            raise RuntimeError("Environment closed")
        from .matched import MatchedTask, TASK_IDS, train_groups

        if isinstance(self._task, MatchedTask) and self._task.scope == "train":
            if seed is not None:
                raise ValueError("Select one of the recorded training layouts")
            scene = self._task
            if options is not None:
                if not isinstance(options, dict) or set(options) != {"state"}:
                    raise ValueError("Expected a registered training state")
                scene = next(
                    (
                        t
                        for t in train_groups()[TASK_IDS[self._task.cell]]
                        if t.objects == options["state"]
                    ),
                    None,
                )
                if scene is None:
                    raise ValueError("Expected a registered training state")
            if scene != self._world.task:
                replacement = scene.make_env()
                self._world.close()
                self._world = replacement
            options = None
        if options is not None and (
            set(options) != {"state"} or options["state"] != self._task.objects
        ):
            raise ValueError("Expected this task's fixed initial state")
        if isinstance(self._task, CubeTask):
            if options is not None and seed is not None:
                raise ValueError("Specify an initial state or a seed, not both")
            scene = (
                self._task
                if options is not None
                else self._task.with_seed(self._next_seed if seed is None else seed)
            )
            self._next_seed = (scene.seed + 1) % 2**63
            self._world.task = self._world.env.task_spec = scene
        elif seed is not None:
            raise ValueError("This suite has a frozen layout")
        self._world.reset()
        self._frames = [self._world.state()]
        return observe(self._world), {"horizon": self.horizon}

    def step(self, action):
        if self._world is None or not self._frames or len(self._frames) > self.horizon:
            raise RuntimeError("Reset a live environment before stepping")
        self._world.step(action)
        self._frames.append(self._world.state())
        done = len(self._frames) == self.horizon + 1
        info = {"score": score(self._world.task, self._frames)} if done else {}
        reward = float(done and info["score"]["strict"])
        return observe(self._world), reward, done, False, info

    def render(self):
        if self._world is None:
            raise RuntimeError("Environment closed")
        return self._world.render()

    def close(self):
        if self._world is not None:
            self._world.close()
            self._world = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def make(suite="colors_questions", task_id=0, **options):
    """Accept a suite name, an already loaded suite, or a single compiled task."""
    if isinstance(suite, str):
        return load(suite, **options).make(task_id)
    if options:
        raise ValueError("Loading options only apply to a named suite")
    if isinstance(suite, Suite):
        return suite.make(task_id)
    if callable(getattr(suite, "make_env", None)) and hasattr(suite, "protocol"):
        if type(task_id) is not int or task_id != 0:
            raise IndexError("A compiled task has only one initial state at index 0")
        horizon(suite)
        return Environment(suite)
    raise TypeError("Expected a COLORS suite name, loaded suite, or compiled task")


def evaluate(task, policy):
    """Run a policy on RGB, proprioception and unchanged language for a fixed horizon."""
    policy.reset()
    with task.make_env() as env:
        states = [env.state()]
        for _ in range(horizon(task)):
            env.step(policy.act(observe(env)))
            states.append(env.state())
    return score(task, states)
