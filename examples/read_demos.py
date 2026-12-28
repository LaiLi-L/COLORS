"""Stream one training demonstration in action-aligned windows."""

import argparse
from pathlib import Path

import colors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite",
        default="CUBES-COLORS",
        choices=colors.list_suites(category="benchmark", series="all"),
    )
    parser.add_argument("--task-id", type=int, default=0)
    parser.add_argument("--demo-id", type=int, default=0)
    parser.add_argument(
        "--root", type=Path, help="Directory containing the downloaded HDF5 files"
    )
    parser.add_argument("--window", type=int, help="Dense window length (default 32)")
    parser.add_argument(
        "--render",
        action="store_true",
        help="Render missing camera ticks at 20 Hz using the sim extra",
    )
    parser.add_argument(
        "--wrist", action="store_true", help="Include wrist RGB and end-effector state"
    )
    args = parser.parse_args(argv)
    if args.window is not None and args.window <= 0:
        parser.error("Use a positive number of steps for --window")

    suite = colors.load(args.suite, split="train")
    task = suite.get_demo_task(args.task_id, args.demo_id)
    print(f"{suite.name}  /  task {args.task_id}  /  demo {args.demo_id}")
    print(task.language)
    with suite.open_demo(args.task_id, args.demo_id, root=args.root) as episode:
        if not getattr(episode, "dense", True) and not args.render:
            if args.window is not None:
                parser.error(
                    "Use --render with --window for dense frames, or omit --window "
                    "to read the recorded camera pairs and their 20-step chunks."
                )
            batch = episode.decisions(wrist=args.wrist)
            print("Recorded cameras at 1 Hz, controls at 20 Hz")
            for key, value in batch["obs"].items():
                if key != "language":
                    print(key, value.shape, value.dtype)
            actions = batch["actions"]
            print("actions", actions.shape, actions.dtype)
            print("After the final action", batch["terminal"]["rgb"].shape)
            print(f"{len(episode)} control steps at 20 Hz")
            return
        steps = 0
        for batch in episode.windows(args.window or 32, wrist=args.wrist):
            obs, actions = batch["obs"], batch["actions"]
            if steps == 0:
                print("First window")
                for key, value in obs.items():
                    if key != "language":
                        print(key, value.shape, value.dtype)
                print("actions", actions.shape, actions.dtype)
            # Feed obs and actions to the training loop. Keep the final short window.
            steps += len(actions)
            if "terminal" in batch:
                print("After the final action", batch["terminal"]["rgb"].shape)
        print(f"{steps} control steps at 20 Hz")


if __name__ == "__main__":
    main()
