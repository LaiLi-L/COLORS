# Paired evaluation · Primitives-Contrasts

[Policy interface](evaluation.md) · [中文摘要](#中文摘要)

Use `colors_matched` to ask whether the same policy can solve **both** versions of a task. Change one phrase on the same initial image (`color`, `shape`, or the destination `space`), or keep the wording and rotate the four objects through the same slots (`position`).

## Inspect a pair

```python
import colors

task = colors.load("colors_matched", split="id")[0]
for axis in ("color", "shape", "space", "position"):
    other = colors.compare(task, axis)
    print(axis, task.language, other.language, other.group)
    assert colors.compare(other, axis) == task
```

## Run and verify

Use `split="val"` for checkpoint selection. For a full evaluation omit `split`, use one fixed checkpoint, and reset policy memory for each episode. Keep the task roster and evaluation metadata outside the policy.

```python
def assess(policy, out, checkpoint_id):
    report = colors.evaluate_suite(
        "colors_matched", policy, out=out, policy_id=checkpoint_id
    )
    if report["complete"]:
        verified = colors.audit_evaluation(out)
        for name, condition in verified["paired"]["conditions"].items():
            for axis, pairs in condition["axes"].items():
                print(name, axis, pairs["strict"]["both"], pairs["n"])
        print(verified["paired"]["all_eight"])
    return report
```

Use a fresh directory for each run. Pass `resume=True` with the original arguments to continue. A partial run reports coverage. The verifier checks the roster, files, RGB and physical state records, then regrades the saved episodes. Every question in a family must start from identical joint and object states and the same desk RGB. Distinct rotations must change both. These checks establish internal consistency of the recorded evidence.

## Read the results

Each family is one scene with two colors × two shapes × two destinations. Each registered pair counts once. Position pairs use rotations 0–1 and, in crossed blocks, 2–3. The full run covers 2,880 episodes and 1,440 pairs per axis.

| Condition | Blocks × rotations | Families | Pairs per axis | Training exposure of the requested triples |
| --- | --- | --- | --- | --- |
| `crossed` | 30 × 4 | 120 | 480 | Four ID and four held-out triples in each family |
| `control_id` | 60 × 2 | 120 | 480 | All eight ID |
| `control_test` | 60 × 2 | 120 | 480 | All eight held out |

In `paired.conditions`, each `axes` table gives `n` pairs. Both `strict` and `first_correct` report `both`, `a_only`, `b_only` and `neither`. These counts sum to `n`. `discordant` sums the two one-sided counts. `both_rate` is `both / n`. A is the ID prompt on crossed language pairs, bit 0 on control language pairs and the earlier rotation on position pairs. `by_split` separates ID and held-out position results.

- `strict` requires successful placement during the episode and a correct terminal state. `first_correct` asks whether the first confirmed lift selected the requested object. A recovery can pass strict after a wrong first lift. Policy errors count as failures.
- `all_eight` counts complete eight-question families and those passing every question on each metric. `all_four` separately counts observed four-question groups.
- On language pairs, `same_trace.equal` counts identical recorded joint states, velocities and actions among the `same_trace.n` pairs that completed without policy errors. Distinct traces can still represent similar behavior. Trace equality is a diagnostic and does not affect the scores.

An `id` or `test` run covers 1,440 episodes. It includes 120 crossed quartets with 240 position pairs and 120 full control families with 480 pairs per axis. Validation covers 30 quartets in one rotation each. Unobservable comparisons return `null`. Only complete families enter `all_eight`.

These are descriptive counts. A crossed language change also switches training exposure. Controls retain exposure but use different vocabulary pairings. A difference between conditions cannot isolate the causal effect of a word. Questions and rotations share a block. For uncertainty analysis, resample whole blocks within condition and keep every rotation and prompt together.

## 中文摘要

完整评测包含 360 景、每景 8 问。固定初态改颜色、形状或目的地，另有固定指令换位置。每轴 1,440 对，按跨曝光、全部已见、全部留出三种条件分开统计。各条件分别报告双成功、仅 A 成功、仅 B 成功、均失败，以及首抓正确和八问全对。策略报错计失败。

用 `val` 选择检查点，评测时省略 `split` 可获得完整对照。单独运行 `id` 或 `test` 时，跨曝光组每景只能观察四问，无法配对的指标记为 `null`。跨曝光组改变词位也会改变训练曝光，结果只能描述差异。估计不确定性时，应在各条件内整块重抽样，保留块内全部轮次和问题。
