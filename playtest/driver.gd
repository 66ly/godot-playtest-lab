extends SceneTree
# Staged in a new private project for the duration of a single worker.
const Adapter = preload("res://pt_adapter.gd")
const MARK = "@@PT1 "
var host
var ticks = 0

func _initialize():
    host = Adapter.new()
    host.tree = self
    loop.call_deferred()

func ints(x):
    if x is Dictionary:
        for k in x:
            x[k] = ints(x[k])
    elif x is Array:
        for i in x.size(): x[i] = ints(x[i])
    elif x is float and x == floor(x) and abs(x) < 9007199254740992.0:
        return int(x)
    return x

func send(data):
    print(MARK + JSON.stringify(data, "", false, true))

func loop():
    send({"v":1, "user":OS.get_user_data_dir(), "build":Engine.get_version_info().string, "caps":host.probe()})
    while true:
        var line = OS.read_string_from_stdin(1048576)
        if line.is_empty(): break
        var cmd = ints(JSON.parse_string(line))
        if not (cmd is Dictionary):
            send({"error":"protocol"})
            continue
        var data
        match cmd.op:
            "reset": data = await host.reset(cmd.scenario, cmd.seed, cmd.profile)
            "observe": data = host.observe(cmd.player_id)
            "actions": data = host.actions(cmd.observation)
            "plan": data = host.plan(cmd.ids,cmd.budget)
            "step": data = await host.step(cmd.id,cmd.budget)
            "diagnostics": data = host.diagnostics()
            "snapshot": data = host.snapshot()
            "restore": data = host.restore(cmd.key)
            "close": break
            _: data = {"error":"unknown operation"}
        if data == null:
            send({"error":"null reply from " + cmd.op})
        else:
            send(data)
    if host.has_method("dispose"): host.dispose()
    quit()
