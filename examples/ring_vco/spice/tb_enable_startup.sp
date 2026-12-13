* Testbench: Enable / Startup / Power-down transient at Vctrl = 1.0V
.include {{NETLIST_PATH}}

Vdd vdd 0 1.8
Vss vss 0 0
Vctrl vctrl 0 {{VCTRL}}
Ven en 0 PULSE(0 1.8 50n 1n 1n 400n 2u)

Xdut vctrl en vout vdd vss ring_vco

.tran 0.25n 600n 0 0.25n uic

.control
set wr_vecnames
run
wrdata {{OUTPUT_RAW}} v(vctrl) v(en) v(vout)
quit
.endc
.end
