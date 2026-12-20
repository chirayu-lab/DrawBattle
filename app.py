
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room
import secrets
import string
import random
import re

app = Flask(__name__)
app.config["SECRET_KEY"] = "drawbattle-development-key"

socketio = SocketIO(app, cors_allowed_origins="*")

rooms = {}
player_rooms = {}

MAX_PLAYERS = 8
AVATARS = ["🦊", "🐼", "🐸", "🐙", "🦄", "🐯", "🐵", "🐧",
           "🦁", "🐰", "🐨", "🐲", "🦉", "🐝", "🐳", "🦖"]
MAX_HISTORY = 8000
ROUND_TIME = 60
TOTAL_ROUNDS = 3

WORDS = [
    "Elephant", "Pizza", "Rocket", "Rainbow",
    "Guitar", "Penguin", "Volcano", "Butterfly",
    "Airplane", "Pineapple", "Robot", "Castle",
    "Mountain", "Football", "Dinosaur", "Camera",
    "Sunflower", "Helicopter", "Turtle", "Chocolate"
]


def generate_room_code():
    characters = string.ascii_uppercase + string.digits

    while True:
        code = ''.join(
            secrets.choice(characters) for _ in range(6)
        )

        if code not in rooms:
            return code


def make_hint(word, share):
    """Reveal a share of the letters, always the same ones for a word."""
    rng = random.Random(word)
    reveal = set(rng.sample(range(len(word)), max(1, int(len(word) * share))))
    return " ".join(c if i in reveal else "_" for i, c in enumerate(word))


def is_close(guess, word):
    """True when the guess is exactly one edit away from the word."""
    a, b = guess.lower(), word.lower()
    if len(b) < 4 or a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def pick_avatar(room, wanted=None):
    taken = {p["avatar"] for p in room["players"].values()}
    if wanted in AVATARS and wanted not in taken:
        return wanted
    return next(a for a in AVATARS if a not in taken)


def lobby_players(room):
    return [
        {
            "username": p["username"],
            "avatar": p["avatar"],
            "is_host": pid == room["host"]
        }
        for pid, p in room["players"].items()
    ]


def get_players(code):
    return [
        {
            "username": player["username"],
            "score": player["score"],
            "avatar": player["avatar"]
        }
        for player in rooms[code]["players"].values()
    ]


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


def send_game_state(code):
    room = rooms[code]

    socketio.emit("game_state", {
        "players": get_players(code),
        "drawer": room["players"].get(
            room["drawer"], {}
        ).get("username", "Unknown"),
        "is_drawer": False,
        "round": room["round"],
        "total_rounds": TOTAL_ROUNDS,
        "time": ROUND_TIME
    }, to=code)


def run_rounds(code, game_token):
    room = rooms.get(code)

    if not room:
        return

    for round_number in range(1, TOTAL_ROUNDS + 1):

        room = rooms.get(code)

        if not room or room["game_token"] != game_token:
            return

        player_ids = list(room["players"].keys())

        if not player_ids:
            return

        drawer_id = player_ids[
            (round_number - 1) % len(player_ids)
        ]

        word = random.choice(WORDS)

        room["drawer"] = drawer_id
        room["word"] = word
        room["round"] = round_number
        room["guessed"] = set()

        socketio.emit("round_started", {
            "drawer": room["players"][drawer_id]["username"],
            "round": round_number,
            "total_rounds": TOTAL_ROUNDS,
            "time": ROUND_TIME,
            "word_length": len(word),
            "drawer_is": drawer_id
        }, to=code)

        drawer_sid = room["player_sids"].get(drawer_id)

        if drawer_sid:
            socketio.emit("your_word", {
                "word": word
            }, to=drawer_sid)

        room["history"] = []
        socketio.emit("clear_canvas", {}, to=code)

        for remaining in range(ROUND_TIME, 0, -1):

            room = rooms.get(code)

            if not room or room["game_token"] != game_token:
                return

            room["time_left"] = remaining

            socketio.emit("timer_update", {
                "time": remaining
            }, to=code)

            if len(room["guessed"]) >= len(room["players"]) - 1:
                break

            if remaining == ROUND_TIME // 2:
                socketio.emit("hint", {
                    "pattern": make_hint(word, 0.3)
                }, to=code)

            if remaining == ROUND_TIME // 6:
                socketio.emit("hint", {
                    "pattern": make_hint(word, 0.6)
                }, to=code)

            socketio.sleep(1)

        room = rooms.get(code)

        if not room or room["game_token"] != game_token:
            return

        socketio.emit("round_ended", {
            "word": word,
            "players": get_players(code)
        }, to=code)

        socketio.sleep(4)

    room = rooms.get(code)

    if room and room["game_token"] == game_token:
        room["finished"] = True

        rankings = sorted(
            [
                {
                    "username": player["username"],
                    "score": player["score"],
                    "avatar": player["avatar"]
                }
                for player in room["players"].values()
            ],
            key=lambda player: player["score"],
            reverse=True
        )

        socketio.emit("game_over", {
            "rankings": rankings,
            "host_id": room["host"]
        }, to=code)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/room/<room_code>")
def lobby(room_code):
    return render_template(
        "lobby.html",
        room_code=room_code.upper()
    )


@app.route("/game/<room_code>")
def game(room_code):
    return render_template(
        "game.html",
        room_code=room_code.upper()
    )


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
        "round": 0,
        "guessed": set(),
        "history": [],
        "game_token": None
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

    if not player_id:
        emit("room_error", {
            "message": "Player ID missing. Please refresh the page."
        })
        return

    if code not in rooms:
        emit("room_error", {"message": "Room not found!"})
        return

    room = rooms[code]

    if room["started"]:
        emit("room_error", {"message": "Game already started!"})
        return

    if player_id not in room["players"]:

        existing_names = [
            player["username"].lower()
            for player in room["players"].values()
        ]

        if name.lower() in existing_names:
            emit("room_error", {
                "message": "Username already taken!"
            })
            return

        if len(room["players"]) >= MAX_PLAYERS:
            emit("room_error", {"message": "Room is full!"})
            return

        room["players"][player_id] = {
            "username": name,
            "score": 0,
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


def send_room_update(code):
    room = rooms[code]
    socketio.emit("room_update", {
        "players": lobby_players(room),
        "count": len(room["players"])
    }, to=code)


@socketio.on("set_avatar")
def set_avatar(data):
    code, room, player_id = get_room()

    if not room or room["started"]:
        return

    choice = str(data.get("avatar", ""))
    taken = {
        p["avatar"] for pid, p in room["players"].items()
        if pid != player_id
    }

    if choice not in AVATARS or choice in taken:
        emit("room_error", {"message": "That icon is already taken!"})
        return

    room["players"][player_id]["avatar"] = choice
    emit("avatar_set", {"avatar": choice})
    send_room_update(code)


@socketio.on("start_game")
def start_game():
    code, room, player_id = get_room()

    if not room:
        return

    if room["host"] != player_id:
        emit("room_error", {
            "message": "Only the host can start!"
        })
        return

    if len(room["players"]) < 2:
        emit("room_error", {
            "message": "You need at least 2 players!"
        })
        return

    if room["started"]:
        return

    room["started"] = True
    room["finished"] = False

    for player in room["players"].values():
        player["score"] = 0

    room["game_token"] = secrets.token_hex(12)

    socketio.emit("game_started", {
        "code": code
    }, to=code)

    socketio.start_background_task(
        run_rounds, code, room["game_token"]
    )


@socketio.on("game_join")
def game_join(data):
    code = str(data.get("code", "")).strip().upper()
    player_id = str(data.get("player_id", "")).strip()

    if code not in rooms:
        emit("room_error", {
            "message": "Room no longer exists!"
        })
        return

    room = rooms[code]

    if player_id not in room["players"]:
        emit("room_error", {
            "message": "Player not found. Please return to the lobby."
        })
        return

    if not room["started"]:
        emit("room_error", {
            "message": "Game hasn't started yet!"
        })
        return

    room["player_sids"][player_id] = request.sid
    player_rooms[request.sid] = player_id

    join_room(code)

    emit("game_state", {
        "players": get_players(code),
        "drawer": room["players"].get(
            room["drawer"], {}
        ).get("username", "Waiting..."),
        "is_drawer": room["drawer"] == player_id,
        "is_host": room["host"] == player_id,
        "round": room["round"],
        "total_rounds": TOTAL_ROUNDS
    })

    if room["drawer"] == player_id and room["word"]:
        emit("your_word", {
            "word": room["word"]
        })

    emit("redraw", {"history": room["history"]})


@socketio.on("replay_game")
def replay_game():
    code, room, player_id = get_room()

    if not room:
        return

    if room["host"] != player_id:
        emit("room_error", {
            "message": "Only the host can restart the game!"
        })
        return

    if not room["finished"]:
        return

    if len(room["players"]) < 2:
        emit("room_error", {
            "message": "You need at least 2 players!"
        })
        return

    room["started"] = True
    room["finished"] = False
    room["round"] = 0
    room["drawer"] = None
    room["word"] = None
    room["guessed"] = set()
    room["history"] = []

    for player in room["players"].values():
        player["score"] = 0

    room["game_token"] = secrets.token_hex(12)

    # Update every connected player's game state.
    for pid, sid in room["player_sids"].items():
        socketio.emit("game_state", {
            "players": get_players(code),
            "drawer": "Waiting...",
            "is_drawer": False,
            "is_host": pid == room["host"],
            "round": 0,
            "total_rounds": TOTAL_ROUNDS
        }, to=sid)

    socketio.emit("replay_started", {}, to=code)

    socketio.start_background_task(
        run_rounds, code, room["game_token"]
    )


@socketio.on("draw_line")
def draw_line(data):
    code, room, player_id = get_room()

    if not room or not room["started"] or room["finished"]:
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

    socketio.emit(
        "draw_line",
        drawing_data,
        to=code,
        include_self=False
    )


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

    if room and room["drawer"] == player_id:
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

    if not room or not room["started"] or room["finished"]:
        return

    player = room["players"].get(player_id)

    if not player or not room["word"]:
        return

    message = str(data.get("message", "")).strip()[:150]

    if not message:
        return

    word = room["word"].lower()
    is_drawer = room["drawer"] == player_id
    already = player_id in room["guessed"]

    if (is_drawer or already) and word in message.lower():
        emit("room_error", {"message": "Don't give away the word!"})
        return

    if not is_drawer and not already and is_close(message, room["word"]):
        emit("close_guess", {"message": message})

    if room["drawer"] != player_id and message.lower() == room["word"].lower():

        if player_id not in room["guessed"]:
            room["guessed"].add(player_id)
            points = 10 + room.get("time_left", 0) // 6
            player["score"] += points

            room["players"][room["drawer"]]["score"] += 5

            socketio.emit("correct_guess", {
                "username": player["username"],
                "points": points,
                "message": "guessed the word!",
                "players": get_players(code)
            }, to=code)

        return

    socketio.emit("new_chat", {
        "username": player["username"],
        "avatar": player["avatar"],
        "message": message
    }, to=code)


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

            break


if __name__ == "__main__":
    socketio.run(
        app,
        debug=True,
        allow_unsafe_werkzeug=True
    )
