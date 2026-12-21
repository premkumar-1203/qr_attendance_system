const panel = document.getElementById("qrPanel");
const qrImg = document.getElementById("qrImg");
const timerEl = document.getElementById("timer");
const countEl = document.getElementById("count");
const msgEl = document.getElementById("msg");
const rowsEl = document.getElementById("presentRows");
const newBtn = document.getElementById("newBtn");
const fsBtn = document.getElementById("fsBtn");
const qrUrl = panel.dataset.qrUrl;
const statusUrl = panel.dataset.statusUrl;

let remaining = 0;
let timerId = null;

function showError(text) {
  msgEl.textContent = text;
  msgEl.hidden = false;
}

function formatTime(s) {
  return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
}

function renderTimer() {
  if (remaining > 0) {
    timerEl.textContent = "Expires in " + formatTime(remaining);
    timerEl.classList.remove("expired");
    qrImg.style.opacity = 1;
  } else {
    timerEl.textContent = "QR expired. Click New QR.";
    timerEl.classList.add("expired");
    qrImg.style.opacity = 0.2;
  }
}

function renderRows(students) {
  rowsEl.textContent = "";
  if (!students.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 3;
    td.className = "muted";
    td.textContent = "Waiting for students...";
    tr.appendChild(td);
    rowsEl.appendChild(tr);
    return;
  }
  students.forEach(s => {
    const tr = document.createElement("tr");
    [s.id, s.name, s.time].forEach(text => {
      const td = document.createElement("td");
      td.textContent = text;
      tr.appendChild(td);
    });
    rowsEl.appendChild(tr);
  });
}

async function poll() {
  try {
    const res = await fetch(statusUrl);
    const data = await res.json();
    if (!res.ok) return;
    countEl.textContent = "Present: " + data.present + " / " + data.total;
    remaining = data.remaining;       // trust the server's clock
    renderTimer();
    renderRows(data.students);
  } catch (e) { /* try again on the next poll */ }
}

async function newQr() {
  msgEl.hidden = true;
  try {
    const res = await fetch(qrUrl, { method: "POST" });
    const data = await res.json();
    if (!res.ok) { showError(data.error || "Could not create a QR."); return; }
    qrImg.src = data.qr;
    remaining = data.seconds;
    renderTimer();
    poll();
  } catch (e) {
    showError("Server error. Reload the page and log in again if needed.");
  }
}

newBtn.addEventListener("click", newQr);
fsBtn.addEventListener("click", () => {
  const box = document.querySelector(".qr-main");
  if (box.requestFullscreen) box.requestFullscreen();
});

timerId = setInterval(() => { if (remaining > 0) { remaining--; renderTimer(); } }, 1000);
setInterval(poll, 3000);
newQr();
