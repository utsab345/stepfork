# Terminal demos

## Current order-agent recording

The current recording is driven by
[VHS](https://github.com/charmbracelet/vhs):

- `order-agent-demo.tape` - editable VHS recording settings and pacing.
- `order-agent-demo.py` - reproducible demo driver.
- `../../assets/stepfork-demo.gif` - rendered output embedded by the root
  README.

The driver copies only `examples/quickstart/agent.py` and `expected.json` into a
fresh temporary directory. It records both runs there, invokes the real
Stepfork CLI, exports and runs one pytest file against the bug, changes only
the temporary agent copy, and runs that same test again. The temporary
directory is removed on exit; existing examples and traces are not changed.

The recording shows the delivered-versus-shipped bug, trace inspection, frozen
replay, a behavior diff, pytest export, the expected failing assertion, and the
same test passing after the temporary fix. The scenario is deterministic;
no API keys or external services are used.

## Record it

Install the project's development environment with `uv sync`, and install VHS,
`ttyd`, and `ffmpeg` using their platform instructions. From the repository
root:

```sh
uv run python scripts/terminal-demo/order-agent-demo.py
vhs scripts/terminal-demo/order-agent-demo.tape
```

The first command runs the workflow without recording it. The tape uses a
120-column by 34-row terminal, DejaVu Sans Mono, a dark high-contrast theme,
and pauses between stages. It writes `assets/stepfork-demo.gif`; re-running the
tape replaces that designated output GIF.

## Verify the recording

```sh
file assets/stepfork-demo.gif
ffprobe -v error -show_entries stream=width,height -show_entries format=duration \
  -of default=noprint_wrappers=1 assets/stepfork-demo.gif
```

## Previous recording

`stepfork-demo.tape` and `stepfork-demo.gif` are retained unchanged for
reference. The root README embeds the current GIF from `assets/`.