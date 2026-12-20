extends Node2D
## Small keyboard game. Both the native player and adapter use command().
## Overlap is produced by the 2D physics server. It is sampled at the gate.
signal gate_passed(result)
const COLORS = [Color("ff6773"), Color("52e4b6"), Color("ffcf49"), Color("47d1f5")]
const ICONS = ["!", "+", "*", "?"]
const STEP = 100.0
const START = 260
var rng = RandomNumberGenerator.new()
var ship
var targets=[]
var live=false
var mode="signal"
var warning=true
var duration=42
var tick=0
var elapsed=0
var round_no=1
var total=6
var hp=3
var score=0
var collected=[0,0,0,0]
var goal=5
var wave=[0,0,0]
var destination=1
var status=""
var secret=0
var issued=false
var auto_start=true
var last_text=""

func spawn():
    var node=Area2D.new()
    var collider=CollisionShape2D.new()
    collider.shape=CircleShape2D.new()
    collider.shape.radius=15
    node.add_child(collider)
    add_child(node)
    return node

func _ready():
    ship=spawn()
    for i in 3:
        var a=spawn()
        a.position=Vector2(START+STEP*i,275)
        targets.append(a)
    if auto_start:begin("signal",1833,{"duration":80})

func begin(kind,world_seed,options):
    mode=kind
    rng.seed=world_seed
    secret=int(options.get("hidden",0))
    warning=bool(options.get("warning",true))
    duration=clampi(options.get("duration",42),12,180)
    round_no=1
    score=0
    hp=3
    collected=[0,0,0,0]
    elapsed=0
    status=""
    last_text=""
    ship.position=Vector2(START+STEP,275)
    total=6
    goal=5
    if mode in ["demo","unfinished","dual","single"]:total=2
    goal=mini(total,goal)
    live=true
    next_wave()

func next_wave():
    wave=[0,0,0]
    wave[rng.randi_range(0,2)]=1
    if mode=="dual":wave=[1,0,2]
    if mode=="single":wave=[0,1,0]
    if mode in ["lock","hang"]:wave=[0,0,0]
    if mode=="free":wave=[1,2,1]
    issued=false
    destination=clampi(roundi((ship.position.x-START)/STEP),0,2)
    tick=0
    queue_redraw()

func available():
    if mode in ["lock","hang","single"]:return [1]
    if mode=="dual":return [0,2]
    return [0,1,2]

func public_wave():
    return wave.duplicate() if warning else [3,3,3]

func command(lane):
    if not live or lane not in available():return false
    # The interference test has a working clock but a jammed controller.
    if mode!="lock":destination=lane
    issued=true
    return true

func _unhandled_key_input(ev):
    if not ev.pressed or ev.echo:return
    if ev.keycode==KEY_SPACE and not live:begin("signal",rng.randi(),{"duration":80})
    if ev.keycode in [KEY_LEFT,KEY_UP,KEY_RIGHT]:
        command([KEY_LEFT,KEY_UP,KEY_RIGHT].find(ev.keycode))

func _physics_process(delta):
    if not live:return
    tick+=1
    elapsed+=1
    ship.position.x=move_toward(ship.position.x,START+STEP*destination,600.0*delta)
    if auto_start:queue_redraw()
    if mode=="hang" or tick<duration:return
    if mode=="lock":
        tick=0
        gate_passed.emit({"obtained":0,"hurt":0,"contact":-1,"badge":0,"text":"操纵杆无响应","issued":false})
        return
    var contact=-1
    for i in 3:
        if targets[i].overlaps_area(ship):contact=i
    var badge=wave[contact] if contact>=0 else 0
    var got=int(badge>0)
    var hurt=1-got
    score+=got
    hp-=hurt
    collected[badge]+=1
    last_text=("Recovered cargo" if badge==2 else "Beacon reached") if got else "Hull damaged"
    var result={"obtained":got,"hurt":hurt,"contact":contact,"badge":badge,"text":last_text,"issued":issued}
    if round_no==total and mode=="demo":status="demo_end"
    elif round_no==total and mode=="unfinished":status="content_end"
    elif round_no==total and mode=="free":status="window_end"
    elif hp==0:status="loss"
    elif round_no==total:status="win" if score>=goal else "loss"
    if status:live=false
    else:
        round_no+=1
        next_wave()
    gate_passed.emit(result)
    queue_redraw()

func _draw():
    draw_rect(Rect2(0,0,720,420),Color("0e2536"))
    var f=ThemeDB.fallback_font
    draw_string(f,Vector2(38,50),"SIGNAL RELAY     %d / %d" % [round_no,total],HORIZONTAL_ALIGNMENT_LEFT,-1,26,Color.WHITE)
    draw_string(f,Vector2(462,50),"HP %d   SCORE %d" % [hp,score],HORIZONTAL_ALIGNMENT_LEFT,-1,20,COLORS[1])
    draw_string(f,Vector2(38,96),"Reach 5 beacons.  Left / Up / Right to steer.",HORIZONTAL_ALIGNMENT_LEFT,-1,19,Color.WHITE)
    for i in 3:
        var k=public_wave()[i]
        var p=targets[i].position
        draw_line(p-Vector2(0,142),p,Color("2c485a"),4)
        draw_circle(p-Vector2(0,115),27,COLORS[k])
        draw_string(f,p+Vector2(-13,-102),ICONS[k],HORIZONTAL_ALIGNMENT_LEFT,-1,32,Color("0e2536"))
        draw_circle(p,26,COLORS[k],false,4)
    var s=ship.position
    draw_colored_polygon(PackedVector2Array([s+Vector2(0,-17),s+Vector2(-14,10),s+Vector2(14,10)]),Color.WHITE)
    draw_rect(Rect2(40,334,640.0*(duration-tick)/duration,9),COLORS[2])
    draw_string(f,Vector2(40,385),last_text if live else status.to_upper()+"   SPACE to reset",HORIZONTAL_ALIGNMENT_LEFT,-1,20,Color.WHITE)
