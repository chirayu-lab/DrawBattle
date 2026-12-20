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
const arenaTitle = document.querySelector(".arena-top h2");
const drawingStatus = $("drawingStatus");
const board = $("arenaPlayers");
const livePodium = $("livePodium");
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
let guessed = new Set(), prevScores = {}, prevRanks = {}, tipIndex = 0;
let currentMode = "classic", currentAssignmentId = null;
let manualAssignmentId = null;
let sentenceReplayResults = [], finalRankings = [];
let replayIndex = 0, replayAdvanceTimer = null, replayRevealTimer = null;
let replayPlaying = false, replayPaused = false, replayShowingSummary = false;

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
    if (!$("promptOverlay").hidden) $("submitPromptButton").disabled = false;
    if (!$("manualJudgeOverlay").hidden) {
        $("submitManualScore").disabled = false;
        $("manualJudgeStatus").textContent = d.message;
    }
    if (/lobby|exists/i.test(d.message)) setTimeout(() => (window.location.href = "/"), 1800);
});

socket.on("game_state", (d) => {
    currentDrawer = d.drawer;
    currentMode = d.mode || currentMode;
    setRole(d.is_drawer && d.phase === "drawing");
    if (currentMode === "sentence") {
        arenaTitle.textContent = "Draw someone else's sentence";
        roleText.textContent = d.phase === "prompt_submit"
            ? "EVERYONE WRITES"
            : d.phase === "manual_judging" ? "MANUAL JUDGING"
            : d.is_drawer ? "YOUR SECRET SENTENCE" : "SENTENCE RELAY";
        wordDisplay.textContent = d.phase === "prompt_submit"
            ? "Write a scene for another player"
            : d.phase === "manual_judging" ? "Waiting for a manual score"
            : d.is_drawer ? "Loading your prompt…" : "SECRET SENTENCE";
        $("phaseLabel").textContent = d.phase === "prompt_submit"
            ? `Cycle ${d.cycle || 1} · waiting for prompts`
            : d.phase === "manual_judging"
                ? `Manual score · waiting for ${d.manual_judge || "a judge"}`
            : d.phase === "drawing" ? `${d.drawer} is drawing` : "Sentence relay";
        $("promptProgress").textContent = `${d.submitted_count || 0} / ${d.required_count || 0} prompts`;
        setChatMode("sentence");
    } else {
        arenaTitle.textContent = "Make them guess!";
        roleText.textContent = d.is_drawer ? "YOU ARE DRAWING" : "GUESS THE WORD";
        wordDisplay.textContent = d.is_drawer ? "Waiting for word…" : "?????";
        $("phaseLabel").textContent = "Classic round";
        setChatMode("classic");
    }
    renderBoard(d.players);
});

socket.on("round_started", (d) => {
    currentMode = d.mode || currentMode;
    if (d.mode === "sentence" && d.phase === "prompt_submit") {
        currentDrawer = "";
        roundTime = d.time;
        guessed = new Set();
        history = []; redrawAll();
        setRole(false);
        $("gameOverOverlay").hidden = true;
        arenaTitle.textContent = "Write a scene, then draw another";
        roleText.textContent = "EVERYONE WRITES";
        wordDisplay.textContent = "Your prompt stays secret";
        $("phaseLabel").textContent = `Cycle ${d.cycle} of ${d.total_cycles} · prompt writing`;
        $("promptProgress").textContent = `0 / ${d.players} prompts`;
        $("tipText").textContent = "Write one clear, drawable sentence. Your prompt will go to another player.";
        setChatMode("sentence");
        renderBoard(players);
        sys(`Sentence cycle ${d.cycle} of ${d.total_cycles}: everyone write one prompt.`);
        return;
    }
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
    $("promptProgress").textContent = `${d.submitted_count || 0} / ${d.required_count || 0} prompts`;
    $("phaseLabel").textContent = `Cycle ${d.cycle || 1} · write a prompt`;
    roundTime = d.time || roundTime;
    if (d.already_submitted) {
        $("promptOverlay").hidden = true;
        $("promptStatus").textContent = "Your prompt is in. Waiting for the others…";
        $("submitPromptButton").disabled = true;
    } else {
        promptInput.value = "";
        $("promptCount").textContent = "0 / 100";
        $("promptStatus").textContent = "Every player writes one original sentence. You will draw someone else's.";
        $("submitPromptButton").disabled = false;
        $("promptOverlay").hidden = false;
    }
});

socket.on("prompt_submitted", (d) => {
    $("promptProgress").textContent = `${d.submitted_count} / ${d.required_count} prompts`;
    $("phaseLabel").textContent = `Cycle ${d.cycle} · collecting prompts`;
    if (d.drawer === username) {
        $("promptOverlay").hidden = true;
        $("promptStatus").textContent = "Your prompt is in. Waiting for the others…";
        $("submitPromptButton").disabled = true;
    }
    sys(`${d.drawer} submitted a secret prompt · ${d.submitted_count}/${d.required_count}.`);
});

socket.on("prompt_progress", (d) => {
    $("promptProgress").textContent = `${d.submitted_count} / ${d.required_count} prompts`;
    $("phaseLabel").textContent = `Cycle ${d.cycle} · collecting prompts`;
});

socket.on("prompt_assignment", (d) => {
    $("promptOverlay").hidden = true;
    $("phaseLabel").textContent = `Cycle ${d.cycle} · prompts assigned`;
    $("promptStatus").textContent = "Your prompt is assigned to another player.";
    sys(d.message);
});

socket.on("sentence_cycle_skipped", (d) => {
    $("promptOverlay").hidden = true;
    $("phaseLabel").textContent = "Cycle skipped";
    sys(d.message);
});

socket.on("drawing_started", (d) => {
    $("promptOverlay").hidden = true;
    $("wordOptions").hidden = true;
    currentDrawer = d.drawer;
    roundTime = d.time;
    setRole(d.mode === "sentence" ? false : d.drawer_is === playerId);
    roleText.textContent = d.drawer_is === playerId
        ? d.mode === "sentence" ? "DRAW SOMEONE ELSE'S PROMPT" : "YOU ARE DRAWING"
        : d.mode === "sentence" ? `${d.drawer} IS DRAWING` : `${d.drawer} IS DRAWING`;
    $("phaseLabel").textContent = d.mode === "sentence"
        ? `Cycle ${d.cycle} · drawing ${d.assignment_index} of ${d.assignment_count}`
        : "Classic round";
    if (d.drawer_is !== playerId) {
        wordDisplay.textContent = d.mode === "sentence"
            ? "SECRET SENTENCE"
            : Array(d.word_length).fill("_").join(" ");
    } else if (d.mode === "sentence") {
        wordDisplay.textContent = "Loading your prompt…";
    }
    if (d.mode === "sentence") currentAssignmentId = null;
    renderBoard(players);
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
    $("submitPromptButton").disabled = true;
    socket.emit("submit_prompt", { sentence });
});

socket.on("your_word", (d) => { setRole(true); wordDisplay.textContent = d.word; });
socket.on("your_prompt", (d) => {
    currentAssignmentId = d.assignment_id;
    setRole(true);
    wordDisplay.textContent = d.sentence;
    $("phaseLabel").textContent = `Cycle ${d.cycle} · your drawing`;
});
socket.on("hint", (d) => { if (!isDrawer) { wordDisplay.textContent = d.pattern; sys("💡 Hint revealed!"); } });

socket.on("drawing_ended", (d) => {
    const wasDrawer = isDrawer;
    setRole(false);
    if (!wasDrawer || d.assignment_id !== currentAssignmentId) return;
    socket.emit("submit_drawing", {
        assignment_id: currentAssignmentId,
        image: makeDrawingSnapshot()
    });
});

socket.on("drawing_received", (d) => {
    if (d.assignment_id === currentAssignmentId) {
        sys("Drawing submitted for judging.");
    }
});

function scoreBandLabel(score) {
    if (score === 1000) return "Perfect match";
    if (score >= 900) return "Extremely accurate";
    if (score >= 750) return "Very accurate";
    if (score >= 550) return "Good match";
    if (score >= 300) return "Partially accurate";
    if (score >= 100) return "Weak match";
    return "Unrelated";
}

function updateManualScorePreview() {
    const score = Number($("manualScore").value);
    $("manualScoreValue").textContent = `${score} / 1,000 · ${scoreBandLabel(score)}`;
}

$("manualScore").addEventListener("input", updateManualScorePreview);
$("manualJudgeForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const explanation = $("manualExplanation").value.trim();
    if (!manualAssignmentId || !explanation) {
        fx.toast("Add a short explanation for your score.");
        return;
    }
    $("submitManualScore").disabled = true;
    $("manualJudgeStatus").textContent = "Submitting your score…";
    socket.emit("submit_manual_score", {
        assignment_id: manualAssignmentId,
        score: Number($("manualScore").value),
        explanation
    });
});

socket.on("manual_judging_started", (d) => {
    roundTime = d.time;
    roleText.textContent = "MANUAL JUDGING";
    wordDisplay.textContent = "Waiting for the drawing score";
    $("phaseLabel").textContent = `${d.judge} is reviewing ${d.artist}'s drawing`;
});

socket.on("manual_judge_request", (d) => {
    manualAssignmentId = d.assignment_id;
    $("manualJudgePeople").textContent =
        `Prompt by ${d.author} · drawn by ${d.artist} · judged by ${d.judge}`;
    $("manualJudgePrompt").textContent = `“${d.prompt}”`;
    $("manualJudgeImage").src = d.image;
    $("manualScore").value = 500;
    $("manualExplanation").value = "";
    $("manualJudgeStatus").textContent = "Use the prompt and drawing to choose a fair score.";
    $("submitManualScore").disabled = false;
    updateManualScorePreview();
    $("manualJudgeOverlay").hidden = false;
});

socket.on("manual_score_received", () => {
    $("manualJudgeOverlay").hidden = true;
    manualAssignmentId = null;
    sys("Manual score submitted. Updating the leaderboard.");
});

socket.on("timer_update", (d) => {
    const phaseName = d.phase === "prompt_submit"
        ? "PROMPT TIME"
        : d.phase === "word_select" ? "WORD PICK"
        : d.phase === "manual_judging" ? "JUDGE TIME" : "DRAW TIME";
    timerDisplay.innerHTML = `<span>◷</span> <strong>${phaseName} · ${d.time}s</strong>`;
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

function setChatMode(mode) {
    wordPanel.classList.toggle("sentence-mode", mode === "sentence");
    const heading = document.querySelector(".chat-card .sidebar-heading h3");
    const chatInput = $("chatInput");
    if (mode === "sentence") {
        heading.textContent = "Chat";
        chatInput.placeholder = "Send a message…";
    } else {
        heading.textContent = "Chat & guesses";
        chatInput.placeholder = "Type your guess…";
    }
}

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
    renderPlayerAvatar(av, d.avatar);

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
    if (d.mode === "sentence") {
        currentDrawer = "";
        roleText.textContent = "DRAWING SCORED";
        wordDisplay.textContent = `${d.score} points · ${d.artist}`;
        $("phaseLabel").textContent = "Drawing scored · leaderboard updated";
        renderBoard(d.players);
        return;
    }
    wordDisplay.textContent = d.word;
    roleText.textContent = "THE WORD WAS";
    sys(`⏰ Round over! The word was “${d.word}”.`);
    renderBoard(d.players);
});

socket.on("game_over", (d) => {
    setRole(false);
    roleText.textContent = "GAME FINISHED";
    finalRankings = Array.isArray(d.rankings) ? d.rankings : [];
    renderPodium(d.rankings);
    renderSentenceResults(d.results || []);
    const amHost = d.host_id === playerId;
    $("playAgainButton").hidden = !amHost;
    $("playAgainButton").disabled = false;
    $("replayMessage").textContent = amHost ? "" : "Waiting for the host to start a rematch…";
    $("gameOverOverlay").hidden = false;
    fx.confetti(110);
});

socket.on("drawing_scored", (d) => {
    $("manualJudgeOverlay").hidden = true;
    renderBoard(d.players);
    const who = d.artist === username ? "Your drawing" : `${d.artist}'s drawing`;
    const judge = d.judge === "manual"
        ? `Manual review by ${d.judge_name || "a player"}`
        : d.judge;
    sys(`${who}: ${d.score} points · ${d.band} · ${judge}.`, "good");
    if (d.artist === username) fx.toast(`🎨 ${d.score} points · ${d.band}`);
});

$("playAgainButton").addEventListener("click", () => {
    $("playAgainButton").disabled = true;
    socket.emit("replay_game");
});
socket.on("replay_started", () => {
    stopReplayPlayback();
    $("replayGalleryOverlay").hidden = true;
    sentenceReplayResults = [];
    finalRankings = [];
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
    const sorted = [...players].sort((a, b) => b.score - a.score);
    const top = Math.max(1, sorted[0] ? sorted[0].score : 1);
    const ranks = {};
    sorted.forEach((player, index) => { ranks[player.username] = index + 1; });
    const oldPositions = new Map(Array.from(board.children, (row) => [
        row.dataset.player,
        row.getBoundingClientRect().top
    ]));
    const oldScores = { ...prevScores };
    const oldRanks = { ...prevRanks };

    livePodium.innerHTML = "";
    [1, 0, 2].forEach((index) => {
        const p = sorted[index];
        if (!p) return;
        const rank = index + 1;
        const place = document.createElement("div");
        place.className = `live-podium-place place-${rank}`;
        if (p.username === currentDrawer) place.classList.add("drawing");
        if (p.username === username) place.classList.add("me");
        if (guessed.has(p.username)) place.classList.add("guessed");
        if (oldRanks[p.username] && oldRanks[p.username] !== rank) place.classList.add("podium-moved");

        const avatar = document.createElement("span");
        avatar.className = "live-podium-avatar";
        renderPlayerAvatar(avatar, p.avatar);
        if (rank === 1) {
            const crown = document.createElement("span");
            crown.className = "player-crown";
            crown.textContent = "👑";
            crown.setAttribute("aria-label", "First place");
            avatar.appendChild(crown);
        }

        const name = document.createElement("span");
        name.className = "live-podium-name";
        name.textContent = p.username;
        const you = p.username === username ? "YOU" : "";
        const artist = p.username === currentDrawer ? "DRAWING" : "";
        const streak = p.streak ? `🔥 ${p.streak}` : "";
        const rankChange = oldRanks[p.username] ? oldRanks[p.username] - rank : 0;
        const movement = rankChange
            ? `${rankChange > 0 ? "▲" : "▼"}${Math.abs(rankChange)}`
            : "";
        const meta = document.createElement("span");
        meta.className = "live-podium-meta";
        meta.textContent = [you, artist, streak, movement].filter(Boolean).join(" · ") || `#${rank}`;
        if (rankChange) meta.classList.add(rankChange > 0 ? "rank-shift-up" : "rank-shift-down");

        const score = document.createElement("strong");
        score.className = "live-podium-score";
        animateScore(score, oldScores[p.username], p.score);
        place.append(avatar, name, meta, score);
        const gain = p.score - (oldScores[p.username] || 0);
        if (gain > 0 && oldScores[p.username] !== undefined) {
            const pop = document.createElement("span");
            pop.className = "podium-gain";
            pop.textContent = `+${gain}`;
            place.appendChild(pop);
        }
        livePodium.appendChild(place);
    });

    board.innerHTML = "";
    sorted.slice(3).forEach((p, index) => {
        const rankNo = index + 4;
        const li = document.createElement("li");
        li.className = "board-row";
        li.dataset.player = p.username;
        const previousRank = oldRanks[p.username];
        li.classList.toggle("rank-up", !!previousRank && previousRank > rankNo);
        li.classList.toggle("rank-down", !!previousRank && previousRank < rankNo);
        if (p.username === currentDrawer) li.classList.add("drawing");
        if (guessed.has(p.username)) li.classList.add("guessed");
        if (p.username === username) li.classList.add("me");

        const fill = document.createElement("i");
        fill.className = "board-fill";
        fill.style.width = `${Math.max(4, (p.score / top) * 100)}%`;

        const rank = document.createElement("span");
        rank.className = "board-rank";
        rank.textContent = rankNo;

        const av = document.createElement("span");
        av.className = "board-av";
        renderPlayerAvatar(av, p.avatar);

        const name = document.createElement("span");
        name.className = "board-name";
        name.textContent = p.username;
        const markers = document.createElement("span");
        markers.className = "board-markers";
        if (p.username === currentDrawer) markers.textContent = "✎ DRAWING";
        else if (guessed.has(p.username)) markers.textContent = "✓ GOT IT";
        if (markers.textContent) name.appendChild(markers);
        const streak = document.createElement("span");
        streak.className = "board-streak";
        streak.textContent = p.streak ? `🔥${p.streak}` : "";
        const shift = document.createElement("span");
        shift.className = "board-shift";
        if (previousRank && previousRank !== rankNo) {
            const change = previousRank - rankNo;
            shift.classList.add(change > 0 ? "rank-shift-up" : "rank-shift-down");
            shift.textContent = `${change > 0 ? "▲" : "▼"}${Math.abs(change)}`;
        }

        const score = document.createElement("strong");
        score.className = "board-score";
        animateScore(score, oldScores[p.username], p.score);

        li.append(fill, rank, av, name, streak, shift, score);

        const gain = p.score - (oldScores[p.username] || 0);
        if (gain > 0 && prevScores[p.username] !== undefined) {
            const pop = document.createElement("em");
            pop.className = "board-gain";
            pop.textContent = "+" + gain;
            li.appendChild(pop);
        }
        board.appendChild(li);
    });

    if (!board.children.length && sorted.length > 0) {
        const note = document.createElement("li");
        note.className = "board-empty";
        note.textContent = "Everyone is on the podium!";
        board.appendChild(note);
    }

    Array.from(board.children).forEach((row) => {
        const previousTop = oldPositions.get(row.dataset.player);
        if (previousTop === undefined) {
            row.classList.add("rank-arrive");
            return;
        }
        const delta = previousTop - row.getBoundingClientRect().top;
        if (delta) {
            row.style.transition = "none";
            row.style.transform = `translateY(${delta}px)`;
            requestAnimationFrame(() => {
                row.style.transition = "";
                row.style.transform = "";
            });
        }
    });

    const oldMyRank = oldRanks[username];
    if (ranks[username] === 1 && oldMyRank && oldMyRank > 1) {
        fx.toast("👑 You took the lead!");
        fx.confetti(36);
    }
    prevScores = Object.fromEntries(players.map((player) => [player.username, player.score]));
    prevRanks = ranks;
}

function animateScore(element, from, to) {
    if (from === undefined || from === to) {
        element.textContent = to;
        return;
    }
    const start = performance.now();
    const duration = 520;
    const update = (now) => {
        const progress = Math.min(1, (now - start) / duration);
        const eased = 1 - Math.pow(1 - progress, 3);
        element.textContent = Math.round(from + (to - from) * eased);
        if (progress < 1) requestAnimationFrame(update);
    };
    requestAnimationFrame(update);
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
        renderPlayerAvatar(av, p.avatar);
        if (idx === 0) av.dataset.crown = "👑";
        const nm = document.createElement("div");
        nm.className = "podium-name";
        nm.textContent = p.username;
        if (p.streak) {
            const streak = document.createElement("small");
            streak.className = "podium-streak";
            streak.textContent = `🔥 ${p.streak} streak`;
            nm.appendChild(streak);
        }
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
        l.className = "ranking-player";
        const avatar = document.createElement("span");
        avatar.className = "ranking-avatar";
        renderPlayerAvatar(avatar, p.avatar);
        const name = document.createElement("span");
        name.textContent = `${i + 4}. ${p.username}${p.streak ? ` · 🔥 ${p.streak}` : ""}`;
        l.append(avatar, name);
        const s = document.createElement("span");
        s.className = "ranking-score";
        s.textContent = `${p.score} pts`;
        row.append(l, s);
        rest.appendChild(row);
    });
}

function makeDrawingSnapshot() {
    const scale = Math.min(1, 640 / canvas.width, 420 / canvas.height);
    const image = document.createElement("canvas");
    image.width = Math.max(1, Math.round(canvas.width * scale));
    image.height = Math.max(1, Math.round(canvas.height * scale));
    const imageContext = image.getContext("2d");
    imageContext.fillStyle = "#ffffff";
    imageContext.fillRect(0, 0, image.width, image.height);
    imageContext.drawImage(canvas, 0, 0, image.width, image.height);
    return image.toDataURL("image/png");
}

function renderSentenceResults(results) {
    const section = $("sentenceResults");
    const container = $("sentenceResultCards");
    sentenceReplayResults = Array.isArray(results) ? results : [];
    $("viewGameReplay").hidden = !sentenceReplayResults.length;
    container.innerHTML = "";
    section.hidden = !sentenceReplayResults.length;
    $("gameOverOverlay").querySelector(".game-over-card")
        .classList.toggle("sentence-results-open", sentenceReplayResults.length > 0);
    if (!sentenceReplayResults.length) return;

    sentenceReplayResults.forEach((result) => {
        const card = document.createElement("article");
        card.className = "sentence-result-card";

        const prompt = document.createElement("blockquote");
        prompt.textContent = `“${result.prompt}”`;

        const people = document.createElement("div");
        people.className = "sentence-result-people";
        [
            ["Prompt by", result.author, result.author_avatar],
            ["Drawn by", result.artist, result.artist_avatar]
        ].forEach(([label, name, avatar]) => {
            const person = document.createElement("div");
            person.className = "sentence-result-person";
            const icon = document.createElement("span");
            icon.className = "sentence-result-avatar";
            renderPlayerAvatar(icon, avatar);
            const identity = document.createElement("span");
            const caption = document.createElement("small");
            caption.textContent = label;
            const usernameText = document.createElement("strong");
            usernameText.textContent = name;
            identity.append(caption, usernameText);
            person.append(icon, identity);
            people.appendChild(person);
        });

        const drawing = document.createElement("div");
        drawing.className = "sentence-result-image";
        if (result.image_url) {
            const image = document.createElement("img");
            image.src = result.image_url;
            image.alt = `Drawing for: ${result.prompt}`;
            image.loading = "lazy";
            drawing.appendChild(image);
        } else {
            drawing.textContent = "No drawing image was submitted";
        }

        const scoreLine = document.createElement("div");
        scoreLine.className = "sentence-result-score";
        const points = document.createElement("strong");
        points.textContent = `${result.score} / 1,000`;
        const band = document.createElement("span");
        band.textContent = result.band;
        scoreLine.append(points, band);

        const method = document.createElement("span");
        method.className = "sentence-result-method";
        method.textContent = result.judge === "AI"
            ? "AI judged"
            : result.judge === "manual"
                ? `Manual review by ${result.judge_name || "a player"}`
            : result.judge === "effort fallback"
                ? "Effort fallback · not semantic"
                : "Not judged";

        const explanation = document.createElement("p");
        explanation.className = "sentence-result-explanation";
        explanation.textContent = result.explanation;
        card.append(prompt, people, drawing, scoreLine, method, explanation);
        container.appendChild(card);
    });
}

function stopReplayPlayback() {
    clearTimeout(replayAdvanceTimer);
    clearTimeout(replayRevealTimer);
    replayAdvanceTimer = null;
    replayRevealTimer = null;
    replayPlaying = false;
    replayPaused = false;
    const pauseButton = $("replayPause");
    if (pauseButton) {
        pauseButton.disabled = true;
        pauseButton.textContent = "Ⅱ Pause";
    }
}

function renderReplaySummary() {
    const leaderboard = $("replayLeaderboard");
    const bestDrawings = $("replayBestDrawings");
    leaderboard.replaceChildren();
    bestDrawings.replaceChildren();

    [...finalRankings]
        .sort((a, b) => b.score - a.score)
        .forEach((player, index) => {
            const row = document.createElement("li");
            row.className = "replay-ranking";
            const rank = document.createElement("span");
            rank.className = "replay-ranking-place";
            rank.textContent = `#${index + 1}`;
            const avatar = document.createElement("span");
            avatar.className = "replay-ranking-avatar";
            renderPlayerAvatar(avatar, player.avatar);
            const name = document.createElement("strong");
            name.textContent = player.username;
            const score = document.createElement("b");
            score.textContent = `${player.score} pts`;
            row.append(rank, avatar, name, score);
            leaderboard.appendChild(row);
        });

    const best = sentenceReplayResults
        .filter((result) => result.image_url)
        .slice()
        .sort((a, b) => b.score - a.score)
        .slice(0, 3);
    if (!best.length) {
        const empty = document.createElement("p");
        empty.className = "replay-empty";
        empty.textContent = "No submitted drawings are available to highlight.";
        bestDrawings.appendChild(empty);
        return;
    }

    best.forEach((result) => {
        const card = document.createElement("article");
        card.className = "replay-best-card";
        const image = document.createElement("img");
        image.src = result.image_url;
        image.alt = `Best drawing for: ${result.prompt}`;
        image.loading = "lazy";
        image.addEventListener("error", () => {
            image.replaceWith(Object.assign(document.createElement("span"), {
                className: "replay-best-missing",
                textContent: "Drawing unavailable"
            }));
        }, { once: true });
        const prompt = document.createElement("p");
        prompt.textContent = result.prompt || "Prompt unavailable";
        const score = document.createElement("strong");
        score.textContent = `${result.score} / 1,000`;
        card.append(image, prompt, score);
        bestDrawings.appendChild(card);
    });
}

function showReplaySummary() {
    stopReplayPlayback();
    replayShowingSummary = true;
    $("replayFrame").hidden = true;
    $("replaySummary").hidden = false;
    $("replayProgress").textContent = `Replay complete · ${sentenceReplayResults.length} drawings`;
    $("replayProgressFill").style.width = "100%";
    $("replayPrevious").textContent = "← Last drawing";
    $("replayPrevious").disabled = sentenceReplayResults.length === 0;
    $("replayNext").hidden = true;
    renderReplaySummary();
}

function showReplayItem(index) {
    if (index < 0 || index >= sentenceReplayResults.length) return;
    clearTimeout(replayRevealTimer);
    replayShowingSummary = false;
    replayIndex = index;
    const result = sentenceReplayResults[index];
    $("replayFrame").hidden = false;
    $("replaySummary").hidden = true;
    $("replayNext").hidden = false;
    $("replayPrevious").textContent = "← Previous";
    $("replayPrevious").disabled = index === 0;
    $("replayNext").disabled = false;
    $("replayProgress").textContent = `${index + 1} / ${sentenceReplayResults.length}`;
    $("replayProgressFill").style.width =
        `${((index + 1) / sentenceReplayResults.length) * 100}%`;
    $("replayPrompt").textContent = `“${result.prompt || "Prompt unavailable"}”`;
    $("replayScore").textContent = `${Number(result.score) || 0} / 1,000`;
    $("replayBand").textContent = result.band || "Score unavailable";
    $("replayExplanation").textContent =
        result.explanation || "No scoring explanation was saved.";

    const people = $("replayPeople");
    people.replaceChildren();
    [
        ["Prompt by", result.author, result.author_avatar],
        ["Drawn by", result.artist, result.artist_avatar]
    ].forEach(([label, name, avatar]) => {
        const person = document.createElement("div");
        person.className = "replay-person";
        const icon = document.createElement("span");
        icon.className = "replay-person-avatar";
        renderPlayerAvatar(icon, avatar);
        const identity = document.createElement("span");
        const caption = document.createElement("small");
        caption.textContent = label;
        const playerName = document.createElement("strong");
        playerName.textContent = name || "Player unavailable";
        identity.append(caption, playerName);
        person.append(icon, identity);
        people.appendChild(person);
    });

    const drawing = $("replayDrawing");
    drawing.replaceChildren();
    const placeholder = document.createElement("p");
    placeholder.className = "replay-drawing-placeholder";
    placeholder.textContent = "Prompt revealed — drawing appears next…";
    drawing.appendChild(placeholder);
    replayRevealTimer = setTimeout(() => {
        if (replayIndex !== index || replayShowingSummary) return;
        if (!result.image_url) {
            placeholder.textContent = "No drawing was submitted for this prompt.";
            placeholder.classList.add("replay-drawing-missing");
            return;
        }
        const image = document.createElement("img");
        image.className = "replay-drawing-image";
        image.alt = `Drawing for: ${result.prompt || "this prompt"}`;
        image.addEventListener("load", () => {
            requestAnimationFrame(() => image.classList.add("revealed"));
        }, { once: true });
        image.addEventListener("error", () => {
            if (replayIndex !== index || replayShowingSummary) return;
            drawing.replaceChildren();
            const missing = document.createElement("p");
            missing.className = "replay-drawing-placeholder replay-drawing-missing";
            missing.textContent = "This drawing is no longer available.";
            drawing.appendChild(missing);
        }, { once: true });
        image.src = result.image_url;
        drawing.replaceChildren(image);
        if (image.complete && image.naturalWidth) {
            requestAnimationFrame(() => image.classList.add("revealed"));
        }
    }, 500);
}

function openReplayGallery() {
    if (!sentenceReplayResults.length) return;
    stopReplayPlayback();
    replayShowingSummary = false;
    $("replayGalleryOverlay").hidden = false;
    showReplayItem(0);
}

function scheduleReplayAdvance() {
    clearTimeout(replayAdvanceTimer);
    replayAdvanceTimer = setTimeout(() => {
        if (!replayPlaying) return;
        if (replayIndex + 1 >= sentenceReplayResults.length) {
            showReplaySummary();
            return;
        }
        showReplayItem(replayIndex + 1);
        scheduleReplayAdvance();
    }, 3200);
}

$("viewGameReplay").addEventListener("click", openReplayGallery);
$("exitReplay").addEventListener("click", () => {
    stopReplayPlayback();
    $("replayGalleryOverlay").hidden = true;
    $("viewGameReplay").focus();
});
$("replayPrevious").addEventListener("click", () => {
    stopReplayPlayback();
    if (replayShowingSummary) {
        showReplayItem(sentenceReplayResults.length - 1);
    } else {
        showReplayItem(replayIndex - 1);
    }
});
$("replayNext").addEventListener("click", () => {
    stopReplayPlayback();
    if (replayIndex + 1 >= sentenceReplayResults.length) showReplaySummary();
    else showReplayItem(replayIndex + 1);
});
$("replayAll").addEventListener("click", () => {
    if (!sentenceReplayResults.length) return;
    stopReplayPlayback();
    replayPlaying = true;
    $("replayPause").disabled = false;
    $("replayPause").textContent = "Ⅱ Pause";
    showReplayItem(0);
    scheduleReplayAdvance();
});
$("replayPause").addEventListener("click", () => {
    if (replayPlaying) {
        replayPlaying = false;
        replayPaused = true;
        clearTimeout(replayAdvanceTimer);
        $("replayPause").textContent = "▶ Resume";
    } else if (replayPaused) {
        replayPaused = false;
        replayPlaying = true;
        $("replayPause").textContent = "Ⅱ Pause";
        scheduleReplayAdvance();
    }
});
