* =============================================================================
* ldo.sp — Programmable 3-Bit Low-Dropout Voltage Regulator (0-5V In, 0-3.3V Out)
* =============================================================================
* Analog Design Delivery — Reference Closed-Loop PMOS LDO SPICE Subcircuit
*
* Ports:
*   vin   : Unregulated input supply (0.0 V to 5.0 V)
*   en    : Active-high digital enable (Vth = 0.9 V)
*   vsel2 : Output voltage select bit 2 (MSB, Vth = 0.9 V)
*   vsel1 : Output voltage select bit 1 (Vth = 0.9 V)
*   vsel0 : Output voltage select bit 0 (LSB, Vth = 0.9 V)
*   vout  : Regulated analog output (0.0 V to 3.3 V, rated Iload <= 10 mA)
*   vss   : Ground reference (0.0 V)
*
* Output Voltage Table (vsel[2:0]):
*   000 -> 1.2 V | 001 -> 1.5 V | 010 -> 1.8 V | 011 -> 2.1 V
*   100 -> 2.4 V | 101 -> 2.7 V | 110 -> 3.0 V | 111 -> 3.3 V
* =============================================================================

.model pmos_pass pmos (level=1 vto=-0.60 kp=120u lambda=0.02
+ cgso=0.4n cgdo=0.4n cbd=20f cbs=20f)
.model nmos_sw   nmos (level=1 vto=0.50  kp=180u lambda=0.04
+ cgso=0.2n cgdo=0.2n cbd=10f cbs=10f)

.subckt ldo vin en vsel2 vsel1 vsel0 vout vss
* --- 1. Enable & Supply UVLO + Soft-Start Ramp (tau_ss = 5 us) ---
Ben_ok  en_ok  vss V = 0.5*(1 + tanh((V(en,vss)  - 0.9)/0.04))
Buvlo   uvlo   vss V = 0.5*(1 + tanh((V(vin,vss) - 0.85)/0.08))
Bss_drv ss_drv vss V = V(en_ok,vss) * V(uvlo,vss)
Rss     ss_drv ss_ramp 50k
Css     ss_ramp vss 100p

* --- 2. 3-Bit Digital Code Decoder (1.2 V to 3.3 V in 0.3 V steps) ---
Bb2 b2 vss V = 0.5*(1 + tanh((V(vsel2,vss) - 0.9)/0.04))
Bb1 b1 vss V = 0.5*(1 + tanh((V(vsel1,vss) - 0.9)/0.04))
Bb0 b0 vss V = 0.5*(1 + tanh((V(vsel0,vss) - 0.9)/0.04))
Bvtgt_raw vtgt_raw vss V = (1.2 + 0.3*(4*V(b2,vss) + 2*V(b1,vss) + V(b0,vss))) * V(ss_ramp,vss)
* Smooth code-step reference filter (tau_ref = 0.5 us)
Rref vtgt_raw vref 5k
Cref vref vss 100p

* --- 3. PMOS Pass Transistor + Current-Sense Resistor ---
* Rsense = 10 Ohm -> Vsense = 100 mV at rated 10 mA max load
Rsense vin vsrc 10
Mpass  vout vgate vsrc vin pmos_pass w=400u l=0.5u

* --- 4. Closed-Loop Error Amplifier + Over-Current Limit (~12.5 mA) ---
* Positive I(vgate -> vss) pulls vgate DOWN (increases PMOS drive).
*   - Regulation term: gm = 2 mA/V * (V(vref) - V(vout)) when enabled
*   - Disable pull-up: pulls vgate to vin when en_ok = 0
*   - Current limit: pulls vgate UP when V(vin,vsrc) > 0.120 V (I > 12 mA)
*   - Smooth rail clamps: keeps vgate strictly within [vss, vin]
Berr vgate vss I =
+   (2m * (V(vref,vss) - V(vout,vss)) * V(en_ok,vss) * V(uvlo,vss))
+ - (2m * (1 - V(en_ok,vss) * V(uvlo,vss)) * (V(vin,vss) - V(vgate,vss)))
+ - (250m * 0.5*((V(vin,vsrc) - 0.115) + sqrt((V(vin,vsrc) - 0.115)*(V(vin,vsrc) - 0.115) + 1e-6)))
+ - (20m * 0.5*((V(vss,vgate)) + sqrt(V(vss,vgate)*V(vss,vgate) + 1e-5)))
+ + (20m * 0.5*((V(vgate,vin)) + sqrt(V(vgate,vin)*V(vgate,vin) + 1e-5)))

* Dominant-pole load impedance + Miller frequency compensation
Rgate vgate vin 200k
Cgate vgate vin 10p
Rm    vgate n_cm 1.5k
Cm    n_cm  vout 12p

* --- 5. Output Stabilization Capacitor (ESR) + Active Shutdown Discharge ---
Cout   vout  n_esr 10n
Resr   n_esr vss   0.5
* Passive high-Z sense bleeder (keeps unloaded output well-defined)
Rbleed vout  vss   200k
* Active NMOS discharge switch when disabled (en_ok = 0)
Ben_b  en_b  vss V = 1.8 * (1 - V(en_ok,vss))
Mdis   vout  en_b vss vss nmos_sw w=20u l=0.5u
.ends ldo
