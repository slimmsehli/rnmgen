// -----------------------------------------------------------------------------
// rnm_macros.svh — Portable Real Number Modeling (RNM) Preprocessor Layer
// -----------------------------------------------------------------------------
// Compiles cleanly as SystemVerilog `real` under open-source simulators
// (Verilator, Icarus, Verible) and maps to IEEE 1800 SV-RNM `nettype` or
// Verilog-AMS `wreal` when targeting simulators that support those dialects.
//
// Compile-time dialect selection:
//   (default / -DRNM_DIALECT_REAL)  -> standard SystemVerilog `real` ports
//   -DRNM_DIALECT_NETTYPE           -> IEEE 1800-2017 `nettype` (rnm_real_net)
//   -DRNM_DIALECT_WREAL             -> Verilog-AMS / SV-AMS `wreal`
// -----------------------------------------------------------------------------

`ifndef RNM_MACROS_SVH
`define RNM_MACROS_SVH

`ifdef RNM_DIALECT_NETTYPE
  `define RNM_REAL_IN(name)   input  rnm_pkg::rnm_real_net name
  `define RNM_REAL_OUT(name)  output rnm_pkg::rnm_real_net name
  `define RNM_REAL_INOUT(name) inout rnm_pkg::rnm_real_net name
`elsif RNM_DIALECT_WREAL
  `define RNM_REAL_IN(name)   input  wreal name
  `define RNM_REAL_OUT(name)  output wreal name
  `define RNM_REAL_INOUT(name) inout wreal name
`else
  // Default: Verilator & portable SystemVerilog `real`
  `define RNM_REAL_IN(name)   input  real name
  `define RNM_REAL_OUT(name)  output real name
  `define RNM_REAL_INOUT(name) inout real name
`endif

// Clamp helper macro for analog bounds
`define RNM_CLAMP(val, lo, hi) (((val) < (lo)) ? (lo) : (((val) > (hi)) ? (hi) : (val)))

`endif // RNM_MACROS_SVH
