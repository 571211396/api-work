# API Work

[中文](README.md) · [Windows release](https://github.com/571211396/api-work/releases/latest) · [MIT](LICENSE)

Delegate a single coding task from Codex on Windows to the OpenAI [Responses API](https://developers.openai.com/api/docs/guides/function-calling). The model can read selected files, edit designated sources and run one predefined Python check in a Windows sandbox. Each edit invalidates the previous check. The process exits after the task.

```text
$api-work Fix the calculation in calc.py in a separate working copy.
Only edit calc.py. Run verify.py and report the failure, fix, checks and token usage.
```

The skill disables implicit invocation. It leaves the existing Codex sign-in in place and uses the Codex CLI only for local sandboxing. This is an independent community project. The skill instructions, diagnostics and model reports are in Chinese.

## Worked example · Seven days of battery dispatch

[Read the walkthrough](examples/battery-dispatch/README.en.md) · [Inspect the 672-interval schedule](examples/battery-dispatch/schedule.csv)

The model wrote a solver from scratch. The legacy meter failed 23 of 40 small cases. Two unit corrections brought failures to zero, and an independent HiGHS solve confirmed the weekly optimum. The original eight API rounds took 267.566 seconds end to end and cost an estimated US$0.8809.

From the root of the `main` branch, run `python -I -B examples/battery-dispatch/replay.py` for a key-free offline replay.

[![Day 3 of the synthetic week. Peak import falls from 80 to 62 kW.](examples/battery-dispatch/dispatch.png)](examples/battery-dispatch/README.en.md)

## Install on Windows

Use Windows 11 with [Microsoft Execution Containers (MXC)](https://developers.openai.com/codex/windows/), the official Codex CLI and Python 3.10+ with Tk. Tested on Python 3.12 and Codex CLI 0.171.0. No pip dependencies are required.

Review the [script](skills/api-work/scripts/api_work.py) and [skill](skills/api-work/SKILL.md). From a trusted directory in PowerShell, clone the release and run the offline tests. They exercise MXC without reading a key or making API calls.

```powershell
git clone --branch v0.1.0 --depth 1 https://github.com/571211396/api-work.git
Set-Location api-work
python -I -B tests/test_offline.py -v
```

Copy the skill to the [user-level skills directory](https://developers.openai.com/codex/skills/). If a previous version exists, back it up and compare the files before updating.

```powershell
$dest = Join-Path $HOME '.agents/skills/api-work'
if (Test-Path -LiteralPath $dest) { throw "Already installed: $dest" }
New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
Copy-Item -LiteralPath './skills/api-work' -Destination $dest -Recurse
```

Alternatively, extract the release asset and copy its `api-work` folder to `$HOME\.agents\skills\`. Check that `api-work\SKILL.md` exists. Start a new Codex conversation to select the skill.

## Configure and run

Run setup on the interactive desktop. Enter your own OpenAI API key in the masked local prompt. Setup reuses an existing key. Use `setup --replace` only to rotate it.

```powershell
$script = Join-Path $HOME '.agents/skills/api-work/scripts/api_work.py'
python -I -B $script setup
```

The optional live test **incurs API usage**. It creates a broken function in a temporary folder, checks the initial failure, asks the model to repair it and independently checks the result. Look for exit code 0, a `passed` value for `live_test`, checks going from 7 to 0 and matching `actual` and `independent` values.

```powershell
python -I -B $script test
```

For direct use, prepare a disposable `work` directory with `calc.py` and a trusted `verify.py`. Keep the UTF-8 task description outside that directory.

```powershell
python -I -B $script run --project ./work --brief ./brief.txt --edit calc.py --check verify.py
```

- `read_file` can read the UTF-8 files explicitly listed with `--read`, `--edit` or `--check`. For analysis only, use `--read-only` with `--read`.
- `edit_file` can create an allowed file or replace a unique substring in a file it has read.
- `run_check` runs the selected Python checker under MXC. Declare individual dependencies with relative paths using forward slashes. Load a source with `runpy.run_path("calc.py")` when directory enumeration is restricted. For file output, pre-create an empty file and pass `--output result.json`. Each new check clears that file before the checker writes to it.
- Defaults are `gpt-6.3-astra` and `max`. Override with `--model` and `--effort` if needed. A task can involve up to 32 API rounds, or 8 for the live test. Check [pricing](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and your API billing dashboard.

## Privacy and review

Windows [DPAPI](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) protects the saved key at `%LOCALAPPDATA%\CodexApiWork\openai.dpapi`. Other processes running as the same user may be able to decrypt it. The check subprocess does not inherit the API key.

Task details, authorized paths, requested contents and check output may be sent to OpenAI with `store=false`. Only use data cleared for sharing. Keep secrets out of the brief, project and check output.

Checks execute generated code. Work in an isolated copy, fix the criteria up front and review the diff and results. If a run stops, files may already have changed. Inspect the files and request IDs before retrying. Keep sandbox restrictions in place if MXC fails.

To uninstall, remove the installed skill folder. If retiring the key, separately remove its encrypted file and revoke the key on the API platform.
