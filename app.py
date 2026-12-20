from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room
import secrets
import string
import random
import re
import time

app = Flask(__name__)
app.config["SECRET_KEY"] = "drawbattle-development-key"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

rooms = {}
player_rooms = {}

MAX_PLAYERS = 8
AVATARS = [
    "🦊", "🐼", "🐸", "🐙", "🦄", "🐯", "🐵", "🐧",
    "🦁", "🐰", "🐨", "🐲", "🦉", "🐝", "🐳", "🦖",
] + [f"pixel-{number:02d}" for number in range(1, 41)] + [
    f"cat3d-{number:02d}" for number in range(1, 5)
]
MAX_HISTORY = 8000

WORDS = [
    "Elephant", "Pizza", "Rocket", "Rainbow", "Guitar", "Penguin",
    "Volcano", "Butterfly", "Airplane", "Pineapple", "Robot", "Castle",
    "Mountain", "Football", "Dinosaur", "Camera", "Sunflower",
    "Helicopter", "Turtle", "Chocolate", "Skateboard", "Ice Cream",
    "Lightning", "Spider", "Snowman", "Treasure", "Wizard", "Spaceship"
]

PROFANE_WORDS = {"damn", "shit", "fuck", "bitch", "asshole"}


def generate_room_code():
    characters = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(characters) for _ in range(6))
        if code not in rooms:
            return code


def normalize_answer(value):
    value = value.lower()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    words = [word for word in value.split() if word not in {
        "a", "an", "the", "of", "to", "in", "on", "with"
    }]
    aliases = {
        "plane": "airplane",
        "aeroplane": "airplane",
        "bike": "bicycle",
        "motorbike": "motorcycle",
        "sofa": "couch",
        "automobile": "car"
    }
    return " ".join(aliases.get(word, word) for word in words)


def is_close(guess, word):
    guess = normalize_answer(guess)
    answer = normalize_answer(word)
    if not guess or not answer:
        return False
    if guess == answer:
        return True
    if abs(len(guess) - len(answer)) <= 2:
        distance = sum(a != b for a, b in zip(guess, answer))
        distance += abs(len(guess) - len(answer))
        if distance == 1:
            return True

    expected = set(answer.split())
    received = set(guess.split())
    if len(expected) >= 3 and len(received) >= 2:
        overlap = len(expected & received) / len(expected)
        if overlap >= 0.8:
            return True
    return False


def pick_avatar(room, wanted=None):
    taken = {p["avatar"] for p in room["players"].values()}
    if wanted in AVATARS and wanted not in taken:
        return wanted
    for avatar in AVATARS:
        if avatar not in taken:
            return avatar
    return random.choice(AVATARS)


def lobby_players(room):
    return [{
        "username": p["username"],
        "avatar": p["avatar"],
        "is_host": pid == room["host"],
        "connected": bool(room["player_sids"].get(pid))
    } for pid, p in room["players"].items()]


def get_players(code):
    room = rooms[code]
    return [{
        "username": p["username"],
        "score": p["score"],
        "avatar": p["avatar"],
        "streak": p["streak"],
        "connected": bool(room["player_sids"].get(pid))
    } for pid, p in rooms[code]["players"].items()]


def get_player_id():
    return player_rooms.get(request.sid)


def get_room():
    player_id = get_player_id()
    if not player_id:
        return None, None, None
    for code, room in rooms.items():
        if player_id in room["players"]:
            return code, room, player_id
    return None, None, None


def send_room_update(code):
    room = rooms[code]
    socketio.emit("room_update", {
        "players": lobby_players(room),
        "count": len(room["players"]),
        "max_players": room["settings"]["max_players"],
        "settings": room["settings"],
        "mode": room["settings"]["mode"],
        "is_host": False
    }, to=code)

    for pid, sid in list(room["player_sids"].items()):
        socketio.emit("room_update", {
            "players": lobby_players(room),
            "count": len(room["players"]),
            "max_players": room["settings"]["max_players"],
            "settings": room["settings"],
            "mode": room["settings"]["mode"],
            "is_host": pid == room["host"]
        }, to=sid)


def make_hint(answer, share):
    answer = answer.strip()
    letters = [i for i, char in enumerate(answer) if char.isalnum()]
    count = max(1, int(len(letters) * share))
    rng = random.Random(answer)
    revealed = set(rng.sample(letters, min(count, len(letters))))
    return " ".join(char if i in revealed or char == " " else "_" for i, char in enumerate(answer))


def validate_settings(room, data):
    old = room["settings"]
    mode = str(data.get("mode", old["mode"]))
    if mode not in ("classic", "sentence"):
        mode = old["mode"]
    try:
        rounds = int(data.get("rounds", old["rounds"]))
        drawing_time = int(data.get("drawing_time", old["drawing_time"]))
        prompt_time = int(data.get("prompt_time", old["prompt_time"]))
        max_players = int(data.get("max_players", old["max_players"]))
    except (TypeError, ValueError):
        return False

    room["settings"] = {
        "mode": mode,
        "rounds": max(1, min(5, rounds)),
        "drawing_time": max(20, min(180, drawing_time)),
        "prompt_time": max(15, min(90, prompt_time)),
        "max_players": max(2, min(MAX_PLAYERS, max_players)),
        "allow_join": bool(data.get("allow_join", old["allow_join"])),
        "difficulty": str(data.get("difficulty", old["difficulty"])).lower()
    }
    if room["settings"]["difficulty"] not in ("easy", "medium", "hard"):
        room["settings"]["difficulty"] = "easy"
    return True


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/room/<room_code>")
def lobby(room_code):
    return render_template("lobby.html", room_code=room_code.upper())


@app.route("/game/<room_code>")
def game(room_code):
    return render_template("game.html", room_code=room_code.upper())


@socketio.on("create_room")
def create_room(data=None):
    code = generate_room_code()
    rooms[code] = {
        "players": {},
        "player_sids": {},
        "host": None,
        "started": False,
        "finished": False,
        "drawer": None,
        "word": None,
        "sentence": None,
        "round": 0,
        "total_rounds": 0,
        "phase": "lobby",
        "guessed": set(),
        "history": [],
        "time_left": 0,
        "game_token": None,
        "settings": {
            "mode": "classic",
            "rounds": 2,
            "drawing_time": 60,
            "prompt_time": 30,
            "max_players": MAX_PLAYERS,
            "allow_join": False,
            "difficulty": "easy"
        }
    }
    emit("room_created", {"code": code})


@socketio.on("join_room")
def handle_join(data):
    code = str(data.get("code", "")).strip().upper()
    name = str(data.get("username", "Player")).strip()[:16]
    player_id = str(data.get("player_id", "")).strip()
    wanted_avatar = str(data.get("avatar", ""))

    if not name:
        name = "Player"
    if not re.fullmatch(r"[\w .'-]{1,16}", name, re.UNICODE):
        emit("room_error", {"message": "Use a valid name of 1-16 characters."})
        return
    if not player_id or len(player_id) > 100:
        emit("room_error", {"message": "Player ID missing. Please refresh."})
        return
    if code not in rooms:
        emit("room_error", {"message": "Room not found!"})
        return

    room = rooms[code]
    existing = room["players"].get(player_id)
    if existing:
        # Reconnecting with the same server-authenticated session ID preserves score and host status.
        existing["username"] = name
    elif room["started"] and not room["settings"]["allow_join"]:
        emit("room_error", {"message": "This game does not allow players to join after it starts."})
        return
    elif room["started"] or room["finished"]:
        emit("room_error", {"message": "The game is still active. Wait for the lobby."})
        return
    else:
        existing_names = [p["username"].lower() for p in room["players"].values()]
        if name.lower() in existing_names:
            emit("room_error", {"message": "Username already taken!"})
            return
        if len(room["players"]) >= room["settings"]["max_players"]:
            emit("room_error", {"message": "Room is full!"})
            return
        room["players"][player_id] = {
            "username": name,
            "score": 0,
            "streak": 0,
            "avatar": pick_avatar(room, wanted_avatar)
        }

    room["player_sids"][player_id] = request.sid
    player_rooms[request.sid] = player_id
    join_room(code)
    if room["host"] is None:
        room["host"] = player_id

    emit("joined_room", {
        "code": code,
        "username": room["players"][player_id]["username"],
        "avatar": room["players"][player_id]["avatar"],
        "avatars": AVATARS,
        "is_host": room["host"] == player_id
    })
    send_room_update(code)


@socketio.on("set_avatar")
def set_avatar(data):
    code, room, player_id = get_room()
    if not room or room["started"]:
        return
    choice = str(data.get("avatar", ""))
    if choice == "random":
        taken = {p["avatar"] for pid, p in room["players"].items() if pid != player_id}
        available = [avatar for avatar in AVATARS if avatar not in taken]
        choice = random.choice(available) if available else random.choice(AVATARS)
    taken = {p["avatar"] for pid, p in room["players"].items() if pid != player_id}
    if choice not in AVATARS or choice in taken:
        emit("room_error", {"message": "That icon is already taken!"})
        return
    room["players"][player_id]["avatar"] = choice
    emit("avatar_set", {"avatar": choice})
    send_room_update(code)


@socketio.on("update_settings")
def update_settings(data):
    code, room, player_id = get_room()
    if not room or room["host"] != player_id or room["started"]:
        emit("room_error", {"message": "Only the host can change lobby settings."})
        return
    if validate_settings(room, data or {}):
        send_room_update(code)


@socketio.on("start_game")
def start_game(data=None):
    code, room, player_id = get_room()
    if not room:
        return
    if room["host"] != player_id:
        emit("room_error", {"message": "Only the host can start!"})
        return
    if len(room["players"]) < 2:
        emit("room_error", {"message": "You need at least 2 players!"})
        return
    if room["started"]:
        return

    if data:
        validate_settings(room, data)

    room["started"] = True
    room["finished"] = False
    room["round"] = 0
    room["drawer"] = None
    room["word"] = None
    room["sentence"] = None
    room["guessed"] = set()
    room["history"] = []
    room["game_token"] = secrets.token_hex(12)
    room["total_rounds"] = room["settings"]["rounds"] * len(room["players"])

    for player in room["players"].values():
        player["score"] = 0
        player["streak"] = 0

    socketio.emit("game_started", {"code": code, "mode": room["settings"]["mode"]}, to=code)
    socketio.start_background_task(run_turns, code, room["game_token"])


def run_turns(code, game_token):
    room = rooms.get(code)
    if not room:
        return
    player_ids = list(room["players"].keys())
    turn = 0
    for cycle in range(room["settings"]["rounds"]):
        if room["game_token"] != game_token:
            return
        # One turn for every player in each configured cycle.
        for drawer_id in player_ids:
            room = rooms.get(code)
            if not room or room["game_token"] != game_token:
                return
            if len(room["players"]) < 2:
                return
            if drawer_id not in room["players"]:
                continue

            turn += 1
            room["round"] = turn
            room["drawer"] = drawer_id
            room["word"] = None
            room["sentence"] = None
            room["guessed"] = set()
            room["history"] = []
            room["phase"] = "word_select" if room["settings"]["mode"] == "classic" else "prompt_submit"
            socketio.emit("clear_canvas", {}, to=code)

            if room["settings"]["mode"] == "classic":
                choices = random.sample(WORDS, 3)
                room["choices"] = choices
                socketio.emit("word_options", {
                    "choices": choices,
                    "round": turn,
                    "total_rounds": room["total_rounds"],
                    "drawer": room["players"][drawer_id]["username"]
                }, to=room["player_sids"].get(drawer_id))
                socketio.emit("round_started", {
                    "mode": "classic",
                    "drawer": room["players"][drawer_id]["username"],
                    "drawer_is": drawer_id,
                    "round": turn,
                    "total_rounds": room["total_rounds"],
                    "time": room["settings"]["drawing_time"],
                    "phase": "word_select"
                }, to=code)
                wait_for_word_selection(code, game_token, room["settings"]["prompt_time"])
                if room["game_token"] != game_token or room["word"] is None:
                    continue
                run_drawing_round(code, game_token)
            else:
                socketio.emit("prompt_request", {
                    "round": turn,
                    "total_rounds": room["total_rounds"],
                    "time": room["settings"]["prompt_time"]
                }, to=room["player_sids"].get(drawer_id))
                socketio.emit("round_started", {
                    "mode": "sentence",
                    "drawer": room["players"][drawer_id]["username"],
                    "drawer_is": drawer_id,
                    "round": turn,
                    "total_rounds": room["total_rounds"],
                    "time": room["settings"]["prompt_time"],
                    "phase": "prompt_submit"
                }, to=code)
                wait_for_prompt(code, game_token, room["settings"]["prompt_time"])
                if room["game_token"] != game_token or room["sentence"] is None:
                    continue
                run_drawing_round(code, game_token)

    room = rooms.get(code)
    if room and room["game_token"] == game_token:
        room["finished"] = True
        room["started"] = False
        room["phase"] = "finished"
        rankings = sorted([
            {"username": p["username"], "score": p["score"], "avatar": p["avatar"],
             "streak": p["streak"]}
            for p in room["players"].values()
        ], key=lambda p: p["score"], reverse=True)
        socketio.emit("game_over", {
            "rankings": rankings,
            "host_id": room["host"]
        }, to=code)


def wait_for_word_selection(code, game_token, seconds):
    room = rooms.get(code)
    if not room:
        return
    drawer_id = room["drawer"]
    drawer_sid = room["player_sids"].get(drawer_id)
    for remaining in range(seconds, 0, -1):
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return
        room["time_left"] = remaining
        socketio.emit("timer_update", {"time": remaining, "phase": "word_select"}, to=code)
        if drawer_sid and not room["player_sids"].get(drawer_id):
            socketio.sleep(1)
            return
        if room["word"] is not None:
            return
        socketio.sleep(1)
    room = rooms.get(code)
    if room and room["game_token"] == game_token and room["word"] is None:
        choices = room.get("choices", [])
        room["word"] = random.choice(choices) if choices else random.choice(WORDS)


def wait_for_prompt(code, game_token, seconds):
    room = rooms.get(code)
    if not room:
        return
    for remaining in range(seconds, 0, -1):
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return
        room["time_left"] = remaining
        socketio.emit("timer_update", {"time": remaining, "phase": "prompt_submit"}, to=code)
        if room["sentence"] is not None:
            return
        socketio.sleep(1)


@socketio.on("select_word")
def select_word(data):
    code, room, player_id = get_room()
    if not room or room["game_token"] is None or room["phase"] != "word_select":
        return
    if room["drawer"] != player_id:
        return
    choice = str(data.get("word", ""))
    if choice not in room.get("choices", []):
        return
    room["word"] = choice
    room["phase"] = "drawing"
    socketio.emit("word_selected", {
        "word_length": len(choice),
        "pattern": "_" + " ".join("_" for _ in choice[1:])
    }, to=code)
    # Reveal the exact word only to the drawer.
    emit("your_word", {"word": choice})


@socketio.on("submit_prompt")
def submit_prompt(data):
    code, room, player_id = get_room()
    if not room or room["phase"] != "prompt_submit" or room["drawer"] != player_id:
        return
    sentence = str(data.get("sentence", "")).strip()
    if not 3 <= len(sentence) <= 100:
        emit("room_error", {"message": "Prompt must contain 3-100 characters."})
        return
    normalized = normalize_answer(sentence)
    if any(re.search(rf"\b{re.escape(word)}\b", normalized) for word in PROFANE_WORDS):
        emit("room_error", {"message": "Please use a suitable prompt."})
        return

    alternatives = []
    raw_alternatives = data.get("alternatives", [])
    if isinstance(raw_alternatives, list):
        alternatives = [str(value).strip()[:100] for value in raw_alternatives[:3] if str(value).strip()]
    room["sentence"] = sentence
    room["alternatives"] = alternatives
    room["phase"] = "drawing"
    # No secret prompt is included in payloads to guessers.
    socketio.emit("prompt_submitted", {
        "drawer": room["players"][player_id]["username"],
        "round": room["round"],
        "total_rounds": room["total_rounds"]
    }, to=code)


def run_drawing_round(code, game_token):
    room = rooms.get(code)
    if not room:
        return
    answer = room["word"] if room["settings"]["mode"] == "classic" else room["sentence"]
    room["phase"] = "drawing"
    room["time_left"] = room["settings"]["drawing_time"]
    socketio.emit("clear_canvas", {}, to=code)
    socketio.emit("drawing_started", {
        "mode": room["settings"]["mode"],
        "drawer": room["players"][room["drawer"]]["username"],
        "drawer_is": room["drawer"],
        "round": room["round"],
        "total_rounds": room["total_rounds"],
        "time": room["settings"]["drawing_time"],
        "word_length": len(answer) if room["settings"]["mode"] == "classic" else None
    }, to=code)
    drawer_sid = room["player_sids"].get(room["drawer"])
    if drawer_sid:
        if room["settings"]["mode"] == "classic":
            socketio.emit("your_word", {"word": room["word"]}, to=drawer_sid)
        else:
            socketio.emit("your_prompt", {"sentence": room["sentence"]}, to=drawer_sid)

    seconds = room["settings"]["drawing_time"]
    for remaining in range(seconds, -1, -1):
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return
        room["time_left"] = remaining
        socketio.emit("timer_update", {"time": remaining, "phase": "drawing"}, to=code)
        if room["settings"]["mode"] == "classic":
            elapsed = seconds - remaining
            if elapsed == seconds // 2:
                socketio.emit("hint", {"pattern": make_hint(room["word"], 0.3)}, to=code)
            if elapsed == (seconds * 5) // 6:
                socketio.emit("hint", {"pattern": make_hint(room["word"], 0.6)}, to=code)
        if not room["player_sids"].get(room["drawer"]):
            socketio.sleep(1)
            return
        eligible = [
            pid for pid in room["players"]
            if pid != room["drawer"] and room["player_sids"].get(pid)
        ]
        if eligible and all(pid in room["guessed"] for pid in eligible):
            break
        if remaining > 0:
            socketio.sleep(1)

    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return
    for player_id, player in room["players"].items():
        if player_id != room["drawer"] and player_id not in room["guessed"]:
            player["streak"] = 0
    socketio.emit("round_ended", {
        "word": answer,
        "mode": room["settings"]["mode"],
        "players": get_players(code)
    }, to=code)
    socketio.sleep(4)


@socketio.on("game_join")
def game_join(data):
    code = str(data.get("code", "")).strip().upper()
    player_id = str(data.get("player_id", "")).strip()
    if code not in rooms:
        emit("room_error", {"message": "Room no longer exists!"})
        return
    room = rooms[code]
    if player_id not in room["players"]:
        emit("room_error", {"message": "Player not found. Please return to the lobby."})
        return
    if not room["started"] and not room["finished"]:
        emit("room_error", {"message": "Game hasn't started yet!"})
        return
    room["player_sids"][player_id] = request.sid
    player_rooms[request.sid] = player_id
    join_room(code)

    emit("game_state", {
        "players": get_players(code),
        "drawer": room["players"].get(room["drawer"], {}).get("username", "Waiting..."),
        "is_drawer": room["drawer"] == player_id,
        "is_host": room["host"] == player_id,
        "round": room["round"],
        "total_rounds": room["total_rounds"],
        "mode": room["settings"]["mode"],
        "phase": room["phase"],
        "time": room["time_left"]
    })
    if room["finished"]:
        rankings = sorted(get_players(code), key=lambda p: p["score"], reverse=True)
        emit("game_over", {"rankings": rankings, "host_id": room["host"]})
    if room["drawer"] == player_id:
        if room["settings"]["mode"] == "classic" and room["phase"] == "word_select":
            emit("word_options", {"choices": room.get("choices", []),
                                  "round": room["round"], "total_rounds": room["total_rounds"]})
        elif room["settings"]["mode"] == "classic" and room["word"]:
            emit("your_word", {"word": room["word"]})
        elif room["settings"]["mode"] == "sentence" and room["phase"] == "prompt_submit":
            emit("prompt_request", {"round": room["round"], "total_rounds": room["total_rounds"],
                                    "time": room["time_left"]})
        elif room["settings"]["mode"] == "sentence" and room["sentence"]:
            emit("your_prompt", {"sentence": room["sentence"]})
    emit("redraw", {"history": room["history"]})


@socketio.on("replay_game")
def replay_game():
    code, room, player_id = get_room()
    if not room or room["host"] != player_id:
        emit("room_error", {"message": "Only the host can restart the game!"})
        return
    if not room["finished"]:
        return
    if len(room["players"]) < 2:
        emit("room_error", {"message": "You need at least 2 players!"})
        return
    room["started"] = False
    room["finished"] = False
    room["round"] = 0
    room["total_rounds"] = 0
    room["drawer"] = None
    room["word"] = None
    room["sentence"] = None
    room["guessed"] = set()
    room["history"] = []
    room["phase"] = "lobby"
    room["game_token"] = secrets.token_hex(12)
    for player in room["players"].values():
        player["score"] = 0
        player["streak"] = 0
    socketio.emit("replay_started", {}, to=code)


@socketio.on("draw_line")
def draw_line(data):
    code, room, player_id = get_room()
    if not room or not room["started"] or room["finished"] or room["phase"] != "drawing":
        return
    if room["drawer"] != player_id:
        return
    try:
        drawing_data = {
            "x1": max(0, min(1, float(data["x1"]))),
            "y1": max(0, min(1, float(data["y1"]))),
            "x2": max(0, min(1, float(data["x2"]))),
            "y2": max(0, min(1, float(data["y2"]))),
            "color": str(data.get("color", "#24233b")),
            "size": max(1, min(30, float(data.get("size", 4)))),
            "s": str(data.get("s", ""))[:40] or secrets.token_hex(4)
        }
    except (KeyError, ValueError, TypeError):
        return
    if not re.fullmatch(r"#[0-9a-fA-F]{3,8}", drawing_data["color"]):
        return
    if len(room["history"]) < MAX_HISTORY:
        room["history"].append(drawing_data)
    socketio.emit("draw_line", drawing_data, to=code, include_self=False)


@socketio.on("react")
def react(data):
    code, room, player_id = get_room()
    if not room or not room["started"]:
        return
    emoji = str(data.get("emoji", ""))[:2]
    if emoji not in ("🔥", "😂", "👏", "😮", "🎨"):
        return
    socketio.emit("reaction", {
        "emoji": emoji,
        "username": room["players"][player_id]["username"]
    }, to=code)


@socketio.on("clear_canvas")
def clear_canvas():
    code, room, player_id = get_room()
    if room and room["drawer"] == player_id and room["phase"] == "drawing":
        room["history"] = []
        socketio.emit("clear_canvas", {}, to=code)


@socketio.on("undo")
def undo():
    code, room, player_id = get_room()
    if not room or room["drawer"] != player_id or not room["history"]:
        return
    last = room["history"][-1]["s"]
    room["history"] = [h for h in room["history"] if h["s"] != last]
    socketio.emit("redraw", {"history": room["history"]}, to=code)


@socketio.on("send_chat")
def send_chat(data):
    code, room, player_id = get_room()
    if not room or not room["started"] or room["finished"] or room["phase"] != "drawing":
        return
    player = room["players"].get(player_id)
    if not player:
        return
    message = str(data.get("message", "")).strip()[:150]
    if not message:
        return

    is_drawer = room["drawer"] == player_id
    already = player_id in room["guessed"]
    mode = room["settings"]["mode"]
    answer = room["word"] if mode == "classic" else room["sentence"]
    accepted = [answer] + room.get("alternatives", []) if answer else []

    if is_drawer:
        emit("room_error", {"message": "The drawer cannot submit guesses."})
        return
    if already:
        emit("room_error", {"message": "You already guessed correctly."})
        return

    correct = any(is_close(message, candidate) for candidate in accepted if candidate)
    if correct:
        room["guessed"].add(player_id)
        player["streak"] += 1
        remaining_ratio = room["time_left"] / max(1, room["settings"]["drawing_time"])
        points = max(100, int(500 + 500 * remaining_ratio))
        # Faster guesses receive 100-1000 points; no duplicate award is possible.
        player["score"] += points
        drawer = room["players"].get(room["drawer"])
        if drawer:
            drawer["score"] += 75
        socketio.emit("correct_guess", {
            "username": player["username"],
            "points": points,
            "message": "guessed it!",
            "players": get_players(code)
        }, to=code)
        return

    if any(is_close(message, candidate) and normalize_answer(message) != normalize_answer(candidate)
           for candidate in accepted if candidate):
        emit("close_guess", {})

    socketio.emit("new_chat", {
        "username": player["username"],
        "avatar": player["avatar"],
        "message": message
    }, to=code)


@socketio.on("leave_room")
def leave_room():
    code, room, player_id = get_room()
    if not room:
        return
    sid = request.sid
    room["player_sids"].pop(player_id, None)
    room["players"].pop(player_id, None)
    player_rooms.pop(sid, None)
    if room["host"] == player_id:
        room["host"] = next(iter(room["players"]), None)
    if not room["players"]:
        rooms.pop(code, None)
        return
    send_room_update(code)
    if room["started"] and room["drawer"] == player_id:
        room["time_left"] = 0


@socketio.on("disconnect")
def handle_disconnect():
    player_id = player_rooms.pop(request.sid, None)
    if not player_id:
        return
    for code, room in rooms.items():
        if room["player_sids"].get(player_id) == request.sid:
            room["player_sids"].pop(player_id, None)
            socketio.emit("player_disconnected", {
                "username": room["players"][player_id]["username"]
            }, to=code)
            send_room_update(code)
            break


if __name__ == "__main__":
    socketio.run(app, debug=True, allow_unsafe_werkzeug=True)
