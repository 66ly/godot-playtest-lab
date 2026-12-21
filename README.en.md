# Godot Playtest Lab

[简体中文](README.md) · [Snake report](#snake-playtest-report) · [How to install](#how-to-install) · [How to use](#how-to-use)

Godot Playtest Lab helps indie developers playtest a Godot 4 game locally. Connect your game with an [adapter](docs/adapter.md) and run a pilot to have **72 simulated players play five times each**. See where they get stuck, what they try on later runs, and what happens if you change one move just before a loss. You can try it right away with the included Snake game.

Say beginners keep dying in the first room of your demo. Would an earlier warning help? Would two more seconds help more? The report breaks down losses by player group, links findings to replays, and suggests a change to test. You can [compare builds](docs/cli.md#版本对照) with the same players and level seeds.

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

## How the model chooses moves and scores the results

**Choosing a move.** A player considers a limited set of visible options. The model weighs immediate rewards, play style, future opportunities and past experience against risk and effort. [Softmax](docs/model.md) converts those values into choice probabilities. Players can miss a hazard or pick a right turn and press straight by mistake. Godot runs the actual input through your game’s rules.

**Scoring a run history.** The report measures what happened in the game. Challenge tracks the share of runs lost. Discovery tracks how often a player tries a new method, rule or combination on a replay. The lab calculates these rates per player, averages across eligible players and multiplies by 100. You can filter by skill level, play style or individual player.

**Testing memory and planning.** Replay the same opening with the same player and change one condition. For learning, keep or clear the player’s memory. For strategy, switch lookahead on or off. Among pairs where only one side won, what percentage did the player with memory or lookahead win? A score of 50 means an even split. The lab withholds the score if fewer than 10 pairs split.

<details>
<summary>How move probabilities, memory and scores are calculated</summary>

- **Move selection** uses Softmax over the options the player noticed. `P(a) = exp(Q(a) / T) ÷ Σ exp(Q / T)`. The utility `Q` includes immediate reward, weighted preferences, lookahead, habit and novelty, minus risk, effort and repetition costs. Lower `T` favors high-utility moves.
- **Memory** uses an exponentially weighted average. `new habit = (1 − learning rate) × old habit + learning rate × feedback`. Habit strength decays at the end of each run.
- **Learning and strategic depth** use `100 × pairs won only with memory or lookahead ÷ pairs with different outcomes`. The win rate difference uses all valid pairs.
- **Payoff** defaults to the share of runs with two consecutive successes among runs with at least two known stage outcomes. **Agency** measures how often at least two distinct outcomes are close to the best available option. It averages decisions by run, then by player.
- **Discovery** counts replays featuring a new method, rule or combination. **Challenge** is the loss rate among runs with a clear win or loss. **Frustration risk** measures how often the player loses in the same scene for a previously observed reason, starting after the first loss with a known cause.

[Decision model](docs/model.md) · [Scoring rules, sample requirements and uncertainty](docs/experience.md)

</details>

The measures answer different questions, so there’s no overall grade. Use them to decide what to ask [human playtesters](docs/feedback.md), especially about enjoyment and whether they want another run.

## Snake playtest report

In this [turn-based Snake game](fixtures/snake/snake.gd), you have 36 moves to collect five pieces of fruit on a 7×7 board. This excerpt comes from a `pilot` with 360 main runs and 936 additional control runs.

**Of 113 wall crashes, 68 happened after the model had chosen a safe move.** Take a regular puzzle player on their fifth run. On move 29, they chose to turn right for the fruit. The simulated input went straight into the wall. Would the right turn have saved the run?

![On move 29, straight hits the wall and right takes the fourth fruit. After the right turn, nine moves separate the snake from the last fruit, with seven moves left.](demo/snake.svg)

We replayed the first 28 moves and changed only the input on move 29. The snake ate the fourth fruit, but its body blocked the way down. **Seven moves left. Nine needed.** All six continuations ran out of moves.

**One change to test.** In 203 of the main runs, players reached the last fruit spawn. In at least 10, they couldn’t get there in time even if they could pass through their own body. Try spawning just the final fruit within reach. Repeat the experiment and check both reachability and win rates by group.

### Eight measures from the report

| Measure | Score | What happened |
| --- | ---: | --- |
| Learning | — | On unfamiliar openings, clearing memory changed the outcome in only 3 pairs. Too few to score. |
| Payoff | 90.4 | Each fruit is a stage goal. In eligible runs, 90.4% had two consecutive successes and 72.2% had three. |
| Agency | 78.0 | About 78% of decisions offered at least two competitive moves after merging equivalent outcomes. |
| Strategic depth | 90.0 | Lookahead turned 9 losses into wins and 1 win into a loss. The other 62 pairs ended the same way. |
| Discovery | 29.2 | The share of runs with a new interaction fell from 45.8% on run two to 19.4% on run five. |
| Challenge | 52.8 | Players lost 190 of 360 runs. Beginners lost 84 of 90, experts 22 of 90. |
| Frustration risk | 61.0 | After the first loss with a known cause, about six in ten losses repeated a previous cause in the same scene. There were 64 repeat wall crashes. |
| Desire to replay | Uncalibrated | Everyone was assigned five runs. We still need to ask people whether they would choose to play again. |

**How much did lookahead help?** Lookahead won 9 of the 10 pairs where results differed. Across all 72 pairs, the player won 56 times with lookahead and 48 without it. That gives a strategic depth score of 90 and a win rate difference of **11.11 percentage points**.

We ran a larger test with 480 simulated players and 25 runs each. In the separate controls, lookahead improved win rates by **8.75 percentage points** on one set of unfamiliar openings and **5.83 points** on another. The effect of retaining memory changed direction between the two sets.

[Check move 29 and the 12,000-run study](demo/snake.md#english) · [Another example with earlier warnings and longer input windows](demo/README.md#english) · [Download the bilingual Signal Relay replay viewer](https://github.com/66ly/godot-playtest-lab/raw/refs/heads/main/demo/index.html)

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

Open `experiments/snake-pilot/report/index.html`. Select **体验** for the findings, then **分组、个人得分和算法** for group scores. The same folder contains `SUMMARY.md`. For the replay above, open `players/usual-strategy-002.html` and select run 5. [Replay move 29](demo/snake.md#english)

Use a fresh `--id` for each experiment. To try the game yourself, open `fixtures/snake/project.godot` in Godot. Each arrow key press moves one square. Space restarts the game.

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

Other agents can run `python3 lab.py brief --experiment snake-pilot --json` and read `experience` for scores, trends, recommendations and file paths.

[CLI and troubleshooting](docs/cli.md) · [Agent guide](docs/agent.md) · [Skill](skills/godot-playtest-lab/SKILL.md) · [Metrics](docs/metrics.tsv) · [Research](docs/research.md)
