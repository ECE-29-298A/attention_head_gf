// seq_eq lemmas for candidate a11 (opt/best/attention_controller.sv) against the golden, in the format
// of verif/formal/lemma_prep.py. Every lemma is an ASSERTION proven together with a_eq; none is assumed.
// They translate the opt/bridge observer invariants (obs_st, obs_tk, obs_lg) into the reset-anchored
// miter (independent power-up states; freshness observers an, f_ctl, f_oi, ...), on top of the golden
// self-lemmas for the unchanged registers.
//
// a11 state codes: IDLE 0, RESTART 2, CMD 6, SCORE 7, VALUE 3, DIV_START 1, DIV_WAIT 5, OUTPUT 4
// (golden: IDLE 0, RESTART 1, CMD 2, SCORE 3, VALUE 4, DIV_START 5, DIV_WAIT 6, OUTPUT 7).
//
// Reset registers: candidate state is the golden state under the code map (obs_st); the rest equal.
l_rst:   assert property (!an || (cand.state == (gold.state == 3'd0 ? 3'd0 : gold.state == 3'd1 ? 3'd2 :
                                                 gold.state == 3'd2 ? 3'd6 : gold.state == 3'd3 ? 3'd7 :
                                                 gold.state == 3'd4 ? 3'd3 : gold.state == 3'd5 ? 3'd1 :
                                                 gold.state == 3'd6 ? 3'd5 : 3'd4)
                          && cand.flash_open == gold.flash_open
                          && cand.spi_sck == gold.spi_sck && cand.score_done == gold.score_done
                          && ((gold.divider_unit.state == 2'd0) == (cand.divider_unit.step >= 5'd24))
                          && cand.divider_unit.done == gold.divider_unit.done));
// obs_lg: score_done only in SCORE or VALUE (golden), so max_reg reads `first` only where token agrees.
l_sdone: assert property (!an || !gold.score_done || gold.state == 3'd3 || gold.state == 3'd4);
l_ctl0:  assert property (!an || gold.state == 3'd0 || f_ctl);
// obs_tk, part 1: pos and second_pass equal from the first start; token equal in RESTART, CMD, SCORE and
// VALUE (golden codes 1..4). In IDLE and DIV_START..OUTPUT token is dead in the golden and is the output
// index in the candidate.
l_ctl:   assert property (!f_ctl || (cand.pos == gold.pos && cand.second_pass == gold.second_pass));
l_tok:   assert property (!f_ctl || gold.state == 3'd0 || gold.state >= 3'd5 || cand.token == gold.token);
l_oi0:   assert property (!an || gold.state < 3'd5 || f_oi);
// obs_tk, part 2: in DIV_START, DIV_WAIT and OUTPUT (golden codes 5..7) the candidate's token[P-1:0] is
// the golden's output_index.
// @config 8
l_oi8:   assert property (!f_oi || gold.state < 3'd5 || cand.token[2:0] == gold.output_index);
// @config 4
l_oi4:   assert property (!f_oi || gold.state < 3'd5 || cand.token[1:0] == gold.output_index);
// @config 2
l_oi2:   assert property (!f_oi || gold.state < 3'd5 || cand.token[0] == gold.output_index);
// @config all
// Data path (unchanged registers): equal where the observer says the golden register is fresh
l_nib3:  assert property (!f_nib[3] || cand.nibble[3] == gold.nibble[3]);
l_nib2:  assert property (!f_nib[2] || cand.nibble[2] == gold.nibble[2]);
l_nib1:  assert property (!f_nib[1] || cand.nibble[1] == gold.nibble[1]);
l_nib0:  assert property (!f_nib[0] || cand.nibble[0] == gold.nibble[0]);
l_q:     assert property (((cand.q ^ gold.q) & f_q) == 8'd0);
l_s:     assert property (!f_S || cand.mac.S == gold.mac.S);
l_m:     assert property (!f_M || cand.max_unit.M == gold.max_unit.M);
l_l:     assert property (!f_L || cand.mac.L == gold.mac.L);
l_dstep: assert property (!an || gold.divider_unit.state == 2'd0 || cand.divider_unit.step == gold.divider_unit.step);
l_dq:    assert property (!f_req || gold.divider_unit.state == 2'd0
                          || (cand.divider_unit.dq == (gold.divider_unit.step <= 5'd19 ? (((gold.divider_unit.quotient >> (gold.divider_unit.step + 5'd4)) << gold.divider_unit.step) | ((gold.divider_unit.quotient ^ {23{gold.divider_unit.negative}}) & ((23'd1 << gold.divider_unit.step) - 23'd1))) : {4'd0, gold.divider_unit.quotient[18:0] ^ {19{gold.divider_unit.negative}}})
                              && cand.divider_unit.remainder_value == gold.divider_unit.remainder_value
                              && cand.divider_unit.negative == gold.divider_unit.negative));
// composed core (auditor B): c06 divider inside the candidate. Divider lemmas 1 and 2, from the anchor.
l_dgl:   assert property (!an || (gold.divider_unit.state == 2'd0 || (gold.divider_unit.state == 2'd1 && gold.divider_unit.step <= 5'd22 && (gold.divider_unit.quotient & (23'hF << gold.divider_unit.step)) == 23'd0) || (gold.divider_unit.state == 2'd2 && gold.divider_unit.step == 5'd23)));
l_dcl:   assert property (!an || cand.divider_unit.step <= 5'd24);
l_res:   assert property (!f_res || cand.divider_unit.result == gold.divider_unit.result);
// @config all
l_r0:    assert property (!f_ring[0] || cand.mac.ring[19:0] == gold.mac.ring[19:0]);
// @config all
l_r1:    assert property (!f_ring[1] || cand.mac.ring[39:20] == gold.mac.ring[39:20]);
// @config 4 8
l_r2:    assert property (!f_ring[2] || cand.mac.ring[59:40] == gold.mac.ring[59:40]);
// @config 4 8
l_r3:    assert property (!f_ring[3] || cand.mac.ring[79:60] == gold.mac.ring[79:60]);
// @config 8
l_r4:    assert property (!f_ring[4] || cand.mac.ring[99:80] == gold.mac.ring[99:80]);
// @config 8
l_r5:    assert property (!f_ring[5] || cand.mac.ring[119:100] == gold.mac.ring[119:100]);
// @config 8
l_r6:    assert property (!f_ring[6] || cand.mac.ring[139:120] == gold.mac.ring[139:120]);
// @config 8
l_r7:    assert property (!f_ring[7] || cand.mac.ring[159:140] == gold.mac.ring[159:140]);
// @config all
