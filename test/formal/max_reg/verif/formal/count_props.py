#!/usr/bin/env python3
"""Count assert and cover cells in an SBY model/design.json.

The file is in Yosys JNY format. Guards against vacuous or
mis-configured runs: run_all.sh checks the count expected for each
task (prove/pdr step 5, seq 3, pu 1 asserts; cover 9 asserts and 23
covers).
"""
import json
import sys

design = json.load(open(sys.argv[1]))
property_counts = {"assert": 0, "cover": 0}
for module in design["modules"]:
    for cell_sort in module.get("cell_sorts", []):
        for cell in cell_sort.get("cells", []):
            if cell_sort["type"] in ("$assert", "$cover"):
                # "$assert" -> "assert", "$cover" -> "cover".
                property_counts[cell_sort["type"][1:]] += 1
            elif cell_sort["type"] == "$check":
                # Newer Yosys: one $check cell type, its kind in FLAVOR.
                flavor = cell.get("parameters", {}).get("FLAVOR")
                if flavor in property_counts:
                    property_counts[flavor] += 1
print(f"asserts={property_counts['assert']} "
      f"covers={property_counts['cover']}")
