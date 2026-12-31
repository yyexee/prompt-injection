# PromptInjection OpenCode Extension

PromptInjection can be installed into OpenCode as a local extension. The extension registers a `prompt_injection_scan` tool and a `/prompt_injection` slash command that run the existing PromptInjection CLI.

## Requirements

- OpenCode 1.x. The extension uses the V1 custom tool API. OpenCode 2.x
  requires a [plugin port](https://opencode.ai/docs/build/plugins/migrate-v1/#migrate-custom-tools).
- Python in the [package's supported range](../pyproject.toml); Python 3.12 or 3.13
  is recommended for prebuilt YARA wheels. See the
  [installation notes](../README.md#python-installation-notes).
- `uv` recommended.
- This repo checked out locally.
- Node 22+ to run the extension unit tests (type stripping, no extra dependencies).

## Install

For one project, copy this repo's `.opencode/` directory into the project root:

```bash
cp -r /path/to/PromptInjection/.opencode /path/to/my-project/
```

For all projects, copy `tools/` and `commands/` directly into your OpenCode
configuration directory:

```bash
opencode_config="${XDG_CONFIG_HOME:-$HOME/.config}/opencode"
mkdir -p "$opencode_config"
cp -R /path/to/PromptInjection/.opencode/tools /path/to/PromptInjection/.opencode/commands "$opencode_config/"
```

This puts the slash command at `$opencode_config/commands/prompt_injection.md` and
the tool and its helper in `$opencode_config/tools/`.

Make sure `prompt_injection` is on PATH, or point `PROMPT_INJECTION_BIN` at the binary:

```bash
export PROMPT_INJECTION_BIN=/path/to/PromptInjection/.venv/bin/prompt_injection
```

Restart OpenCode or start a new session to discover `/prompt_injection`.
To verify a global install on OpenCode 1.x, run `opencode debug config`
from a directory with no `.opencode/` in it or any parent directory.
Check that `prompt_injection` appears under `command`. A project-local copy
can otherwise hide a misplaced global installation.

## Basic scan

In OpenCode:

```text
/prompt_injection ./my-skill
```

Equivalent CLI (static analysis only):

```bash
prompt_injection scan ./my-skill --no-llm --format json
```

Before starting the CLI, the tool asks OpenCode for the capabilities used by
that invocation: target reads (and remote fetches), report writes, external
paths, and the CLI subprocess. A denied request stops the invocation before
the subprocess starts.

### Permissions and path checks

- OpenCode saves an "always" answer as a wildcard rule, where `*` and `?`
  match any text and `\` matches `/`. When a target, report path, URL or
  binary path contains one of these characters literally (`\` only outside
  Windows), the tool saves no rule, so the approval covers that call only.
- Before starting the CLI, the tool refuses a local target, report path or
  absolute binary path that passes through a symlink. The CLI repeats the
  target and report checks when it opens files, without following symlinks,
  so a symlink swapped in after the tool's check makes the scan fail instead
  of reading or writing somewhere else.
- The CLI binary is trusted by location: `PROMPT_INJECTION_BIN`, the worktree's
  `.venv`, or `PATH`. Anyone who can write to that location can change what
  runs, with or without a symlink, so keep the binary where only you can
  write.

## Tool parameters

- `target`: path, URL, zip, Git repo, or `SKILL.md` to scan.
- `format`: `terminal`, `json`, `markdown`, or `sarif`. Default: `json`.
- `output`: optional report path.
- `noLlm`: default `true`.

Static scans have a 120-second subprocess limit. With `noLlm=false`, the limit
is 630 seconds, independent of the CLI's default 1080-second workflow budget.
This tool can therefore stop a scan before its workflow deadline. Session
cancellation still stops the scan; a longer configured CLI workflow budget does
not extend this tool limit. Use the CLI directly for longer scans.

Unlike the [Pi extension](PI_EXTENSION.md), this tool has no `provider`, `model`, `yaraRulesDir`, or `verbose` parameters: LLM-backed analysis is configured through the environment instead (see below).

## LLM-backed analysis

Static scan is default. To use semantic LLM analysis, configure a supported
provider before launching OpenCode, then call the tool with `noLlm` false. The
tool makes a separate permission request naming the provider, model, and
credential-free destination before analyzer-eligible skill content can leave
the host:

```text
Use prompt_injection_scan on ./my-skill with noLlm=false.
```

```bash
export PROMPT_INJECTION_PROVIDER=nv_build
export NVIDIA_INFERENCE_KEY=nvapi-...
# Optional; omit to use nv_build's bundled default model.
# export PROMPT_INJECTION_MODEL=z-ai/glm-5.3-flash
```

Other valid providers and their credential variables are listed in the main
[LLM Analysis](../README.md#llm-analysis) table. The extension passes the
environment to the existing PromptInjection CLI, but never puts credentials in a
permission request. Model-visible output is bounded and redacts the supported
provider credential values and names.

## Unit tests

Pure tool helpers live in dependency-free `.opencode/tools/prompt_injection_scan_lib.ts`, covered by `tests/opencode/prompt_injection_scan_lib.test.ts` via stdlib `node --test` (zero new dependencies):

```bash
node --test tests/opencode/prompt_injection_scan_lib.test.ts
```

## Remove

Remove `tools/prompt_injection_scan.ts`, `tools/prompt_injection_scan_lib.ts`, and
`commands/prompt_injection.md` from your project's `.opencode/` directory or
the global `$opencode_config` directory used above.
