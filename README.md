
# AI-Optimized Two-Stage CMOS Operational Amplifier (`sky130A`)
Live Interactive 3D Showcase: https://deekshithadream.github.io/ai-cmos-opamp/



Overview

This project demonstrates a closed-loop, AI-assisted analog IC design flow built entirely with open-source Electronic Design Automation (EDA) tools and the Google SkyWater 130 nm (sky130A) Process Design Kit.
Instead of manual transistor sizing and GUI-based layout drawing, a Python optimization agent iteratively synthesizes SPICE netlists, runs batch simulations in ngspice-44, tunes MOSFET dimensions (W, L, nf) and compensation capacitance (Cc), verifies performance across 8 Process-Voltage-Temperature (PVT) corners, and generates a compact 71.0 × 34.0 µm physical GDSII layout.

Verified Performance Summary (1.80 V, 2.0 pF Load)

• DC Open-Loop Gain (\(A_{OL}\)): 69.75 dB (Target ≥ 60.0 dB, +37.31 dB over baseline)
• Unity-Gain Bandwidth (UGB): 23.04 MHz (Target ≥ 10.0 MHz)
• Phase Margin (PM): 71.2° (Target ≥ 60.0°)
• Quiescent Power Dissipation: 230.32 µW (Target ≤ 500.0 µW)
• Slew Rate (Unity-Gain Step): 18.50 V/µs
• CMRR & Input-Referred Noise: 69.8 dB CMRR | 42.3 nV/√Hz spot noise
• Silicon Die Area: 0.0024 mm² (71.0 × 34.0 µm)

Repository Structure

• index.html — Interactive web showcase featuring a drag-to-rotate 3D GDSII silicon floorplan explorer, live behavioral AC Bode & transient oscilloscope, and 8-corner PVT sign-off charts.
• ai_opamp_agent.py — Autonomous Python optimization loop that interfaces with ngspice -b to tune device dimensions until all target specs pass.
• run_full_signoff.py — Automated multi-corner PVT (tt, ff, ss, sf, fs), transient step slew-rate, noise, and CMRR testbench runner.
• final_optimized_opamp.spice — Final AI-synthesized BSIM4 SPICE netlist on sky130A.
• ai_opamp.gds — Generated physical GDSII chip layout with 8 multi-fingered 01v8 MOSFETs and a 2.0 pF MIM compensation capacitor.
• optimization_log.csv & signoff_results.json — Logged iteration convergence history and full corner sign-off metrics.

