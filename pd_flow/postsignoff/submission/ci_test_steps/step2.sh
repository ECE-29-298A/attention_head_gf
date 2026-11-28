cd test/blocks
for block in mac_unit max_reg exp_lut; do
  rm -rf sim_build/$block results.xml
  make $block
  # results.xml is overwritten per block, so check each one
  python -m cocotb_tools.check_results results.xml
done
