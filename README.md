# API Work · 单次委派

[English](README.en.md) · [下载 Windows 技能包](https://github.com/571211396/api-work/releases/latest) · [MIT 许可证](LICENSE)

在 Windows 上，用一条 `$api-work` 指令把当前任务交给 OpenAI Responses API。你指定可读、可改的文件和验收程序。模型读代码、提交修改、运行本机检查，根据报错继续修复。每次编辑都会让上一次检查失效。

```text
$api-work 在独立副本里修复 calc.py 的计算错误。只允许修改 calc.py，
用 verify.py 验收。汇报首次失败、修改内容、复测结果和 Token 用量。
```

技能关闭了隐式调用。每次委派结束后进程退出，保留原有 Codex 登录状态。脚本直接向 [Responses API](https://developers.openai.com/api/docs/guides/function-calling) 发请求，Codex CLI 仅用于本机沙箱。项目由社区独立维护，交互和报告默认使用中文。

## 公开演示 · 一周储能调度

[查看完整过程、报错与费用](examples/battery-dispatch/README.md) · [下载 672 段调度表](examples/battery-dispatch/schedule.csv)

模型从零实现调度求解器。旧计量模块让 40 组小算例中的 23 组未通过，修复两处换算后全部通过。独立 HiGHS 求解器得到相同最优费用。原始委派耗时 267.566 秒，8 轮请求估算为 0.8809 美元。

在本仓库 `main` 分支根目录运行 `python -I -B examples/battery-dispatch/replay.py` 即可离线复现。无需密钥。

[![合成工厂第三天负荷与储能库存，峰值购电功率从 80 降至 62 kW](examples/battery-dispatch/dispatch.png)](examples/battery-dispatch/README.md)

## 安装

需要支持 [Microsoft Execution Containers（MXC）的 Windows 11](https://developers.openai.com/codex/windows/)、官方 Codex CLI、带 Tk 的 Python 3.10+ 和可用的 OpenAI API 密钥。脚本只依赖 Python 标准库。已在 Python 3.12 和 Codex CLI 0.171.0 上验证。

在可信目录用 PowerShell 运行以下命令。安装前可以先审阅 [技能说明](skills/api-work/SKILL.md) 和 [Python 源码](skills/api-work/scripts/api_work.py)。如果已有同名技能，先备份并比较差异。

```powershell
git clone --branch v0.1.0 --depth 1 https://github.com/571211396/api-work.git
Set-Location api-work
$dest = Join-Path $HOME '.agents/skills/api-work'
if (Test-Path -LiteralPath $dest) { throw "Already installed: $dest" }
New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
Copy-Item -LiteralPath './skills/api-work' -Destination $dest -Recurse
```

也可从 Releases 下载 `api-work-v0.1.0.zip`，解压后将其中的 `api-work` 目录放入 `$HOME\.agents\skills\`。确认 `SKILL.md` 位于 `api-work` 目录第一层。在新的 Codex 对话中输入 `$api-work` 即可选用。[用户级技能说明](https://developers.openai.com/codex/skills/)

## 先自检，再配置

从仓库根目录运行离线测试。它会在独立临时目录中实际调用 MXC，不读取密钥，也不发起模型请求。

```powershell
python -I -B tests/test_offline.py -v
```

运行以下命令，在本机掩码窗口输入自己的 API 密钥。这一步不发起模型请求。

```powershell
$script = Join-Path $HOME '.agents/skills/api-work/scripts/api_work.py'
python -I -B $script setup
```

已有凭据会自动复用。仅在确实需要更换密钥时运行 `setup --replace`。凭据通过当前 Windows 用户的 [DPAPI](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) 加密，保存在 `%LOCALAPPDATA%\CodexApiWork\openai.dpapi`。同一 Windows 身份下的程序可能解密它。请使用可信电脑，不要把密钥写入聊天、任务书、代码或日志。

### 可选的真实测试会产生 API 用量

```powershell
python -I -B $script test
```

脚本生成随机数据和一个有错误的平方和函数。检查程序先复现错误，再让模型读取并修复代码。成功时进程退出码为 0，输出包含 `live_test: passed`，检查记录从 7 变为 0，且 `actual` 等于 `independent`。临时目录在结束后清除。

## 如何限制一次任务

| 工具 | 允许的操作 |
| --- | --- |
| `read_file` | 读取列入清单的 UTF-8 文件，包括验收脚本。 |
| `edit_file` | 新建指定文件，或对已读文件做唯一匹配的精确替换。 |
| `run_check` | 在 MXC 中运行本机预先指定的 Python 验收程序，返回退出码和末尾输出。 |

也可以直接使用脚本。假设 `work` 是独立工作副本，包含 `calc.py` 和可信的 `verify.py`，任务说明保存在外部 UTF-8 文件 `brief.txt` 中。

```powershell
python -I -B $script run --project ./work --brief ./brief.txt --edit calc.py --check verify.py
```

- 只读分析使用 `--read-only --read 文件名`。只读任务没有本机验收时，`verified` 为假。
- 每个额外输入用一次 `--read`。文件名使用工作副本内的相对路径和正斜线。逐文件授权时，验收脚本可用 `runpy.run_path("calc.py")` 加载代码。
- 需要结果文件时，先在副本里创建空文件，再加 `--output result.json`。每次复验前会清空指定输出，验收脚本应直接写入并检查新内容。
- 默认模型为 `gpt-6.3-astra`，推理强度为 `max`。按账号权限用 `--model` 和 `--effort` 显式覆盖。一次任务可能产生多次收费请求，普通任务最多 32 轮，内置测试最多 8 轮。请核对[模型价格](https://developers.openai.com/api/docs/models/gpt-6.3-astra)与实际 API 账单。

## 使用边界

任务书、授权文件名、模型读取的内容和检查输出可能发送至 OpenAI。请求设置 `store=false`。请只提供可外发的数据。检查程序要避免打印秘密或无关路径。计算子进程不会继承 API 密钥。

检查程序会运行模型生成的代码。请使用独立副本，事先固定验收条件，复核改动和结果后再合入项目。运行失败或中断时文件可能已修改。先核对文件和请求编号，避免重复收费。MXC 不可用时请检查系统和 CLI 兼容性，保留隔离设置。

卸载时移除用户技能目录下的 `api-work`。如不再使用该凭据，另行删除上述密文文件，并在 API 平台撤销对应密钥。
