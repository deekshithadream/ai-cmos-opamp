import subprocess
import re
import csv
import random

TARGETS = {
    "gain_db": 60.0,     # >= 60 dB
    "ugb_mhz": 10.0,     # >= 10 MHz
    "pm_deg": 60.0,      # >= 60 degrees
    "power_uw": 500.0    # <= 500 uW
}

NETLIST_TEMPLATE = """* AI-Optimized Two-Stage Miller Op-Amp (SkyWater 130nm)
.lib "/home/ttuser/pdk/sky130A/libs.tech/ngspice/sky130.lib.spice" tt

Vdd vdd 0 1.8
Vss vss 0 0
Vcm vcm 0 0.9
Idc vdd nbias {ibias}u

Vin_p inp vcm dc 0 ac 0.5
Vin_n inn vcm dc 0 ac -0.5

* Bias Mirror
XMbias nbias nbias vss vss sky130_fd_pr__nfet_01v8 L={L2} W={W_bias} nf=2
XMtail ntail nbias vss vss sky130_fd_pr__nfet_01v8 L={L2} W={W_tail} nf=4

* Stage 1: Differential Pair & Active Load
XM1 n1 inp ntail vss sky130_fd_pr__nfet_01v8 L={L1} W={W1} nf=4
XM2 n2 inn ntail vss sky130_fd_pr__nfet_01v8 L={L1} W={W1} nf=4
XM3 n1 n1 vdd vdd sky130_fd_pr__pfet_01v8 L={L2} W={W3} nf=4
XM4 n2 n1 vdd vdd sky130_fd_pr__pfet_01v8 L={L2} W={W3} nf=4

* Stage 2: Common-Source Gain Stage
XM5 out n2 vdd vdd sky130_fd_pr__pfet_01v8 L={L1} W={W5} nf=8
XM6 out nbias vss vss sky130_fd_pr__nfet_01v8 L={L2} W={W6} nf=8

* Miller Compensation & Load
Cc n2 out {Cc}p
Cload out vss 2p

.control
  op
  let pwr_uw = -1.8 * i(vdd) * 1e6
  print pwr_uw
  ac dec 50 1 1G
  meas ac dc_gain MAX vdb(out)
  meas ac ugb WHEN vdb(out)=0
  meas ac phase_rad FIND vp(out) WHEN vdb(out)=0
  let phase_margin = 180 + (phase_rad * 180 / 3.14159265)
  print dc_gain ugb phase_margin
.endc
.end
"""

def evaluate_design(params):
    netlist = NETLIST_TEMPLATE.format(**params)
    with open("agent_run.spice", "w") as f:
        f.write(netlist)

    res = subprocess.run(["ngspice", "-b", "agent_run.spice"], capture_output=True, text=True)
    out = res.stdout + "\n" + res.stderr

    def extract(name):
        m = re.search(rf"{name}\s*=\s*([-+0-9.eE]+)", out)
        return float(m.group(1)) if m else None

    gain = extract("dc_gain")
    ugb = extract("ugb")
    pm = extract("phase_margin")
    pwr_uw = extract("pwr_uw")

    if None in (gain, ugb, pm, pwr_uw) or ugb <= 0:
        return None, out

    ugb_mhz = ugb / 1e6

    penalty = 0.0
    if gain < TARGETS["gain_db"]:
        penalty += (TARGETS["gain_db"] - gain) * 2.0
    if ugb_mhz < TARGETS["ugb_mhz"]:
        penalty += (TARGETS["ugb_mhz"] - ugb_mhz) * 3.0
    if pm < TARGETS["pm_deg"]:
        penalty += (TARGETS["pm_deg"] - pm) * 1.5
    if pwr_uw > TARGETS["power_uw"]:
        penalty += (pwr_uw - TARGETS["power_uw"]) * 0.05

    return {
        "gain_db": round(gain, 2),
        "ugb_mhz": round(ugb_mhz, 2),
        "pm_deg": round(pm, 2),
        "power_uw": round(pwr_uw, 2),
        "penalty": round(penalty, 3)
    }, out

def mutate(params):
    new_p = params.copy()
    key = random.choice(["W1", "W3", "W5", "W6", "L1", "L2", "ibias", "Cc"])
    if key in ["W1", "W3", "W5", "W6"]:
        new_p[key] = round(max(4.0, min(160.0, new_p[key] * random.uniform(0.75, 1.35))), 1)
    elif key in ["L1", "L2"]:
        new_p[key] = round(max(0.5, min(3.0, new_p[key] + random.choice([-0.25, 0.25, 0.5]))), 2)
    elif key == "ibias":
        new_p[key] = round(max(10.0, min(60.0, new_p[key] + random.choice([-5, 5, 10]))), 1)
    elif key == "Cc":
        new_p[key] = round(max(0.5, min(5.0, new_p[key] + random.choice([-0.3, 0.3]))), 2)
    new_p["W_bias"] = 10.0
    new_p["W_tail"] = round(new_p["ibias"], 1)
    return new_p

def main():
    best_params = {
        "W1": 20.0, "W3": 15.0, "W5": 60.0, "W6": 40.0,
        "L1": 0.5, "L2": 1.0, "ibias": 20.0, "Cc": 2.0,
        "W_bias": 10.0, "W_tail": 20.0
    }

    best_metrics, log = evaluate_design(best_params)
    if not best_metrics:
        print("Baseline failed. Ngspice output:\n", log[-600:])
        return

    print(f"Iter 00 [BASELINE]: Gain={best_metrics['gain_db']}dB | UGB={best_metrics['ugb_mhz']}MHz | PM={best_metrics['pm_deg']}deg | Pwr={best_metrics['power_uw']}uW | Penalty={best_metrics['penalty']}")

    with open("optimization_log.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Iteration", "Gain_dB", "UGB_MHz", "PM_deg", "Power_uW", "Penalty", "Params"])
        writer.writerow([0, best_metrics["gain_db"], best_metrics["ugb_mhz"], best_metrics["pm_deg"], best_metrics["power_uw"], best_metrics["penalty"], best_params])

        for i in range(1, 61):
            candidate = mutate(best_params)
            metrics, _ = evaluate_design(candidate)
            if metrics and metrics["penalty"] <= best_metrics["penalty"]:
                best_params = candidate
                best_metrics = metrics
                print(f"Iter {i:02d} [IMPROVED]: Gain={metrics['gain_db']}dB | UGB={metrics['ugb_mhz']}MHz | PM={metrics['pm_deg']}deg | Pwr={metrics['power_uw']}uW | Penalty={metrics['penalty']}")
                writer.writerow([i, metrics["gain_db"], metrics["ugb_mhz"], metrics["pm_deg"], metrics["power_uw"], metrics["penalty"], best_params])
                if metrics["penalty"] == 0.0:
                    print("\n>>> ALL TARGET SPECIFICATIONS ACHIEVED! <<<")
                    break

    with open("final_optimized_opamp.spice", "w") as f:
        f.write(NETLIST_TEMPLATE.format(**best_params))
    print("\nSaved winning netlist to final_optimized_opamp.spice and metrics to optimization_log.csv")
    print("Winning Parameters:", best_params)

if __name__ == "__main__":
    main()

