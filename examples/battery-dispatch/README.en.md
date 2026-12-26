# Battery dispatch · 23 failed checks, two fixes, one independent optimum

[中文](README.md) · [Project](../../README.en.md) · [672-interval schedule](schedule.csv) · [Sanitized run data](run.json)

How much could a 38 kWh battery save a synthetic factory in one week? We asked API Work to implement the solver from scratch, integrate a legacy meter with **two deliberately seeded defects**, run the checker, diagnose the failures and retest. The exercise used the regular `run` command.

**Peak grid import fell from 80 to 62 kW.** The weekly bill fell from CNY 5,877.000 with the battery idle to CNY 5,500.512, a saving of CNY 376.488 (6.41%). These figures apply to the supplied synthetic load and tariff. They exclude equipment capital costs.

![Day 3. At 10:00 the battery supplies 18 kW of an 80 kW factory load, holding grid import at 62 kW. The lower panel tracks stored energy.](dispatch.png)

Day 3 is the first day to hit the weekly maximum. During the 10:00–10:15 interval the battery gives up 4.75 kWh of stored energy and delivers 4.5 kWh to the load. Over 15 minutes that offsets 18 kW of demand. [Plot source](plot.py) · [Model inputs](week.json)

## Reproduce the checks offline

From the repository root on `main`, run the following with Python 3.12. The standard-library replay uses a temporary directory. It runs both versions, checks every row of the published CSV and recalculates the historical API cost. It needs no key, network or Codex installation.

```sh
cd examples/battery-dispatch
python -I -B replay.py
```

For the optional independent solve and plot, use a Python environment with the following packages. These versions were used to verify the demo.

```sh
python -m pip install numpy==2.5.4 scipy==1.18.1
python -I -B replay.py --milp
python -m pip install matplotlib==3.11.2
python -I -B plot.py
```

Expect the legacy checker to exit with code 7, the repaired one to exit with 0, and the replay itself to finish with `PASS`. Only `--milp` reruns the independent optimization.

## The original run

Eight completed Responses API calls used `gpt-6.3-astra`, reasoning effort `max`, default service tier and `store=false`. Checks ran locally in a Windows MXC sandbox. Times are cumulative from process start, measured at tool completion or final response. The public data omits identifiers, local paths and wall-clock timestamps.

| Round | Elapsed seconds | Action | Input tokens | Output tokens |
|---:|---:|---|---:|---:|
| 1 | 3.948 | Check whether `dispatch.py` exists | 878 | 83 |
| 2 | 6.847 | Read the legacy meter | 982 | 19 |
| 3 | 235.907 | Write [dispatch.py](dispatch.py) | 1,095 | 14,738 |
| 4 | 239.146 | Run the checker, exit 7, 23 errors | 15,851 | 29 |
| 5 | 242.986 | Read the meter again | 16,255 | 187 |
| 6 | 245.677 | Change two coefficients in [meter.py](meter.py) | 16,536 | 91 |
| 7 | 248.145 | Rerun the checker, exit 0 | 16,645 | 14 |
| 8 | 266.592 | Return final report | 16,756 | 1,358 |

The process exited at **267.566 seconds**. The two checker calls measured 0.3450 and 0.3248 seconds internally, totaling 0.6698 seconds within that duration. The separate HiGHS solve measured 0.0806 seconds. The timers cover different work and cannot establish a solver speed comparison.

## What failed

The solver first ran with the [original meter](meter_before.py), reconstructed from the recorded changes and matched to its pre-run SHA-256. The checker reported these discrepancies.

```text
week cost mismatch reported=5305387000 independently priced=5500512000, peak=62.0 kW
meter.grid_wh(8000,-5) returned 3250, expected 3500
meter.peak_kw(250) returned 0.25, expected 1.0
```

```diff
-    return load_wh + step * 950
+    return load_wh + step * 900
-    return wh / 1000
+    return wh / 250
```

Each discharged cell contains 950 Wh but delivers only 900 Wh. Dividing Wh by 1,000 yields kWh. Converting that energy to average kW over 0.25 hours requires one more division by 0.25. The model changed only the meter after the failure.

The first report **understated the cost by CNY 195.125**. Its schedule cost CNY 5,500.512 when repriced correctly, despite the reported CNY 5,305.387. The offline replay found 41 different actions between the two schedules. Both happen to be optimal under the correct tariff. The short cases exposed defects that a comparison of weekly optima alone would miss.

## Optimization and independent checks

In each 15-minute interval, choose an integer action `a` from −5 to 5. Stock starts and ends at 20 cells and cannot exceed 40 cells. Each cell holds 0.95 kWh. The minimum end stock varies between 4 and 13 cells. Imports must stay within 0–21,000 Wh per interval, with no export or curtailment.

- Grid energy in Wh is `g = load + 1000 × max(a, 0) − 900 × max(−a, 0)`. Average power is `g / 250` kW.
- Minimize `Σ(g × price + |a| × wear) + demand × max(g / 250)` in micro-CNY. Tariffs are 0.26, 0.65 or 1.25 CNY/kWh. Throughput costs CNY 0.024 per cell and the weekly peak costs CNY 3.50 per kW.
- The [generated solver](dispatch.py) fixes an import ceiling, uses dynamic programming over inventory levels and backtracks the cheapest path. It then tries lower peaks until a bound rules out further improvement.
- The [frozen evaluator](verify.py) recomputes feasibility and cost. Exhaustive search found 25 feasible and 15 infeasible short cases. All 40 matched after repair.
- The [independent formulation](reference.py) uses [SciPy MILP / HiGHS](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html) without importing the generated solver or meter. It uses 2,017 integer variables and 1,344 linear constraint rows plus variable bounds. The objective and dual bound both equal **5,500,512,000 micro-CNY**, with a **zero MIP gap** for this discrete instance.

The independent formulation separates charging from discharging. Minimum load is 7,000 Wh, above maximum discharge of 4,500 Wh. With positive prices, cancelling simultaneous charging and discharging leaves inventory intact and reduces cost without causing export. The solver output is also checked for simultaneous actions. Revisit these assumptions before substituting other data.

| Weekly cost in CNY | Idle | Optimized |
|---|---:|---:|
| Energy | 5,597.000 | 5,259.320 |
| Throughput | 0.000 | 24.192 |
| Demand | 280.000 | 217.000 |
| **Total** | **5,877.000** | **5,500.512** |

## API usage and cost

The original run used **101,517 tokens**. The 84,998 input tokens include cache reads and writes. The 16,519 output tokens already include 14,123 reasoning tokens. Using the recorded [model rates](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and [cache accounting](https://developers.openai.com/api/docs/guides/prompt-caching) gives the estimate below.

| Category | Tokens | USD per million | Estimated USD |
|---|---:|---:|---:|
| Ordinary input | 3,455 | 8.00 | 0.0276400 |
| Cache reads | 64,887 | 0.40 | 0.0259548 |
| Cache writes, 30 min | 16,656 | 10.00 | 0.1665600 |
| Output | 16,519 | 40.00 | 0.6607600 |
| **Total** | **101,517** | | **0.8809148** |

Actual billing and credit deductions were not verified. Use [run.json](run.json) to check the historical estimate. A new run may use different actions, times, tokens and rates.

## Optional paid delegation

After [setup](../../README.en.md), run the following in PowerShell from this directory. The [reconstructed task brief](task.md) preserves the original constraints and requires the first run against the broken meter. The clean working copy excludes the completed solution, past results and independent solver.

```powershell
$job = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
Copy-Item -LiteralPath week.json,verify.py -Destination $job.FullName
Copy-Item -LiteralPath meter_before.py -Destination (Join-Path $job.FullName 'meter.py')
New-Item -ItemType File -Path (Join-Path $job.FullName 'result.json') | Out-Null
$script = Join-Path $HOME '.agents/skills/api-work/scripts/api_work.py'
& python -I -B $script run --project $job.FullName --brief (Resolve-Path task.md).Path --read week.json --edit dispatch.py --edit meter.py --check verify.py --output result.json
```

Inspect the working copy and compare feasibility and cost. Multiple schedules can be optimal. If interrupted, examine existing receipts before retrying. Remove raw receipts, account identifiers and local paths before sharing results.
