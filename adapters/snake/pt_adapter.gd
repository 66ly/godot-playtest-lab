extends RefCounted
## Both the keyboard and this turn-based adapter use Snake.move().
const Snake = preload("res://snake.gd")
const TURNS = {"left": -1, "ahead": 0, "right": 1}
const LABELS = {"left": "左转", "ahead": "直行", "right": "右转"}

var tree
var game = Snake.new()


func probe():
    return {"mode": "turn", "snapshot": "prefix"}


func _hash():
    return str(hash([game.body, game.heading, game.fruit, game.turns, game.status, game.rng.state]))


func reset(_scenario, world_seed, _profile):
    game.begin(world_seed)
    return {"hash": _hash(), "opening": {"hp": 1}, "stage_limit": Snake.GOAL,
            "role": "snake", "progress": {}}


func _xy(p):
    return [p.x, p.y]


func _direction(id):
    return (game.heading + TURNS[id] + 4) % 4


func observe(_pid):
    var ahead = game.forecast(game.heading)
    return {"scene": "果园", "phase": "move", "title": "贪吃蛇", "stage": game.score + 1,
            "turn": game.turns + 1, "limit": Snake.GOAL, "score": game.score, "goal": Snake.GOAL,
            "moves_left": Snake.LIMIT - game.turns, "body": game.body.map(_xy),
            "heading": game.heading, "fruit": _xy(game.fruit), "can_plan": true,
            "hp": 1, "cap": 1, "threat": int(not ahead.cause.is_empty())}


func _distance(cell):
    var delta = (cell - game.fruit).abs()
    return delta.x + delta.y


func actions(_observation):
    var options = []
    for id in TURNS:
        var step = game.forecast(_direction(id))
        var head = step.body[0]
        var closer = _distance(head) < _distance(game.body[0])
        var lost = not step.cause.is_empty()
        var gain = 2.0 if step.ate else (1.0 if closer else 0.0)
        var effect = step.cause if lost else str(head)
        var label = LABELS[id]
        options.append({
            "id": id, "title": label, "method": label, "kind": "play", "effect": effect,
            "sal": 1.0 if step.ate else 0.5, "base": gain, "risk": 2.0 if lost else 0.0,
            "cost": 0.0, "hit": int(step.ate), "loss": int(lost),
            "reference": -3.0 if lost else gain,
            # Distance, no combos, immediate fruit, turns, collection, simple input.
            "feat": [float(closer), 0, float(step.ate), 0.3 * int(id != "ahead"),
                     float(closer), 0.3 * int(id == "ahead")]
        })
    return options


# Look one turn past the candidate. After a pickup only the exits are known.
func plan(ids, width):
    var plans = {}
    for id in ids:
        var direction = _direction(id)
        var step = game.forecast(direction)
        if step.cause or (step.ate and game.score + 1 == Snake.GOAL):
            continue
        var food = Vector2i(-2, -2) if step.ate else game.fruit
        var exits = 0
        var best = 0.0
        var tested = 0
        for offset in [0, -1, 1].slice(0, width):
            var follow = Snake.preview(step.body, (direction + offset + 4) % 4, food)
            tested += 1
            if follow.cause:
                continue
            exits += 1
            if not step.ate and _distance(follow.body[0]) < _distance(step.body[0]):
                best = maxf(best, 2.0 if follow.ate else 1.0)
        var value = best + 0.25 * exits if exits else -4.0
        plans[id] = {"value": value, "tested": tested, "next": exits, "path": []}
    return plans


func step(id, _budget):
    if id not in TURNS:
        return {"input_error": "未知转向"}
    var before = {"hp": 1, "score": game.score}
    var tail = game.body[-1]
    var result = game.move(_direction(id))
    var lost = int(game.status == "loss")
    var rules = ["进食"] if result.ate else []
    if game.body[0] == tail:
        rules.append("尾格腾空")
    var event = {"type": "move", "head": _xy(result.body[0]), "ate": result.ate, "cause": result.cause}
    return {"status": game.status, "game_ticks": 1, "impact": int(result.ate), "loss": lost,
            "stage_result": "win" if result.ate else game.status, "targets": int(result.ate),
            "progress": float(game.score) / Snake.GOAL, "rules": rules, "before": before,
            "after": {"hp": 1 - lost, "score": game.score}, "forced": false,
            "cause": result.cause, "events": [event]}


func diagnostics():
    return {"origin": "snake.gd::move", "state": _hash(), "carry": "", "progress": {}}


func snapshot():
    return {"error": "replay from prefix"}


func restore(_key):
    return {"error": "replay from prefix"}


func dispose():
    game.free()
