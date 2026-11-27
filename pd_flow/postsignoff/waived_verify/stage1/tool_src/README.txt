OpenROAD sources cited in ../analysis.txt (line numbers refer to these copies).
- RepairDesign.cc, Resizer.tcl: fetched from the OpenROAD repository during this round, intended for the image's
  OpenROAD. The commit was not recorded.
- TritonCTS.cpp, CtsOptions.h: fetched the same way; commit not recorded.
Authority is the image itself (ghcr.io/librelane/librelane:3.0.14), probed read-only in image_probe.txt:
  - `openroad -version` = dcf36133a369abc8f3c5e5738cd4d82e4903c0e0;
  - `info body rsz::check_max_wire_length`, identical to Resizer.tcl lines 936-952 here (the RSZ-0065 condition);
  - `help clock_tree_synthesis`, which has -dont_use_dummy_load (LibreLane 3.0.14 cts.tcl never passes it);
  - `help repair_design`.
Behaviour also confirmed by the run logs: RSZ-0065 appears with DESIGN_REPAIR_MAX_WIRE_LENGTH 300 (REF) and not with 0
(E3); CTS-0207 "Dummy loads inserted" is 2 (REF) and 12 (E1/E2/E3).
