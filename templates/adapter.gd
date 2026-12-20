extends RefCounted
# Independent adapter draft for Godot 4. Remains outside discovery until reviewed.
# Use an original scene, controller or command model from the target project.
var tree
var game
var commands = {}
var last = {}

func probe():
    return {"mode":"turn","snapshot":"prefix"}

func reset(scenario, world_seed, profile):
    dispose()
    # Example of the contract, after native start and the first input signal
    # return {"hash": str(hash(native_state)), "opening": resources, "stage_limit": total, "role": profile.hero, "progress": {}}
    return {"error":"TODO reset using the game's start/retry API"}

func observe(_player_id):
    # Include phase, scene, stage and turn. Only expose observable cues.
    # return {"scene":"hall", "phase":"play", "stage":1, "turn":1, "can_plan":false}
    return {"error":"TODO read the native UI state"}

func actions(_visible):
    # Cache native payloads in commands. Only send public identifiers and estimates out.
    # return [{"id":"take","kind":"play","title":"拾取","method":"take","item":"box",
    #   "effect":"take/box","sal":1,"base":1,"cost":0,"risk":0,"feat":[0,0,0,0,1,0]}]
    return {"error":"TODO enumerate known controls"}

func plan(_ids, _width):
    # Return an empty object if the game has no legal preview model.
    return {}

func step(_id, _budget):
    # Send one input, wait for actual settlement and the next decision.
    # last = {"origin":"<game file>::<method>", "state":str(hash(native_state)), "carry":"", "progress":{}}
    # return {"status":"", "game_ticks":0, "progress":fraction, "events":receipts,
    #   "impact":earned, "loss":lost, "before":before, "after":after, "rules":rules, "stage_result":""}
    return {"error":"TODO apply an original command and await a game signal"}

func diagnostics():
    return last

func snapshot():
    return {"error":"restore by replaying prefix"}

func restore(_key):
    return {"error":"restore by replaying prefix"}

func dispose():
    commands.clear()
    last.clear()
    # Detach any game signals, dispose old nodes, cancel pending callbacks.
    if is_instance_valid(game) and game is Node:
        game.queue_free()
    game = null
