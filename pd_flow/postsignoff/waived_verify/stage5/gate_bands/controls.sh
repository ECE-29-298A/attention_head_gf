#!/usr/bin/env bash
# Verifier's controls for the default bands of pd_flow/scripts/signoff_gate.py:
#   old = 7026faf's file (60ae3dc3..., default slew 381, fanout 11), new = the working tree's (c72bff6a..., 0/0).
# Both are copied into the scratch dir first, so a later edit of the working tree cannot change the result.
# Real runs are read only. Synthetic runs are copies of orch_7026faf_arm64's final/metrics.json and
# resolved.json with one metric changed.
# usage: controls.sh <new scratch dir ~/ttharden/wvv_*>
# One line per control; CONTROLS: PASS only if every control gives the expected result.
set -u
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
S5="$REPO/pd_flow/postsignoff/waived_verify/stage5"
W="${1:-}"
case "$W" in "$HOME"/ttharden/wvv_*) ;; *) echo "usage: $0 <new scratch dir ~/ttharden/wvv_*>"; exit 2;; esac
[ -e "$W" ] && { echo "scratch $W exists: use a fresh name"; exit 2; }
mkdir -p "$W/old" "$W/new" "$W/syn" "$W/out"
git -C "$REPO" show 7026faf:pd_flow/scripts/signoff_gate.py > "$W/old/signoff_gate.py"
cp "$REPO/pd_flow/scripts/signoff_gate.py" "$W/new/signoff_gate.py"
fail=0; n=0
res() { n=$((n+1)); if [ "$1" = 1 ]; then echo "PASS  $2"; else echo "FAIL  $2"; fail=1; fi; }
t() { [ "$@" ] && echo 1 || echo 0; }

# 1. the two files
ho=$(shasum -a 256 "$W/old/signoff_gate.py" | cut -d' ' -f1); hn=$(shasum -a 256 "$W/new/signoff_gate.py" | cut -d' ' -f1)
res "$(t "$ho" = 60ae3dc31f079ff4b7020314c08a2e608285913dab0c07e6653eb2e8163d81ac)" "old file = 7026faf's: $ho"
res "$(t "$hn" = c72bff6ad6b6d8f0484961598f096619e3082ff91ce4f9a53d099de14a5a8094)" "new file = working tree: $hn"
# 2. syntax trees: apart from the module docstring, exactly one statement differs, the band constants
ast_out=$(python3 -I - "$W/old/signoff_gate.py" "$W/new/signoff_gate.py" <<'EOF'
import ast, sys
trees, docs = [], []
for p in sys.argv[1:3]:
    t = ast.parse(open(p).read())
    docs.append(ast.get_docstring(t, clean=False))
    t.body = t.body[1:]  # the module docstring
    trees.append(t)
a, b = trees
same_len = len(a.body) == len(b.body)
diff = [(x, y) for x, y in zip(a.body, b.body) if ast.dump(x) != ast.dump(y)] if same_len else []
first = docs[0].split('\n')[0] == docs[1].split('\n')[0]  # argparse uses only the docstring's first line
print(f'{len(a.body)} and {len(b.body)} statements; {len(diff)} differ; docstring first line equal: {first}')
for x, y in diff: print(f'  {ast.unparse(x)}  =>  {ast.unparse(y)}')
def consts(s):
    ok = isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Tuple)
    return (tuple(e.id for e in s.targets[0].elts), ast.literal_eval(s.value)) if ok else None
names = ('SLEW_BAND', 'FANOUT_BAND', 'PRECHECK_TESTS')
want = ((names, (381, 11, 12)), (names, (0, 0, 12)))
only = same_len and first and len(diff) == 1 and (consts(diff[0][0]), consts(diff[0][1])) == want
print('VERDICT only-bands' if only else 'VERDICT other-changes')
EOF
)
echo "$ast_out" | sed 's/^/      /'
res "$(t "$(echo "$ast_out" | tail -1)" = "VERDICT only-bands")" "syntax: apart from the docstring, only SLEW_BAND, FANOUT_BAND, PRECHECK_TESTS = 381, 11, 12 -> 0, 0, 12"

# helpers: g <ver> <label> <args...> runs a gate copy; rc and output go to $W/out/<ver>.<label>.{rc,txt}
g() { local v="$1" l="$2"; shift 2; python3 -I "$W/$v/signoff_gate.py" "$@" > "$W/out/$v.$l.txt" 2>&1; echo $? > "$W/out/$v.$l.rc"; }
same() { cmp -s "$W/out/$1.txt" "$W/out/$2.txt" && cmp -s "$W/out/$1.rc" "$W/out/$2.rc" && echo 1 || echo 0; }
rc() { cat "$W/out/$1.rc"; }
failed() { tail -1 "$W/out/$1.txt" | sed -n 's/.*failed: \(.*\))$/\1/p'; }
last() { tail -1 "$W/out/$1.txt"; }

# 3. real runs: flags override both defaults identically; each flag alone overrides only its own band
T=$HOME/ttharden
for spec in arm:$T/orch_7026faf_arm64 amd:$T/orch_7026faf_amd64 ref:$T/orch_head_17808ff c4643b6:$T/orch_c4643b6_arm64; do
  L=${spec%%:*}; R=${spec#*:}/runs/wokwi
  for v in old new; do
    g $v $L.none "$R"
    g $v $L.z0 "$R" --slew-band 0 --fanout-band 0
    g $v $L.b381_11 "$R" --slew-band 381 --fanout-band 11
    g $v $L.s381 "$R" --slew-band 381
    g $v $L.f11 "$R" --fanout-band 11
    g $v $L.s381_f0 "$R" --slew-band 381 --fanout-band 0
    g $v $L.s0_f11 "$R" --slew-band 0 --fanout-band 11
  done
  echo "  $L: old no flags: rc $(rc old.$L.none) $(last old.$L.none)"
  echo "  $L: new no flags: rc $(rc new.$L.none) $(last new.$L.none)"
  res "$(same old.$L.z0 new.$L.z0)" "$L: --slew-band 0 --fanout-band 0, old = new (output and rc)"
  res "$(same old.$L.b381_11 new.$L.b381_11)" "$L: --slew-band 381 --fanout-band 11, old = new"
  res "$(same old.$L.s381_f0 new.$L.s381_f0)" "$L: --slew-band 381 --fanout-band 0, old = new"
  res "$(same old.$L.s0_f11 new.$L.s0_f11)" "$L: --slew-band 0 --fanout-band 11, old = new"
  res "$(same new.$L.none old.$L.z0)" "$L: new without flags = old with 0/0 (new default is 0/0)"
  res "$(same old.$L.none new.$L.b381_11)" "$L: old without flags = new with 381/11 (old default was 381/11)"
  res "$(same new.$L.s381 new.$L.s381_f0)" "$L: new --slew-band 381 alone keeps fanout at 0"
  res "$(same new.$L.f11 new.$L.s0_f11)" "$L: new --fanout-band 11 alone keeps slew at 0"
  res "$(same old.$L.s381 old.$L.b381_11)" "$L: old --slew-band 381 alone kept fanout at 11"
  res "$(same old.$L.f11 old.$L.b381_11)" "$L: old --fanout-band 11 alone kept slew at 381"
done
# expected verdicts on the real runs
res "$(t "$(rc new.arm.none)$(rc new.amd.none)$(rc old.arm.none)$(rc old.amd.none)" = 0000)" "7026faf builds pass without flags, old and new"
for L in ref c4643b6; do
  o=$(failed old.$L.none); nw=$(failed new.$L.none)
  exp=$( { [ -n "$o" ] && echo "$o" | tr ',' '\n' | tr -d ' '; echo slew-band; } | sort -u | tr '\n' ' ')
  got=$(echo "$nw" | tr ',' '\n' | tr -d ' ' | sort -u | tr '\n' ' ')
  res "$(t "$(rc new.$L.none)" = 1 -a "$got" = "$exp")" "$L (124/111/87 slew violations at the ss corners): new without flags FAILs, failed = old's failed + slew-band: [$got]"
done
# with the precheck: the new default reproduces my stage-5 A4/A5 gate output byte for byte
for b in arm64 amd64; do
  L=p$b; R=$T/orch_7026faf_$b/runs/wokwi; P="$S5/A4A5/orch_7026faf_$b/precheck"
  g new $L.none "$R" --precheck "$P"; g old $L.z0 "$R" --precheck "$P" --slew-band 0 --fanout-band 0
  echo "  $b with precheck, new no flags: rc $(rc new.$L.none) $(last new.$L.none)"
  res "$(same new.$L.none old.$L.z0)" "$b with --precheck: new without flags = old with 0/0"
  cmp -s "$W/out/new.$L.none.txt" "$S5/A4A5/orch_7026faf_$b/signoff_gate.txt" && x=1 || x=0
  res "$x" "$b with --precheck: new without flags = stage5/A4A5/orch_7026faf_$b/signoff_gate.txt byte for byte"
done

# 4. synthetic runs: one metric changed at one corner (or overall, or deleted)
S=design__max_slew_violation__count; F=design__max_fanout_violation__count; A=$T/orch_7026faf_arm64/runs/wokwi
mk() {  # mk <case> <key> <value|DELETE>...
  local c="$1"; shift; mkdir -p "$W/syn/$c/final"; cp "$A/resolved.json" "$W/syn/$c/"
  python3 -I - "$A/final/metrics.json" "$W/syn/$c/final/metrics.json" "$@" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1])); kv = sys.argv[3:]
for k, v in zip(kv[0::2], kv[1::2]):
    assert k in m, k
    if v == 'DELETE': del m[k]
    else: m[k] = int(v)
json.dump(m, open(sys.argv[2], 'w'), indent=2)
EOF
}
mk base
for x in 1 11 12; do mk fan$x ${F}__corner:max_ss_125C_3v00 $x $F $x; done
mk fanovr1 $F 1; mk fanmiss ${F}__corner:min_ff_n40C_3v60 DELETE
for x in 1 381 382; do mk slew$x ${S}__corner:max_ss_125C_3v00 $x $S $x; done
mk slewovr1 $S 1; mk slewmiss ${S}__corner:min_ff_n40C_3v60 DELETE
# case : old no flags : new no flags : new 381/11 : new 0/0 : new band 1 (the changed metric's flag)
while read -r c eo en eb ez e1 chk; do
  R=$W/syn/$c; flag1=--fanout-band; [ "${c#slew}" != "$c" ] && flag1=--slew-band
  g old syn.$c.none "$R"; g new syn.$c.none "$R"; g new syn.$c.b381_11 "$R" --slew-band 381 --fanout-band 11
  g new syn.$c.z0 "$R" --slew-band 0 --fanout-band 0; g new syn.$c.one "$R" $flag1 1
  got="$(rc old.syn.$c.none) $(rc new.syn.$c.none) $(rc new.syn.$c.b381_11) $(rc new.syn.$c.z0) $(rc new.syn.$c.one)"
  # every failing run must fail on exactly the changed check (base: none)
  only=1
  for k in old.syn.$c.none new.syn.$c.none new.syn.$c.b381_11 new.syn.$c.z0 new.syn.$c.one; do
    f=$(failed $k); [ "$(rc $k)" = 0 ] && [ -z "$f" ] && continue; [ "$f" = "$chk" ] || only=0
  done
  res "$(t "$got" = "$eo $en $eb $ez $e1" -a $only = 1)" "synthetic $c: rc old/new/new381-11/new0-0/new $flag1 1 = $got (expected $eo $en $eb $ez $e1); failures only on $chk"
done <<'EOF'
base     0 0 0 0 0 -
fan1     0 1 0 1 0 fanout-band
fan11    0 1 0 1 1 fanout-band
fan12    1 1 1 1 1 fanout-band
fanovr1  0 1 0 1 0 fanout-band
fanmiss  1 1 1 1 1 fanout-band
slew1    0 1 0 1 0 slew-band
slew381  0 1 0 1 1 slew-band
slew382  1 1 1 1 1 slew-band
slewovr1 0 1 0 1 0 slew-band
slewmiss 1 1 1 1 1 slew-band
EOF
echo "  synthetic base, new no flags: $(last new.syn.base.none)"
echo "  synthetic fan1, new no flags: $(grep fanout-band "$W/out/new.syn.fan1.none.txt")"

# 5. usage errors still exit 2
for v in old new; do
  g $v u1 "$A" --slew-band x; g $v u2 "$A" --fanout-band; g $v u3 "$W/syn/none_such"
  res "$(t "$(rc $v.u1)$(rc $v.u2)$(rc $v.u3)" = 222)" "$v: --slew-band x, --fanout-band without a value, a missing run: exit 2 each"
done

# 6. the working tree still holds the file that was tested
res "$(t "$(shasum -a 256 "$REPO/pd_flow/scripts/signoff_gate.py" | cut -d' ' -f1)" = "$hn")" "working tree unchanged during the controls"
echo "$n controls"
if [ $fail -eq 0 ]; then echo "CONTROLS: PASS"; exit 0; else echo "CONTROLS: FAIL"; exit 1; fi
