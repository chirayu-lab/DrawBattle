const socket = io();

const lobby = document.getElementById("lobby");
const roomCode = lobby.dataset.roomCode;

const playerList = document.getElementById("playerList");
const playerCount = document.getElementById("playerCount");
const roomMessage = document.getElementById("roomMessage");
const startButton = document.getElementById("startGame");
const picker = document.getElementById("avatarPicker");
const myLabel = document.getElementById("myAvatarLabel");
const randomAvatarButton = document.getElementById("randomAvatar");

const username = sessionStorage.getItem("username");
let playerId = sessionStorage.getItem("playerId");
let myAvatar = sessionStorage.getItem("avatar") || "";
let allAvatars = JSON.parse(lobby.dataset.avatars || "[]");
let lastPlayers = [];
let isInRoom = false;

if (!playerId) {
    playerId = crypto.randomUUID();
    sessionStorage.setItem("playerId", playerId);
}
if (!username) window.location.href = "/";

socket.on("connect", () => {
    socket.emit("join_room", { code: roomCode, username, player_id: playerId, avatar: myAvatar });
});

socket.on("joined_room", (data) => {
    isInRoom = true;
    startButton.hidden = !data.is_host;
    roomMessage.textContent = `Welcome, ${data.username}! Choose an avatar and wait for friends.`;
    myAvatar = data.avatar;
    allAvatars = data.avatars || allAvatars;
    sessionStorage.setItem("avatar", myAvatar);
    renderPicker();
});

socket.on("disconnect", () => {
    isInRoom = false;
    roomMessage.textContent = "Reconnecting to room...";
    renderPicker();
});

const hostControls = document.getElementById("hostControls");
let selectedMode = "classic";

function collectSettings() {
    return {
        mode: selectedMode,
        rounds: Number(document.getElementById("roundsSetting").value),
        drawing_time: Number(document.getElementById("drawingSetting").value),
        prompt_time: Number(document.getElementById("promptSetting").value),
        max_players: Number(document.getElementById("maxPlayersSetting").value),
        difficulty: document.getElementById("difficultySetting").value,
        allow_join: document.getElementById("allowJoinSetting").checked
    };
}

document.querySelectorAll(".mode-card").forEach((button) => {
    button.addEventListener("click", () => {
        selectedMode = button.dataset.mode;
        document.querySelectorAll(".mode-card").forEach((card) => {
            card.classList.toggle("active", card.dataset.mode === selectedMode);
        });
        socket.emit("update_settings", collectSettings());
    });
});

["roundsSetting", "drawingSetting", "promptSetting", "maxPlayersSetting",
 "difficultySetting", "allowJoinSetting"].forEach((id) => {
    const element = document.getElementById(id);
    element.addEventListener("change", () => socket.emit("update_settings", collectSettings()));
});

socket.on("avatar_set", (data) => {
    myAvatar = data.avatar;
    sessionStorage.setItem("avatar", myAvatar);
    renderPicker();
});

function renderPicker() {
    myLabel.textContent = !isInRoom
        ? "Connecting to room..."
        : myAvatar ? `Selected: ${pixelAvatarName(myAvatar)}` : "Choose a look";
    randomAvatarButton.disabled = !isInRoom;
    picker.innerHTML = "";

    const takenBy = {};
    lastPlayers.forEach(p => { takenBy[p.avatar] = p.username; });

    allAvatars.forEach((icon) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "avatar-option";
        btn.setAttribute("role", "option");

        const owner = takenBy[icon];
        const mine = isInRoom && icon === myAvatar;
        btn.classList.toggle("selected", mine);
        btn.setAttribute("aria-selected", mine);
        btn.disabled = !isInRoom || (!!owner && !mine);
        btn.title = !isInRoom
            ? "Connect to the room to choose this avatar"
            : mine ? "Your avatar" : owner ? `Taken by ${owner}` : pixelAvatarName(icon);
        renderPlayerAvatar(btn, icon);

        btn.addEventListener("click", () => socket.emit("set_avatar", { avatar: icon }));
        picker.appendChild(btn);
    });
}

randomAvatarButton.addEventListener("click", () => {
    if (isInRoom) socket.emit("set_avatar", { avatar: "random" });
});

socket.on("room_update", (data) => {
    lastPlayers = data.players;
    playerCount.textContent = `${data.count} / ${data.max_players || 8}`;
    playerList.innerHTML = "";

    data.players.forEach((player) => {
        const card = document.createElement("div");
        card.className = "lobby-player" + (player.username === username ? " me" : "");

        const avatar = document.createElement("span");
        avatar.className = "player-icon";
        renderPlayerAvatar(avatar, player.avatar);

        const name = document.createElement("span");
        name.textContent = player.username;

        card.append(avatar, name);

        if (player.is_host) {
            const host = document.createElement("small");
            host.className = "host-tag";
            host.textContent = "👑 HOST";
            card.appendChild(host);
        }
        playerList.appendChild(card);
    });

    startButton.disabled = data.count < 2;
    hostControls.hidden = !data.is_host;
    if (data.settings) {
        selectedMode = data.settings.mode;
        document.querySelectorAll(".mode-card").forEach((card) => {
            card.classList.toggle("active", card.dataset.mode === selectedMode);
        });
        document.getElementById("roundsSetting").value = data.settings.rounds;
        document.getElementById("drawingSetting").value = data.settings.drawing_time;
        document.getElementById("promptSetting").value = data.settings.prompt_time;
        document.getElementById("maxPlayersSetting").value = data.settings.max_players;
        document.getElementById("difficultySetting").value = data.settings.difficulty;
        document.getElementById("allowJoinSetting").checked = data.settings.allow_join;
    }
    renderPicker();
});

renderPicker();

startButton.addEventListener("click", () => {
    startButton.disabled = true;
    startButton.textContent = "Starting...";
    socket.emit("start_game", collectSettings());
});

socket.on("game_started", () => { window.location.href = `/game/${roomCode}`; });

socket.on("room_error", (data) => {
    fx.toast(data.message);
    startButton.disabled = false;
    startButton.textContent = "Start Game →";
});

document.getElementById("copyCode").addEventListener("click", async () => {
    const button = document.getElementById("copyCode");
    try {
        await navigator.clipboard.writeText(roomCode);
        button.textContent = "COPIED!";
        fx.toast("Code copied. Send it to your friends!");
        setTimeout(() => { button.textContent = "COPY"; }, 1500);
    } catch {
        fx.toast("Room code: " + roomCode);
    }
});

document.getElementById("leaveLobby").addEventListener("click", () => {
    socket.emit("leave_room");
    window.location.href = "/";
});
