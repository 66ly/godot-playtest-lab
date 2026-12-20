extends RefCounted
# Same native command and collision handler as the playable game.
var tree
var game
var choices={}
var last={}
var result={}
var mode=""
var hint={}
func probe():
    return {"mode":"fixed physics","fps":60,"snapshot":"prefix"}
func _completed(ev):
    game.set_physics_process(false)
    result=ev
func _hash():
    return str(hash([game.wave,game.rng.state,game.secret,game.score,game.hp,game.round_no,game.ship.position,game.status,game.elapsed]))
func reset(scenario,world_seed,_profile):
    dispose()
    mode=scenario.id
    game=load("res://relay.tscn").instantiate()
    game.auto_start=false
    game.gate_passed.connect(_completed)
    tree.root.add_child(game)
    game.begin(mode,world_seed,scenario.get("options",{}))
    game.set_physics_process(false)
    await tree.process_frame
    last={}
    result={}
    return {"hash":_hash(),"opening":{"hp":game.hp},"stage_limit":game.total,"role":"pilot","progress":{}}
func observe(_pid):
    hint={"scene":"relay","phase":"gate","title":"航标门","stage":game.round_no,"turn":game.round_no,
        "limit":game.total,"hp":game.hp,"cap":3,"score":game.score,"goal":game.goal,
        "lane":game.destination,"markers":game.public_wave(),"duration":game.duration,"can_plan":false}
    return hint
func actions(_obs):
    choices={}
    var options=[]
    for i in game.available():
        var badge=hint.markers[i]
        var act=str(i)
        var label=["左","中","右"][i]
        var known=badge!=3
        var safe=badge>0
        var distance=abs(hint.lane-i)
        var cargo=badge==2
        var item=["危险","信标","货箱","未知"][badge]
        var actions_feat=[0.5,0.1,0.2,0.4,1.7,0.4] if cargo else [0.5,0.1,1.7,0.4,0.2,0.4]
        var a={"id":act,"title":label+" · "+item,"item":item,"method":item,"kind":"play","effect":str(i)+"/"+item,
            "base":3.0 if safe and known else 0.0,"risk":1.0 if not safe else 0.0,"cost":0.02*distance,
            "feat":actions_feat,"sal":0.6 if safe and known else 0.5}
        if known:
            a.hit=int(safe)
            a.loss=int(not safe)
            a.reference=1 if safe else -1
        choices[act]=i
        options.append(a)
    if mode=="invalid":return []
    return options
func plan(_ids,_width):
    return {}
func step(id,budget):
    if mode=="crash":
        tree.quit(42)
        await tree.process_frame
        return {}
    if not id in choices:return {"input_error":"未知按键"}
    var before={"hp":game.hp,"score":game.score}
    var start=game.elapsed
    var wait_frames=ceili(float(budget.lag_ms)*60.0/1000)
    result={}
    game.set_physics_process(true)
    # Run actual ticks, never teleport, never advance by hand. The result
    # callback may arrive before a delayed input, which counts as a miss.
    while game.elapsed-start<wait_frames and not result:await tree.physics_frame
    var acted=false
    if not result:acted=game.command(choices[id])
    if not result:await game.gate_passed
    await tree.process_frame
    var rx=[]
    if result.obtained:rx=["信标" if result.badge==1 else "货箱"]
    var attack=result.hurt
    var warned=attack if game.warning else 0
    var after={"hp":game.hp,"score":game.score}
    var why=""
    if game.status=="loss":why="碰撞" if game.hp<=0 else "目标不足"
    var raw=result.duplicate()
    raw.type="gate"
    raw.acted=acted
    last={"origin":"relay.gd::_physics_process","state":_hash(),"carry":"","progress":{}}
    return {"status":game.status,"game_ticks":game.elapsed-start,"loss":result.hurt,"impact":result.obtained,
        "targets":int(result.contact>=0),"stage_result":("win" if result.obtained else "loss") if mode!="lock" else "",
        "progress":minf(float(game.score)/game.goal,1.0),"rules":rx,"before":before,"after":after,
        "forced":mode=="lock","attack":attack,"warned":warned,"cause":why,"events":[raw]}
func diagnostics():return last
func snapshot():return {"error":"replay from prefix"}
func restore(_key):return {"error":"replay from prefix"}
func dispose():
    if is_instance_valid(game):
        game.set_physics_process(false)
        game.queue_free()
    game=null
