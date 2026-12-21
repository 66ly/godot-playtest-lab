# Godot Playtest Lab

[简体中文](README.md) · [Download ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) · [Download offline demo](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html) · [Sample scores](demo/experience.md#english) · [Connect your game](#connect-your-game)

Run the same simulated players through two versions of your Godot 4 game. [Compare win rates](docs/cli.md#版本对照), then replay the same level side by side to see where their decisions changed.

**What if the player pressed the right key and still missed?** In Signal Relay, players switch between three lanes to collect beacons. Showing beacon and hazard positions in advance raised the simulated win rate from 2.50% to 88.75%. In **270 of the 612 remaining misses**, the player chose the correct lane but the ship arrived too late. We kept the cue and gave the ship 0.9 seconds per gate instead of 0.7. The win rate reached **96.25%**. [Read the experiment](demo/README.md#english)

[![Both inputs take 393 ms. Without the cue, the ship moves right into a hazard. With the cue, it moves left and picks up the beacon.](demo/preview.en.png)](demo/README.md#english)

## Run the example

To explore the results, unzip the repository, open `demo/index.html` and select **English**. You can step through all 1,440 pairs offline. Run `python3 tools/demo.py --check` to verify the numbers. Neither step requires Godot.

To run a playtest, you'll need Python 3.9+, [Godot 4 Standard](https://godotengine.org/download/) and a POSIX system with Python's `resource` and `fcntl` modules. We tested on macOS with Godot 4.7.1. Everything runs locally, with no extra Python packages or API keys. The demo is bilingual. Most generated reports and command help are in Chinese.

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py play --project fixtures/relay --preset smoke \
  --id relay-smoke --workers 2 --controls memory --deep
```

If you downloaded the ZIP, run the last two commands in the directory containing `lab.py`. If the runner can't find Godot, set `GODOT` to the absolute path of the executable.

**Open `experiments/relay-smoke/report/index.html`.** This smoke test includes 48 main runs and 192 controls that test the effect of memory. Use it to confirm that the game runs and the replays work. To reproduce the larger cue experiment, follow the [demo instructions](demo/README.md#english).

To play it yourself, open `fixtures/relay/project.godot` in Godot. Use ←, ↑ and → to select the left, middle and right lanes. Press Space after a run to restart.

## Read a playtest report

In a [separate 360-run pilot](demo/experience.md#english), players cleared two consecutive gates in 95% of runs. Finishing the level took five beacons in six gates. The skill breakdown showed that beginners accounted for 60 of the 66 losses.

| Question | Where to look in the experiment directory |
| --- | --- |
| Who got stuck? | Filter `report/index.html` by skill, play style or attempt. [See a screenshot](demo/lab.png). |
| Do players keep finding new moves? Who benefits from planning? | Open `report/experience.html`. Select any of the eight measures for its [formula](docs/experience.md#english), sample size and available replays. |
| What else could the player have done? | `report/players/<ID>.html` shows the options, input and outcome at each step. [Inspect and replay a decision](docs/cli.md#从总体找到一步). |
| What should I change first? | `report/SUMMARY.md` lists findings, caveats and experiments to try next. |

[Simulated players](playtest/policy.py) choose actions based on visible information, preferences and past attempts. They can react late or press the wrong key. [Godot](playtest/driver.gd) runs your game's own physics and scoring code. The defaults combine four skill levels and six play styles into 24 groups. Both versions use the same level seeds so you can compare runs in pairs.

| [Preset](config/default.json) | Main runs | Use it to |
| --- | ---: | --- |
| `smoke` | 48 | Check the adapter and replays |
| `pilot` | 360 | Find problems worth investigating |
| `full` | 12,000 | Compare groups on a question chosen in advance |

Counts assume everyone finishes all scheduled runs. Controls are extra. Preferences are set before play begins. To find out whether people enjoyed a change or want to play again, [ask human playtesters](docs/feedback.md).

## Connect your game

Each game needs an adapter that starts a run and tells the lab what players can see and do. Without a matching adapter, `play` returns `inspect_only` after a static check and leaves the game closed.

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief --json
python3 lab.py scaffold --project "$GAME" --name river
```

Use the [working example](adapters/relay/pt_adapter.gd) to finish the draft in `drafts/river/`, then follow the [adapter guide](docs/adapter.md) to register and test it. The lab supports GDScript projects in Godot 4. Games that rely on C#, Autoloads, native extensions or online services may need a separate offline entry point. Run only trusted code. Temporary directories don't sandbox the game.

## Use the lab with Codex

Run these commands from the repository root. They keep an existing installation in place and print the lab directory the skill will use.

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 "$target/scripts/lab.py" --root
```

> Use $godot-playtest-lab to play the game in this directory. Where do beginners and experts lose? Show one replay from each group, suggest one change and tell me how to test it.

Other assistants can run `python3 lab.py brief --experiment relay-smoke --json` and read the `experience` field for scores, trends, suggestions and file paths. [Skill](skills/godot-playtest-lab/SKILL.md) · [Agent guide](docs/agent.md)

## Tests and local data

Run the test suite with `python3 -m unittest discover -s tests -v`. Check staged files before sharing. `archives/` can contain game source. Experiments, drafts and feedback can include local paths and personal data. Git ignores these directories and new local adapters by default.

[CLI guide](docs/cli.md) · [Model and equations](docs/model.md) · [Metric definitions](docs/metrics.tsv) · [Research notes](docs/research.md)
