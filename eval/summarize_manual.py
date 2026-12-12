import argparse
import csv
from collections import defaultdict
from pathlib import Path

TRUE_VALUES = {"1", "true", "yes", "correct"}
FALSE_VALUES = {"0", "false", "no", "incorrect"}


def summarize(path: Path) -> dict[str, tuple[int, int]]:
    scores: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if "manual_correct" not in (reader.fieldnames or []):
            raise ValueError(f"{path} has no manual_correct column.")
        if "mode" not in (reader.fieldnames or []):
            raise ValueError(f"{path} has no mode column.")
        for line_number, row in enumerate(reader, start=2):
            value = (row["manual_correct"] or "").strip().casefold()
            if not value:
                continue
            if value not in TRUE_VALUES | FALSE_VALUES:
                raise ValueError(
                    f"Invalid manual_correct value {value!r} on CSV line "
                    f"{line_number}; use true/false or yes/no."
                )
            group = scores[row["mode"]]
            group[1] += 1
            group[0] += int(value in TRUE_VALUES)
    if not scores:
        raise ValueError("No manual_correct values have been filled in.")
    return {mode: (values[0], values[1]) for mode, values in scores.items()}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Summarize manually reviewed evaluation accuracy."
    )
    parser.add_argument("details_csv", type=Path)
    args = parser.parse_args()
    try:
        results = summarize(args.details_csv)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    total_correct = sum(correct for correct, _ in results.values())
    total_reviewed = sum(reviewed for _, reviewed in results.values())
    print("| Mode | Correct | Reviewed | Accuracy |")
    print("| --- | ---: | ---: | ---: |")
    for mode, (correct, reviewed) in sorted(results.items()):
        print(
            f"| {mode} | {correct} | {reviewed} | "
            f"{100 * correct / reviewed:.1f}% |"
        )
    print(
        f"| all | {total_correct} | {total_reviewed} | "
        f"{100 * total_correct / total_reviewed:.1f}% |"
    )


if __name__ == "__main__":
    main()
