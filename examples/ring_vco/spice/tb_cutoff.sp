* Testbench: Sub-threshold Vctrl cutoff (0.35V) followed by turn-on to 1.2V
.include {{NETLIST_PATH}}

Vdd vdd 0 1.8
Vss vss 0 0
Ven en 0 PULSE(0 1.8 5n 1n 1n 2u 4u)
Vctrl vctrl 0 PWL(0n 0.35 198n 0.35 202n 1.2 500n 1.2)

Xdut vctrl en vout vdd vss ring_vco

.tran 0.25n 500n 0 0.25n uic

.control
set wr_vecnames
run
wrdata {{OUTPUT_RAW}} v(vctrl) v(en) v(vout)
quit
.endc
.end
