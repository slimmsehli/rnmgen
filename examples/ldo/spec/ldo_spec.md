# Programmable 3-Bit LDO Voltage Regulator — Analog Specification

**Block Name:** `ldo`  
**SPICE Subcircuit:** `.subckt ldo vin en vsel2 vsel1 vsel0 vout vss`  
**Reference Netlist:** `spice/ldo.sp`  
**Delivery Stage:** Analog Design Handoff (for SV-RNM modeling & AMS verification)

---

## 1. Overview

`ldo` is a digitally configurable Low-Dropout (LDO) linear voltage regulator designed for SoC power management. It regulates an unregulated input supply `vin` (`0 V` to `5.0 V`) down to one of **8 programmable output voltage levels** (`1.2 V` to `3.3 V`) selected via a 3-bit digital input bus (`vsel[2:0]`), delivering up to **10 mA** of continuous load current.

The block includes active-high enable control (`en`) with controlled soft-start, active output discharge on shutdown, input under-voltage lockout (UVLO), dropout tracking when `vin` approaches the programmed target, and over-current limiting above the rated 10 mA load.

---

## 2. Pin Interface

| Pin | Direction | Domain | Voltage Range | Description |
|---|---|---|---|---|
| `vin` | Input | Analog Supply | `0.0 V` – `5.0 V` | Unregulated input voltage supply |
| `en` | Input | Digital Control | `0.0 V` / `1.8 V` (Vth = `0.9 V`) | Active-high regulator enable |
| `vsel2` | Input | Digital Bus (MSB) | `0.0 V` / `1.8 V` (Vth = `0.9 V`) | Output voltage select bit 2 |
| `vsel1` | Input | Digital Bus | `0.0 V` / `1.8 V` (Vth = `0.9 V`) | Output voltage select bit 1 |
| `vsel0` | Input | Digital Bus (LSB) | `0.0 V` / `1.8 V` (Vth = `0.9 V`) | Output voltage select bit 0 |
| `vout` | Output | Analog Regulated | `0.0 V` – `3.3 V` | Regulated output voltage (`Iload <= 10 mA`) |
| `vss` | Inout | Ground | `0.0 V` | Ground reference |

---

## 3. Output Voltage Programming Table (`vsel[2:0]`)

When enabled (`en >= 0.9 V`) and in regulation (`vin >= Vtarget + Vdo`, `Iload <= 10 mA`):

| `vsel2` | `vsel1` | `vsel0` | Code | Nominal `Vout` |
|---|---|---|---|---|
| `0` | `0` | `0` | `0` | `1.20 V` |
| `0` | `0` | `1` | `1` | `1.50 V` |
| `0` | `1` | `0` | `2` | `1.80 V` |
| `0` | `1` | `1` | `3` | `2.10 V` |
| `1` | `0` | `0` | `4` | `2.40 V` |
| `1` | `0` | `1` | `5` | `2.70 V` |
| `1` | `1` | `0` | `6` | `3.00 V` |
| `1` | `1` | `1` | `7` | `3.30 V` |

Formula: `Vtarget = 1.2 V + 0.3 V * (4*vsel2 + 2*vsel1 + vsel0)`

---

## 4. Electrical & Functional Characteristics (`T = 27°C`)

| Parameter | Symbol | Min | Typ | Max | Unit | Notes |
|---|---|---|---|---|---|---|
| Input Supply Voltage | `Vin` | `0.0` | `4.5` | `5.0` | `V` | UVLO releases above `~0.85 V` |
| Output Voltage Range | `Vout` | `0.0` | — | `3.3` | `V` | `0.0 V` when disabled or under UVLO |
| Rated Load Current | `Iload` | `0.0` | — | `10.0` | `mA` | Continuous regulated output current |
| Over-Current Limit | `Ilim` | `11.5` | `13.0` | `15.0` | `mA` | Soft current limit protects pass FET |
| DC Regulation Accuracy | `ΔVout` | `-15` | `-3` | `+15` | `mV` | Across `0..10 mA` and `Vin >= Vtarget + 0.3 V` |
| Dropout Voltage (@ 10 mA) | `Vdo` | — | `140` | `250` | `mV` | `Vout ≈ Vin - Iload * Rpass_eff` in dropout |
| Digital Input Threshold | `Vth` | — | `0.90` | — | `V` | Applies to `en` and `vsel[2:0]` |
| Soft-Start Time Constant | `τ_ss` | — | `5.0` | — | `µs` | Monotonic startup ramp, no overshoot |
| Dynamic Code Step Settling | `t_code` | — | `2.0` | `5.0` | `µs` | Smooth transition on `vsel[2:0]` change |
| Shutdown Output State | `Vout_off` | — | `0.0` | `0.02` | `V` | Active NMOS bleed discharges `vout` to `0 V` |

---

## 5. Operating Regimes

1. **Disabled (`en < 0.9 V`)**: Pass device off, active discharge switch pulls `vout` cleanly to `0 V`.
2. **UVLO (`vin < 0.85 V`)**: Internal bias held off, `vout = 0 V`.
3. **Soft-Start (`en` rises `0 -> 1`)**: Reference ramps exponentially (`τ ≈ 5 µs`) so `vout` rises monotonically to `Vtarget` without overshoot.
4. **Dropout (`0.85 V < vin < Vtarget + Vdo`)**: Pass FET fully turned on; `vout` tracks `vin` minus pass-path IR drop (`~14 Ω` effective resistance including current-sense resistor).
5. **Active Regulation (`vin >= Vtarget + Vdo`, `Iload <= 10 mA`)**: Closed-loop regulation holds `vout ≈ Vtarget` across line variations (`Vin` up to `5.0 V`), load steps (`0.1 mA` to `10 mA`), and dynamic `vsel[2:0]` code changes.
6. **Current Limit (`Iload > 11.5 mA`)**: Output current is clamped near `~13 mA`, reducing `vout` accordingly to protect the pass device.

---

## 6. Target RNM Acceptance Criteria (For Downstream AMS Verification)

- **All 8 `vsel[2:0]` steady-state levels**: `|Vout_rnm - Vout_spice| <= 15 mV`
- **Enable soft-start & shutdown transient**: `RMSE <= 35 mV`, correlation `>= 0.99`, disabled steady-state error `<= 20 mV`
- **Line & dropout sweep (`0 V -> 5.0 V`)**: `RMSE <= 40 mV`, correlation `>= 0.99`
- **Load step (`0.1 mA -> 10 mA`)**: steady-state error `<= 15 mV`, transient `RMSE <= 30 mV`
