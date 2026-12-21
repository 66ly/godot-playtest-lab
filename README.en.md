# Godot Playtest Lab

English · [简体中文](README.md)　|　[Download ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip) · [Demo report](demo/README.md#english) · [Sample scores](demo/experience.md#english) · [Example adapter](adapters/relay/pt_adapter.gd) · [Agent guide](docs/agent.md)

Godot Playtest Lab lets you run the same simulated players through two versions of a Godot 4 game. If a player beats a level they used to lose, you can replay both attempts to see where their choices differed.

In Signal Relay, the sample game, you switch between three lanes to fly through six gates and collect at least five beacons. When the ship misses one, did the player pick the wrong lane or run out of time to get there?

Showing the positions of the beacon and the hazard in advance raised the simulated win rate from 2.50% to 88.75%. When we checked the replays, we found that **in 270 of the 612 remaining misses, the player had pressed the correct key**. The ship hadn't reached the target lane when it crossed the gate. We kept the cue and [gave players another 0.2 seconds per gate](demo/README.md#english). The win rate rose to 96.25%.

[![At the same gate, both players take 393 ms to respond. Without a cue, the ship goes right and takes damage. With the cue, it goes left and reaches the beacon.](demo/preview.en.png)](demo/README.md#english)

[Read the results on GitHub](demo/README.md#english) or [download the interactive report](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html) and select **English**. You can step through all 1,440 pairs of runs in your browser, even offline. If the download opens as plain text, save it as `index.html` or unzip the repository and open `demo/index.html`. You don't need Godot or a web server to view it.

## Run the example

Clone the repository and check the published results. The last command uses Python to recalculate both win rates and the confidence interval for the difference. You can run it without installing Godot.

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
python3 tools/demo.py --check
```

If you [downloaded the ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip), unzip it and run the last command in the directory that contains `lab.py`.

To run the playtest, you'll need Python 3.9 or later, the [standard edition of Godot 4](https://godotengine.org/download/) and a POSIX system with the `resource` and `fcntl` modules. We tested on macOS with Godot 4.7.1 and Python 3.9 and 3.12. The runner uses only the Python standard library and runs locally, so you don't need pip packages, API keys or an online service. The demo is bilingual. Most of the command help, full reports and detailed guides are in Chinese.

If the runner can't find Godot, set `GODOT` to the absolute path of the executable. The runner checks the command-line flag `--godot` first, then `GODOT`, then `godot4` and `godot` on PATH. On macOS it also checks the default app location.

```sh
python3 lab.py doctor --project fixtures/relay --steps 6
python3 lab.py play --project fixtures/relay --preset smoke \
  --id relay-smoke --workers 2 --controls memory --deep
```

Open `experiments/relay-smoke/report/index.html` in your browser. On macOS, you can run `open experiments/relay-smoke/report/index.html`.

In this smoke test, 24 simulated players each play twice. The runner then plays 192 more games to compare players who keep what they learned with players who start fresh. It's a quick way to check that the game runs and the replays work. You'll need more independent sets of level seeds to draw conclusions about design changes.

- If you stop partway through, resume with `python3 lab.py finish --experiment relay-smoke --workers 2`. Pick a new experiment ID if you change the code or settings.
- To reproduce the cue experiment, run `python3 tools/demo.py` and open `outputs/relay/index.html`. Running the command again checks the existing results. The `matches_bundled_data` field tells you whether they match the published records exactly.
- To play it yourself, import `fixtures/relay/project.godot` in Godot. Use ←, ↑ and → for the left, middle and right lanes. Press Space after a run to start again. You get 80 physics ticks per gate when playing by hand. The cue experiment uses 42.

## Read a playtest report

Open the **Experience** section (体验) on the report home page. It shows eight measures and the main findings. In the [360-run pilot](demo/experience.md#english), players cleared two gates in a row on 95% of attempts. Yet beginners accounted for 60 of the 66 losses. A short streak tells you little about who can finish the level.

Open `report/experience.html` to compare skill levels and play styles. Pick a player and click a measure to see how it was calculated and replay the relevant decisions. [How to read the scores](docs/experience.md#english)

| Question | Where to look |
| --- | --- |
| Who gets stuck? Does another attempt help? | Filter `report/index.html` by skill level, preference or attempt. [See a sample report](demo/lab.png). |
| What did a player know when they made a choice? | Open `report/players/<ID>.html` to see the available options, the input, how the game responded and what the player remembered. |
| Could a different move have saved the run? | `branch` replays the game up to that move. It tries another legal input and plays out both versions. |
| Does practice help on a new level? | Use `controls`, `pairs` and `replicate` to compare players who start in the same state with and without their previous experience. |
| Can I analyze the results elsewhere? | Read `report/SUMMARY.md` for a summary, `analysis/overview.json` for aggregate results or `analysis/episodes.csv` for individual runs. Scripts can call `brief --json`. |

Take the second gate in one player's first run. The first command shows that the player chose the right lane and collected the beacon. The second replays that decision twice using the game rules saved with the experiment.

```sh
python3 lab.py events --experiment relay-smoke --player usual-arcade-001 \
  --epoch 1 --turn 2 --event gate --json
python3 lab.py replay --run relay-smoke__usual-arcade-001__0001 \
  --decision 2 --project @frozen --repredict --repeat 2 --json
```

## Connect your game

Each game needs a small adapter. It tells the runner how to start a session, what the player can see and which actions the game accepts. Replace the path below with your project directory.

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief --json
python3 lab.py scaffold --project "$GAME" --name river
```

The scaffold command puts a draft in `drafts/river/`. Until the runner finds a matching adapter, `play` stops after inspecting the project and returns `inspect_only`. It won't launch the game.

1. Check which files and services your game depends on and what it can change outside the project. Choose a playable loop and define how you'll measure progress and success.
2. Follow the [example configuration](adapters/relay/adapter.json), [GDScript adapter](adapters/relay/pt_adapter.gd) and [adapter guide](docs/adapter.md). Give the player only the information available on screen. Pass inputs to the game's own code and let it decide the outcome.
3. Once you've reviewed the files, put them in `adapters/river/` as `adapter.json` and `pt_adapter.gd`. Run `python3 lab.py doctor --project "$GAME" --adapter river --steps 12`. Check that changing a hidden detail leaves the player's current view and choice probabilities unchanged.
4. Run `python3 lab.py play --project "$GAME" --adapter river --preset smoke --controls none --deep`. Play the same sequence on screen and compare it with the report.

The runner supports reviewed Godot 4 GDScript projects. If your game relies on Autoloads, C#, native extensions or online services, you may need a separate entry point for offline play. Run only code you trust. The runner uses separate temporary directories for its files and saves. These directories don't sandbox the game's code.

## How the players make decisions

[A headless Godot process](playtest/driver.gd) runs the scenes your adapter selects. Your game handles physics, triggers events and decides when a run ends.

[The simulated player](playtest/policy.py) notices a subset of the visible options. It weighs the likely payoff and risk against its preferences and what it remembers from earlier runs. If the game offers a preview, the player can look ahead. It can also react late or press the wrong key. You can adjust these behaviors in the [JSON configuration](config/default.json).

The default setup combines four skill levels with six preferences to make 24 groups. Each player carries their own history from run to run. When you compare versions, both use the same level seeds and random draws for decisions. To estimate how much the results vary across seeds, the [statistics code](playtest/stats.py) keeps everyone who played the same sequence of levels together and resamples those groups.

| Preset | Players per group × runs per player | Main runs | When to use it |
| --- | ---: | ---: | --- |
| `smoke` | 1 × 2 | 48 | Check the adapter and replay a few inputs |
| `pilot` | 3 × 5 | 360 | Find problems worth a closer look |
| `full` | 20 × 25 | 12,000 | Compare groups on a question you chose in advance |

These counts assume all 24 groups play every scheduled run. Control runs are extra. The [local HTML reports](playtest/report.py) let you trace a result back to a player, a run and an input. An AI assistant can read the same records as JSON and look for cases that contradict an explanation.

You set the simulated players' preferences before they play. The records can tell you which route they took. To learn whether people understood a cue, had fun or want to play again tomorrow, you'll need human playtests.

[Model and equations](docs/model.md) · [Metric definitions](docs/metrics.tsv) · [Research notes](docs/research.md) · [Collecting feedback](docs/feedback.md)

## Use the lab with an AI assistant

The [skill directory](skills/godot-playtest-lab/SKILL.md) contains instructions for the assistant and a Python entry point. If you use Codex, run these commands from the repository root. They'll leave an existing installation in place.

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 skills/godot-playtest-lab/scripts/lab.py --root
```

Then you can ask Codex to investigate a specific question.

> Use $godot-playtest-lab on the game in this directory. Compare beginner and skilled failures. Give me a replayable example, a counterexample and a follow-up experiment.

Other assistants can run `python3 /path/to/lab.py play --project . --preset smoke --json`. Parse stdout as JSON and read progress from stderr. Check for `inspect_only` before interpreting the results. [See the integration example](docs/agent.md).

## Tests and local data

Run `python3 -m unittest discover -s tests -v` from the repository root. The tests use the included game and synthetic feedback. See the [CLI guide](docs/cli.md) for more commands.

Before sharing your work, check which files you've staged. The `archives/` directory can contain game source. Experiments, drafts, comparisons and feedback can include local paths, input histories and participant data. Git ignores these directories and additional local adapters by default.
