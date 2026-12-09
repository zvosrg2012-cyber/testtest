const BRIDGE_API = "http://127.0.0.1:10809";
const DEFAULT_SUB = "https://vpnkeys.me/sub/happ/for_russia";

const powerBtn = document.getElementById("power-btn");
const statusBadge = document.getElementById("status-badge");
const timerEl = document.getElementById("timer");
const ipDisplay = document.getElementById("ip-display");
const serverSelect = document.getElementById("server-select");
const refreshBtn = document.getElementById("refresh-btn");
const bridgeStatus = document.getElementById("bridge-status");
const subUrlInput = document.getElementById("sub-url");
const saveSettingsBtn = document.getElementById("save-settings-btn");

let timerInterval = null;

async function init() {
  const data = await chrome.storage.local.get(["connected", "connectedSince", "subUrl", "selectedIndex"]);
  subUrlInput.value = data.subUrl || DEFAULT_SUB;

  await loadServers(false, data.selectedIndex || 0);
  updateUI(Boolean(data.connected), data.connectedSince);
  checkIP();
}

async function loadServers(forceRefresh = false, savedIndex = 0) {
  serverSelect.innerHTML = `<option>Загрузка серверов...</option>`;
  try {
    const endpoint = forceRefresh ? `${BRIDGE_API}/refresh` : `${BRIDGE_API}/servers`;
    const res = await fetch(endpoint, {
      method: forceRefresh ? "POST" : "GET",
      headers: { "Content-Type": "application/json" },
      body: forceRefresh ? JSON.stringify({ url: subUrlInput.value.trim() }) : undefined
    });
    const data = await res.json();

    bridgeStatus.textContent = "Ядро Xray активно (готово к работе)";
    bridgeStatus.className = "hint ok";

    serverSelect.innerHTML = "";
    data.servers.forEach((srv, idx) => {
      const opt = document.createElement("option");
      opt.value = idx;
      opt.textContent = srv.name;
      serverSelect.appendChild(opt);
    });

    serverSelect.value = savedIndex < data.servers.length ? savedIndex : 0;
  } catch (e) {
    bridgeStatus.textContent = "Запустите start_vpn.bat из папки bridge!";
    bridgeStatus.className = "hint err";
    serverSelect.innerHTML = `<option>Нет связи с локальным ядром</option>`;
  }
}

function updateUI(connected, connectedSince) {
  if (connected) {
    powerBtn.classList.remove("off");
    powerBtn.classList.add("on");
    statusBadge.textContent = "ПОДКЛЮЧЕНО";
    statusBadge.classList.add("active");
    startTimer(connectedSince || Date.now());
  } else {
    powerBtn.classList.remove("on");
    powerBtn.classList.add("off");
    statusBadge.textContent = "ОТКЛЮЧЕНО";
    statusBadge.classList.remove("active");
    stopTimer();
  }
}

function startTimer(since) {
  stopTimer();
  const tick = () => {
    const diff = Math.max(0, Math.floor((Date.now() - since) / 1000));
    const h = String(Math.floor(diff / 3600)).padStart(2, "0");
    const m = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
    const s = String(diff % 60).padStart(2, "0");
    timerEl.textContent = `${h}:${m}:${s}`;
  };
  tick();
  timerInterval = setInterval(tick, 1000);
}

function stopTimer() {
  if (timerInterval) clearInterval(timerInterval);
  timerEl.textContent = "00:00:00";
}

async function checkIP() {
  ipDisplay.textContent = "IP: обновление...";
  try {
    const res = await fetch("https://api.ipify.org?format=json");
    const data = await res.json();
    ipDisplay.textContent = `IP: ${data.ip}`;
  } catch (_) {
    ipDisplay.textContent = "IP: нет соединения";
  }
}

async function connectSelectedServer() {
  const idx = Number(serverSelect.value) || 0;
  const res = await fetch(`${BRIDGE_API}/connect`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ index: idx, url: subUrlInput.value.trim() })
  });
  if (!res.ok) throw new Error("Bridge connect failed");

  await chrome.runtime.sendMessage({
    action: "ENABLE_PROXY",
    scheme: "socks5",
    host: "127.0.0.1",
    port: 10808
  });
}

powerBtn.addEventListener("click", async () => {
  const { connected } = await chrome.storage.local.get("connected");
  const nextState = !connected;

  if (nextState) {
    try {
      await connectSelectedServer();
      const now = Date.now();
      await chrome.storage.local.set({ connected: true, connectedSince: now });
      updateUI(true, now);
    } catch (e) {
      bridgeStatus.textContent = "Ошибка: запустите start_vpn.bat!";
      bridgeStatus.className = "hint err";
    }
  } else {
    try {
      await fetch(`${BRIDGE_API}/disconnect`, { method: "POST" });
    } catch (_) {}
    await chrome.runtime.sendMessage({ action: "DISABLE_PROXY" });
    await chrome.storage.local.set({ connected: false, connectedSince: null });
    updateUI(false);
  }

  setTimeout(checkIP, 900);
});

serverSelect.addEventListener("change", async () => {
  const idx = Number(serverSelect.value);
  await chrome.storage.local.set({ selectedIndex: idx });
  const { connected } = await chrome.storage.local.get("connected");
  if (connected) {
    await connectSelectedServer();
    setTimeout(checkIP, 900);
  }
});

refreshBtn.addEventListener("click", () => {
  loadServers(true, Number(serverSelect.value) || 0);
});

saveSettingsBtn.addEventListener("click", async () => {
  const url = subUrlInput.value.trim();
  await chrome.storage.local.set({ subUrl: url, selectedIndex: 0 });
  await loadServers(true, 0);
  saveSettingsBtn.textContent = "Обновлено!";
  setTimeout(() => (saveSettingsBtn.textContent = "Обновить источник"), 1200);
});

init();
