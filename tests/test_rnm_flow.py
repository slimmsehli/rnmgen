"""Unit tests for agentic-rnm-flow core modules (no external simulator required)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import numpy as np

from rnm_flow.compare import compare_test_case
from rnm_flow.config import MetricTolerance, TestCaseConfig, load_flow_config
from rnm_flow.init_flow import generate_flow_yaml
from rnm_flow.plot import render_waveform_comparison_svg
from rnm_flow.simulators import list_simulators
from rnm_flow.spec_parser import extract_spec_text, parse_spice_netlist
from rnm_flow.waveform import WaveformSet, analyze_oscillation, extract_edges, parse_ngspice_wrdata


REPO_ROOT = Path(__file__).resolve().parent.parent
RING_VCO_FLOW = REPO_ROOT / "examples" / "ring_vco" / "flow.yaml"


class TestWaveformEngine(unittest.TestCase):
    def test_csv_roundtrip_and_resample(self) -> None:
        t = np.linspace(0.0, 1e-6, 101)
        wf = WaveformSet(time=t, signals={"vout": np.sin(2.0 * np.pi * 10e6 * t)})
        with tempfile.TemporaryDirectory() as td:
            p = wf.save_csv(Path(td) / "wf.csv")
            loaded = WaveformSet.load_csv(p)
            self.assertEqual(loaded.signal_names, ["vout"])
            self.assertTrue(np.allclose(loaded.time, t, atol=1e-15))
            self.assertTrue(np.allclose(loaded.signals["vout"], wf.signals["vout"], atol=1e-7))

        grid = np.linspace(0.0, 1e-6, 51)
        rs = wf.resample(grid)
        self.assertEqual(len(rs.time), 51)

    def test_ngspice_wrdata_parser_pairs(self) -> None:
        sample = (
            "0.000e+00  0.700e+00  0.000e+00  1.800e+00\n"
            "1.000e-09  0.700e+00  1.000e-09  0.000e+00\n"
            "2.000e-09  1.000e+00  2.000e-09  1.800e+00\n"
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "wrdata.txt"
            p.write_text(sample, encoding="utf-8")
            wf = parse_ngspice_wrdata(p, ["vctrl", "vout"])
            self.assertEqual(len(wf.time), 3)
            self.assertAlmostEqual(wf.signals["vctrl"][2], 1.0)
            self.assertAlmostEqual(wf.signals["vout"][1], 0.0)

    def test_edge_and_frequency_extraction(self) -> None:
        f_true = 100.0e6
        t = np.linspace(0.0, 200e-9, 8001)
        v = 0.9 + 0.9 * np.sin(2.0 * np.pi * f_true * t)
        rising, falling = extract_edges(t, v, threshold_hi=1.0, threshold_lo=0.8)
        self.assertGreaterEqual(len(rising), 18)
        self.assertGreaterEqual(len(falling), 18)
        m = analyze_oscillation(t, v, threshold_hi=1.0, threshold_lo=0.8)
        self.assertIsNotNone(m["avg_freq_hz"])
        err_pct = abs(m["avg_freq_hz"] - f_true) / f_true * 100.0  # type: ignore[operator]
        self.assertLess(err_pct, 0.2)
        self.assertIsNotNone(m["duty_cycle_pct"])
        self.assertLess(abs(m["duty_cycle_pct"] - 50.0), 3.0)  # type: ignore[operator]


class TestComparisonEngine(unittest.TestCase):
    def test_frequency_pass_and_fail_hints(self) -> None:
        t = np.linspace(0.0, 200e-9, 4001)
        ref = WaveformSet(time=t, signals={"vout": 0.9 + 0.9 * np.sin(2.0 * np.pi * 100e6 * t)})
        good = WaveformSet(time=t, signals={"vout": 0.9 + 0.9 * np.sin(2.0 * np.pi * 100.5e6 * t)})
        bad = WaveformSet(time=t, signals={"vout": 0.9 + 0.9 * np.sin(2.0 * np.pi * 120e6 * t)})

        tc = TestCaseConfig(
            name="osc_test",
            signals=["vout"],
            checks=[MetricTolerance(signal="vout", mode="frequency", max_freq_err_pct=2.0)],
        )
        rep_good = compare_test_case(tc, ref, good)
        self.assertTrue(rep_good.passed)

        rep_bad = compare_test_case(tc, ref, bad)
        self.assertFalse(rep_bad.passed)
        self.assertTrue(len(rep_bad.checks[0].violations) >= 1)
        self.assertTrue(len(rep_bad.checks[0].hints) >= 1)

    def test_svg_plotter(self) -> None:
        t = np.linspace(0.0, 100e-9, 501)
        ref = WaveformSet(time=t, signals={"vout": 0.9 + 0.9 * np.sin(2.0 * np.pi * 80e6 * t)})
        dut = WaveformSet(time=t, signals={"vout": 0.9 + 0.9 * np.sin(2.0 * np.pi * 81e6 * t)})
        with tempfile.TemporaryDirectory() as td:
            out = render_waveform_comparison_svg(
                "Unit Test Plot", ref, dut, ["vout"], Path(td) / "plot.svg", include_inst_freq_for="vout"
            )
            txt = out.read_text(encoding="utf-8")
            self.assertIn("<svg", txt)
            self.assertIn("Unit Test Plot", txt)


class TestConfigAndSpecParsers(unittest.TestCase):
    def test_ring_vco_config_and_intake(self) -> None:
        flow = load_flow_config(RING_VCO_FLOW)
        self.assertEqual(flow.block_name, "ring_vco")
        self.assertEqual(flow.analog_sim.backend, "ngspice")
        self.assertEqual(flow.digital_sim.backend, "verilator")
        self.assertEqual(len(flow.tests), 3)

        net = parse_spice_netlist(flow.spice_netlist)
        sub_names = [s.name for s in net.subckts]
        self.assertIn("ring_vco", sub_names)
        top = next(s for s in net.subckts if s.name == "ring_vco")
        self.assertEqual(top.ports, ["vctrl", "en", "vout", "vdd", "vss"])

        self.assertIsNotNone(flow.spec_path)
        spec = extract_spec_text(flow.spec_path)  # type: ignore[arg-type]
        self.assertEqual(spec["format"], "pdf")
        self.assertIn("RING_VCO IP SPECIFICATION", spec["text"])
        self.assertIn("vctrl", spec["text"])

    def test_simulator_registry_and_plugin_loader(self) -> None:
        from rnm_flow.config import SimulatorConfig
        from rnm_flow.simulators import get_analog_simulator, get_digital_simulator

        sims = list_simulators()
        analog_names = [s["name"] for s in sims["analog"]]
        digital_names = [s["name"] for s in sims["digital"]]
        self.assertEqual(analog_names, ["ngspice"])
        self.assertEqual(digital_names, ["verilator"])

        # Verify dynamic module:Class plugin loading works for custom adapters
        a_sim = get_analog_simulator(SimulatorConfig(backend="rnm_flow.simulators.ngspice:NgspiceAdapter"))
        d_sim = get_digital_simulator(SimulatorConfig(backend="rnm_flow.simulators.verilator:VerilatorAdapter"))
        self.assertEqual(a_sim.name, "ngspice")
        self.assertEqual(d_sim.name, "verilator")

    def test_init_flow_auto_generation(self) -> None:
        ldo_dir = REPO_ROOT / "examples" / "ldo"
        vco_dir = REPO_ROOT / "examples" / "ring_vco"
        with tempfile.TemporaryDirectory() as td:
            ldo_out = Path(td) / "ldo_flow.yaml"
            res_ldo = generate_flow_yaml(target_dir=ldo_dir, out_path=ldo_out)
            self.assertEqual(res_ldo["block_name"], "ldo")
            self.assertEqual(res_ldo["detected_archetype"], "regulator")
            self.assertIn("vsel_sweep", res_ldo["generated_tests"])
            cfg_ldo = load_flow_config(ldo_out)
            self.assertEqual(cfg_ldo.block_name, "ldo")
            self.assertGreaterEqual(len(cfg_ldo.tests), 4)

            vco_out = Path(td) / "vco_flow.yaml"
            res_vco = generate_flow_yaml(target_dir=vco_dir, out_path=vco_out)
            self.assertEqual(res_vco["block_name"], "ring_vco")
            self.assertEqual(res_vco["detected_archetype"], "oscillator")
            cfg_vco = load_flow_config(vco_out)
            self.assertEqual(cfg_vco.block_name, "ring_vco")


if __name__ == "__main__":
    unittest.main()
