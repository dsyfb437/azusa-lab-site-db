"""Read a fenced example from the learner's actual step for integration tests."""
from pathlib import Path
import re
import sys


def snippet(step, prefix):
    path = Path(__file__).resolve().parents[1] / "steps" / f"{step - 1}.md"
    blocks = re.findall(r"^```\w+\n(.*?)\n```$", path.read_text(encoding="utf-8"), re.M | re.S)
    matches = {block for block in blocks if block.startswith(prefix)}
    if len(matches) != 1:
        raise ValueError(f"Step {step} needs exactly one example starting with {prefix!r}")
    return matches.pop()


if __name__ == "__main__":
    print(snippet(int(sys.argv[1]), sys.argv[2]))
