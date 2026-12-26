"""15 分钟储能调度。库存和动作以格计，购电量以 Wh 计，费用以微元计。"""

import runpy
from fractions import Fraction


def _bounded_path(rows, cap, start, end, ceiling, mark_fee=None):
    """固定购电上限下的最小加性费用路径。可选地在恰好一段收取 mark_fee。"""
    # 通常只有库存一层。需要选段时，层 0/1 分别表示尚未选段/已经选段。
    layers = 1 if mark_fee is None else 2
    edges = ((0, 0),) if layers == 1 else ((0, 0), (0, 1), (1, 1))
    costs = [[None] * (cap + 1) for _ in range(layers)]
    costs[0][start] = 0
    history = []

    for row in rows:
        nxt = [[None] * (cap + 1) for _ in range(layers)]
        parents = [[None] * (cap + 1) for _ in range(layers)]
        for a, b in edges:
            src, dst, back = costs[a], nxt[b], parents[b]
            for step, wh, fee, origins in row:
                if wh > ceiling:  # 动作按购电量递增排列
                    break
                if a != b:
                    fee += mark_fee(wh)
                link = (a, step, wh)
                for before in origins:
                    old = src[before]
                    if old is None:
                        continue
                    after = before + step
                    candidate = old + fee
                    if dst[after] is None or candidate < dst[after]:
                        dst[after] = candidate
                        back[after] = link
        if not any(map(any, parents)):
            return None
        history.append(parents)
        costs = nxt

    layer = layers - 1
    value = costs[layer][end]
    if value is None:
        return None
    state, peak = end, 0
    steps = []
    for parents in reversed(history):
        layer, step, wh = parents[layer][state]
        steps.append(step)
        state -= step
        peak = max(peak, wh)
    steps.reverse()
    return value, peak, steps


def solve(case):
    """返回全局最优调度和整数总费用，不可行时返回 None。"""
    meter = runpy.run_path("meter.py")
    grid_wh, peak_kw = meter["grid_wh"], meter["peak_kw"]
    cap, start, end = case["cap"], case["start"], case["end"]
    if not (0 <= start <= cap and 0 <= end <= cap):
        return None
    limit = min(cap, case["limit"])
    grid_max, wear, demand = case["grid_max"], case["wear"], case["demand"]

    def peak_charge(wh):
        # 用有理数输入让计量函数的除法保持精确。合法需量单价保证乘积为整数。
        return int(demand * peak_kw(Fraction(wh)))

    # 每个时段、每个动作只计量一次，预存允许的段初库存区间供各轮 DP 共用。
    rows = []
    peak_floor = 0
    lo = hi = start
    n = len(case["load"])
    data = zip(case["load"], case["price"], case["reserve"], strict=True)
    for t, (load, price, reserve) in enumerate(data):
        reach = (n - t - 1) * limit
        low, high = max(reserve, end - reach), min(cap, end + reach)
        row = []
        for step in range(-limit, limit + 1):
            origins = range(max(lo, low - step), min(hi, high - step) + 1)
            if not origins:
                continue
            wh = grid_wh(load, step)
            if 0 <= wh <= grid_max:
                row.append((step, wh, wh * price + abs(step) * wear, origins))
        if not row:
            return None
        rows.append(row)
        peak_floor = max(peak_floor, row[0][1])
        lo = max(low, lo + row[0][0])
        hi = min(high, hi + row[-1][0])

    # 若需量单价为负，乘以最大功率等价于选恰好一段、最小化该段需量费。
    mark_fee = peak_charge if demand < 0 else None
    floor_charge = peak_charge(peak_floor)
    ceiling = grid_max
    best = None
    while ceiling >= peak_floor:
        path = _bounded_path(rows, cap, start, end, ceiling, mark_fee)
        if path is None:
            break
        base, peak, steps = path
        total = base if mark_fee else base + peak_charge(peak)
        if best is None or total < best["cost_micro"]:
            best = {"steps": steps, "cost_micro": total}

        # 非负需量价下，实际峰值 >= peak 的其余路径不可能更优。
        # 再收紧上限时，加性费用不会变小；用全局峰值下界提前终止。
        if demand <= 0 or base + floor_charge >= best["cost_micro"]:
            break
        ceiling = peak - 1
    return best
