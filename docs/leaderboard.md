# Report a COLORS result

[简体中文](leaderboard.zh-CN.md) · [Training protocols](training-protocols.md)

Data edition 1.2 uses the same evaluation episodes as edition 1.0. Select the edition recorded in the training plan when submitting.

A leaderboard compares runs with the **same suite, training data edition and protocol**. Independent and Joint have separate rankings. Joint uses the six-source plan filtered for that target. The primary metric is the fraction of episodes that satisfy both process and terminal checks. All scheduled episodes count, including policy errors. Ties share a rank, so two first-place results are followed by third place.

| Suite | Ranked episodes | Control shown alongside |
| --- | ---: | ---: |
| Cubes-Colors | 60 main | 20 swaps |
| Primitives-Color&Shape | 60 held out | 60 in distribution |
| Primitives-Color&Shape&Space | 540 held out | 540 in distribution |
| Primitives-Order | 36 held out | 36 in distribution |
| Primitives-Length | 48 held out | 16 in distribution |
| Primitives-Contrasts | 1,440 held out | 1,440 in distribution |

The control is reported separately and never breaks ties. Use the standard RGB, proprioception and language inputs with default phrasing and the complete roster. Keep per-suite scores separate.

## Save the evidence

Train from a [saved plan](training-protocols.md). Prepare a UTF-8 policy manifest that identifies the exact checkpoint by SHA-256 and records preprocessing, normalization, controller settings, execution window, inference seeds and code revision. Freeze it before evaluation. Install the simulation dependencies and supply your policy object.

```python
from hashlib import sha256
from pathlib import Path
import colors

plan = colors.read_training_plan("plan.json")
policy_id = sha256(Path("policy.json").read_bytes()).hexdigest()
result = colors.evaluate_suite(
    plan.suite, policy, training_plan=plan, policy_id=policy_id, out="evaluation"
)
assert result["complete"]
```

An interruption can be resumed with the same arguments and `resume=True`. The run and every case bind the plan and policy digests. Keep the unmodified `evaluation/` tree, including `run.json`, `summary.json` and all case files. Include the interruption log when one exists.

Share a public GitHub, Hugging Face or Zenodo record containing the evaluation files, training plan, policy manifest, training log and reproduction instructions. List external datasets and pretraining, explain checkpoint selection and give the total parameter count including frozen parameters. Review the shared files for local paths and credentials.

## Submit on the project page

1. Open **Leaderboard**. Select the suite, training protocol and data edition used in the run.
2. Choose **Submit a result** and import `evaluation/summary.json`. The page reads this file on the device. Check the two success counts.
3. Supply a model and version, a public team or author name, the integer parameter count and the evidence link. A team can use its institution name. A logo or avatar is optional.
4. For an image, choose PNG, JPEG or WebP. Save the prepared `logo.png` and attach that exact file to the GitHub issue or include it in the evidence directory. The page fits the artwork into a transparent 96 × 96 square and includes its SHA-256 in the report.
5. **Save report** downloads the public fields as JSON. **Review on GitHub** opens a draft. Inspect the text and submit the issue on GitHub. The evaluation archive and image stay local until you share them.

The reviewer checks the team attribution and training provenance, verifies the plan, regrades all saved cases and compares the counts and digests with the submission. Approved results appear after the site rebuild. The model name opens the evidence. The issue number opens the review record.

## Prepare a report offline

With the data dependencies installed, regrade a complete run and write a portable report. Replace the example details with your own.

```sh
colors-bench report-result evaluation --model "Model 1" --team "Research group" --parameters 500000 --evidence https://github.com/OWNER/RECORD --out report.json
```

Add `--logo logo.png` to reference a local image. Attach the same file to the issue. Import `report.json` in the submission window to fill the fields. A report contains digests, counts and public metadata. Episode traces and file paths stay in the evidence directory.

## Maintainer workflow

Compare the submission with the issue, team, checkpoint, data sources, training logs and inference settings. Confirm the declared edition and standard source set. Review pretraining exposure and investigate discrepancies before approval. A selection digest identifies the intended training data. Actual model provenance requires review.

Save the submitted JSON or the original issue body as a local file. Use a local evidence directory containing only regular evaluation files. The review command reads the numeric records and image hashes without downloading or executing a submitted policy. After human review, substitute the issue number in both positions below. Add `--logo logo.png` if the submission includes a logo digest.

```sh
colors-bench review-result evaluation report.json --issue 42 --reviewed --out leaderboard/verified/42.json
python -m scripts.build_leaderboard
python -m scripts.build_leaderboard --check
```

Run the last two commands from the project source tree. Each issue, evaluation digest and policy within a track can appear once. Keep only maintainer-generated approval records in the verified directory. Commit approved records with the regenerated data asset through the project’s usual review and Pages deployment. Public builds compare the asset against those records and accept released editions only.
