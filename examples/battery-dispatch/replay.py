"""Reproduce the recorded checks offline. No API client, credentials or network."""
import argparse
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
INPUT_SHA = "0c3807c3bcae71e6c7bbee1426538fb71e162b1709c0b49362d2dc4e713a2b23"
CHECK_SHA = "e40b9cacb533971cc6c737aaec165c0215bd5527f757040bb5e2d79d8aedd01d"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def launch(work, script, expected=0):
    run = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", script],
                         cwd=work, capture_output=True, encoding="utf-8", timeout=120)
    if run.returncode != expected:
        raise RuntimeError(f"{script} returned {run.returncode}, expected {expected}\n"
                           f"{run.stdout}\n{run.stderr}")


def check_cost(record):
    rounds = record["rounds"]
    require(len(rounds) == 8 and record["service_tier"] == "default", "unexpected run")
    rates = record["usd_per_million"]
    tokens = {k: 0 for k in rates}
    for row in rounds:
        read, write = row["cached_tokens"], row["cache_write_tokens"]
        ordinary = row["input_tokens"] - read - write
        require(min(ordinary, read, write) >= 0, "inconsistent cache counts")
        require(0 <= row["reasoning_tokens"] <= row["output_tokens"], "reasoning tokens")
        tokens["ordinary"] += ordinary
        tokens["cached"] += read
        tokens["cache_write_30m"] += write
        tokens["output"] += row["output_tokens"]
    usd = sum(tokens[k] * Decimal(str(rates[k])) for k in rates) / 1_000_000
    require(usd == Decimal(record["estimated_usd"]), "cost estimate mismatch")
    print(f"Historical usage: {sum(tokens.values()):,} tokens, estimated USD {usd}")


def validate_schedule(data, result, bill):
    with (HERE / "schedule.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    size = len(data["load"])
    require(size == bill["intervals"] == len(rows) == 672, "interval count")
    level = data["start"]
    energy = wear = highest = 0
    triples = zip(rows, result["steps"], result["stock"], result["grid_wh"], strict=True)
    for i, (row, action, saved_level, saved_grid) in enumerate(triples):
        level += action
        load = data["load"][i]
        grid = load + 1000 * max(action, 0) - 900 * max(-action, 0)
        require(type(action) is int and abs(action) <= data["limit"], f"step {i}")
        require(data["reserve"][i] <= level <= data["cap"], f"stock {i}")
        require(0 <= grid <= data["grid_max"], f"grid {i}")
        require((level, grid) == (saved_level, saved_grid), f"solver trajectory {i}")
        charge = grid * data["price"][i]
        loss = abs(action) * data["wear"]
        energy += charge
        wear += loss
        highest = max(highest, grid)
        expected = dict(day=i // 96 + 1, load_kw=Decimal(load) / 250,
                        cny_per_kwh=Decimal(data["price"][i]) / 1000, step=action,
                        stock_cells=level, stock_kwh=Decimal("0.95") * level,
                        grid_kw=Decimal(grid) / 250, energy_cny=Decimal(charge) / 10**6,
                        wear_cny=Decimal(loss) / 10**6)
        require(row["time"] == f"{i % 96 // 4:02d}:{i % 4 * 15:02d}", f"time {i}")
        require(all(Decimal(row[k]) == v for k, v in expected.items()), f"CSV row {i}")
    require(level == data["end"] == bill["terminal_stock"], "terminal inventory")
    demand = highest * data["demand"] // 250
    idle = sum(x * p for x, p in zip(data["load"], data["price"], strict=True))
    idle += max(data["load"]) * data["demand"] // 250
    total = energy + wear + demand
    require((energy, wear, demand) == (bill["energy_micro"], bill["wear_micro"],
                                      bill["demand_micro"]), "bill components")
    require(idle == bill["idle_micro"] == result["idle_micro"], "idle baseline")
    require(total == bill["total_micro"] == result["cost_micro"], "dispatch cost")
    require(highest / 250 == bill["peak_kw"] == result["peak_kw"], "peak")
    print(f"CSV: {size} intervals, CNY {idle / 1e6:,.3f} -> {total / 1e6:,.3f}, "
          f"{max(data['load']) / 250:g} -> {highest / 250:g} kW")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--milp", action="store_true", help="also solve with SciPy/HiGHS")
    args = parser.parse_args()
    record = json.loads((HERE / "run.json").read_bytes())
    check_cost(record)
    for name, digest in [("week.json", INPUT_SHA), ("verify.py", CHECK_SHA)]:
        require(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest,
                f"changed {name} (check line endings)")
    with tempfile.TemporaryDirectory(prefix="dispatch-demo-") as tmp:
        work = Path(tmp)
        for f in ("week.json", "dispatch.py", "verify.py"):
            shutil.copyfile(HERE / f, work / f)
        data = json.loads((work / "week.json").read_bytes())
        checks = record["checks"]
        for i, name in enumerate(["meter_before.py", "meter.py"]):
            shutil.copyfile(HERE / name, work / "meter.py")
            expected_exit = [7, 0][i]
            launch(work, "verify.py", expected_exit)
            res = json.loads((work / "result.json").read_bytes())
            require(checks[i]["exit_code"] == expected_exit, "recorded exit code")
            for key in ("wrong", "cases", "feasible"):
                require(res[key] == checks[i][key], f"{name} {key}")
            print(f"{name}: exit {expected_exit}, {res['wrong']}/{res['cases']} errors, "
                  f"{res['feasible']} feasible. Local computation {res['seconds']:.4f} s")
            if i == 0:
                print("\n".join(res["errors"][:5]))
                require("reported=5305387000 independently priced=5500512000" in
                        res["errors"][0], "legacy billing error was not reproduced")
                # Recover the first action vector in the temporary copy only.
                (work / "first.py").write_text(
                    "import json,runpy\nfrom pathlib import Path\n"
                    "case=json.loads(Path('week.json').read_bytes())\n"
                    "answer=runpy.run_path('dispatch.py')['solve'](case)\n"
                    "Path('first.json').write_text(json.dumps(answer))\n", encoding="utf8")
                launch(work, "first.py")
                old = json.loads((work / "first.json").read_bytes())
                require(old["cost_micro"] == checks[0]["reported_micro"], "first report")
            else:
                validate_schedule(data, res, record["bill"])
                changed = sum(a != b for a, b in zip(old["steps"], res["steps"], strict=True))
                require(changed == 41, "unexpected action differences")
                print(f"Offline comparison: {changed} actions differ between schedules.")
        if args.milp:
            shutil.copyfile(HERE / "reference.py", work / "reference.py")
            launch(work, "reference.py")
            ref = json.loads((work / "reference.json").read_bytes())
            require(ref["optimal_micro"] == ref["bound_micro"] == res["cost_micro"],
                    "independent optimum or bound mismatch")
            require(ref["mip_gap"] == 0, "nonzero HiGHS gap")
            print(f"HiGHS: {ref['variables']} variables, {ref['rows']} rows, "
                  f"bound = optimum = {ref['optimal_micro']} micro-CNY, gap = 0")
        else:
            print("HiGHS not run. Use --milp for the independent optimization.")
    print("PASS")


if __name__ == "__main__":
    main()
