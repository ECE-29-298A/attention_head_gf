#!/bin/sh
# Failure paths of tt_precheck_drc.rb, run inside the LibreLane image. Each case must end with a non-zero
# klayout exit status (LibreLane's KLayout.DRC then fails the flow).
K=/Users/samuelzhang/ttharden/kdrc_patch/repo/src/klayout_drc/tt_precheck_drc.rb
T=/Users/samuelzhang/ttharden/kdrc_work/tests/failpaths
G=/Users/samuelzhang/ttharden/kdrc_work/gds/shipped.gds
run() { name=$1; shift; mkdir -p $T/out/$name; echo "== $name: klayout -b -zz -r $*"; klayout -b -zz -r "$@" > $T/out/$name/log 2>&1; rc=$?; grep -E "tt_precheck_drc|ERROR|Error|rror:" $T/out/$name/log | grep -v "^.*Memory Usage" | tail -4; echo "   exit status $rc"; }
run tampered_deck $T/tamper/klayout_drc/tt_precheck_drc.rb -rd input=$G -rd topcell=tt_um_attention_head_gf -rd report=$T/out/tampered_deck/drc.klayout.lyrdb -rd thr=1
run extra_rule_deck $T/extra/klayout_drc/tt_precheck_drc.rb -rd input=$G -rd topcell=tt_um_attention_head_gf -rd report=$T/out/extra_rule_deck/drc.klayout.lyrdb -rd thr=1
run define_variant $K -rd input=$G -rd topcell=tt_um_attention_head_gf -rd report=$T/out/define_variant/drc.klayout.lyrdb -rd thr=1 -rd variant=gf180mcuC
run define_decks $K -rd input=$G -rd topcell=tt_um_attention_head_gf -rd report=$T/out/define_decks/drc.klayout.lyrdb -rd thr=1 -rd decks=antenna
run missing_gds $K -rd input=$T/does_not_exist.gds -rd topcell=tt_um_attention_head_gf -rd report=$T/out/missing_gds/drc.klayout.lyrdb -rd thr=1
run wrong_topcell $K -rd input=$G -rd topcell=not_the_top -rd report=$T/out/wrong_topcell/drc.klayout.lyrdb -rd thr=1
for n in tampered_deck extra_rule_deck define_variant define_decks missing_gds wrong_topcell; do echo "$n report written: $(ls $T/out/$n/drc.klayout.lyrdb 2>/dev/null || echo no)"; done
