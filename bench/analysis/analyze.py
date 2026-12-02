"""Summarize benchmark results and draw the paper's figures.

Usage: python analyze.py <results-dir> <paper-figures-dir>
Writes summary.csv into the results dir, and PDF figures into the figures dir.
"""
import csv
import glob
import json
import os
import re
import statistics
import sys
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES, FIG = sys.argv[1], sys.argv[2]
os.makedirs(FIG, exist_ok=True)

APIS = ["go-api", "fastapi-api", "spring-api"]
LABEL = {"go-api": "Go", "fastapi-api": "FastAPI", "spring-api": "Spring Boot"}
COLOR = {"go-api": "#2a78b5", "fastapi-api": "#2e9e6b", "spring-api": "#d9822b"}
ENDPOINTS = ["json", "payload", "cpu", "db-read", "db-write"]
EP_LABEL = {"json": "/json", "payload": "/payload", "cpu": "/cpu",
            "db-read": "/db/read", "db-write": "/db/write"}
CONC = [16, 64, 256]
CORES = 2  # CPU limit of each API container


def mem_mib(s):
    m = re.match(r"([\d.]+)\s*([KMG]i?B)", s.strip())
    if not m:
        return None
    v, u = float(m.group(1)), m.group(2)
    return v * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "kB": 1 / 1000, "MB": 1, "GB": 1000}.get(u, 1)


def read_stats(path):
    cpu, mem = [], []
    for line in open(path):
        parts = line.strip().split(",")
        if len(parts) < 2 or not parts[0].endswith("%"):
            continue
        cpu.append(float(parts[0].rstrip("%")))
        m = mem_mib(parts[1].split("/")[0])
        if m is not None:
            mem.append(m)
    cpu = cpu[1:-1] if len(cpu) > 3 else cpu  # drop ramp-up / ramp-down samples
    return (statistics.mean(cpu) if cpu else float("nan"), max(mem) if mem else float("nan"))


runs = defaultdict(list)
for f in glob.glob(os.path.join(RES, "*__*__c*__r*.json")):
    api, ep, c, r = os.path.basename(f)[:-5].split("__")
    d = json.load(open(f))
    s, lp = d["summary"], d["latencyPercentiles"]
    cpu, mem = read_stats(f[:-5] + ".stats")
    runs[(api, ep, int(c[1:]))].append({
        "rps": s["requestsPerSec"], "success": s["successRate"],
        "p50": lp["p50"] * 1000, "p99": lp["p99"] * 1000, "cpu": cpu, "mem": mem,
    })

summary = {}
with open(os.path.join(RES, "summary.csv"), "w", newline="") as out:
    w = csv.writer(out)
    w.writerow(["api", "endpoint", "concurrency", "reps", "rps_mean", "rps_cv_pct",
                "p50_ms", "p99_ms", "cpu_pct", "rps_per_core", "mem_max_mib", "success_min"])
    for api in APIS:
        for ep in ENDPOINTS:
            for c in CONC:
                rs = runs.get((api, ep, c))
                if not rs:
                    continue
                rps = [x["rps"] for x in rs]
                m = statistics.mean(rps)
                cv = 100 * statistics.stdev(rps) / m if len(rps) > 1 else 0.0
                cpu = statistics.mean(x["cpu"] for x in rs)
                row = dict(rps=m, cv=cv,
                           p50=statistics.median(x["p50"] for x in rs),
                           p99=statistics.median(x["p99"] for x in rs),
                           cpu=cpu, per_core=m / (cpu / 100) if cpu > 0 else float("nan"),
                           mem=max(x["mem"] for x in rs),
                           success=min(x["success"] for x in rs))
                summary[(api, ep, c)] = row
                w.writerow([api, ep, c, len(rs), f"{m:.0f}", f"{cv:.1f}", f"{row['p50']:.2f}",
                            f"{row['p99']:.2f}", f"{cpu:.0f}", f"{row['per_core']:.0f}",
                            f"{row['mem']:.0f}", f"{row['success']:.4f}"])

plt.rcParams.update({"font.size": 8, "font.family": "serif", "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42})

# Figure 1: peak throughput per endpoint (best concurrency level), log scale.
fig, ax = plt.subplots(figsize=(3.5, 2.2))
width = 0.26
for i, api in enumerate(APIS):
    vals = [max((summary[(api, ep, c)]["rps"] for c in CONC if (api, ep, c) in summary), default=0)
            for ep in ENDPOINTS]
    xs = [j + (i - 1) * width for j in range(len(ENDPOINTS))]
    ax.bar(xs, vals, width, label=LABEL[api], color=COLOR[api])
ax.set_yscale("log")
ax.set_xticks(range(len(ENDPOINTS)), [EP_LABEL[e] for e in ENDPOINTS], fontsize=7)
ax.set_ylabel("Peak throughput (req/s, log)")
ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.18))
ax.grid(axis="y", which="major", alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "throughput.pdf"))

# Figure 2: p99 latency vs concurrency for three representative endpoints.
fig, axes = plt.subplots(1, 3, figsize=(3.5, 1.9), sharey=False)
for ax, ep in zip(axes, ["json", "cpu", "db-write"]):
    for api in APIS:
        ys = [summary[(api, ep, c)]["p99"] for c in CONC if (api, ep, c) in summary]
        ax.plot(CONC[:len(ys)], ys, marker="o", ms=3, lw=1.2, color=COLOR[api], label=LABEL[api])
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xticks(CONC, [str(c) for c in CONC])
    ax.minorticks_off()
    ax.set_title(EP_LABEL[ep], fontsize=8)
    ax.set_xlabel("connections")
    ax.grid(alpha=0.3)
axes[0].set_ylabel("p99 latency (ms)")
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.04))
fig.tight_layout(rect=(0, 0, 1, 0.9))
fig.savefig(os.path.join(FIG, "latency.pdf"))

# Print a compact view for writing the paper.
print(f"{'endpoint':10} {'c':>4} " + " ".join(f"{LABEL[a]:>24}" for a in APIS))
for ep in ENDPOINTS:
    for c in CONC:
        cells = []
        for a in APIS:
            r = summary.get((a, ep, c))
            cells.append(f"{r['rps']:>8.0f} p99={r['p99']:>6.1f} cpu={r['cpu']:>3.0f}%" if r else " " * 24)
        print(f"{ep:10} {c:>4} " + " ".join(cells))
