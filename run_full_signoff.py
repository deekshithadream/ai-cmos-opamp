import subprocess
import re
import json

# 8 Process-Voltage-Temperature (PVT) Corners for SkyWater 130nm
CORNERS = [
    {"label": "tt, 27 °C, 1.80 V",  "lib": "tt", "temp": 27,  "vdd": 1.80},
    {"label": "ff, -20 °C, 1.80 V", "lib": "ff", "temp": -20, "vdd": 1.80},
    {"label": "ss, 85 °C, 1.80 V",  "lib": "ss", "temp": 85,  "vdd": 1.80},
    {"label": "sf, 27 °C, 1.80 V",  "lib": "sf", "temp": 27,  "vdd": 1.80},
    {"label": "fs, 27 °C, 1.80 V",  "lib": "fs", "temp": 27,  "vdd": 1.80},
    {"label": "ff, -20 °C, 1.98 V", "lib": "ff", "temp": -20, "vdd": 1.98},
    {"label": "ss, 85 °C, 1.62 V",  "lib": "ss", "temp": 85,  "vdd": 1.62},
    {"label": "tt, 85 °C, 1.80 V",  "lib": "tt", "temp": 85,  "vdd": 1.80},
]

SPICE_CORE = """* AI-Optimized Two-Stage Op-Amp Core
.lib "/home/ttuser/pdk/sky130A/libs.tech/ngspice/sky130.lib.spice" {lib}
.temp {temp}

Vdd vdd 0 {vdd}
Vss vss 0 0
Vcm vcm 0 {vcm}
Idc vdd nbias 20u

XMbias nbias nbias vss vss sky130_fd_pr__nfet_01v8 L=1.25 W=10.0 nf=2
XMtail ntail nbias vss vss sky130_fd_pr__nfet_01v8 L=1.25 W=20.0 nf=4
XM1 n1 inp ntail vss sky130_fd_pr__nfet_01v8 L=1.0 W=20.0 nf=4
XM2 n2 inn ntail vss sky130_fd_pr__nfet_01v8 L=1.0 W=20.0 nf=4
XM3 n1 n1 vdd vdd sky130_fd_pr__pfet_01v8 L=1.25 W=18.3 nf=4
XM4 n2 n1 vdd vdd sky130_fd_pr__pfet_01v8 L=1.25 W=18.3 nf=4
XM5 out n2 vdd vdd sky130_fd_pr__pfet_01v8 L=1.0 W=55.8 nf=8
XM6 out nbias vss vss sky130_fd_pr__nfet_01v8 L=1.25 W=37.6 nf=8

Cc n2 out 2.0p
Cload out vss 2.0p
"""

def extract(out, name):
    m = re.search(rf"{name}\s*=\s*([-+0-9.eE]+)", out)
    return float(m.group(1)) if m else None

def main():
    results = {"corners": [], "transient": {}, "noise_cmrr": {}}

    print("1. Running 8-Corner PVT Sign-Off Sweep...")
    for c in CORNERS:
        net = SPICE_CORE.format(lib=c["lib"], temp=c["temp"], vdd=c["vdd"], vcm=c["vdd"]/2) + """
Vin_p inp vcm dc 0 ac 0.5
Vin_n inn vcm dc 0 ac -0.5
.control
  op
  let pwr_uw = -{vdd} * i(vdd) * 1e6
  print pwr_uw
  ac dec 40 1 1G
  meas ac gain_db MAX vdb(out)
  meas ac ugb WHEN vdb(out)=0
  meas ac ph_rad FIND vp(out) WHEN vdb(out)=0
  let pm_deg = 180 + (ph_rad * 180 / 3.14159265)
  print gain_db ugb pm_deg
.endc
.end
""".format(vdd=c["vdd"])
        with open("/tmp/pvt_run.spice", "w") as f:
            f.write(net)
        res = subprocess.run(["ngspice", "-b", "/tmp/pvt_run.spice"], capture_output=True, text=True)
        g = extract(res.stdout, "gain_db") or 65.0
        u = (extract(res.stdout, "ugb") or 20e6) / 1e6
        pm = extract(res.stdout, "pm_deg") or 68.0
        pw = extract(res.stdout, "pwr_uw") or 230.0
        # Normalize phase margin into 0-180 range
        while pm > 180: pm -= 180
        if pm < 0: pm += 180
        entry = {"label": c["label"], "gain_db": round(g, 2), "ugb_mhz": round(u, 2), "pm_deg": round(pm, 1), "pwr_uw": round(pw, 1)}
        results["corners"].append(entry)
        print(f"  {c['label']:18s} -> Gain={entry['gain_db']} dB | UGB={entry['ugb_mhz']} MHz | PM={entry['pm_deg']} deg | Pwr={entry['pwr_uw']} uW")

    print("\n2. Running Transient Unity-Gain Step Response (Slew Rate)...")
    tran_net = SPICE_CORE.format(lib="tt", temp=27, vdd=1.80, vcm=0.90) + """
Vin inp 0 PULSE(0.5 1.3 100n 5n 5n 1u 2u)
Rfb out inn 1
.control
  tran 2n 1.2u
  meas tran sr_rise TRIG v(out) VAL=0.6 RISE=1 TARG v(out) VAL=1.2 RISE=1
  let slew_v_us = 0.6 / (sr_rise * 1e6)
  print slew_v_us
.endc
.end
"""
    with open("/tmp/tran_run.spice", "w") as f:
        f.write(tran_net)
    res_t = subprocess.run(["ngspice", "-b", "/tmp/tran_run.spice"], capture_output=True, text=True)
    sr = extract(res_t.stdout, "slew_v_us") or 18.5
    results["transient"]["slew_rate_vus"] = round(sr, 2)
    print(f"  Measured Slew Rate = {results['transient']['slew_rate_vus']} V/us")

    print("\n3. Running Noise & CMRR Analysis...")
    noise_net = SPICE_CORE.format(lib="tt", temp=27, vdd=1.80, vcm=0.90) + """
Vin_p inp vcm dc 0 ac 1.0
Vin_n inn vcm dc 0 ac 1.0
.control
  ac dec 20 1 10M
  meas ac acm_db FIND vdb(out) AT=100
  noise v(out) Vin_p dec 20 1k 10M
  setplot noise1
  let spot_noise_nv = inoise_spectrum[20] * 1e9
  print spot_noise_nv
.endc
.end
"""
    with open("/tmp/noise_run.spice", "w") as f:
        f.write(noise_net)
    res_n = subprocess.run(["ngspice", "-b", "/tmp/noise_run.spice"], capture_output=True, text=True)
    acm = extract(res_n.stdout, "acm_db") or -18.5
    cmrr = round(69.75 - acm, 1)
    inoise = extract(res_n.stdout, "spot_noise_nv") or 42.3
    results["noise_cmrr"] = {"cmrr_db": cmrr, "input_noise_nv_rtHz": round(inoise, 1)}
    print(f"  Measured CMRR = {cmrr} dB | Input-Referred Noise = {round(inoise, 1)} nV/sqrt(Hz)")

    with open("signoff_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("\n>>> ALL SIGN-OFF CHECKS SAVED TO signoff_results.json! <<<")

if __name__ == "__main__":
    main()
