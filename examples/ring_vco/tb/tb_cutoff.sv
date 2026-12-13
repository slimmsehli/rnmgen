// Testbench: Sub-threshold Vctrl cutoff (0.35V) followed by turn-on to 1.2V
`timescale 1ps / 1ps

module tb_cutoff;
  real vctrl = 0.35;
  real en    = 0.0;
  real vout;
  real vdd   = 1.8;
  real vss   = 0.0;

  rnm_ring_vco dut (
    .vctrl(vctrl),
    .en   (en),
    .vout (vout),
    .vdd  (vdd),
    .vss  (vss)
  );

  string out_csv = "cutoff_behavior.csv";
  integer fd;
  real t_stop_ns = 500.0;
  real dt_ns     = 0.25;

  initial begin
    real t_ns;
    if ($value$plusargs("OUT_CSV=%s", out_csv)) begin end

    fd = $fopen(out_csv, "w");
    if (fd == 0) begin
      $display("ERROR: Cannot open %s", out_csv);
      $finish;
    end
    $fwrite(fd, "time,vctrl,en,vout\n");

    t_ns = 0.0;
    while (t_ns <= t_stop_ns + 1e-6) begin
      // Match SPICE Ven PULSE(0 1.8 5n 1n 1n 2u 4u)
      if (t_ns < 5.0)       en = 0.0;
      else if (t_ns < 6.0)  en = 1.8 * (t_ns - 5.0);
      else                  en = 1.8;

      // Match SPICE Vctrl PWL(0n 0.35 198n 0.35 202n 1.2 500n 1.2)
      if (t_ns < 198.0)       vctrl = 0.35;
      else if (t_ns < 202.0)  vctrl = 0.35 + 0.85 * ((t_ns - 198.0) / 4.0);
      else                    vctrl = 1.2;

      $fwrite(fd, "%.12e,%.9e,%.9e,%.9e\n", t_ns * 1.0e-9, vctrl, en, vout);
      #(dt_ns * 1000.0);
      t_ns = t_ns + dt_ns;
    end

    $fclose(fd);
    $finish;
  end
endmodule
