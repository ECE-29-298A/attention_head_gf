"""Summarize run_sta.sh's logs; exit 1 if a gated check fails.

Gated (coupling factor 1, the flow's setting): check_setup and the
violator report are empty, there are no recovery/removal paths, and
min-pulse-width, setup and hold slack are >= 0 at all 9 corners. With
coupling 0 and 2, setup and hold slack must stay >= 0; slew/cap violators
there are reported but not gated.
"""
import collections
import glob
import os
import re
import sys

# A glitch report line: the decoded pin, then increment and arrival.
GLITCH_ARRIVAL = re.compile(
    r'^(uo_out\[1\]|uio_oe\[1\])\s+\(output\)\s+([-\d.]+)\s+([-\d.]+)')


def find_number(pattern, text):
    """Return group 1 of the first match as a float, or None."""
    match = re.search(pattern, text)
    return float(match.group(1)) if match else None


output_directory = sys.argv[1]
failures = []
rows = []
for log_path in sorted(glob.glob(os.path.join(output_directory,
                                              '*.crf*.log'))):
    log_name = os.path.basename(log_path)
    corner, coupling = re.match(r'(.*)\.crf(\d)\.log', log_name).groups()
    text = open(log_path).read()
    setup_slack = find_number(r'worst slack max (\S+)', text)
    hold_slack = find_number(r'worst slack min (\S+)', text)
    pulse_section = re.search(
        r'--- worst min pulse width check(.*?)--- worst setup', text, re.S)
    if pulse_section:
        pulse_slack_match = re.search(
            r'(-?[\d.]+)\s+slack \((MET|VIOLATED)\)', pulse_section.group(1))
    else:
        pulse_slack_match = None
    if pulse_slack_match:
        pulse_width_slack = float(pulse_slack_match.group(1))
    else:
        pulse_width_slack = None
    check_setup_section = re.search(
        r'--- check_setup.*?\n(.*?)--- recovery', text, re.S).group(1)
    # Non-empty lines of check_setup and the violator report.
    extra_lines = []
    for line in check_setup_section.splitlines():
        if line.strip() and not line.startswith('---'):
            extra_lines.append(line)
    violated_count = 0
    for line in extra_lines:
        if 'VIOLATED' in line:
            violated_count += 1
    recovery_removal = re.search(r'--- recovery/removal paths\n(.*?)---',
                                 text, re.S).group(1).strip()
    errors = []
    for line in text.splitlines():
        if line.startswith('Error'):
            errors.append(line)
    rows.append((corner, coupling, setup_slack, hold_slack,
                 pulse_width_slack, violated_count, len(extra_lines),
                 recovery_removal))
    if errors or setup_slack is None or hold_slack is None:
        failures.append(f'{log_name}: STA did not finish ({errors[:1]})')
        continue
    if setup_slack < 0 or hold_slack < 0:
        failures.append(f'{log_name}: setup {setup_slack} hold {hold_slack}')
    if coupling == '1':
        if extra_lines:
            failures.append(f'{log_name}: check_setup/violators not empty '
                            f'({len(extra_lines)} lines)')
        if recovery_removal != 'No paths found.':
            failures.append(f'{log_name}: recovery/removal paths found')
        if pulse_width_slack is None or pulse_width_slack < 0:
            failures.append(f'{log_name}: min pulse width slack '
                            f'{pulse_width_slack}')
print(f"{'corner':18s} {'coupling':>8s} {'setup ns':>9s} {'hold ns':>8s} "
      f"{'MPW ns':>7s} {'slew/cap violators':>18s}")
for (corner, coupling, setup_slack, hold_slack, pulse_width_slack,
     violated_count, extra_count, recovery_removal) in sorted(rows):
    print(f'{corner:18s} {coupling + "x":>8s} {setup_slack:9.2f} '
          f'{hold_slack:8.3f} {pulse_width_slack:7.2f} {violated_count:18d}')
recovery_removal_results = set()
for row in rows:
    recovery_removal_results.add(row[7])
print('recovery/removal:', ', '.join(sorted(recovery_removal_results)))
print('== glitch window at the decoded output pins (latest minus earliest '
      'arrival from the state flops)')
for log_path in sorted(glob.glob(os.path.join(output_directory,
                                              'glitch_*.log'))):
    # Start pin -> arrivals of every path from it.
    arrivals = collections.defaultdict(list)
    current_path = None
    for line in open(log_path):
        if line.startswith('Q '):
            current_path = line.split()[1:]
        arrival = GLITCH_ARRIVAL.match(line)
        if arrival and current_path:
            arrivals[current_path[0]].append(float(arrival.group(3)))
    corner = os.path.basename(log_path)[7:-4]
    for pin, pin_arrivals in arrivals.items():
        print(f'  {corner:14s} {pin:10s} {len(pin_arrivals)} paths, arrivals '
              f'{min(pin_arrivals):.2f} to {max(pin_arrivals):.2f} ns: '
              f'widest possible glitch '
              f'{max(pin_arrivals) - min(pin_arrivals):.2f} ns')
    if len(arrivals) != 2:
        failures.append(f'{log_path}: arrivals missing')
for failure in failures:
    print('FAIL', failure)
print('== STA', 'FAIL' if failures else 'PASS')
sys.exit(1 if failures else 0)
