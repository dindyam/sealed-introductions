let currentMatch = null;

function el(id) { return document.getElementById(id); }

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

async function getJson(path) {
  const response = await fetch(path);
  return response.json();
}

async function postJson(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Sealed-Request": "1" },
    body: JSON.stringify(payload || {})
  });
  const data = await response.json();
  return { status: response.status, data };
}

function renderDesk(desk) {
  const items = [
    ["Wants", desk.wants],
    ["Offers", desk.offers],
    ["Strong matches", desk.strong_matches],
    ["Sealed packets", desk.sealed_packets]
  ];
  el("desk").innerHTML = items.map(function (item) {
    return '<div class="stat"><strong>' + escapeHtml(item[1]) + "</strong>" + escapeHtml(item[0]) + "</div>";
  }).join("");
  el("connector").textContent = desk.connector.detail;
}

function renderMatches(matches) {
  currentMatch = matches[0] || null;
  el("matches").innerHTML = matches.map(function (match, index) {
    const reasons = match.reasons.map(function (reason) { return "<li>" + escapeHtml(reason) + "</li>"; }).join("");
    const missing = match.missing.map(function (item) { return "<li>" + escapeHtml(item) + "</li>"; }).join("");
    return '<article class="match"><div class="score">' + escapeHtml(match.score) + " of 100</div>" +
      "<p><strong>Want,</strong> " + escapeHtml(match.want.summary) + "</p>" +
      "<p><strong>Offer,</strong> " + escapeHtml(match.offer.summary) + "</p>" +
      "<p><strong>Why it fits</strong></p><ul>" + reasons + "</ul>" +
      "<p><strong>Missing proof</strong></p><ul>" + (missing || "<li>none</li>") + "</ul>" +
      '<button type="button" data-room="' + index + '">Open in sealed room</button></article>';
  }).join("");
  document.querySelectorAll("[data-room]").forEach(function (button) {
    button.addEventListener("click", function () {
      currentMatch = matches[Number(button.getAttribute("data-room"))];
      renderRoom();
    });
  });
  renderRoom();
}

function renderRoom() {
  if (!currentMatch) {
    el("room").textContent = "No match yet, add one want and one offer.";
    return;
  }
  el("room").innerHTML =
    "<p><strong>Side one,</strong> " + escapeHtml(currentMatch.want.masked_name) + ", " + escapeHtml(currentMatch.want.masked_contact) + "</p>" +
    "<p>" + escapeHtml(currentMatch.want.summary) + "</p>" +
    "<p><strong>Side two,</strong> " + escapeHtml(currentMatch.offer.masked_name) + ", " + escapeHtml(currentMatch.offer.masked_contact) + "</p>" +
    "<p>" + escapeHtml(currentMatch.offer.summary) + "</p>" +
    "<p><strong>Score,</strong> " + escapeHtml(currentMatch.score) + " of 100</p>";
  el("packetPreview").textContent =
    "Packet preview\nScore, " + currentMatch.score + " of 100\n" +
    "Want, " + currentMatch.want.summary + "\n" +
    "Offer, " + currentMatch.offer.summary + "\n" +
    "Names and contacts stay sealed until consent and terms are complete.";
  updateGate();
}

function updateGate() {
  const ready = el("consentOne").checked && el("consentTwo").checked && el("terms").checked && currentMatch;
  el("filePacket").disabled = !ready;
  el("packetStatus").textContent = ready
    ? "Gate open, packet can be filed."
    : "Reveal stays locked until all three switches are on.";
}

function renderAudit(audit) {
  el("audit").innerHTML = audit.slice().reverse().map(function (item) {
    return "<li>" + escapeHtml(item.event) + ", " + escapeHtml(item.detail) + "</li>";
  }).join("") || "<li>No audit entries yet.</li>";
}

async function refresh() {
  const state = await getJson("/api/state");
  renderDesk(state.desk);
  renderMatches(state.matches);
  renderAudit(state.audit);
}

el("cardForm").addEventListener("submit", async function (event) {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.target).entries());
  await postJson("/api/cards", payload);
  event.target.reset();
  refresh();
});

["consentOne", "consentTwo", "terms"].forEach(function (id) {
  el(id).addEventListener("change", updateGate);
});

el("filePacket").addEventListener("click", async function () {
  if (!currentMatch) return;
  const result = await postJson("/api/packet", {
    want_id: currentMatch.want_id,
    offer_id: currentMatch.offer_id,
    consent_one: el("consentOne").checked,
    consent_two: el("consentTwo").checked,
    terms: el("terms").checked
  });
  if (result.data.ok) {
    el("packetStatus").textContent = result.data.packet.label + ", score " + result.data.packet.score + ".";
    el("packetPreview").textContent = result.data.packet.preview;
  } else {
    el("packetStatus").textContent = result.data.error;
  }
  refresh();
});

el("resetSeed").addEventListener("click", async function () {
  const result = await postJson("/api/reset_seed", {});
  if (!result.data.ok) {
    el("packetStatus").textContent = result.data.error || "Reset is locked in this deployment.";
    return;
  }
  el("consentOne").checked = false;
  el("consentTwo").checked = false;
  el("terms").checked = false;
  refresh();
});

el("sweaterToggle").addEventListener("click", function () {
  document.body.classList.toggle("sweater");
  el("sweaterBanner").hidden = !document.body.classList.contains("sweater");
});

refresh();
