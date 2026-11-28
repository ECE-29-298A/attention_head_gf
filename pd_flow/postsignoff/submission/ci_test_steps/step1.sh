cd test
make clean
make
# make will return success even if the tests fail, so check results.xml for failed tests
python -m cocotb_tools.check_results results.xml
