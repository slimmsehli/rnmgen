// Testbench: Multi-level Vctrl tuning curve staircase (0.7V -> 1.0V -> 1.3V -> 1.6V)
`timescale 1ps / 1ps

module tb_vctrl_sweep;
  real vctrl = 0.7;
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

  string out_csv = "vctrl_sweep.csv";
  integer fd;
  real t_stop_ns = 1000.0;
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

      // Match SPICE Vctrl PWL(0n 0.7 248n 0.7 252n 1.0 498n 1.0 502n 1.3 748n 1.3 752n 1.6 1000n 1.6)
      if (t_ns < 248.0)       vctrl = 0.7;
      else if (t_ns < 252.0)  vctrl = 0.7 + 0.3 * ((t_ns - 248.0) / 4.0);
      else if (t_ns < 498.0)  vctrl = 1.0;
      else if (t_ns < 502.0)  vctrl = 1.0 + 0.3 * ((t_ns - 498.0) / 4.0);
      else if (t_ns < 748.0)  vctrl = 1.3;
      else if (t_ns < 752.0)  vctrl = 1.3 + 0.3 * ((t_ns - 748.0) / 4.0);
      else                    vctrl = 1.6;

      $fwrite(fd, "%.12e,%.9e,%.9e,%.9e\n", t_ns * 1.0e-9, vctrl, en, vout);
      #(dt_ns * 1000.0);
      t_ns = t_ns + dt_ns;
    end

    $fclose(fd);
    $finish;
  end
endmodule
