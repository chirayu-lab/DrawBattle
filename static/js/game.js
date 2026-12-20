const socket = io();

const roomCode = window.location.pathname.split("/").pop();
const username = sessionStorage.getItem("username");
const playerId = sessionStorage.getItem("playerId");
if (!username || !playerId) window.location.href = "/";

const $ = (id) => document.getElementById(id);
const canvas = $("drawingCanvas");
const ctx = canvas.getContext("2d");
const preview = $("previewCanvas");
const pctx = preview.getContext("2d");
const canvasCard = document.querySelector(".canvas-card");
const wordDisplay = $("wordDisplay");
const wordPanel = $("wordPanel");
const roleText = $("roleText");
const timerDisplay = document.querySelector(".round-timer");
const timerBar = document.querySelector(".timer-bar");
const timerFill = $("timerFill");
const drawingStatus = $("drawingStatus");
const board = $("arenaPlayers");
const chatMessages = $("chatMessages");
const jump = $("jumpLatest");

const COLORS = ["#24233b", "#7a7890", "#ffffff", "#ef4a5f", "#ff8a3d", "#f5b942", "#8bc34a",
                "#36b98b", "#4a9de8", "#2b59c3", "#7959ed", "#c04fd8", "#ff7aa8", "#8a5a3c"];
const TIPS = [
    "Draw big, simple shapes first. Details come later.",
    "Guessing? Short, quick guesses win more points.",
    "Use the shape tools for clean lines and circles.",
    "Faster guesses earn bonus points!",
    "Made a mistake? Ctrl+Z undoes your last stroke.",
    "Hit a reaction button to cheer on the artist."
];

let isDrawer = false, drawing = false, lastPoint = null, startPoint = null;
let tool = "brush", color = COLORS[0], brushSize = 6, strokeNo = 0;
let history = [], roundTime = 60, currentDrawer = "", players = [];
let guessed = new Set(), prevScores = {}, tipIndex = 0;

// ---------- Canvas ----------
function sizeCanvas(c, rect) {
    const r = window.devicePixelRatio || 1;
    c.width = rect.width * r;
    c.height = rect.height * r;
    c.getContext("2d").setTransform(r, 0, 0, r, 0, 0);
}

function resizeCanvas() {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    sizeCanvas(canvas, rect);
    sizeCanvas(preview, rect);
    redrawAll();
}

function seg(c, d) {
    const rect = canvas.getBoundingClientRect();
    c.beginPath();
    c.moveTo(d.x1 * rect.width, d.y1 * rect.height);
    c.lineTo(d.x2 * rect.width, d.y2 * rect.height);
    c.strokeStyle = d.color;
    c.lineWidth = d.size;
    c.lineCap = c.lineJoin = "round";
    c.stroke();
}

function wipe(c, el) {
    c.save();
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, el.width, el.height);
    c.restore();
}

function redrawAll() {
    wipe(ctx, canvas);
    history.forEach(d => seg(ctx, d));
}

function point(e) {
    const r = canvas.getBoundingClientRect();
    return {
        x: Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)),
        y: Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))
    };
}

function shapeSegments(kind, a, b) {
    if (kind === "line") return [[a.x, a.y, b.x, b.y]];
    if (kind === "rect") return [[a.x, a.y, b.x, a.y], [b.x, a.y, b.x, b.y],
                                 [b.x, b.y, a.x, b.y], [a.x, b.y, a.x, a.y]];
    const cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2;
    const rx = Math.abs(b.x - a.x) / 2, ry = Math.abs(b.y - a.y) / 2, out = [];
    for (let i = 0; i < 40; i++) {
        const t1 = (i / 40) * Math.PI * 2, t2 = ((i + 1) / 40) * Math.PI * 2;
        out.push([cx + rx * Math.cos(t1), cy + ry * Math.sin(t1),
                  cx + rx * Math.cos(t2), cy + ry * Math.sin(t2)]);
    }
    return out;
}

function commit(coords, id) {
    coords.forEach(([x1, y1, x2, y2]) => {
        const d = { x1, y1, x2, y2, size: brushSize, s: id,
                    color: tool === "eraser" ? "#ffffff" : color };
        history.push(d);
        seg(ctx, d);
        socket.emit("draw_line", d);
    });
}

function setRole(drawer) {
    isDrawer = drawer;
    canvasCard.classList.toggle("locked", !drawer);
    wordPanel.classList.toggle("is-drawer", drawer);
    canvas.style.cursor = drawer ? "crosshair" : "not-allowed";
}
setRole(false);

canvas.addEventListener("pointerdown", (e) => {
    if (!isDrawer) return;
    drawing = true;
    canvas.setPointerCapture(e.pointerId);
    startPoint = lastPoint = point(e);
    strokeNo++;
    if (tool === "brush" || tool === "eraser") {
        commit([[startPoint.x, startPoint.y, startPoint.x, startPoint.y]], curId());
    }
});

canvas.addEventListener("pointermove", (e) => {
    if (!drawing || !isDrawer) return;
    const p = point(e);
    if (tool === "brush" || tool === "eraser") {
        commit([[lastPoint.x, lastPoint.y, p.x, p.y]], curId());
        lastPoint = p;
    } else {
        wipe(pctx, preview);
        shapeSegments(tool, startPoint, p).forEach(([x1, y1, x2, y2]) =>
            seg(pctx, { x1, y1, x2, y2, size: brushSize, color }));
    }
});

function endStroke(e) {
    if (!drawing) return;
    drawing = false;
    if (["line", "rect", "circle"].includes(tool) && e && e.type === "pointerup") {
        wipe(pctx, preview);
        commit(shapeSegments(tool, startPoint, point(e)), curId());
    }
    wipe(pctx, preview);
    lastPoint = null;
}
function curId() { return `${playerId.slice(0, 6)}-${strokeNo}`; }
["pointerup", "pointercancel"].forEach(t => canvas.addEventListener(t, endStroke));

socket.on("draw_line", (d) => { history.push(d); seg(ctx, d); });
socket.on("redraw", (d) => { history = d.history || []; redrawAll(); });
socket.on("clear_canvas", () => { history = []; redrawAll(); });
window.addEventListener("resize", resizeCanvas);
resizeCanvas();

// ---------- Toolbar ----------
const palette = $("palette");
COLORS.forEach((c, i) => {
    const b = document.createElement("button");
    b.className = "color" + (i === 0 ? " active" : "");
    b.style.setProperty("--c", c);
    b.dataset.color = c;
    b.setAttribute("aria-label", "Colour " + c);
    b.addEventListener("click", () => pickColor(c, b));
    palette.appendChild(b);
});
const custom = document.createElement("input");
custom.type = "color";
custom.className = "color-custom";
custom.value = "#7959ed";
custom.title = "Custom colour";
custom.addEventListener("input", () => pickColor(custom.value, custom));
palette.appendChild(custom);

function pickColor(c, el) {
    color = c;
    palette.querySelectorAll(".color, .color-custom").forEach(x => x.classList.remove("active"));
    el.classList.add("active");
    if (tool === "eraser") selectTool("brush");
    updateDot();
}

function selectTool(t) {
    tool = t;
    document.querySelectorAll("[data-tool]").forEach(b => b.classList.toggle("active", b.dataset.tool === t));
    updateDot();
}
document.querySelectorAll("[data-tool]").forEach(b => b.addEventListener("click", () => selectTool(b.dataset.tool)));

function updateDot() {
    const d = $("sizeDot");
    d.style.width = d.style.height = Math.max(6, brushSize) + "px";
    d.style.background = tool === "eraser" ? "#fff" : color;
}
$("brushSize").addEventListener("input", (e) => { brushSize = Number(e.target.value); updateDot(); });
updateDot();

function doUndo() { if (isDrawer) socket.emit("undo"); }
$("undoBtn").addEventListener("click", doUndo);
$("clearCanvas").addEventListener("click", () => {
    if (!isDrawer) return;
    history = []; redrawAll();
    socket.emit("clear_canvas");
});

document.addEventListener("keydown", (e) => {
    if (/INPUT|TEXTAREA/.test(document.activeElement.tagName)) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); doUndo(); return; }
    const map = { b: "brush", e: "eraser", l: "line", r: "rect", o: "circle" };
    if (isDrawer && map[e.key.toLowerCase()]) selectTool(map[e.key.toLowerCase()]);
});

// ---------- Connection / flow ----------
socket.on("connect", () => {
    drawingStatus.textContent = "● Connected";
    socket.emit("game_join", { code: roomCode, player_id: playerId });
});
socket.on("disconnect", () => { drawingStatus.textContent = "Reconnecting…"; });

socket.on("room_error", (d) => {
    fx.toast(d.message);
    if (/lobby|exists/i.test(d.message)) setTimeout(() => (window.location.href = "/"), 1800);
});

socket.on("game_state", (d) => {
    currentDrawer = d.drawer;
    setRole(d.is_drawer);
    roleText.textContent = d.is_drawer ? "YOU ARE DRAWING" : "GUESS THE WORD";
    wordDisplay.textContent = d.is_drawer ? "Waiting for word…" : "?????";
    renderBoard(d.players);
});

socket.on("round_started", (d) => {
    const me = d.drawer_is === playerId;
    currentDrawer = d.drawer;
    roundTime = d.time;
    guessed = new Set();
    history = []; redrawAll();
    setRole(me);
    $("gameOverOverlay").hidden = true;
    roleText.textContent = me ? "YOU ARE DRAWING" : `${d.drawer} IS DRAWING`;
    if (!me) wordDisplay.textContent = d.mode === "sentence" ? "SECRET SENTENCE" : "?????";
    $("tipText").textContent = TIPS[tipIndex++ % TIPS.length];
    sys(`Round ${d.round} of ${d.total_rounds}: ${me ? "your turn to draw!" : d.drawer + " is drawing"}`);
    renderBoard(players);
    if (me) fx.toast("🎨 Your turn! Check the word above.");
});

socket.on("word_options", (d) => {
    const box = $("wordOptions");
    if (d.choices && d.choices.length) {
        box.hidden = false;
        box.innerHTML = "<strong>Choose your word</strong>";
        d.choices.forEach((word) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = word;
            button.addEventListener("click", () => {
                box.hidden = true;
                socket.emit("select_word", { word });
            });
            box.appendChild(button);
        });
    }
});

socket.on("word_selected", (d) => {
    $("wordOptions").hidden = true;
    if (!isDrawer) wordDisplay.textContent = d.pattern;
});

socket.on("prompt_request", (d) => {
    if (isDrawer) {
        $("promptOverlay").hidden = false;
        roleText.textContent = "WRITE YOUR PROMPT";
        wordDisplay.textContent = "SECRET";
    }
});

socket.on("prompt_submitted", (d) => {
    $("promptOverlay").hidden = true;
    sys(`${d.drawer} submitted a secret prompt.`);
});

socket.on("drawing_started", (d) => {
    $("promptOverlay").hidden = true;
    $("wordOptions").hidden = true;
    roundTime = d.time;
    setRole(d.drawer_is === playerId);
    roleText.textContent = d.drawer_is === playerId
        ? "YOU ARE DRAWING"
        : `${d.drawer} IS DRAWING`;
    if (d.drawer_is !== playerId) {
        wordDisplay.textContent = d.mode === "sentence"
            ? "GUESS THE SENTENCE"
            : Array(d.word_length).fill("_").join(" ");
    }
});

const promptInput = $("promptInput");
promptInput.addEventListener("input", () => {
    $("promptCount").textContent = `${promptInput.value.length} / 100`;
});
$("promptForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const sentence = promptInput.value.trim();
    if (sentence.length < 3 || sentence.length > 100) {
        fx.toast("Prompt must contain 3-100 characters.");
        return;
    }
    socket.emit("submit_prompt", { sentence });
});

socket.on("your_word", (d) => { setRole(true); wordDisplay.textContent = d.word; });
socket.on("your_prompt", (d) => {
    setRole(true);
    wordDisplay.textContent = d.sentence;
});
socket.on("hint", (d) => { if (!isDrawer) { wordDisplay.textContent = d.pattern; sys("💡 Hint revealed!"); } });

socket.on("timer_update", (d) => {
    timerDisplay.innerHTML = `<span>◷</span> <strong>${d.time}s</strong>`;
    const low = d.time <= 10;
    timerDisplay.classList.toggle("timer-warning", low);
    timerBar.classList.toggle("low", low);
    timerFill.style.width = `${(d.time / roundTime) * 100}%`;
});

// ---------- Chat ----------
const input = $("chatInput");
input.addEventListener("input", () => { $("charCount").textContent = 150 - input.value.length; });

$("chatForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const message = input.value.trim();
    if (!message) return;
    socket.emit("send_chat", { message });
    input.value = "";
    $("charCount").textContent = 150;
});

function atBottom() { return chatMessages.scrollHeight - chatMessages.scrollTop - chatMessages.clientHeight < 60; }
function pushMsg(el, force) {
    const stick = force || atBottom();
    chatMessages.appendChild(el);
    if (stick) { chatMessages.scrollTop = chatMessages.scrollHeight; jump.hidden = true; }
    else jump.hidden = false;
}
chatMessages.addEventListener("scroll", () => { if (atBottom()) jump.hidden = true; });
jump.addEventListener("click", () => { chatMessages.scrollTop = chatMessages.scrollHeight; jump.hidden = true; });

socket.on("new_chat", (d) => {
    const mine = d.username === username;
    const row = document.createElement("div");
    row.className = "msg" + (mine ? " mine" : "");

    const av = document.createElement("span");
    av.className = "msg-av";
    av.textContent = d.avatar || "🙂";

    const body = document.createElement("div");
    body.className = "msg-body";

    const meta = document.createElement("div");
    meta.className = "msg-meta";
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    meta.textContent = mine ? time : `${d.username} · ${time}`;

    const text = document.createElement("div");
    text.className = "msg-text";
    text.textContent = d.message;

    body.append(meta, text);
    row.append(av, body);
    pushMsg(row, mine);
});

socket.on("close_guess", () => sys("🔥 So close! Check your spelling.", "warm"));

socket.on("correct_guess", (d) => {
    guessed.add(d.username);
    sys(`🎉 ${d.username} ${d.message} (+${d.points})`, "good");
    renderBoard(d.players, d.username);
    if (d.username === username) { fx.confetti(); wordDisplay.textContent = "✔ You got it!"; }
});

$("reactions").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-e]");
    if (b) socket.emit("react", { emoji: b.dataset.e });
});
socket.on("reaction", (d) => fx.floatEmoji(d.emoji, d.username));

// ---------- Round / game end ----------
socket.on("round_ended", (d) => {
    setRole(false);
    wordDisplay.textContent = d.word;
    roleText.textContent = "THE WORD WAS";
    sys(`⏰ Round over! The word was “${d.word}”.`);
    renderBoard(d.players);
});

socket.on("game_over", (d) => {
    setRole(false);
    roleText.textContent = "GAME FINISHED";
    renderPodium(d.rankings);
    const amHost = d.host_id === playerId;
    $("playAgainButton").hidden = !amHost;
    $("playAgainButton").disabled = false;
    $("replayMessage").textContent = amHost ? "" : "Waiting for the host to start a rematch…";
    $("gameOverOverlay").hidden = false;
    fx.confetti(110);
});

$("playAgainButton").addEventListener("click", () => {
    $("playAgainButton").disabled = true;
    socket.emit("replay_game");
});
socket.on("replay_started", () => {
    window.location.href = `/room/${roomCode}`;
});
socket.on("player_disconnected", (d) => sys(`👋 ${d.username} lost connection.`));

$("leaveRoomButton").addEventListener("click", () => {
    socket.emit("leave_room");
    window.location.href = "/";
});
$("leaveGame").addEventListener("click", (event) => {
    event.preventDefault();
    socket.emit("leave_room");
    window.location.href = "/";
});

// ---------- Leaderboard ----------
function sys(text, kind = "") {
    const el = document.createElement("div");
    el.className = "system-message " + kind;
    el.textContent = text;
    pushMsg(el, true);
}

function renderBoard(list, justGuessed) {
    players = list || [];
    $("arenaPlayerCount").textContent = players.length;
    board.innerHTML = "";
    const sorted = [...players].sort((a, b) => b.score - a.score);
    const top = Math.max(1, sorted[0] ? sorted[0].score : 1);
    const medals = ["🥇", "🥈", "🥉"];

    sorted.forEach((p, i) => {
        const li = document.createElement("li");
        li.className = "board-row rank-" + (i + 1);
        if (p.username === currentDrawer) li.classList.add("drawing");
        if (guessed.has(p.username)) li.classList.add("guessed");
        if (p.username === username) li.classList.add("me");

        const fill = document.createElement("i");
        fill.className = "board-fill";
        fill.style.width = `${Math.max(4, (p.score / top) * 100)}%`;

        const rank = document.createElement("span");
        rank.className = "board-rank";
        rank.textContent = medals[i] && p.score > 0 ? medals[i] : i + 1;

        const av = document.createElement("span");
        av.className = "board-av";
        av.textContent = p.avatar || "🙂";

        const name = document.createElement("span");
        name.className = "board-name";
        name.textContent = p.username;
        if (p.username === currentDrawer) name.append(" ✏️");
        if (guessed.has(p.username)) name.append(" ✔");

        const score = document.createElement("strong");
        score.className = "board-score";
        score.textContent = p.score;

        li.append(fill, rank, av, name, score);

        const gain = p.score - (prevScores[p.username] || 0);
        if (gain > 0 && prevScores[p.username] !== undefined) {
            const pop = document.createElement("em");
            pop.className = "board-gain";
            pop.textContent = "+" + gain;
            li.appendChild(pop);
        }
        board.appendChild(li);
    });
    players.forEach(p => { prevScores[p.username] = p.score; });
}

function renderPodium(rankings) {
    const pod = $("podium"), rest = $("finalRankings");
    pod.innerHTML = rest.innerHTML = "";
    const order = [1, 0, 2];
    order.forEach((idx) => {
        const p = rankings[idx];
        if (!p) return;
        const col = document.createElement("div");
        col.className = "podium-col place-" + (idx + 1);
        const av = document.createElement("div");
        av.className = "podium-av";
        av.textContent = p.avatar || "🙂";
        if (idx === 0) av.dataset.crown = "👑";
        const nm = document.createElement("div");
        nm.className = "podium-name";
        nm.textContent = p.username;
        const step = document.createElement("div");
        step.className = "podium-step";
        step.innerHTML = `<b>${idx + 1}</b><span>${p.score} pts</span>`;
        col.append(av, nm, step);
        pod.appendChild(col);
    });
    rankings.slice(3).forEach((p, i) => {
        const row = document.createElement("div");
        row.className = "ranking-item";
        const l = document.createElement("span");
        l.textContent = `${i + 4}. ${p.avatar || ""} ${p.username}`;
        const s = document.createElement("span");
        s.className = "ranking-score";
        s.textContent = `${p.score} pts`;
        row.append(l, s);
        rest.appendChild(row);
    });
}
