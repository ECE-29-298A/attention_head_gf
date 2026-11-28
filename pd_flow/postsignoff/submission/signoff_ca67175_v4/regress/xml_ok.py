"""One cocotb results.xml: it exists, holds at least one testcase, and none failed or errored."""
import sys
import xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
cases = list(root.iter('testcase'))
bad = [c.get('name') for c in cases if any(ch.tag in ('failure', 'error') for ch in c.iter())]
suites = [root] if root.tag == 'testsuite' else list(root.iter('testsuite'))
counted = sum(int(s.get(k) or 0) for s in suites for k in ('failures', 'errors'))
print(f'{sys.argv[1]}: {len(cases)} testcases, {len(bad)} failed or errored {bad}, suite counters {counted}')
sys.exit(0 if cases and not bad and not counted else 1)
