module m;
 wire a;
 assign \a = 1'b1;
 initial #1 $display("a=%b", a);
endmodule
