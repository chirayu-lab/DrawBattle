from flask import Flask, Response, render_template, request
from flask_socketio import SocketIO, emit, join_room
import base64
import http.client
import json
import math
import os
import secrets
import string
import random
import re
import threading
import time
import urllib.error
import urllib.request
import zlib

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
MAX_DRAWING_BYTES = 2_000_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

WORD_CATEGORIES = {
    "animals": """
        dog | cat | horse | cow | pig | sheep | goat | chicken | duck | goose | turkey
        rabbit | mouse | hamster | squirrel | fox | wolf | bear | lion | tiger | elephant
        giraffe | zebra | monkey | gorilla | kangaroo | koala | panda | deer | moose
        hedgehog | porcupine | raccoon | skunk | beaver | otter | bat | whale | dolphin
        shark | octopus | crab | lobster | turtle | frog | snake | lizard | crocodile
        penguin | flamingo | peacock | owl | eagle | parrot | toucan | swan | seagull
        butterfly | bee | ladybug | spider | snail | ant | caterpillar
    """,
    "food": """
        apple | banana | orange | lemon | lime | watermelon | strawberry | blueberry
        raspberry | cherry | peach | pear | pineapple | mango | coconut | avocado
        grapes | tomato | carrot | potato | corn | broccoli | cabbage | lettuce
        cucumber | pumpkin | mushroom | onion | garlic | pepper | bread | toast
        sandwich | hamburger | hot dog | pizza | taco | burrito | spaghetti | noodles
        pancake | waffle | doughnut | muffin | cake | cupcake | cookie | pie | ice cream
        chocolate | popcorn | pretzel | cheese | egg | bacon | sausage | soup | salad
        sushi | dumpling | rice | cereal | honey | jam | peanut butter
    """,
    "objects": """
        chair | table | desk | bed | pillow | blanket | lamp | candle | clock | mirror
        window | door | key | lock | umbrella | backpack | suitcase | wallet | purse
        glasses | sunglasses | hat | scarf | glove | shoe | boot | sock | shirt | jacket
        pants | dress | skirt | belt | tie | button | needle | thread | scissors | hammer
        screwdriver | wrench | saw | ladder | bucket | broom | mop | vacuum | fan
        radio | book | newspaper | pencil | pen | crayon | paintbrush | notebook
        paper | envelope | stamp | box | bottle | cup | mug | plate | bowl | fork | spoon
        knife | pot | pan | toaster | kettle | refrigerator | washing machine
        toothbrush | toothpaste | comb | hairbrush | soap | towel | tissue
        bicycle | helmet | ball | kite | balloon | yo-yo | teddy bear
    """,
    "technology": """
        computer | laptop | keyboard | mouse | monitor | printer | scanner | tablet
        smartphone | telephone | camera | video camera | headphones | microphone
        speaker | television | remote control | game controller | video game
        robot | drone | satellite | rocket | spaceship | telescope | microscope
        calculator | flashlight | battery | light bulb | power plug
        charging cable | smartwatch | alarm clock | memory card | hard drive
        router | antenna | USB drive | electric fan | electric guitar | synthesizer
        projector | digital clock | security camera | traffic light | vending machine
    """,
    "nature": """
        sun | moon | star | planet | Earth | comet | rainbow | cloud | rain | snow
        lightning | thunder | tornado | hurricane | volcano | mountain | hill
        valley | cave | waterfall | river | lake | ocean | island | beach | desert
        forest | jungle | tree | pine tree | palm tree | leaf | flower | rose | tulip
        sunflower | daisy | cactus | grass | mushroom | fern | seashell | coral
        rock | pebble | crystal | snowflake | icicle | puddle | campfire
        mountain peak | canyon | glacier | garden | nest | spider web | sunrise | sunset
        pond | stream
    """,
    "sports": """
        soccer | basketball | baseball | tennis | volleyball | badminton | golf
        bowling | hockey | ice hockey | rugby | cricket | ping pong | swimming
        diving | surfing | skateboarding | skiing | snowboarding | sledding
        gymnastics | boxing | wrestling | karate | fencing | archery | cycling
        running | marathon | jumping rope | weightlifting | rowing | sailing
        fishing | horseback riding | rock climbing | trampoline | yoga
        football | cheerleading | figure skating | dancing | hula hoop
        basketball hoop | soccer ball | baseball bat | tennis racket
        golf club | football helmet | trophy | race car
    """,
    "places": """
        house | apartment | castle | school | library | hospital | restaurant | cafe
        bakery | grocery store | supermarket | farm | barn | stable | zoo | aquarium
        museum | art gallery | theater | cinema | circus | stadium | playground
        park | forest | campsite | beach | island | lighthouse | harbor | airport
        train station | bus stop | fire station | police station | post office
        bank | church | temple | mosque | hotel | tent | cabin | treehouse
        city | town | village | bridge | tunnel | road | street | alley | garden
        swimming pool | classroom | kitchen | bedroom | bathroom | attic | basement
        garage | rooftop | tower | palace | pyramid | windmill
    """,
    "vehicles": """
        car | taxi | bus | school bus | truck | fire truck | ambulance | police car
        race car | tractor | van | camper | motorcycle | scooter | bicycle | tricycle
        skateboard | wagon | carriage | horse cart | train | subway | tram
        airplane | helicopter | hot air balloon | blimp | glider | seaplane
        rocket | spaceship | sailboat | rowboat | canoe | kayak | ferry | cruise ship
        submarine | jet ski | snowmobile | bulldozer | excavator | dump truck
        ice cream truck | delivery truck | tractor trailer | tow truck
        garbage truck | golf cart | wheelchair | forklift
    """,
    "professions": """
        teacher | doctor | nurse | dentist | veterinarian | firefighter | police officer
        chef | baker | farmer | gardener | artist | painter | musician | singer | actor
        dancer | photographer | astronaut | pilot | sailor | construction worker
        mechanic | plumber | electrician | carpenter | mail carrier | delivery driver
        bus driver | train conductor | scientist | librarian | journalist | barber
        hairdresser | tailor | judge | lawyer | lifeguard | coach | referee | magician
        clown | architect | fisherman | zookeeper | florist | cashier | waiter | waitress
    """,
    "activities": """
        brushing teeth | taking a bath | washing hands | combing hair
        getting dressed | tying shoes | cooking breakfast | baking a cake
        eating lunch | drinking water | washing dishes | setting the table
        making a bed | vacuuming | sweeping the floor | watering plants
        planting a flower | picking apples | raking leaves | shoveling snow
        walking the dog | feeding a cat | riding a bicycle | flying a kite
        blowing bubbles | building a snowman | making a sandcastle
        reading a book | writing a letter | drawing a picture | painting
        taking a photo | playing guitar | playing piano | singing a song
        dancing | waving hello | giving a hug | shaking hands | laughing
        sleeping | waking up | stretching | running | jumping | skipping
        climbing a tree | fishing | camping | roasting marshmallows
        walking in the rain | opening a present | wrapping a gift
        washing a car | mowing the lawn | carrying groceries
        waiting for a bus | crossing the street | shopping
    """
}

def build_word_library(categories):
    words = []
    seen = set()
    for entries in categories.values():
        for word in entries.split("|"):
            word = " ".join(word.split())
            key = word.casefold()
            if word and key not in seen:
                seen.add(key)
                words.append(word.title())
    return words


WORDS = build_word_library(WORD_CATEGORIES)


def refill_word_pool(room):
    room["word_pool"] = list(WORDS)
    random.shuffle(room["word_pool"])


def draw_word_choices(room, count=3):
    if not room["word_pool"]:
        refill_word_pool(room)
    return [
        room["word_pool"].pop()
        for _ in range(min(count, len(room["word_pool"])))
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


def normalize_prompt(value):
    return " ".join(re.sub(r"[^\w\s]", " ", value.casefold(), flags=re.UNICODE).split())


def is_valid_png(image_bytes):
    if len(image_bytes) < 57 or not image_bytes.startswith(PNG_SIGNATURE):
        return False
    offset = len(PNG_SIGNATURE)
    saw_header = False
    saw_data = False
    while offset + 12 <= len(image_bytes):
        chunk_size = int.from_bytes(image_bytes[offset:offset + 4], "big")
        chunk_type = image_bytes[offset + 4:offset + 8]
        chunk_end = offset + 12 + chunk_size
        if chunk_end > len(image_bytes):
            return False
        chunk_data = image_bytes[offset + 8:offset + 8 + chunk_size]
        expected_crc = int.from_bytes(image_bytes[offset + 8 + chunk_size:chunk_end], "big")
        if zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF != expected_crc:
            return False
        if not saw_header:
            if chunk_type != b"IHDR" or chunk_size != 13:
                return False
            width = int.from_bytes(chunk_data[:4], "big")
            height = int.from_bytes(chunk_data[4:8], "big")
            if not 1 <= width <= 1024 or not 1 <= height <= 1024:
                return False
            saw_header = True
        elif chunk_type == b"IHDR":
            return False
        if chunk_type == b"IDAT":
            saw_data = True
        offset = chunk_end
        if chunk_type == b"IEND":
            return chunk_size == 0 and saw_data and offset == len(image_bytes)
    return False


def assign_prompt_authors(player_ids):
    if len(player_ids) < 2 or len(set(player_ids)) != len(player_ids):
        raise ValueError("A prompt cycle requires at least two unique players.")
    while True:
        authors = list(player_ids)
        random.shuffle(authors)
        assignments = dict(zip(player_ids, authors))
        if all(artist_id != author_id for artist_id, author_id in assignments.items()):
            return assignments


def score_band(score):
    if score == 1000:
        return "Perfect match"
    if score >= 900:
        return "Extremely accurate"
    if score >= 750:
        return "Very accurate"
    if score >= 550:
        return "Good match"
    if score >= 300:
        return "Partially accurate"
    if score >= 100:
        return "Weak match"
    return "Unrelated"


def ai_judging_configured():
    return bool(os.environ.get("OPENAI_API_KEY", "").strip())


def choose_manual_judge(room, assignment):
    artist_id = assignment["artist_id"]
    preferred = []
    if room.get("host") != artist_id:
        preferred.append(room.get("host"))
    preferred.append(assignment.get("author_id"))
    preferred.extend(room["players"])
    candidates = [
        player_id for player_id in dict.fromkeys(preferred)
        if player_id in room["players"] and player_id != artist_id
    ]
    return next(
        (player_id for player_id in candidates if room["player_sids"].get(player_id)),
        candidates[0] if candidates else None
    )


def fallback_drawing_score(history):
    stroke_count = len(history)
    if not stroke_count:
        return 0, "AI judging is not configured; no drawing activity was recorded.", "effort fallback"
    colors = {stroke.get("color") for stroke in history}
    path_length = sum(
        math.hypot(stroke["x2"] - stroke["x1"], stroke["y2"] - stroke["y1"])
        for stroke in history
    )
    estimate = min(99, stroke_count * 2 + len(colors) * 5 + int(min(path_length, 1) * 20))
    explanation = (
        "AI judging is not configured. This is a deterministic activity estimate "
        f"({stroke_count} strokes, {len(colors)} colors), not a semantic accuracy score."
    )
    return estimate, explanation, "effort fallback"


def judge_drawing(prompt, image_bytes, history):
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return fallback_drawing_score(history)

    image_data = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
    request_body = {
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        "messages": [
            {
                "role": "system",
                "content": (
                    "Judge how accurately the drawing depicts its assigned sentence. "
                    "Assess the main objects, actions, and relationships. Return JSON with "
                    "integer score 0-1000, boolean perfect_match, and a short explanation. "
                    "Use exactly 1000 only for a clear perfect match; unrelated drawings "
                    "must score 0-99. Follow these bands: extremely accurate 900-999, "
                    "very accurate 750-899, good match 550-749, partially accurate 300-549, "
                    "weak match 100-299, unrelated 0-99."
                )
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Assigned sentence: {prompt}"},
                    {"type": "image_url", "image_url": {"url": image_data, "detail": "low"}}
                ]
            }
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": 180
    }
    request_data = json.dumps(request_body).encode("utf-8")
    api_request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=request_data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(api_request, timeout=20) as response:
            response_data = json.loads(response.read().decode("utf-8"))
        content = response_data["choices"][0]["message"]["content"]
        judgment = json.loads(content)
        raw_score = judgment["score"]
        if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
            raise ValueError("The judge returned a non-numeric score.")
        if not math.isfinite(raw_score):
            raise ValueError("The judge returned a non-finite score.")
        score = max(0, min(1000, int(raw_score)))
        perfect_match = judgment.get("perfect_match") is True
        score = 1000 if perfect_match else min(999, score)
        explanation = str(judgment.get("explanation", "")).strip()[:300]
        if not explanation:
            raise ValueError("The judge returned no explanation.")
        return score, explanation, "AI"
    except (
        urllib.error.URLError,
        http.client.HTTPException,
        OSError,
        TimeoutError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        IndexError,
        AttributeError,
        OverflowError
    ) as error:
        app.logger.warning(
            "AI drawing judge unavailable (%s); using deterministic effort fallback.",
            type(error).__name__
        )
        return fallback_drawing_score(history)


def public_results(room):
    return [
        {key: value for key, value in result.items() if key != "image_bytes"}
        for result in room["results"]
    ]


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
    with room["lock"]:
        return [{
            "username": p["username"],
            "score": p["score"],
            "avatar": p["avatar"],
            "streak": p["streak"],
            "connected": bool(room["player_sids"].get(pid))
        } for pid, p in room["players"].items()]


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
    return render_template(
        "lobby.html",
        room_code=room_code.upper(),
        avatars=AVATARS
    )


@app.route("/game/<room_code>")
def game(room_code):
    return render_template("game.html", room_code=room_code.upper())


@app.route("/room/<room_code>/results/<result_id>.png")
def sentence_result_image(room_code, result_id):
    room = rooms.get(room_code.upper())
    if not room or not room["finished"]:
        return Response(status=404)
    result = next(
        (item for item in room["results"] if item["id"] == result_id),
        None
    )
    if not result or not result.get("image_bytes"):
        return Response(status=404)
    return Response(
        result["image_bytes"],
        mimetype="image/png",
        headers={"Cache-Control": "no-store"}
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
        "word_pool": [],
        "sentence": None,
        "round": 0,
        "total_rounds": 0,
        "phase": "lobby",
        "guessed": set(),
        "history": [],
        "time_left": 0,
        "game_token": None,
        "cycle": 0,
        "cycle_participants": [],
        "prompts": {},
        "assignments": {},
        "current_assignment": None,
        "drawing_submissions": {},
        "manual_judge_id": None,
        "manual_judgment": None,
        "results": [],
        "lock": threading.RLock(),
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
    refill_word_pool(room)
    room["sentence"] = None
    room["guessed"] = set()
    room["history"] = []
    room["cycle"] = 0
    room["cycle_participants"] = []
    room["prompts"] = {}
    room["assignments"] = {}
    room["current_assignment"] = None
    room["drawing_submissions"] = {}
    room["manual_judge_id"] = None
    room["manual_judgment"] = None
    room["results"] = []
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
    if room["settings"]["mode"] == "sentence":
        for cycle in range(room["settings"]["rounds"]):
            room = rooms.get(code)
            if not room or room["game_token"] != game_token:
                return
            run_sentence_cycle(code, game_token, cycle + 1)
        finish_game(code, game_token)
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
            room["phase"] = "word_select"
            socketio.emit("clear_canvas", {}, to=code)

            choices = draw_word_choices(room)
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

    finish_game(code, game_token)


def finish_game(code, game_token):
    room = rooms.get(code)
    if not room:
        return
    with room["lock"]:
        if room["game_token"] != game_token:
            return
        room["finished"] = True
        room["started"] = False
        room["phase"] = "finished"
        rankings = sorted([
            {"username": p["username"], "score": p["score"], "avatar": p["avatar"],
             "streak": p["streak"]}
            for p in room["players"].values()
        ], key=lambda p: p["score"], reverse=True)
        host_id = room["host"]
        results = public_results(room) if room["settings"]["mode"] == "sentence" else []
    socketio.emit("game_over", {
        "rankings": rankings,
        "host_id": host_id,
        "results": results
    }, to=code)


def run_sentence_cycle(code, game_token, cycle_number):
    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return
    with room["lock"]:
        participants = [
            player_id for player_id in room["players"]
            if room["player_sids"].get(player_id)
        ]
    if len(participants) < 2:
        socketio.emit("sentence_cycle_skipped", {
            "cycle": cycle_number,
            "message": "At least two connected players are needed for a prompt cycle."
        }, to=code)
        return

    with room["lock"]:
        room["cycle"] = cycle_number
        room["cycle_participants"] = participants
        room["prompts"] = {}
        room["assignments"] = {}
        room["current_assignment"] = None
        room["drawing_submissions"] = {}
        room["manual_judge_id"] = None
        room["manual_judgment"] = None
        room["phase"] = "prompt_submit"
        room["drawer"] = None
        room["sentence"] = None
        room["history"] = []
        room["time_left"] = room["settings"]["prompt_time"]

    socketio.emit("clear_canvas", {}, to=code)
    socketio.emit("round_started", {
        "mode": "sentence",
        "drawer": "",
        "drawer_is": None,
        "round": room["round"],
        "total_rounds": room["total_rounds"],
        "cycle": cycle_number,
        "total_cycles": room["settings"]["rounds"],
        "time": room["settings"]["prompt_time"],
        "phase": "prompt_submit",
        "players": len(participants)
    }, to=code)
    for player_id in participants:
        sid = room["player_sids"].get(player_id)
        if sid:
            socketio.emit("prompt_request", {
                "cycle": cycle_number,
                "total_cycles": room["settings"]["rounds"],
                "time": room["settings"]["prompt_time"],
                "submitted_count": 0,
                "required_count": len(participants),
                "already_submitted": False
            }, to=sid)

    wait_for_sentence_prompts(code, game_token, room["settings"]["prompt_time"])
    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return
    with room["lock"]:
        room["phase"] = "prompt_assign"
        active = [
            player_id for player_id in room["cycle_participants"]
            if player_id in room["players"]
            and room["player_sids"].get(player_id)
            and player_id in room["prompts"]
        ]
        if len(active) < 2:
            room["phase"] = "cycle_skipped"
            room["drawer"] = None
            room["sentence"] = None
            socketio.emit("sentence_cycle_skipped", {
                "cycle": cycle_number,
                "message": "At least two players must submit prompts to continue."
            }, to=code)
            return

        authors = assign_prompt_authors(active)
        room["cycle_participants"] = active
        room["assignments"] = {}
        for artist_id, author_id in authors.items():
            author = room["players"][author_id]
            artist = room["players"][artist_id]
            room["assignments"][artist_id] = {
                "id": secrets.token_hex(12),
                "author_id": author_id,
                "author": author["username"],
                "author_avatar": author["avatar"],
                "artist_id": artist_id,
                "artist": artist["username"],
                "artist_avatar": artist["avatar"],
                "sentence": room["prompts"][author_id]
            }

    socketio.emit("prompt_assignment", {
        "cycle": cycle_number,
        "total_cycles": room["settings"]["rounds"],
        "players": len(active),
        "message": "Prompts assigned. Get ready to draw!"
    }, to=code)

    draw_order = list(active)
    random.shuffle(draw_order)
    for assignment_index, drawer_id in enumerate(draw_order, start=1):
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return
        if len(room["players"]) < 2:
            break
        assignment = room["assignments"].get(drawer_id)
        if not assignment:
            continue
        with room["lock"]:
            room["round"] += 1
            room["drawer"] = drawer_id
            room["sentence"] = assignment["sentence"]
            room["current_assignment"] = assignment
            room["manual_judge_id"] = None
            room["manual_judgment"] = None
            room["history"] = []
            room["guessed"] = set()
            room["phase"] = "drawing"
        socketio.emit("clear_canvas", {}, to=code)
        socketio.emit("drawing_started", {
            "mode": "sentence",
            "drawer": room["players"][drawer_id]["username"],
            "drawer_is": drawer_id,
            "round": room["round"],
            "total_rounds": room["total_rounds"],
            "cycle": cycle_number,
            "total_cycles": room["settings"]["rounds"],
            "assignment_index": assignment_index,
            "assignment_count": len(draw_order),
            "time": room["settings"]["drawing_time"],
            "word_length": None
        }, to=code)
        run_drawing_round(code, game_token)


def wait_for_sentence_prompts(code, game_token, seconds):
    for remaining in range(seconds, 0, -1):
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return
        with room["lock"]:
            active = [
                player_id for player_id in room["cycle_participants"]
                if player_id in room["players"]
            ]
            room["cycle_participants"] = active
            submitted_count = sum(player_id in room["prompts"] for player_id in active)
            required_count = len(active)
            room["time_left"] = remaining
        socketio.emit("prompt_progress", {
            "cycle": room["cycle"],
            "submitted_count": submitted_count,
            "required_count": required_count,
            "time": remaining
        }, to=code)
        socketio.emit("timer_update", {
            "time": remaining,
            "phase": "prompt_submit"
        }, to=code)
        if submitted_count >= required_count:
            return
        socketio.sleep(1)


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
        if choices:
            room["word"] = random.choice(choices)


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
    if (
        not room
        or room["settings"]["mode"] != "sentence"
        or room["phase"] != "prompt_submit"
        or player_id not in room["cycle_participants"]
    ):
        return
    if not isinstance(data, dict):
        emit("room_error", {"message": "Prompt submission is invalid."})
        return
    sentence_value = data.get("sentence")
    if not isinstance(sentence_value, str):
        emit("room_error", {"message": "Prompt must be text."})
        return
    sentence = sentence_value.strip()
    if not 3 <= len(sentence) <= 100:
        emit("room_error", {"message": "Prompt must contain 3-100 characters."})
        return
    normalized = normalize_prompt(sentence)
    if not normalized:
        emit("room_error", {"message": "Prompt must contain at least one word."})
        return
    if any(re.search(rf"\b{re.escape(word)}\b", normalized) for word in PROFANE_WORDS):
        emit("room_error", {"message": "Please use a suitable prompt."})
        return

    with room["lock"]:
        if (
            room["phase"] != "prompt_submit"
            or player_id not in room["cycle_participants"]
            or player_id not in room["players"]
        ):
            emit("room_error", {"message": "The prompt-writing phase has ended."})
            return
        if player_id in room["prompts"]:
            emit("room_error", {"message": "You already submitted a prompt this cycle."})
            return
        if any(normalize_prompt(prompt) == normalized for prompt in room["prompts"].values()):
            emit("room_error", {"message": "That prompt was already submitted. Write a different one."})
            return
        room["prompts"][player_id] = sentence
        submitter_name = room["players"][player_id]["username"]
        submitted_count = len(room["prompts"])
        required_count = len(room["cycle_participants"])
    socketio.emit("prompt_submitted", {
        "drawer": submitter_name,
        "cycle": room["cycle"],
        "submitted_count": submitted_count,
        "required_count": required_count,
        "round": room["round"],
        "total_rounds": room["total_rounds"]
    }, to=code)


@socketio.on("submit_drawing")
def submit_drawing(data):
    code, room, player_id = get_room()
    if (
        not room
        or not room["started"]
        or room["finished"]
        or room["settings"]["mode"] != "sentence"
        or room["phase"] != "drawing_review"
        or room["drawer"] != player_id
    ):
        return
    if not isinstance(data, dict):
        emit("room_error", {"message": "Drawing submission is invalid."})
        return
    assignment = room.get("current_assignment")
    assignment_id = str(data.get("assignment_id", ""))
    if not assignment or assignment_id != assignment["id"]:
        emit("room_error", {"message": "This drawing does not match the current assignment."})
        return
    if assignment_id in room["drawing_submissions"]:
        emit("room_error", {"message": "You already submitted this drawing."})
        return

    image = str(data.get("image", ""))
    prefix = "data:image/png;base64,"
    if not image.startswith(prefix) or len(image) > (MAX_DRAWING_BYTES * 4 // 3) + 128:
        emit("room_error", {"message": "Drawing image is invalid or too large."})
        return
    try:
        image_bytes = base64.b64decode(image[len(prefix):], validate=True)
    except (ValueError, base64.binascii.Error):
        emit("room_error", {"message": "Drawing image is invalid."})
        return
    if (
        len(image_bytes) > MAX_DRAWING_BYTES
        or not is_valid_png(image_bytes)
    ):
        emit("room_error", {"message": "Drawing must be a valid PNG under 2 MB."})
        return

    with room["lock"]:
        current_assignment = room.get("current_assignment")
        if (
            room["phase"] != "drawing_review"
            or room["drawer"] != player_id
            or not current_assignment
            or current_assignment["id"] != assignment_id
        ):
            emit("room_error", {"message": "The drawing submission window has ended."})
            return
        if assignment_id in room["drawing_submissions"]:
            emit("room_error", {"message": "You already submitted this drawing."})
            return
        room["drawing_submissions"][assignment_id] = image_bytes
    emit("drawing_received", {"assignment_id": assignment_id})


def manual_judge_request(room):
    assignment = room.get("current_assignment")
    if not assignment:
        return None
    image_bytes = room["drawing_submissions"].get(assignment["id"])
    judge_id = room.get("manual_judge_id")
    judge = room["players"].get(judge_id)
    if not image_bytes or not judge:
        return None
    return {
        "assignment_id": assignment["id"],
        "prompt": assignment["sentence"],
        "author": assignment["author"],
        "artist": assignment["artist"],
        "image": "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii"),
        "judge": judge["username"]
    }


def wait_for_manual_judgment(code, game_token, assignment, history):
    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return None
    judge_id = choose_manual_judge(room, assignment)
    if not judge_id:
        score, explanation, judge = fallback_drawing_score(history)
        return score, explanation, judge, None

    with room["lock"]:
        room["phase"] = "manual_judging"
        room["manual_judge_id"] = judge_id
        room["manual_judgment"] = None
        room["time_left"] = 90
        judge = room["players"][judge_id]["username"]
        payload = manual_judge_request(room)

    socketio.emit("manual_judging_started", {
        "artist": assignment["artist"],
        "judge": judge,
        "time": 90
    }, to=code)
    judge_sid = room["player_sids"].get(judge_id)
    if judge_sid and payload:
        socketio.emit("manual_judge_request", payload, to=judge_sid)

    for remaining in range(90, -1, -1):
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return None
        with room["lock"]:
            judgment = room.get("manual_judgment")
            room["time_left"] = remaining
        if judgment:
            return (
                judgment["score"],
                judgment["explanation"],
                "manual",
                judge
            )
        socketio.emit("timer_update", {
            "time": remaining,
            "phase": "manual_judging"
        }, to=code)
        if remaining:
            socketio.sleep(1)

    score, explanation, judge = fallback_drawing_score(history)
    explanation = "Manual judging timed out. " + explanation
    return score, explanation, judge, None


@socketio.on("submit_manual_score")
def submit_manual_score(data):
    code, room, player_id = get_room()
    if not room or not isinstance(data, dict):
        return
    assignment_id = str(data.get("assignment_id", ""))
    score = data.get("score")
    explanation = str(data.get("explanation", "")).strip()[:300]
    with room["lock"]:
        assignment = room.get("current_assignment")
        if (
            room["phase"] != "manual_judging"
            or not assignment
            or assignment["id"] != assignment_id
            or room.get("manual_judge_id") != player_id
            or player_id == assignment["artist_id"]
        ):
            emit("room_error", {"message": "You are not allowed to judge this drawing."})
            return
        if (
            isinstance(score, bool)
            or not isinstance(score, int)
            or not 0 <= score <= 1000
            or not explanation
        ):
            emit("room_error", {
                "message": "Choose a score from 0 to 1,000 and add a short explanation."
            })
            return
        room["manual_judgment"] = {
            "score": score,
            "explanation": explanation
        }
        room["phase"] = "scoring"
    emit("manual_score_received", {"assignment_id": assignment_id})


def run_drawing_round(code, game_token):
    room = rooms.get(code)
    if not room:
        return
    if room["settings"]["mode"] == "sentence":
        run_sentence_drawing_round(code, game_token)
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


def run_sentence_drawing_round(code, game_token):
    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return
    assignment = room.get("current_assignment")
    if not assignment:
        return
    drawer_id = room["drawer"]
    room["phase"] = "drawing"
    room["time_left"] = room["settings"]["drawing_time"]
    socketio.emit("clear_canvas", {}, to=code)
    drawer_sid = room["player_sids"].get(drawer_id)
    if drawer_sid:
        socketio.emit("your_prompt", {
            "sentence": assignment["sentence"],
            "assignment_id": assignment["id"],
            "cycle": room["cycle"]
        }, to=drawer_sid)

    remaining = room["settings"]["drawing_time"]
    disconnected_seconds = 0
    while remaining >= 0:
        room = rooms.get(code)
        if not room or room["game_token"] != game_token:
            return
        if drawer_id not in room["players"]:
            break
        if not room["player_sids"].get(drawer_id):
            disconnected_seconds += 1
            if disconnected_seconds >= 30:
                break
            socketio.sleep(1)
            continue
        disconnected_seconds = 0
        room["time_left"] = remaining
        socketio.emit("timer_update", {"time": remaining, "phase": "drawing"}, to=code)
        if remaining == 0:
            break
        socketio.sleep(1)
        remaining -= 1

    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return
    room["phase"] = "drawing_review"
    socketio.emit("drawing_ended", {
        "assignment_id": assignment["id"]
    }, to=code)

    image_bytes = None
    for _ in range(5):
        with room["lock"]:
            image_bytes = room["drawing_submissions"].get(assignment["id"])
        if image_bytes:
            break
        socketio.sleep(1)

    with room["lock"]:
        room["phase"] = "scoring"
        image_bytes = room["drawing_submissions"].get(assignment["id"])
    judge_name = None
    if image_bytes and ai_judging_configured():
        score, explanation, judge = judge_drawing(
            assignment["sentence"], image_bytes, list(room["history"])
        )
        if judge != "AI":
            manual_result = wait_for_manual_judgment(
                code, game_token, assignment, list(room["history"])
            )
            if manual_result is None:
                return
            score, explanation, judge, judge_name = manual_result
    elif image_bytes:
        manual_result = wait_for_manual_judgment(
            code, game_token, assignment, list(room["history"])
        )
        if manual_result is None:
            return
        score, explanation, judge, judge_name = manual_result
    else:
        score = 0
        explanation = "No drawing image was received before the submission deadline."
        judge = "unavailable"

    room = rooms.get(code)
    if not room or room["game_token"] != game_token:
        return
    with room["lock"]:
        room["phase"] = "result_display"
        artist = room["players"].get(drawer_id)
        if artist:
            artist["score"] += score
            artist["streak"] = artist["streak"] + 1 if score >= 550 else 0

    result_id = secrets.token_hex(12)
    result = {
        "id": result_id,
        "cycle": room["cycle"],
        "prompt": assignment["sentence"],
        "author": assignment["author"],
        "author_avatar": assignment["author_avatar"],
        "artist": assignment["artist"],
        "artist_avatar": assignment["artist_avatar"],
        "score": score,
        "band": score_band(score),
        "judge": judge,
        "judge_name": judge_name,
        "explanation": explanation,
        "image_url": f"/room/{code}/results/{result_id}.png" if image_bytes else None,
        "image_bytes": image_bytes
    }
    room["results"].append(result)
    players = get_players(code)
    socketio.emit("drawing_scored", {
        "artist": assignment["artist"],
        "score": score,
        "band": result["band"],
        "judge": judge,
        "judge_name": judge_name,
        "players": players
    }, to=code)
    socketio.emit("round_ended", {
        "mode": "sentence",
        "players": players,
        "round": room["round"],
        "score": score,
        "artist": assignment["artist"]
    }, to=code)
    socketio.sleep(2)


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
    with room["lock"]:
        room["player_sids"][player_id] = request.sid
    player_rooms[request.sid] = player_id
    join_room(code)
    resume_drawing_submission = False

    emit("game_state", {
        "players": get_players(code),
        "drawer": room["players"].get(room["drawer"], {}).get("username", "Waiting..."),
        "is_drawer": room["drawer"] == player_id,
        "is_host": room["host"] == player_id,
        "round": room["round"],
        "total_rounds": room["total_rounds"],
        "mode": room["settings"]["mode"],
        "phase": room["phase"],
        "time": room["time_left"],
        "cycle": room["cycle"],
        "total_cycles": room["settings"]["rounds"],
        "submitted_count": len(room["prompts"]),
        "required_count": len(room["cycle_participants"]),
        "manual_judge": room["players"].get(
            room.get("manual_judge_id"), {}
        ).get("username")
    })
    if room["finished"]:
        rankings = sorted(get_players(code), key=lambda p: p["score"], reverse=True)
        emit("game_over", {
            "rankings": rankings,
            "host_id": room["host"],
            "results": public_results(room) if room["settings"]["mode"] == "sentence" else []
        })
    if room["drawer"] == player_id:
        if room["settings"]["mode"] == "classic" and room["phase"] == "word_select":
            emit("word_options", {"choices": room.get("choices", []),
                                  "round": room["round"], "total_rounds": room["total_rounds"]})
        elif room["settings"]["mode"] == "classic" and room["word"]:
            emit("your_word", {"word": room["word"]})
    if room["settings"]["mode"] == "sentence" and room["phase"] == "prompt_submit":
        emit("prompt_request", {
            "cycle": room["cycle"],
            "total_cycles": room["settings"]["rounds"],
            "time": room["time_left"],
            "submitted_count": len(room["prompts"]),
            "required_count": len(room["cycle_participants"]),
            "already_submitted": player_id in room["prompts"]
        })
    elif room["settings"]["mode"] == "sentence" and room["phase"] == "manual_judging":
        emit("manual_judging_started", {
            "artist": room.get("current_assignment", {}).get("artist", "Artist"),
            "judge": room["players"].get(room.get("manual_judge_id"), {}).get("username", "Judge"),
            "time": room["time_left"]
        })
        if room.get("manual_judge_id") == player_id:
            payload = manual_judge_request(room)
            if payload:
                emit("manual_judge_request", payload)
    elif (
        room["settings"]["mode"] == "sentence"
        and room["phase"] in ("drawing", "drawing_review")
        and room["drawer"] == player_id
        and room.get("current_assignment")
    ):
        emit("your_prompt", {
            "sentence": room["current_assignment"]["sentence"],
            "assignment_id": room["current_assignment"]["id"],
            "cycle": room["cycle"]
        })
        resume_drawing_submission = room["phase"] == "drawing_review"
    emit("redraw", {"history": room["history"]})
    if resume_drawing_submission:
        emit("drawing_ended", {
            "assignment_id": room["current_assignment"]["id"]
        })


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
    room["cycle"] = 0
    room["cycle_participants"] = []
    room["prompts"] = {}
    room["assignments"] = {}
    room["current_assignment"] = None
    room["drawing_submissions"] = {}
    room["manual_judge_id"] = None
    room["manual_judgment"] = None
    room["results"] = []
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
    if (
        not room
        or room["phase"] != "drawing"
        or room["drawer"] != player_id
        or not room["history"]
    ):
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
    if mode == "sentence":
        socketio.emit("new_chat", {
            "username": player["username"],
            "avatar": player["avatar"],
            "message": message
        }, to=code)
        return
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
    with room["lock"]:
        room["player_sids"].pop(player_id, None)
        room["players"].pop(player_id, None)
        if room["phase"] == "prompt_submit":
            room["cycle_participants"] = [
                participant for participant in room["cycle_participants"]
                if participant != player_id
            ]
        if room["host"] == player_id:
            room["host"] = next(iter(room["players"]), None)
        empty = not room["players"]
        if room["started"] and room["drawer"] == player_id:
            room["time_left"] = 0
    player_rooms.pop(request.sid, None)
    if empty:
        rooms.pop(code, None)
        return
    send_room_update(code)


@socketio.on("disconnect")
def handle_disconnect():
    player_id = player_rooms.pop(request.sid, None)
    if not player_id:
        return
    for code, room in list(rooms.items()):
        with room["lock"]:
            if room["player_sids"].get(player_id) != request.sid:
                continue
            room["player_sids"].pop(player_id, None)
            player = room["players"].get(player_id)
            username_value = player["username"] if player else "A player"
        socketio.emit("player_disconnected", {
            "username": username_value
        }, to=code)
        send_room_update(code)
        break


if __name__ == "__main__":
    socketio.run(app, debug=True, allow_unsafe_werkzeug=True)
