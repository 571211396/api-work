Build a weekly battery dispatch solver in a new file, `dispatch.py`, using only Python 3.12's standard library. Integrate both functions from `runpy.run_path("meter.py")`. First run the full checker against the existing meter unchanged. Use the failure output to diagnose any problems, fix them and rerun the checker. Preserve the evaluator, input and objectives. Do not hard-code answers or read outside the assigned files.

Implement `solve(case)`. Return a dictionary with `steps` (list of integer actions) and `cost_micro` (integer minimum total micro-CNY). Return `None` for infeasible cases. Do not mutate the input.

- Each interval lasts 15 minutes. The equal-length lists `load`, `price` and `reserve` specify nonnegative net load in Wh, positive prices in thousandths of a yuan per kWh and minimum end-of-interval stock in cells. There is at least one interval.
- Each cell represents 0.95 kWh of stored energy. Begin at `start`, end at `end`, and add each action to stock. After each step stock must lie between the interval reserve and `cap`, inclusive. Each action is between minus and plus `limit`, inclusive.
- Use `grid_wh(load_wh, step)`. A positive step buys 1,000 additional Wh per cell. Each cell discharged reduces imports by 900 Wh. Grid import must stay between zero and `grid_max` Wh. No export or curtailment.
- Use `peak_kw(wh)` for quarter-hour average power. For imports g in Wh this is g / 250 kW. In micro-CNY, minimize the sum of grid imports times interval price and absolute actions times `wear`, plus `demand` times the largest interval power in kW. The demand rate is an integer multiple of 250 micro-CNY per kW.
- Any optimal schedule is acceptable. Avoid enumerating whole-week action vectors. Consider a peak bound and dynamic programming over stock levels. The main case has 672 intervals, capacity 40, step limit 5 and loads in multiples of 500 Wh.

Only edit `dispatch.py` and `meter.py`. Call `run_check` for each calculation. The checker loads the full week and writes the result. Report the algorithm, observed failures, fixes, final checks and limitations.
