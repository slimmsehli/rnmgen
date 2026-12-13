* =============================================================================
* ring_vco.sp — 5-Stage Current-Starved CMOS Ring Oscillator VCO (PLL Block)
* =============================================================================
* Ports:
*   vctrl : Analog control voltage input (0.0V to 1.8V; active ~0.6V to 1.6V)
*   en    : Digital/analog enable input (0V = disabled, 1.8V = enabled)
*   vout  : Buffered rail-to-rail VCO clock output (0V to vdd)
*   vdd   : Analog supply voltage (nominal 1.8V)
*   vss   : Ground reference (0V)
* =============================================================================

.model nmos_vco nmos (level=1 vto=0.45 kp=220u lambda=0.04 gamma=0.35 phi=0.65
+ cgso=0.3n cgdo=0.3n cbd=10f cbs=10f)
.model pmos_vco pmos (level=1 vto=-0.45 kp=100u lambda=0.05 gamma=0.35 phi=0.65
+ cgso=0.3n cgdo=0.3n cbd=10f cbs=10f)

* --- Current-starved inverter stage ---
.subckt starved_inv in out vbp vbn vdd vss
Mpt top vbp vdd vdd pmos_vco w=6u l=0.5u
Mp  out in  top vdd pmos_vco w=4u l=0.5u
Mn  out in  bot vss nmos_vco w=2u l=0.5u
Mnb bot vbn vss vss nmos_vco w=3u l=0.5u
Cload out vss 120f
.ends starved_inv

* --- Starved 2-input NAND starter stage (enables/resets ring cleanly) ---
.subckt starved_nand a b out vbp vbn vdd vss
Mpt top vbp vdd vdd pmos_vco w=8u l=0.5u
Mp1 out a   top vdd pmos_vco w=4u l=0.5u
Mp2 out b   top vdd pmos_vco w=4u l=0.5u
Mn1 out a   mid vss nmos_vco w=3u l=0.5u
Mn2 mid b   bot vss nmos_vco w=3u l=0.5u
Mnb bot vbn vss vss nmos_vco w=4u l=0.5u
Cload out vss 120f
.ends starved_nand

* --- Standard CMOS output buffer inverter ---
.subckt cmos_inv in out vdd vss
Mp out in vdd vdd pmos_vco w=8u l=0.5u
Mn out in vss vss nmos_vco w=4u l=0.5u
.ends cmos_inv

* --- Top-level 5-stage Current-Starved CMOS Ring Oscillator VCO ---
.subckt ring_vco vctrl en vout vdd vss
* Bias mirror: vctrl -> vbn (buffered/clamped by en) & mirrored vbp
Mbn_ref vbp vctrl vss vss nmos_vco w=3u l=0.5u
Mbp_ref vbp vbp   vdd vdd pmos_vco w=6u l=0.5u
* Low-pass RC on control bias (models realistic filter/routing pole)
Rctrl vctrl vbn 2k
Cctrl vbn   vss 200f

* 5-stage inverting ring (stage 1 is enable-gated NAND so en=0 holds n1=vdd)
Xstg1 n5 en n1 vbp vbn vdd vss starved_nand
Xstg2 n1 n2    vbp vbn vdd vss starved_inv
Xstg3 n2 n3    vbp vbn vdd vss starved_inv
Xstg4 n3 n4    vbp vbn vdd vss starved_inv
Xstg5 n4 n5    vbp vbn vdd vss starved_inv

* 2-stage output buffer + enable-gated output clamp
Xbuf1 n5   nbuf1 vdd vss cmos_inv
Xbuf2 nbuf1 nbuf2 vdd vss cmos_inv
* Output NAND + Inv = AND(nbuf2, en) so vout is cleanly 0V when en=0
Mpo1 n_andb nbuf2 vdd vdd pmos_vco w=8u l=0.5u
Mpo2 n_andb en    vdd vdd pmos_vco w=8u l=0.5u
Mno1 n_andb nbuf2 n_mid vss nmos_vco w=6u l=0.5u
Mno2 n_mid  en    vss   vss nmos_vco w=6u l=0.5u
Xbuf3 n_andb vout vdd vss cmos_inv
Cout vout vss 40f
.ends ring_vco
