# 一周储能调度：从 23 组失败到独立验证

[English](README.en.md) · [项目首页](../../README.md) · [逐时段结果](schedule.csv) · [脱敏实测记录](run.json)

给一座合成工厂配置一块 38 kWh 电池，如何在满足备用电量、功率和期末库存约束的同时，尽量降低一周费用？本次用 API Work 的 `run` 入口，让模型从零编写求解器，接入**预先植入两处错误**的旧计量模块，再根据本机报错修复。

**结果**　峰值购电功率由 80 降至 62 kW，周费用由 5,877.000 降至 5,500.512 元，节省 **376.488 元（6.41%）**。比较基准是同一负荷下的电池闲置方案。负荷和费率均为合成数据，未计入设备投资。这些数值只描述本算例。

![合成周第 3 天，10 点负荷达到 80 kW，电池向负荷供电 18 kW，购电功率为 62 kW。下图显示电池存储电量。](dispatch.png)

图中选取一周内首次出现 80 kW 峰值的第 3 天。10:00 至 10:15 放出 5 格，电池库存减少 4.75 kWh，负荷获得 4.5 kWh，平均功率为 18 kW。全周原始序列见 [week.json](week.json)，图由 [plot.py](plot.py) 根据 [schedule.csv](schedule.csv) 绘制。

## 先在本地复现

从仓库 **main 分支**进入本目录，使用 Python 3.12。无需密钥、外网或 Codex。脚本在临时目录中实际运行两个版本，核对 672 行 CSV 并复算历史费用。它不会发送 API 请求。

```powershell
cd examples/battery-dispatch
python -I -B replay.py
```

要独立求解整周问题，在自己的 Python 环境安装 NumPy 和 SciPy，再运行第二条命令。绘图仅需 Matplotlib。下列版本已实测。

```powershell
python -m pip install numpy==2.5.4 scipy==1.18.1
python -I -B replay.py --milp
python -m pip install matplotlib==3.11.2
python -I -B plot.py
```

第一轮的退出码 7 是预期失败。第二轮必须返回 0，且 40 组算例全部通过。只有加 `--milp` 才会重新计算独立最优界。普通模式会明确显示跳过了哪一步。回放程序本身应以退出码 0 结束。

## 原始调用经历了什么

模型为 `gpt-6.3-astra`，思考强度 `max`，标准服务层，`store=false`。原始调用由 Windows 上的官方 Responses API 完成，本机检查用 MXC 隔离。以下是从进程启动算起的累计秒数，工具轮次取工具完成时间。只保留相对时间、工具名、公开文件名、检查数值和模型用量。

| 轮次 | 累计秒 | 操作及观察 | 输入 Token | 输出 Token |
|---:|---:|---|---:|---:|
| 1 | 3.948 | 检查待创建的 `dispatch.py` | 878 | 83 |
| 2 | 6.847 | 读取旧版 `meter.py` | 982 | 19 |
| 3 | 235.907 | 写入 [dispatch.py](dispatch.py) | 1,095 | 14,738 |
| 4 | 239.146 | 首次运行检查，退出码 7，23 组失败 | 15,851 | 29 |
| 5 | 242.986 | 重新读取计量模块 | 16,255 | 187 |
| 6 | 245.677 | 修改 [meter.py](meter.py) 的两个系数 | 16,536 | 91 |
| 7 | 248.145 | 再次运行，退出码 0，全部通过 | 16,645 | 14 |
| 8 | 266.592 | 返回最终报告 | 16,756 | 1,358 |

原始委派从启动到退出耗时 **267.566 秒（4 分 27.566 秒）**。两次本机检查内部计时分别为 0.3450 和 0.3248 秒，合计 0.6698 秒，已包含在委派时间内。原始独立 HiGHS 求解调用另计 0.0806 秒。各计时口径不同，不能据此比较两种算法的速度。

## 失败的证据与修复

第一次运行时，模型已经写好调度算法，仍使用[旧计量模块](meter_before.py)。以下是本机检查实际输出的节选。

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

第一处把电池内部每格 950 Wh 当成了可供给负荷的电量。第二处只做了 Wh 到 kWh 的转换，漏除了 0.25 小时。模型保留了求解器，仅修改计量模块。旧文件根据记录反向还原，SHA-256 与首次执行前一致。

**少报的 195.125 元和节省的 376.488 元含义不同。** 第一次程序报告 5,305.387 元，按正确费率重算同一动作序列为 5,500.512 元。修复前后，两份周计划在正确规则下恰好都达到最优费用。本次离线比较发现 41 个时段的动作不同。单看周总额会漏掉计量问题，40 组小算例和针对单位的检查揭示了它。

## 算法与独立验证

每 15 分钟选择一个整数动作 `a`，范围为 −5 到 5。库存从 20 格开始，结束时也须为 20 格，容量为 40 格，每格 0.95 kWh。段末库存不得低于输入给定的 4 或 13 格。购电范围为每段 0 到 21,000 Wh，不允许反送电或弃电。

- 购电量 `g = load + 1000 × max(a, 0) − 900 × max(−a, 0)`，单位 Wh。15 分钟平均购电功率为 `g / 250` kW。
- 目标函数为 `Σ(g × price + |a| × wear) + demand × max(g / 250)`，以微元计算。电价为 0.26、0.65 或 1.25 元/kWh，吞吐成本每格 0.024 元，全周峰值需量费每 kW 收取 3.50 元。
- [模型写出的求解器](dispatch.py)固定一个购电上限，以段末库存为状态做动态规划并回溯路径。每轮把上限降至当前实际峰值以下。对本题的非负需量费，若更低峰值的成本下界已不优于现有方案，就可以终止。
- [冻结的验收脚本](verify.py)逐段重算库存、动作和费用。另对 40 个短序列穷举所有动作，25 个有解、15 个无解。修复后费用和可行性判断全部符合穷举结果。
- [独立模型](reference.py)使用 [SciPy MILP / HiGHS](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html)，不导入上述求解器或计量模块。它有 2,017 个整数变量和 1,344 行线性约束，另设变量上下界。最优目标与对偶界均为 **5,500,512,000 微元**，MIP gap 为 **0**。这一结论限于给定的离散模型与数据。

独立模型允许用两个变量分别表示充电和放电。这里最低负荷 7,000 Wh 高于最大放电量 4,500 Wh，且电价为正。若同时充放电，抵消相同格数可以保持库存、降低购电成本且不引起反送电。求解后另行检查没有同时充放电。更换数据前需重新确认这些条件。

| 周费用构成（元） | 闲置 | 优化 |
|---|---:|---:|
| 分时电费 | 5,597.000 | 5,259.320 |
| 电池吞吐成本 | 0.000 | 24.192 |
| 需量费 | 280.000 | 217.000 |
| **合计** | **5,877.000** | **5,500.512** |

## API 用量与费用

8 轮共 **101,517 Token**，其中输入 84,998，输出 16,519。输出已含 14,123 个推理 Token。下表用原始记录中的[标准单价](https://developers.openai.com/api/docs/models/gpt-6.3-astra)和[缓存分类规则](https://developers.openai.com/api/docs/guides/prompt-caching)复算。普通输入等于总输入扣除缓存读写，缓存写入按默认 30 分钟计。

| 类别 | Token | 美元 / 百万 Token | 估算美元 |
|---|---:|---:|---:|
| 普通输入 | 3,455 | 8.00 | 0.0276400 |
| 缓存读取 | 64,887 | 0.40 | 0.0259548 |
| 缓存写入 | 16,656 | 10.00 | 0.1665600 |
| 输出 | 16,519 | 40.00 | 0.6607600 |
| **合计** | **101,517** | | **0.8809148** |

费用为按用量计算的历史估算，未核实账单实扣或赠额抵扣。公开的 [run.json](run.json) 可核算各轮费用。新调用的轮次、耗时、用量和价格都可能不同。

## 可选：重新委派给 API（会产生费用）

按[安装说明](../../README.md)完成配置。在本目录用 PowerShell 创建全新的工作副本。下面的[任务书](task.md)根据原任务重写，保留相同的约束和先失败再修复的要求。只把输入、冻结检查和旧计量模块放入副本，模型不会拿到已完成的求解器、历史结果或独立验证代码。

```powershell
$job = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
Copy-Item -LiteralPath week.json,verify.py -Destination $job.FullName
Copy-Item -LiteralPath meter_before.py -Destination (Join-Path $job.FullName 'meter.py')
New-Item -ItemType File -Path (Join-Path $job.FullName 'result.json') | Out-Null
$script = Join-Path $HOME '.agents/skills/api-work/scripts/api_work.py'
& python -I -B $script run --project $job.FullName --brief (Resolve-Path task.md).Path --read week.json --edit dispatch.py --edit meter.py --check verify.py --output result.json
```

保留该副本以便检查差异。新运行的动作序列可能不同，应比较可行性和最优费用。若请求中断，先检查已有回执和本地文件。公开分享前请移除原始回执、账号标识和本机路径。
