# Godot Playtest Lab

[简体中文](README.md) · [Snake report](#snake-playtest-report) · [How to install](#how-to-install) · [How to use](#how-to-use)

Godot Playtest Lab helps indie developers playtest a Godot 4 game locally. Connect your game with an [adapter](docs/adapter.md) and run a pilot to have **72 simulated players play five times each**. See where they get stuck, what they try on later runs, and what happens if you change one move just before a loss. You can try it right away with the included Snake game.

Say beginners keep dying in the first room of your demo. Would an earlier warning help? Would two more seconds help more? The report breaks down losses by player group, links findings to replays, and suggests a change to test. You can [compare builds](docs/cli.md#版本对照) with the same players and level seeds.

You can also set goals before anyone plays. Say you want beginners to win at least one run in five and experts to have a reason to think. The [design report](docs/health.md#english) shows which goals the runs met, which they missed and which need more evidence.

## Who plays and how often

The lab combines four skill levels (beginner, regular, experienced and expert) with six play styles for 24 groups.

| Play style | Favors | Play style | Favors |
| --- | --- | --- | --- |
| Strategy and puzzles | Planning ahead | Adventure | Exploring new routes |
| Roguelike deckbuilding | Synergies | Management | Collecting resources |
| Arcade | Immediate payoffs | Casual puzzles | Simple moves |

| [Preset](config/default.json) | Players | Runs each | Main runs | A question to start with |
| --- | ---: | ---: | ---: | --- |
| `smoke` | 24 | 2 | 48 | Can the game start, finish and replay a run? |
| `pilot` | 72 | 5 | 360 | Who keeps getting stuck in the same place? |
| `full` | 480 | 25 | 12,000 | Is anyone still finding new ways to play after 20 runs? |

These presets use a fixed number of runs. Each player carries their own memory from one run to the next. Controls for memory, planning and other factors run separately.

## How it plays and what the report tells you

A simulated player considers a limited set of visible options. They can miss a danger or press the wrong key. The model weighs immediate rewards, play style, risk, memory and lookahead. [Softmax](docs/model.md) turns each move’s value into a probability. Godot runs the chosen input through the game’s rules.

The report separates three questions.

1. **What did the simulated players do?** See where they lost, which tactics they tried, and when a second viable move was available. To test planning, replay the same opening with the same player and switch lookahead on or off. The win rate difference counts every pair, including those with identical outcomes.
2. **How does that compare with similar games?** Supply results collected under a common protocol. Each measure needs at least 10 independent games in the same genre before the report shows a median and a percentile. Smaller samples stay unranked.
3. **What might people say?** With [anonymous questionnaires](docs/feedback.md) from your game, you can test separate predictions for enjoyment, challenge, frustration and the desire to play again. The model must consistently beat both the training mean and a win-rate-only model on unseen people and content. Otherwise the report shows the validation errors and withholds the prediction.

[How the eight measures work](docs/experience.md#english) · [Compare games and validate ratings](docs/validation-guide.md#english) · [Reproduce a study with public Sokoban data](demo/puzzles.md#english)

## Snake playtest report

In this [turn-based Snake game](fixtures/snake/snake.gd), you have 36 moves to collect five pieces of fruit on a 7×7 board. This excerpt comes from a `pilot` with 360 main runs and 936 additional control runs.

**Of 113 wall crashes, 68 happened after the model had chosen a safe move.** Take a regular puzzle player on their fifth run. On move 29, they chose to turn right for the fruit. The simulated input went straight into the wall. Would the right turn have saved the run?

![On move 29, straight hits the wall and right takes the fourth fruit. After the right turn, nine moves separate the snake from the last fruit, with seven moves left.](demo/snake.svg)

We replayed the first 28 moves and changed only the input on move 29. The snake ate the fourth fruit, but its body blocked the way down. **Seven moves left. Nine needed.** All six continuations ran out of moves.

**One change to test.** In 203 of the main runs, players reached the last fruit spawn. In at least 10, they couldn’t get there in time even if they could pass through their own body. Try spawning just the final fruit within reach. Repeat the experiment and check both reachability and win rates by group.

### Eight measures from the report

Each percentage has a denominator. In 349 runs we could tell how the first two stages ended. The snake ate at least two pieces of fruit in 317 of them. Averaging the rate per player gives 90.4%. The two fruit could be many moves apart.

| Question | Observed behavior | Result | What happened |
| --- | --- | ---: | --- |
| Learning | Win rate change with memory | +4.17 pp | Only 3 of 72 pairs on unfamiliar openings changed outcome. The direction is uncertain. |
| Payoff | Runs with at least two fruit | 90.4% | Require fruit on two consecutive moves and the rate falls to **16.7%**. Neither rate tells us how much fun people had. |
| Agency | Decisions with multiple competitive moves | 78.0% | Halving the allowed gap between moves from 1.6 to 0.8 drops this to **39.7%**. |
| Strategic depth | Win rate change with lookahead | +11.11 pp | Lookahead alone won 9 pairs, the control alone won 1, and 62 had the same outcome. |
| Discovery | Repeat runs with a new interaction | 29.2% | The share fell from 45.8% on run two to 19.4% on run five. |
| Challenge | Loss rate | 52.8% | Players lost 190 of 360 runs. Beginners lost 84 of 90, experts 22 of 90. |
| Frustration risk | Repeat losses to a known cause in the same scene | 61.0% | Counted after the first loss with a known cause. Wall crashes accounted for 64 repeat losses. |
| Desire to replay | Voluntary continuations | Unobserved | The experiment assigned five runs to each player. They couldn't opt out. |

**How much did lookahead help?** The same players won 56 times with lookahead and 48 without it. Eight extra wins across 72 pairs give a difference of **11.11 percentage points (pp)**. The pilot included only three independent seed blocks.

We ran a larger test with 480 simulated players and 25 runs each. In the separate controls, lookahead improved win rates by **8.75 percentage points** on one set of unfamiliar openings and **5.83 points** on another. The effect of retaining memory changed direction between the two sets.

**Can we rank this game or predict enjoyment yet?** We lack 10 comparable games and ratings for this build. In a [separate 7×7 Snake study](https://eprints.gla.ac.uk/395865/2/395865.pdf#page=4), 18 people gave turn-based play a mean enjoyment rating of 5.67 / 7. The games have different goals, so that rating only provides context.

[Check move 29 and the 12,000-run study](demo/snake.md#english) · [Another example with earlier warnings and longer input windows](demo/README.md#english) · [Download the bilingual Signal Relay replay viewer](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)

### What would you change first?

We ran a second Snake study on 12 fresh sets of maps, with nine targets set in advance. Beginners won only 45 of 360 runs. Experts won 326 of 360. A useful next experiment would change where the first two pieces of fruit spawn while keeping the move limit.

| Design goal | Observed | 95% simulation interval | Verdict |
|---|---:|---:|---|
| Beginners lose at most 80% of runs | 87.50% | 82.78% to 92.23% | Missed |
| Lookahead adds at least 5 percentage points to the win rate | +6.25 points | −2.43 to +13.89 | Inconclusive |
| At least 30% try a new interaction on run five | 16.67% | 11.10% to 23.61% | Missed |

[Read the findings](demo/health.md#english) · [Download the interactive report in Chinese](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/health.html) · [See all nine targets](templates/snake-health.json)

## How to install

You need Python 3.9+, [Godot 4 Standard](https://godotengine.org/download/) and a POSIX system with Python’s `resource` and `fcntl` modules. Tested on macOS with Godot 4.7.1. Everything runs locally without third-party Python packages or API keys. Most generated reports and command help are in Chinese.

```sh
git clone https://github.com/66ly/godot-playtest-lab.git
cd godot-playtest-lab
```

You can also [download the ZIP](https://github.com/66ly/godot-playtest-lab/archive/refs/heads/main.zip), unzip it and open a terminal in the folder containing `lab.py`. If the lab can’t find Godot, set `GODOT` to the absolute path of the executable.

## How to use

### Reproduce the Snake report

```sh
python3 lab.py doctor --project fixtures/snake --steps 12
python3 lab.py play --project fixtures/snake --preset pilot --workers 3 \
  --controls core --deep --id snake-pilot \
  --question 'Does looking one move ahead help Snake players win?'
```

Open `experiments/snake-pilot/report/index.html`. Select **体验** for the findings, then **分组、个人记录和算法** to compare groups. The same folder contains `SUMMARY.md`. For the replay above, open `players/usual-strategy-002.html` and select run 5. [Replay move 29](demo/snake.md#english)

Use a fresh `--id` for each experiment. To try the game yourself, open `fixtures/snake/project.godot` in Godot. Each arrow key press moves one square. Space restarts the game.

### Check your design goals

Select **设计指标** on the report home page to compare each result with its target and 95% simulation interval. Missed targets appear first. The same table is on the experience page and in `report/SUMMARY.md`. Select a metric to open its evidence and the suggested follow-up in `report/health.html`.

The second Snake study uses a different seed and nine targets.

```sh
python3 lab.py play --project fixtures/snake --preset design \
  --config templates/snake-health-run.json --targets templates/snake-health.json \
  --controls core --deep --id snake-design --workers 3
python3 lab.py health --experiment snake-design --verify
python3 lab.py health-check
```

Use `health --experiment ID --catalog` to list measurements. To try new targets on saved runs, use `health --experiment ID --targets review.json`. The report labels this as a retrospective review. To check what one rule changes and what it costs, [register a matched experiment](docs/health-experiment.md#english).

### Connect your game

Each game needs an adapter that starts a run, describes what the player can see, submits inputs and reports outcomes. Start with a static inspection and generate a draft.

```sh
GAME="/absolute/path/to/YourGame"
python3 lab.py inspect --project "$GAME" --brief
python3 lab.py scaffold --project "$GAME" --name river
```

Use the [Snake adapter](adapters/snake/pt_adapter.gd) as a reference. Complete the files in `drafts/river/` and [register the adapter](docs/adapter.md) in `adapters/river/`. Without a matching adapter, `play` returns `inspect_only` and leaves the game closed. Once registered, check the integration with 48 runs.

```sh
python3 lab.py doctor --project "$GAME" --steps 12
python3 lab.py play --project "$GAME" --preset smoke --controls none
```

The runner supports Godot 4 GDScript. Projects that depend on C#, autoloads, native extensions or online services may need a separate offline entry point. Run only trusted projects. Check snapshots and experiments before sharing them. They can contain game source, local paths and player records.

### Ask Codex to run a playtest

Run these commands from the repository root. They preserve any existing installation and print the lab directory in use.

```sh
mkdir -p "$HOME/.codex/skills"
target="$HOME/.codex/skills/godot-playtest-lab"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
  ln -s "$PWD/skills/godot-playtest-lab" "$target"
fi
python3 "$target/scripts/lab.py" --root
```

> Use $godot-playtest-lab to playtest the game in this folder. Where do beginners and experts lose? Show one replay for each group. Suggest one change and explain how to test it.

Other agents can run `python3 lab.py brief --experiment snake-pilot --json` and read `experience.behavior`, `experience.benchmark` and `experience.predictions`. Report paths are under `experience.files`.

[CLI and troubleshooting](docs/cli.md) · [Agent guide](docs/agent.md) · [Skill](skills/godot-playtest-lab/SKILL.md) · [Metrics](docs/metrics.tsv) · [Research](docs/research.md)
