"""Inspect a scene, change its instruction, then look up the evaluation plan."""

import colors


def main():
    suite = colors.load("CUBES-COLORS", split="test")
    task = suite.get_task(0)
    print(f"{suite.n_tasks} tasks")
    for color in task.colors:
        print(task.for_color(color).language)

    for name in colors.list_suites(category="benchmark", series="all"):
        info = colors.describe(name)
        plan = colors.evaluation_plan(name)
        print(f"{info.title} ({name})  |  {len(plan)} evaluation episodes")


if __name__ == "__main__":
    main()
