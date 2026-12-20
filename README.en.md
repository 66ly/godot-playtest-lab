# Godot Playtest Lab

**English** · [简体中文](README.md)　│　[Download ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) · [Demo report](demo/README.md#english) · [Adapter example](adapters/relay/pt_adapter.gd) · [Agent interface](docs/agent.md)

Run the same simulated players through a **Godot 4** game, change one design decision, and replay the input that changed the outcome.

**Did they miss the cue, or run out of time?** In the bundled three-lane game Signal Relay, showing the beacon in advance raised the simulated win rate from **2.50%** to **88.75%**. Of 612 missed gates with the cue visible, **270 followed a correct lane input**. In a [follow-up test](demo/README.md#english), extending the timing window alone raised the win rate to **96.25%**.

[![Paired Signal Relay traces. With identical 393 ms delays the blind player steers right and takes damage, while the player with advance information heads left and reaches a beacon.](demo/preview.en.png)](demo/README.md#english)

[Read the findings on GitHub](demo/README.md#english) or [download the interactive HTML](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html). Open it locally and select **English**. All 1,440 pairs are inside the file. If the browser shows source text, save it as `index.html` or unzip the repository and open `demo/index.html`. No engine or web server needed to explore the demo.

## Quick start

Running a game requires **Python 3.9+**, a **standard Godot 4 executable** and a POSIX environment with `resource` and `fcntl`. Tested on macOS with Godot 4.7.1 and Python 3.9 and 3.12. The runtime uses the Python standard library. There are no pip packages, API keys or online services to configure. The bundled comparison is bilingual. The CLI help, full reports and detailed guides are primarily in Chinese.

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
python3 tools/demo.py --check
```

Alternatively, [download the ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) and work from the extracted directory containing `lab.py`. The check recomputes the bundled statistics from gate records using Python alone.

[Install Godot](https://godotengine.org/download/). The runner looks for `--godot`, the `GODOT` environment variable, `godot4` or `godot` on PATH, then the default macOS application. Set `GODOT` to the absolute path of the executable if needed.

```sh
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py play --project fixtures/relay --preset smoke \
  --id relay-smoke --workers 2 --controls memory --deep
```

Open `experiments/relay-smoke/report/index.html` in a browser. On macOS, run `open experiments/relay-smoke/report/index.html`. This checks 24 identities over two runs each, plus 192 separate memory-control runs. The smoke preset checks integration. It has too few independent seed blocks for inference.

- **Resume an interrupted batch** with `python3 lab.py finish --experiment relay-smoke --workers 2`. Use a fresh ID after changing code or settings.
- **Reproduce the comparison above** with `python3 tools/demo.py`. Open `outputs/relay/index.html`. Repeating the command verifies existing batches. Check `matches_bundled_data` for an exact match.
- **Play by hand** by importing `fixtures/relay/project.godot` in Godot. Use ← ↑ → to steer left, center or right. Collect five beacons in six gates. Space restarts a finished game. Manual play allows 80 ticks per gate. The paired experiment uses 42.

## What you get

| Question | Where to look |
| --- | --- |
| Who gets stuck, and when do they improve? | Filter `report/index.html` by ability, preference and attempt. [Standard report screenshot](demo/lab.png) |
| What could the player see, choose and do? | Open `report/players/<ID>.html` for observations, alternatives, actual inputs, native events and memory updates. |
| Would another input have helped? | `branch` replays a prefix, substitutes a legal input and runs matched continuations. |
| Does practice transfer to unseen levels? | `controls`, `pairs` and `replicate` compare retained and cleared memory from matched starting states. |
| How can I analyze this elsewhere? | Read `report/SUMMARY.md`, `analysis/overview.json`, `analysis/episodes.csv` or `brief --json`. |

Locate a collision at the second gate, then replay the recorded decision twice against the frozen rules.

```sh
python3 lab.py events --experiment relay-smoke --player usual-arcade-001 \
  --epoch 1 --turn 2 --event gate --json
python3 lab.py replay --run relay-smoke__usual-arcade-001__0001 \
  --decision 2 --project @frozen --repredict --repeat 2 --json
```

## Connect your game

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief --json
python3 lab.py scaffold --project "$GAME" --name river
```

**Every new game needs a small adapter.** An unrecognized project returns `inspect_only` from `play` without launching the game. The scaffold command writes an unregistered draft under `drafts/river/`.

1. Review the game's dependencies and side effects. Define an outcome, a progress measure and a playable loop.
2. Use the [fixture configuration](adapters/relay/adapter.json), [GDScript adapter](adapters/relay/pt_adapter.gd) and [contract](docs/adapter.md) as references. Expose only observable information and legal inputs. Let the native game settle the result.
3. Place the reviewed files in `adapters/river/` as `adapter.json` and `pt_adapter.gd`. Run `python3 lab.py doctor --project "$GAME" --adapter river --steps 12`. Check that changing hidden state leaves the current observation and action distribution unchanged.
4. Start with `python3 lab.py play --project "$GAME" --adapter river --preset smoke --controls none --deep`. Check the report against a real on-screen session.

The automatic runner targets reviewed Godot 4 GDScript. Projects using Autoloads, C#, native extensions or online services may require a separate offline entry point. Run trusted projects only. A temporary workspace and an isolated save directory are not an OS security sandbox.

## How it works

- [A headless Godot process](playtest/driver.gd) runs the selected project files. Native physics, game rules and events determine outcomes.
- [Python agents](playtest/policy.py) allocate limited attention and sample actions using visible rewards, preferences, risk, memory and optional planning. Reaction delays and input slips affect execution. Tune these assumptions in [JSON](config/default.json).
- [Matched experiments](playtest/stats.py) cross four ability levels with six preferences. Repeated runs share persistent identities. A/B conditions share content and policy random streams. Intervals resample whole seed blocks.
- [Local HTML reports](playtest/report.py) trace a result back to the player, run, decision and native event. An external agent can read the same evidence via JSON and challenge a hypothesis with counterexamples.

| Preset | Identities per group × runs | Main runs | Purpose |
| --- | ---: | ---: | --- |
| `smoke` | 1 × 2 | 48 | Integration and replay |
| `pilot` | 3 × 5 | 360 | Explore hypotheses |
| `full` | 20 × 25 | 12,000 | Compare prespecified cohorts |

These budgets assume the default roster and forced retries. Controls run separately. **Enjoyment, readability and retention require human validation.** See [model equations](docs/model.md), the [metric dictionary](docs/metrics.tsv), [research notes](docs/research.md) and [feedback protocol](docs/feedback.md).

## Use as an agent skill

The [skill directory](skills/godot-playtest-lab/SKILL.md) includes instructions and a Python entry point. For Codex, run the following from the repository root. An existing installation is left untouched.

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 skills/godot-playtest-lab/scripts/lab.py --root
```

> Use $godot-playtest-lab on the game in this directory. Compare beginner and skilled failures. Give me a replayable example, a counterexample and a follow-up experiment.

Other agents can run `python3 /path/to/lab.py play --project . --preset smoke --json`. Read stdout as JSON, leave stderr for progress, and handle `inspect_only` before interpreting any results. [Example integration](docs/agent.md)

## Development and local data

Run `python3 -m unittest discover -s tests -v` from the repository root. Tests use the bundled fixture and synthetic feedback. See the [CLI guide](docs/cli.md).

The local `archives/` directory may contain game source. Experiments, drafts, comparisons and feedback can include local paths, traces or participant data. These directories and additional adapters are ignored by Git by default. Review the staged files before sharing anything.
