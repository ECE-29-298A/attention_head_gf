"""Summarise Verilator coverage.dat files.

Only src/ points count; they are tabulated per source file and point
type.

A point is identified by its full key (file, line, column, type,
comment, hierarchy), so each instance counts separately (Verilator's
default). Counts of several .dat files are summed (merged runs).

Usage: code_coverage.py [--uncovered] file.dat [file.dat ...]
"""
import re
import sys
from collections import defaultdict

# Point types in the order of the table columns.
TYPES = ("line", "branch", "expr", "toggle")
# A data line of coverage.dat: C '<key fields>' <count>
POINT_LINE = re.compile(r"C '(.*)' (\d+)$")


def read_points(paths):
    """Return the hit count of every src/ point, summed over `paths`.

    The keys are (file, line, column, type, comment, hierarchy)
    tuples, with the file relative to src/.
    """
    points = defaultdict(int)
    for path in paths:
        for line in open(path, encoding="latin-1"):
            match = POINT_LINE.match(line.rstrip("\n"))
            if not match:
                continue
            # The key is a list of name-value pairs: pairs are
            # separated by \x01, and a name from its value by \x02.
            fields = {}
            for pair in match.group(1).split("\x01"):
                if "\x02" in pair:
                    field_name, value = pair.split("\x02", 1)
                    fields[field_name] = value
            # Skip points outside src/ (testbenches, monitors).
            file_name = fields.get("f", "")
            if "/src/" not in file_name and not file_name.startswith("src/"):
                continue
            key = (fields["f"].split("/src/")[-1],
                   int(fields.get("l", 0)),
                   fields.get("n", ""),
                   fields.get("t", ""),
                   fields.get("o", ""),
                   fields.get("h", ""))
            points[key] += int(match.group(2))
    return points


def main():
    """Print the coverage table, then the uncovered points if asked."""
    show_uncovered = "--uncovered" in sys.argv
    paths = []
    for argument in sys.argv[1:]:
        if argument != "--uncovered":
            paths.append(argument)
    points = read_points(paths)

    # For each (file, type), and for ("ALL", type), count the points
    # hit at least once and the total: table[key] = [hit, total].
    table = defaultdict(lambda: [0, 0])
    for (file_name, _, _, point_type, _, _), count in points.items():
        for key in ((file_name, point_type), ("ALL", point_type)):
            table[key][1] += 1
            table[key][0] += count > 0
    source_files = set()
    for file_name, _ in table:
        if file_name != "ALL":
            source_files.add(file_name)
    file_names = sorted(source_files) + ["ALL"]

    # One row per file, then the total; '-' where a file has no points
    # of that type.
    header = f"{'file':26}"
    for point_type in TYPES:
        header += f"{point_type:>20}"
    print(header)
    for file_name in file_names:
        row = ""
        for point_type in TYPES:
            hit, total = table.get((file_name, point_type), (0, 0))
            if total:
                cell = f"{hit}/{total} {100 * hit / total:5.1f}%"
            else:
                cell = "-"
            row += f"{cell:>20}"
        print(f"{file_name:26}{row}")

    if show_uncovered:
        for key, count in sorted(points.items()):
            file_name, line_number, _, point_type, comment, hierarchy = key
            if count == 0:
                print(f"UNCOVERED {point_type:7} {file_name}:{line_number} "
                      f"{comment}  [{hierarchy}]")


if __name__ == "__main__":
    main()
