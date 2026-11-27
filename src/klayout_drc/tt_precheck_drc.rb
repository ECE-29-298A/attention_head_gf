# frozen_string_literal: true

# Tiny Tapeout's gf180mcuD KLayout DRC as the flow's KLayout.DRC runset (KLAYOUT_DRC_RUNSET in src/config.json).
#
# LibreLane 3.0.14 KLayout.DRC (gf180mcu) runs
#   klayout -b -zz -r <this file> -rd input=<GDS> -rd topcell=<DESIGN_NAME> -rd report=<lyrdb> -rd thr=<n>
# and counts the items of <lyrdb> as klayout__drc_error__count; Checker.KLayoutDRC fails the flow if it is not 0.
#
# This file runs the two KLayout checks of TT's precheck for --tech gf180mcuD the way tt/precheck/precheck.py
# (klayout_gf180mcuD_rule_deck) runs them, each in its own KLayout process:
#   "KLayout GF180MCU DRC"  decks=all,-density,-antenna
#   "Antenna check"         decks=antenna
#   klayout -b -r gf180mcu.drc -rd input=<GDS> -rd topcell=<top> -rd variant=gf180mcuD -rd run_mode=deep
#           -rd threads=1 -rd decks=<decks> -rd report=<report>
# deck/ is the unmodified rule deck of the PDK that TT's precheck installs (open_pdks
# e8daeda73ca8f5814dbc0b11d1d05802251a3750, gf180mcuD/libs.tech/klayout/tech/drc without testing/ and README.md;
# pinned in tt-gds-action@ttgf26c precheck/action.yml). It is checked against deck.sha256 before each run.
# Density is not run: the precheck leaves it out because TT adds metal fill later. The two checks are not
# combined into one run: the antenna decks clear the connectivity that the nwell, dnwell, ... decks use.
# Both reports are kept next to <lyrdb> under the precheck's names (drc_gf180mcuD.xml, drc_antenna.xml) and
# merged into <lyrdb>, so klayout__drc_error__count is the sum of the two counts the precheck tests
# (report.num_items()). A KLayout failure (non-zero exit) fails the step, as it fails the precheck.
#
# pmap: the deck's log formatter runs `pmap <pid> | tail -1` and raises when it prints nothing. The LibreLane
# image has no pmap, so the checks then run with a stand-in that prints the process's peak resident set size
# (VmHWM) in the format of pmap's last line. It only feeds the deck's "Memory Usage (...)" log text.

require 'digest'
require 'fileutils'
require 'tmpdir'

module TTPrecheckDRC
  DECK_DIR = File.join(__dir__, 'deck')
  DECK = File.join(DECK_DIR, 'gf180mcu.drc')
  MANIFEST = File.join(__dir__, 'deck.sha256')

  # [precheck check name, report name suffix, decks], from precheck.py
  CHECKS = [
    ['KLayout GF180MCU DRC', 'gf180mcuD', 'all,-density,-antenna'],
    ['Antenna check', 'antenna', 'antenna']
  ].freeze

  # The deck's own options: fixed above, so a KLAYOUT_DRC_DEFINES entry for one of them is an error.
  DECK_OPTIONS = %w[variant run_mode threads decks workers verbose metal_level metal_top mim_option].freeze

  PMAP = <<~'SH'
    #!/bin/sh
    # Stand-in for procps pmap, for the TT DRC deck's log formatter only: pmap's last-line format,
    # with the peak resident set size (VmHWM, kB) of process $1.
    n=0
    while read -r key value unit; do
      [ "$key" = "VmHWM:" ] && n=$value
    done < "/proc/$1/status"
    printf ' total    %12sK\n' "$n"
  SH

  def self.log(msg)
    $stdout.puts("tt_precheck_drc: #{msg}")
    $stdout.flush
  end

  # Every file in deck.sha256 must match, and gf180mcu.drc loads every rule_decks/*.rb, so none may be added.
  def self.verify_deck!
    want = File.readlines(MANIFEST, chomp: true).reject(&:empty?).to_h do |line|
      hash, path = line.split(/\s+/, 2)
      [path, hash]
    end
    want.each do |path, hash|
      raise "deck/#{path} differs from deck.sha256" unless Digest::SHA256.file(File.join(DECK_DIR, path)).hexdigest == hash
    end
    extra = Dir.glob('rule_decks/*.rb', base: DECK_DIR) - want.keys
    raise "deck/ has rule decks not in deck.sha256: #{extra.join(', ')}" unless extra.empty?

    want.size
  end

  def self.on_path?(exe)
    ENV.fetch('PATH', '').split(':').any? { |dir| File.executable?(File.join(dir, exe)) }
  end

  def self.run_check(env, name, tag, decks, input, topcell, report)
    args = ['klayout', '-b', '-r', DECK,
            '-rd', "input=#{input}", '-rd', "topcell=#{topcell}", '-rd', 'variant=gf180mcuD',
            '-rd', 'run_mode=deep', '-rd', 'threads=1', '-rd', "decks=#{decks}", '-rd', "report=#{report}"]
    log("#{name}: #{args.join(' ')}")
    start = Time.now
    peak = 0
    IO.popen(env, args, err: %i[child out]) do |io|
      io.each_line do |line|
        $stdout.write(line)
        peak = [peak, Regexp.last_match(1).to_i].max if line =~ /Memory Usage \((\d+)K\)/
      end
    end
    $stdout.flush
    raise "Klayout #{tag} failed (#{$?})" unless $?.success?

    db = RBA::ReportDatabase.new('')
    db.load(report)
    verdict = db.num_items.zero? ? 'pass' : "FAIL, #{db.num_items} DRC violations"
    log(format('%s: %s; %d rule categories; %.1f s; deck-logged peak memory %d MiB',
               name, verdict, db.each_category.count, Time.now - start, peak / 1024))
    db.each_category { |c| log("  #{c.name}: #{c.num_items}") if c.num_items.positive? }
    db
  end

  def self.run
    input = $input or raise 'no -rd input'
    topcell = $topcell or raise 'no -rd topcell'
    report = $report or raise 'no -rd report'
    given = DECK_OPTIONS.reject { |k| eval("$#{k}").nil? }
    raise "KLAYOUT_DRC_DEFINES #{given.join(', ')}: the precheck's settings are fixed in #{__FILE__}" unless given.empty?

    log("deck/: #{verify_deck!} files match deck.sha256")
    outdir = File.dirname(File.expand_path(report))
    shim = Dir.mktmpdir('tt_precheck_drc')
    begin
      env = {}
      unless on_path?('pmap')
        File.write(File.join(shim, 'pmap'), PMAP)
        File.chmod(0o755, File.join(shim, 'pmap'))
        env['PATH'] = "#{shim}:#{ENV.fetch('PATH', '')}"
        log('pmap not found: using the VmHWM stand-in for the deck log')
      end
      merged = RBA::ReportDatabase.new('Tiny Tapeout precheck: KLayout GF180MCU DRC + Antenna check')
      merged.top_cell_name = topcell
      categories = []
      total = 0
      CHECKS.each do |name, tag, decks|
        db = run_check(env, name, tag, decks, input, topcell, File.join(outdir, "drc_#{tag}.xml"))
        names = db.each_category.map(&:name)
        raise "categories in both checks: #{(names & categories).join(', ')}" unless (names & categories).empty?

        categories += names
        total += db.num_items
        merged.merge(db)
      end
      merged.save(report)
      # read it back as LibreLane's xml_drc_report_to_json.py counts it: items of the top-level categories
      back = RBA::ReportDatabase.new('')
      back.load(report)
      counted = back.each_category.sum(&:num_items)
      raise "#{report} holds #{counted} items, the checks found #{total}" unless counted == total && back.num_items == total

      log("#{categories.size} rule categories, #{total} violation(s) -> #{report}")
    ensure
      FileUtils.remove_entry(shim)
    end
  end
end

TTPrecheckDRC.run
