const socket = io();

const dialog = document.getElementById("nameDialog");
const form = document.getElementById("nameForm");
const nameInput = document.getElementById("nameInput");
const codeInput = document.getElementById("codeInput");
const codeLabel = document.getElementById("codeLabel");
const errorBox = document.getElementById("dialogError");
const createButton = document.getElementById("createRoom");
let mode = "create";

nameInput.value = sessionStorage.getItem("username") || "";

function openDialog(next) {
    mode = next;
    errorBox.textContent = "";
    codeLabel.hidden = next !== "join";
    codeInput.required = next === "join";
    document.getElementById("dialogTitle").textContent =
        next === "join" ? "Join a room" : "Pick your artist name";
    document.getElementById("dialogGo").textContent =
        next === "join" ? "Join room" : "Create room";
    dialog.showModal();
    (next === "join" && nameInput.value ? codeInput : nameInput).focus();
}

createButton.addEventListener("click", () => openDialog("create"));
document.getElementById("joinRoom").addEventListener("click", () => openDialog("join"));
document.getElementById("navPlay").addEventListener("click", () => openDialog("create"));
document.getElementById("dialogCancel").addEventListener("click", () => dialog.close());

form.addEventListener("submit", (event) => {
    event.preventDefault();

    const username = nameInput.value.trim();
    if (!username) {
        errorBox.textContent = "Enter a name so friends know who's drawing.";
        return;
    }

    sessionStorage.setItem("username", username);

    if (mode === "join") {
        const code = codeInput.value.trim().toUpperCase();
        if (!/^[A-Z0-9]{6}$/.test(code)) {
            errorBox.textContent = "Room codes have 6 letters or numbers.";
            return;
        }
        window.location.href = `/room/${code}`;
        return;
    }

    document.getElementById("dialogGo").disabled = true;
    document.getElementById("dialogGo").textContent = "Creating…";
    socket.emit("create_room", {});
});

socket.on("room_created", (data) => {
    window.location.href = `/room/${data.code}`;
});
