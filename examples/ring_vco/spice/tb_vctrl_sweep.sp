* Testbench: Multi-level Vctrl tuning curve staircase (0.7V -> 1.0V -> 1.3V -> 1.6V)
.include {{NETLIST_PATH}}

Vdd vdd 0 1.8
Vss vss 0 0
Ven en 0 PULSE(0 1.8 5n 1n 1n 2u 4u)
Vctrl vctrl 0 PWL(0n 0.7 248n 0.7 252n 1.0 498n 1.0 502n 1.3 748n 1.3 752n 1.6 1000n 1.6)

Xdut vctrl en vout vdd vss ring_vco

.tran 0.25n 1000n 0 0.25n uic

.control
set wr_vecnames
run
wrdata {{OUTPUT_RAW}} v(vctrl) v(en) v(vout)
quit
.endc
.end
