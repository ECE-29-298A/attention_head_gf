"""Functional coverage from Verilator user-coverage points.

The points are the cover statements in the fcov monitors. They are
grouped by monitor module and instance path; several .dat files are
merged (summed counts).

Usage: functional_coverage.py [--misses] file.dat [...]
"""
import re
import sys
from collections import defaultdict

# A data line of coverage.dat: C '<key fields>' <count>
POINT_LINE = re.compile(r"C '(.*)' (\d+)$")
# Cover names that count as chip-level points rather than base points.
CHIP_POINTS = ("x_cmd", "x_cont")


def read_points(paths):
    """Return the hit count of every user point, summed over `paths`.

    The keys are (monitor module, instance, cover name) tuples. The
    instance is the hierarchy path up to the monitor (named fcov), and
    the cover name is the rest of the path.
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
            # Only cover statements; skip line, branch and toggle
            # points.
            if fields.get("t") != "user":
                continue
            module = fields.get("page", "").split("/")[-1]
            hierarchy = fields.get("h", "")
            if ".fcov." in hierarchy:
                instance = hierarchy.rsplit(".fcov.", 1)[0]
            else:
                instance = hierarchy
            name = hierarchy.split(".fcov.")[-1]
            points[(module, instance, name)] += int(match.group(2))
    return points


def main():
    """Print hit/total per group, and the missed points if asked."""
    show_misses = "--misses" in sys.argv
    paths = []
    for argument in sys.argv[1:]:
        if not argument.startswith("--"):
            paths.append(argument)
    points = read_points(paths)

    # Group the points: cross points, chip-level points, and the rest
    # (base). groups[key] = [hit, total, names of missed points].
    groups = defaultdict(lambda: [0, 0, []])
    for (module, instance, name), count in points.items():
        if name.startswith("x_cross"):
            subgroup = "cross"
        elif name in CHIP_POINTS:
            subgroup = "chip"
        else:
            subgroup = "base"
        group = groups[(module, instance, subgroup)]
        group[1] += 1
        group[0] += count > 0
        if count == 0:
            group[2].append(name)

    for (module, instance, subgroup), (hit, total, missed) in sorted(
            groups.items()):
        print(f"{module:16} {subgroup:5} {instance:45} {hit:4}/{total:<4} "
              f"{100 * hit / total:6.1f}%")
        if show_misses and missed:
            print("      missed:", ", ".join(sorted(missed)))


if __name__ == "__main__":
    main()
