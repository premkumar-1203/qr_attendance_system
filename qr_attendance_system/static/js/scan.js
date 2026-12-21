const startBtn = document.getElementById("startBtn");
const resultEl = document.getElementById("result");
const qrFile = document.getElementById("qrFile");
const markUrl = document.currentScript.dataset.markUrl;
let scanner = null;
let busy = false;

function showResult(text, ok) {
  resultEl.textContent = text;
  resultEl.className = "result " + (ok ? "ok" : "bad");
  resultEl.hidden = false;
}

function getLocation() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) { reject(new Error("no geolocation")); return; }
    navigator.geolocation.getCurrentPosition(resolve, reject,
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  });
}

async function submitToken(token) {
  if (busy) return;
  busy = true;
  showResult("Checking your location...", true);
  try {
    const pos = await getLocation();
    const res = await fetch(markUrl, {
      method: "POST",
      body: new URLSearchParams({
        token: token,
        lat: pos.coords.latitude,
        lng: pos.coords.longitude,
        accuracy: pos.coords.accuracy,
      }),
    });
    const data = await res.json();
    showResult(data.message, data.ok);
  } catch (err) {
    if (err && err.code === 1) {
      showResult("Location permission denied. Allow location access and try again.", false);
    } else if (err && err.code) {
      showResult("Could not get your location. Turn on GPS and try again.", false);
    } else {
      showResult("Something went wrong. Please log in again and retry.", false);
    }
  }
  busy = false;
}

async function stopScanner() {
  if (scanner) {
    try { await scanner.stop(); } catch (e) {}
    try { scanner.clear(); } catch (e) {}
    scanner = null;
  }
}

startBtn.addEventListener("click", async () => {
  resultEl.hidden = true;
  await stopScanner();
  scanner = new Html5Qrcode("reader");
  try {
    await scanner.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: { width: 250, height: 250 } },
      async (text) => { await stopScanner(); submitToken(text); },
      () => {}
    );
  } catch (e) {
    showResult("Cannot open the camera. Allow camera access (needs HTTPS or localhost), " +
               "or upload a QR image below.", false);
  }
});

qrFile.addEventListener("change", async () => {
  if (!qrFile.files.length) return;
  await stopScanner();
  const reader = new Html5Qrcode("reader");
  try {
    const text = await reader.scanFile(qrFile.files[0], false);
    submitToken(text);
  } catch (e) {
    showResult("Could not read a QR code from that image.", false);
  }
  try { reader.clear(); } catch (e) {}
  qrFile.value = "";
});
