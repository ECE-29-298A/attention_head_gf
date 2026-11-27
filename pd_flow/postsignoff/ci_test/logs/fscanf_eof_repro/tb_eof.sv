// Minimal reproducer: what does $fscanf return once the file is exhausted?
module tb_eof;
    string path; int fd, a, b, c, status, n = 0;
    initial begin
        void'($value$plusargs("F=%s", path));
        fd = $fopen(path, "r");
        do begin
            status = $fscanf(fd, "%d %d %d", a, b, c);
            $display("call %0d: status=%0d feof=%0d", n++, status, $feof(fd));
        end while (status == 3);
        $finish;
    end
endmodule
