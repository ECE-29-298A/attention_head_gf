#!/usr/bin/env python3
"""List the rule categories and the markers of KLayout report databases (.lyrdb / .xml).
usage: lyrdb_cats.py <report> [--cats OUT] [--items OUT] [--summary]
  --cats OUT   write every category path (nested ones as parent.child), sorted, one per line
  --items OUT  write every marker as 'category<TAB>cell<TAB>values', sorted. An item's values (its geometry and
               any named values such as antenna ratios) are sorted within the item and joined by ' | ':
               KLayout writes the named values of one marker in varying order from run to run.
  --summary    print: number of categories, number of items, items per non-empty category
Pure XML parse (no KLayout needed). Items whose category is not defined are reported as an error."""
import sys
import xml.etree.ElementTree as ET
from collections import Counter

def cat_paths(node, prefix=""):
    out = []
    cats = node.find("categories")
    if cats is None:
        return out
    for c in cats.findall("category"):
        name = c.findtext("name") or ""
        path = f"{prefix}.{name}" if prefix else name
        out.append(path)
        out += cat_paths(c, path)
    return out

def load(p):
    root = ET.parse(p).getroot()
    cats = cat_paths(root)
    items = []
    its = root.find("items")
    for it in (its if its is not None else []):
        cat = (it.findtext("category") or "").strip("'")
        cell = (it.findtext("cell") or "").strip("'")
        vals = sorted((v.text or "").strip() for v in it.iter("value"))
        items.append((cat, cell, " | ".join(vals)))
    return cats, items

if __name__ == "__main__":
    a = sys.argv[1:]
    p = a[0]
    cats, items = load(p)
    undefined = sorted({c for c, _, _ in items} - set(cats))
    if "--cats" in a:
        open(a[a.index("--cats") + 1], "w").write("".join(c + "\n" for c in sorted(cats)))
    if "--items" in a:
        open(a[a.index("--items") + 1], "w").write("".join("\t".join(t) + "\n" for t in sorted(items)))
    if "--summary" in a or len(a) == 1:
        cnt = Counter(c for c, _, _ in items)
        dup = [c for c, n in Counter(cats).items() if n > 1]
        print(f"{p}: categories={len(cats)} unique={len(set(cats))} items={len(items)}"
              + (f" DUPLICATE_CATEGORIES={dup}" if dup else "")
              + (f" UNDEFINED_ITEM_CATEGORIES={undefined}" if undefined else ""))
        for c, n in sorted(cnt.items()):
            print(f"  {c}: {n}")
    sys.exit(1 if undefined else 0)
