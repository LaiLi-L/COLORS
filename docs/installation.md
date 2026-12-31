# Install COLORS Benchmark

[Overview](../README.md) · [中文指南](getting-started.md) · [Datasets](dataset.md) · [Paired experiments](matched.md)

Open [Studio Web](https://laili-l.github.io/COLORS/downloads/COLORS-Studio-Web.html#library) to edit any of the nine suites. For offline use, choose [Download HTML](https://laili-l.github.io/COLORS/#studio). To run the same editor with the simulator, [install from source](#install-from-the-source-tree-with-uv). The v1.2.0 wheel includes Studio Beta. The [quickstart kit](https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/COLORS-Quickstart-1.2.0.zip) opens offline.

| What you need | Python package | Check |
|---|---|---|
| Task definitions, comparisons, offline Studio export | Base | `python -m colors doctor` |
| Read HDF5 demonstrations and camera frames | `data` | `python -m colors doctor --data` |
| Play recordings, run a controller and score trajectories | `sim` | `python -m colors doctor --data --sim` |

Use **CPython 3.11** for a new environment. Python 3.10–3.12 can use the pinned NumPy release for data and simulation. The base package requires Python 3.10 or later. The wheel includes task metadata and Studio assets. [Demonstrations](dataset.md) are a separate download.

## Training data 1.2

```sh
python -m pip install "colors-bench[data] @ https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/colors_bench-1.2.0-py3-none-any.whl"
colors-bench fetch --suite CUBES-COLORS --edition 1.2 --shard 0 --root DATA
```

```python
import colors

plan = colors.training_plan("CUBES-COLORS", "independent", edition="1.2")
data = plan.open(root="DATA")
scene = next(data.scene_refs())
for row in data.iter_chunks(scene, steps=20, wrist=True):
    print(row["obs"]["language"], row["actions"].shape, row["mask"].sum())
```

[Training plans](training-protocols.md) · [Full suites and tray updates](classic-training.md) · [Submitting a result](leaderboard.md)

Fetching by task selects the shard containing demonstration 0. Add `--demo-id` to select another demonstration.

## Install from the release

In a fresh environment, install the data package and fetch the 50 demonstrations for one instruction. The first task uses about 43 MB. The download command verifies each block and resumes interrupted transfers.

```sh
python -m pip install "colors-bench[data] @ https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/colors_bench-1.2.0-py3-none-any.whl"
colors-bench fetch --suite colors_matched --task-id 0
colors-bench demos --suite colors_matched --task-id 0 --verify
colors-bench studio --open
```

Change `[data]` to `[sim]` for physics. For the source workflow, extract the [source package](https://github.com/LaiLi-L/COLORS/releases/download/v1.2.0/COLORS-Source-1.2.0.zip).

## Install from the source tree with uv

Get the current source in a new directory. If you already have the project, open its root instead.

```sh
git clone --depth 1 https://github.com/LaiLi-L/COLORS.git
cd COLORS
```

Install [uv](https://docs.astral.sh/uv/) and run one row from the project root. The scripts use `uv.lock` and print the selected environment. They keep installed extras when switching to a smaller installation. The first sync needs access to the selected package source or a populated cache.

| Installation | Windows PowerShell | Linux and macOS shells |
|---|---|---|
| Base | `.\setup.ps1 -BaseOnly` | `sh setup.sh --base` |
| Data | `.\setup.ps1 -DataOnly` | `sh setup.sh --data-only` |
| Simulator and tests | `.\setup.ps1` | `sh setup.sh` |
| Linux or WSL without desktop input | | `sh setup.sh --headless` |

The default Python version for a new environment is 3.11. Choose another version with `-Python 3.12` or `--python 3.12`. For an existing environment the scripts keep its Python minor version. Select a new directory if you need to change versions.

**Windows.** The simulation setup checks the MuJoCo DLL against the wheel record and prepares robosuite. With the default environment, run

```powershell
.\.venv\Scripts\python.exe -m colors doctor --sim
.\.venv\Scripts\python.exe -m colors list --series all
```

Open `Start COLORS Studio.cmd` for a local session. You can run the CLI directly without activating the environment.

**Linux desktop.** With the default environment, run

```sh
.venv/bin/python -m colors doctor --sim
sh studio.sh
```

**macOS.** Use a native Python environment and matching architecture. Start with the base or data check. For physics, check that the pinned packages have wheels for your Python and CPU, then run `python -m colors doctor --sim` in your desktop session. The Linux EGL settings below are specific to Linux. This release has no macOS simulation test result.

## Linux servers and WSL

Use a Linux interpreter inside WSL. The following example uses the host's EGL and Mesa libraries and defaults to software rendering. The headless installation skips `pynput` and `evdev`, which provide desktop input.

```sh
sh setup.sh --headless --python 3.12
sh scripts/headless.sh doctor --data --sim
sh scripts/headless.sh demo --suite CUBES-COLORS --task-id 0 --seed 43 --no-video
```

Open the generated `index.html`. If your renderer needs a different backend, pass `MUJOCO_GL` explicitly. Set `LIBGL_ALWAYS_SOFTWARE=0` to let an existing EGL driver select hardware. For a wheel-only installation with EGL and Mesa, use

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 python -m colors doctor --sim
```

### Sharing a checkout across systems

The launchers never sync packages. A fresh WSL environment uses `.venv-linux`. Windows keeps `.venv` or chooses `.venv-windows` when `.venv` belongs to a POSIX system. Linux and macOS can reuse an existing native `.venv/bin/python`. If the checkout has a Windows environment, they choose `.venv-linux` or `.venv-macos`. The system-specific directory takes precedence once it exists.

Use `UV_PROJECT_ENVIRONMENT` in the same shell for a custom installation and subsequent launches. To select an already installed interpreter without syncing, set `COLORS_PYTHON`. It takes precedence for Studio and the headless launcher.

```sh
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/colors"
sh setup.sh --headless
sh scripts/headless.sh doctor --sim
```

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\colors"
.\setup.ps1 -DataOnly
& "$env:UV_PROJECT_ENVIRONMENT\Scripts\python.exe" -m colors doctor --data
```

## Install with pip

Create a fresh virtual environment, then use one installation command. In PowerShell use

```powershell
py -3.11 -m venv colors-env
.\colors-env\Scripts\Activate.ps1
```

In a POSIX shell use

```sh
python3.11 -m venv colors-env
. colors-env/bin/activate
```

From the directory containing the wheel, choose the row that matches your workload. Replace the filename if your version differs. The equivalent source commands run from the project root.

| Scope | Wheel | Source |
|---|---|---|
| Base | `python -m pip install colors_bench-1.2.0-py3-none-any.whl` | `python -m pip install .` |
| Data | `python -m pip install "colors_bench-1.2.0-py3-none-any.whl[data]"` | `python -m pip install ".[data]"` |
| Simulator | `python -m pip install "colors_bench-1.2.0-py3-none-any.whl[sim]"` | `python -m pip install ".[sim]"` |

After installing `sim` on **Windows**, run `python -m colors doctor --prepare-windows` once in the selected environment. The command preserves an existing DLL and reports a mismatch.

## Check the installation

Run these commands in the activated environment. The first three use packaged task definitions and need no HDF5 files.

```sh
python -m colors doctor
python -m colors list --series all
python -m colors compare --split id --task-id 0 --axis color
```

- `doctor` checks six benchmarks, three diagnostics, task manifests, Studio modules and the embedded STL and STEP resources.
- `doctor --data` writes and reads compressed HDF5 frames, actions and PNG bytes in memory.
- `doctor --sim` starts a separate process, resets a Panda scene, renders a 224 × 224 frame, executes 200 actions and checks all 201 states.
- The source build also reports the peak and capacity of the [MuJoCo arena](https://mujoco.readthedocs.io/en/3.2.3/modeling.html#memory-allocation) for that scene. Each world reserves 32 MiB for contacts, constraints and temporary calculations. The JSON fields `physical.peak_arena_bytes` and `physical.arena_bytes` measure that workspace alone. Allow additional memory for Python, models, rendering and data.
- Add `--json` for automation. Exit status zero means the requested checks passed. Optional package warnings are reported separately.

If the shell cannot find `colors-bench`, use `python -m colors` with your chosen interpreter. If a resource is missing, run the check outside the checkout to verify the installed wheel. Set `COLORS_TRAINING_DATA` to the folder containing the six suite directories. FFmpeg is optional with `--no-video`.
