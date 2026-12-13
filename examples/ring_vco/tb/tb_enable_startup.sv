// Testbench: Enable / Startup / Power-down transient at Vctrl = 1.0V
`timescale 1ps / 1ps

module tb_enable_startup;
  real vctrl = 1.0;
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

  // Waveform CSV logger
  string out_csv = "enable_startup.csv";
  integer fd;
  real t_stop_ns = 600.0;
  real dt_ns     = 0.25;
  real vctrl_arg = 1.0;

  initial begin
    real t_ns;
    if ($value$plusargs("OUT_CSV=%s", out_csv)) begin end
    if ($value$plusargs("VCTRL=%f", vctrl_arg)) vctrl = vctrl_arg;

    fd = $fopen(out_csv, "w");
    if (fd == 0) begin
      $display("ERROR: Cannot open %s", out_csv);
      $finish;
    end
    $fwrite(fd, "time,vctrl,en,vout\n");

    t_ns = 0.0;
    while (t_ns <= t_stop_ns + 1e-6) begin
      // Match SPICE PULSE(0 1.8 50n 1n 1n 400n 2u)
      if (t_ns < 50.0)       en = 0.0;
      else if (t_ns < 51.0)  en = 1.8 * (t_ns - 50.0);
      else if (t_ns < 451.0) en = 1.8;
      else if (t_ns < 452.0) en = 1.8 * (452.0 - t_ns);
      else                   en = 0.0;

      $fwrite(fd, "%.12e,%.9e,%.9e,%.9e\n", t_ns * 1.0e-9, vctrl, en, vout);
      #(dt_ns * 1000.0);
      t_ns = t_ns + dt_ns;
    end

    $fclose(fd);
    $finish;
  end
endmodule
