extends Node2D
## A turn-based Snake board. A key press and a lab action both call move().

const SIZE = 7
const GOAL = 5
const LIMIT = 36
const DIRECTIONS = [Vector2i.RIGHT, Vector2i.DOWN, Vector2i.LEFT, Vector2i.UP]

var rng := RandomNumberGenerator.new()
var body: Array[Vector2i]
var heading: int
var fruit: Vector2i
var turns: int
var score: int
var status: String


func _ready():
    begin(randi())


func begin(world_seed: int):
    rng.seed = world_seed
    body = [Vector2i(3, 3), Vector2i(2, 3), Vector2i(1, 3), Vector2i(0, 3)]
    heading = 0
    turns = 0
    score = 0
    status = ""
    _place_fruit()
    queue_redraw()


func _place_fruit():
    # There are at most 9 occupied cells on the 49-cell board.
    var free: Array[Vector2i] = []
    for y in SIZE:
        for x in SIZE:
            if Vector2i(x, y) not in body:
                free.append(Vector2i(x, y))
    fruit = free[rng.randi_range(0, free.size() - 1)]


# Forecast a single step using only visible cells. A vacated tail is safe.
static func preview(cells: Array[Vector2i], direction: int, food: Vector2i) -> Dictionary:
    var head: Vector2i = cells[0] + DIRECTIONS[direction]
    var next = cells.duplicate()
    var ate = head == food
    if not ate:
        next.pop_back()
    var cause = ""
    if not Rect2i(0, 0, SIZE, SIZE).has_point(head):
        cause = "撞墙"
    elif head in next:
        cause = "撞到自己"
    next.push_front(head)
    return {"body": next, "ate": ate, "cause": cause}


func forecast(direction: int) -> Dictionary:
    var step = preview(body, direction, fruit)
    step.collision = not step.cause.is_empty()
    if not step.collision and turns + 1 == LIMIT and score + int(step.ate) < GOAL:
        step.cause = "步数用尽"
    return step


func move(direction: int) -> Dictionary:
    if status or direction < 0 or direction >= 4 or (direction + 2) % 4 == heading:
        return {}
    var step = forecast(direction)
    turns += 1
    if not step.collision:
        body = step.body
        heading = direction
        score += int(step.ate)
    if score == GOAL:
        status = "win"
    elif step.cause:
        status = "loss"
    if step.ate and not status:
        _place_fruit()
    queue_redraw()
    return step


func _unhandled_key_input(event):
    if not event.pressed or event.echo:
        return
    if event.keycode == KEY_SPACE:
        begin(randi())
    var direction = [KEY_RIGHT, KEY_DOWN, KEY_LEFT, KEY_UP].find(event.keycode)
    if direction >= 0:
        move(direction)


func _draw():
    var font = ThemeDB.fallback_font
    draw_rect(Rect2(0, 0, 448, 512), Color("132b2b"))
    var label = "Fruit %d/%d     Moves %d/%d" % [score, GOAL, turns, LIMIT]
    draw_string(font, Vector2(28, 39), label, HORIZONTAL_ALIGNMENT_CENTER, 392, 22)
    for y in SIZE:
        for x in SIZE:
            var tile = Rect2(28 + 56 * x, 60 + 56 * y, 56, 56)
            draw_rect(tile.grow(-1), Color("21413e") if (x + y) % 2 else Color("264944"))
    for i in body.size():
        var center = Vector2(56, 88) + Vector2(body[i]) * 56
        draw_circle(center, 23, Color("d6ff81") if i == 0 else Color("60d9af"))
        if i == 0:
            draw_circle(center + Vector2(DIRECTIONS[heading]) * 11, 5, Color("132b2b"))
    if fruit not in body:
        draw_circle(Vector2(56, 88) + Vector2(fruit) * 56, 16, Color("ff806f"))
    var hint = "Arrow keys to move" if not status else ("You win!" if status == "win" else "Game over")
    draw_string(font, Vector2(20, 486), hint + "     Space to restart", HORIZONTAL_ALIGNMENT_CENTER, 408, 18)
