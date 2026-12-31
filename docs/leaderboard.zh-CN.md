# 提交 COLORS 成绩

[English](leaderboard.md) · [训练协议](training-protocols.zh-CN.md)

排行榜使用数据版 1.2。每套任务分别按 Independent 和 Joint 排名，共 12 个赛道。提交的训练清单必须与评测目标和协议一致。

只在**目标套件、训练数据版本和训练协议相同**的条件下排名。Independent 和 Joint 分榜。Joint 采用按目标过滤后的标准六套训练清单。主指标为操作过程与终态都达标的回合占比。分母包含所有规定回合，策略报错也计入分母。成功次数相同则并列，两个第一名之后是第三名。

| 套件 | 排名依据 | 单列对照 |
| --- | ---: | ---: |
| Cubes-Colors | 60 个主测回合 | 20 个换位回合 |
| Primitives-Color&Shape | 60 个留出回合 | 60 个分布内回合 |
| Primitives-Color&Shape&Space | 540 个留出回合 | 540 个分布内回合 |
| Primitives-Order | 36 个留出回合 | 36 个分布内回合 |
| Primitives-Length | 48 个留出回合 | 16 个分布内回合 |
| Primitives-Contrasts | 1,440 个留出回合 | 1,440 个分布内回合 |

对照成绩不参与破同分。使用标准 RGB 图像、本体状态和语言输入，保留默认措辞，运行完整评测。各套件成绩单独报告。

## 保存证据

按[训练清单](training-protocols.zh-CN.md)训练模型。在评测前固定 UTF-8 格式的策略清单，记录权重文件的 SHA-256、预处理、归一化、控制器参数、实际执行窗口、推理种子和代码版本。安装仿真依赖并加载自己的 `policy`。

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

中断后使用相同参数并传入 `resume=True`。运行记录和每个回合都会绑定训练清单与策略摘要。完整保留 `evaluation/` 目录中的 `run.json`、`summary.json`、所有回合文件，以及存在时的中断日志。

在 GitHub、Hugging Face 或 Zenodo 上提供公开的评测文件、训练清单、策略清单、训练日志和复现步骤。列明外部数据来源和预训练情况、如何选择检查点，以及包含冻结参数在内的模型总参数量。上传前检查文件里的本机路径和凭证。

## 通过官网提交

1. 在**排行榜**选择评测套件和训练协议。
2. 点击**提交成绩**，导入 `evaluation/summary.json`。页面在本机读取文件，请核对主测和对照的成功次数。
3. 填写模型与版本、团队或作者的公开名称、整数参数量、公开复现资料链接。机构可使用团队名，个人作者可直接署名。Logo 或头像可选。
4. 如果使用图片，选择 PNG、JPEG 或 WebP。保存页面处理后的 `logo.png`，将同一文件附到 GitHub 议题或放入公开复现资料目录。页面将图片按原比例放入 96 × 96 的透明画布，并把文件的 SHA-256 写入报告。
5. **保存报告**会下载只含公开字段的 JSON。**前往 GitHub 确认**打开草稿，检查内容后在 GitHub 发布议题。评测目录和图片需要自行分享。

维护者检查团队署名和训练来源，核对清单，逐题复算成绩并比对摘要。审核通过后随官网构建更新排名。点击模型名可看复现资料，点击议题编号可看核验记录。

## 离线生成报告

安装数据读取依赖后，可从完整评测目录复算并导出报告。将命令中的示例值替换成实际信息。

```sh
colors-bench report-result evaluation --model "Model 1" --team "Research group" --parameters 500000 --evidence https://github.com/OWNER/RECORD --out report.json
```

可以加 `--logo logo.png`，随议题附上同一文件。在提交窗口导入 `report.json` 即可自动填写表格。JSON 包含摘要、计数和公开资料。回合轨迹和本机路径留在证据目录中。

## 维护者审核

逐项核对议题、团队、检查点、数据来源、训练记录和推理配置。确认使用了所声明的数据版本与标准来源组合。检查预训练是否涉及留出内容，先解决差异再通过审核。清单摘要标识选定的示教范围，实际训练过程仍需核对证据。

将提交的 JSON 或 GitHub 议题正文保存到本地。评测目录只存放普通评测文件。审核工具读取数值记录和图像摘要，不下载或执行提交者的策略。人工核对完成后，把下面两处示例编号替换成议题编号。如报告含图片摘要，传入 `--logo logo.png`。

```sh
colors-bench review-result evaluation report.json --issue 42 --reviewed --out leaderboard/verified/42.json
python -m scripts.build_leaderboard
python -m scripts.build_leaderboard --check
```

后两步在项目源码目录中运行。每个议题、每次评测摘要只能登记一次，同一榜内每个策略只列一次。已核验目录只收录维护者生成的审核记录。通过项目的正常评审和 Pages 部署流程同步审核记录及重建的榜单数据。公开构建逐项比对审核记录，只接受已发布的数据版本。
