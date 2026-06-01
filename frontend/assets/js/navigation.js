const canvas = document.getElementById("visionCanvas");
const ctx = canvas.getContext("2d");
const video = document.getElementById("cameraVideo");
const startButton = document.getElementById("startButton");
const stopButton = document.getElementById("stopButton");
const cameraButton = document.getElementById("cameraButton");
const sosButton = document.getElementById("sosButton");
const closeSos = document.getElementById("closeSos");
const sosDialog = document.getElementById("sosDialog");
const languageSelect = document.getElementById("languageSelect");
const scenarioSelect = document.getElementById("scenarioSelect");
const instructionText = document.getElementById("instructionText");
const explanationText = document.getElementById("explanationText");
const objectList = document.getElementById("objectList");
const directionMeter = document.getElementById("directionMeter");
const navigationStatus = document.getElementById("navigationStatus");
const fpsBadge = document.getElementById("fpsBadge");
const stageCaption = document.getElementById("stageCaption");

let running = false;
let useCamera = false;
let stream = null;
let rafId = 0;
let frame = 0;
let lastFrameTime = performance.now();
let lastSpeakKey = "";
let lastSpeakAt = 0;
let socket = null;
let backendMode = false;
let backendImage = new Image();
let ttsAudio = null;
let backendTtsUnavailable = false;
const speechRepeatMs = 3000;

let availableVoices = [];

function loadVoices() {
  availableVoices = speechSynthesis.getVoices();
  console.log("Loaded Voices:", availableVoices);
}

// Chrome fix for loading voices
speechSynthesis.onvoiceschanged = loadVoices;
loadVoices();

const labels = {
  en: {
    person: "Person",
    chair: "Chair",
    bag: "Bag",
    door: "Door",
    stairs: "Stairs",
    path: "Safe path",
    path_opening: "Safe path",
    obstacle: "Obstacle",
    traffic_signal: "Traffic signal",
    zebra_crossing: "Crosswalk",
    wall: "Wall",
    pole: "Pole",
    car: "Car",
    bus: "Bus",
    bike: "Bike",
    bench: "Bench",
  },
  hi: {
    person: "\u0935\u094d\u092f\u0915\u094d\u0924\u093f",
    chair: "\u0915\u0941\u0930\u094d\u0938\u0940",
    bag: "\u092c\u0948\u0917",
    door: "\u0926\u0930\u0935\u093e\u091c\u093e",
    stairs: "\u0938\u0940\u0922\u093c\u093f\u092f\u093e\u0902",
    path: "\u0938\u0941\u0930\u0915\u094d\u0937\u093f\u0924 \u0930\u093e\u0938\u094d\u0924\u093e",
    path_opening: "\u0938\u0941\u0930\u0915\u094d\u0937\u093f\u0924 \u0930\u093e\u0938\u094d\u0924\u093e",
    obstacle: "\u0930\u0941\u0915\u093e\u0935\u091f",
    traffic_signal: "\u091f\u094d\u0930\u0948\u092b\u093f\u0915 \u0938\u093f\u0917\u094d\u0928\u0932",
    zebra_crossing: "\u091c\u0947\u092c\u094d\u0930\u093e \u0915\u094d\u0930\u0949\u0938\u093f\u0902\u0917",
    wall: "\u0926\u0940\u0935\u093e\u0930",
    pole: "\u0916\u0902\u092d\u093e",
    car: "\u0915\u093e\u0930",
    bus: "\u092c\u0938",
    bike: "\u092c\u093e\u0907\u0915",
    bench: "\u092c\u0947\u0902\u091a",
  },
};

const scenarios = {
  person: [{ label: "person", x: 0.42, y: 0.27, w: 0.18, h: 0.58, confidence: 0.91 }],
  "chair-left": [{ label: "chair", x: 0.08, y: 0.48, w: 0.22, h: 0.34, confidence: 0.86 }],
  "bag-right": [{ label: "bag", x: 0.72, y: 0.58, w: 0.18, h: 0.24, confidence: 0.83 }],
  "door-right": [{ label: "door", x: 0.72, y: 0.18, w: 0.22, h: 0.66, confidence: 0.88 }],
  stairs: [{ label: "stairs", x: 0.34, y: 0.42, w: 0.32, h: 0.36, confidence: 0.9 }],
  clear: [{ label: "path", x: 0.36, y: 0.38, w: 0.28, h: 0.52, confidence: 0.94 }],
};

const autoOrder = ["person", "chair-left", "bag-right", "door-right", "stairs", "clear"];

function text(en, hi) {
  if (languageSelect.value === "hi") return hi;
  if (languageSelect.value === "both") return `${en} ${hi}`;
  return en;
}

let currentUtterance = null;

function findVoice(languageCode) {
  if (languageCode === "hi-IN") {
    return (
      availableVoices.find((voice) => voice.lang === "hi-IN") ||
      availableVoices.find((voice) => voice.lang.includes("hi")) ||
      availableVoices.find((voice) => voice.name.toLowerCase().includes("hindi"))
    );
  }

  return (
    availableVoices.find((voice) => voice.lang === "en-IN") ||
    availableVoices.find((voice) => voice.lang === "en-US") ||
    availableVoices.find((voice) => voice.lang.includes("en"))
  );
}

function createUtterance(message, languageCode) {
  const utterance = new SpeechSynthesisUtterance(message);
  utterance.lang = languageCode;
  utterance.rate = 1.25;
  utterance.pitch = 1;
  utterance.volume = 1;
  const selectedVoice = findVoice(languageCode);
  if (selectedVoice) utterance.voice = selectedVoice;
  return utterance;
}

function containsHindi(message) {
  return /[\u0900-\u097F]/.test(message);
}

function romanizeHindi(message) {
  const phrases = [
    ["कृपया", "kripya"],
    ["सुरक्षित", "surakshit"],
    ["सावधानी", "saavdhaani"],
    ["रास्ते", "raaste"],
    ["रास्ता", "raasta"],
    ["आगे", "aage"],
    ["बढ़", "badh"],
    ["बढ़ें", "badhein"],
    ["बढ़ सकते हैं", "badh sakte hain"],
    ["रुकें", "rukein"],
    ["बंद", "band"],
    ["थोड़ा", "thoda"],
    ["बाएं", "baayein"],
    ["दाएं", "daayein"],
    ["तरफ", "taraf"],
    ["व्यक्ति", "vyakti"],
    ["कुर्सी", "kursi"],
    ["बैग", "bag"],
    ["दरवाजा", "darwaza"],
    ["सीढ़ियां", "seedhiyan"],
    ["रुकावट", "rukawat"],
    ["सामने", "saamne"],
    ["मिला", "mila"],
    ["पास", "paas"],
    ["जगह", "jagah"],
    ["है", "hai"],
    ["हैं", "hain"],
    ["आप", "aap"],
    ["से", "se"],
    ["में", "mein"],
    ["का", "ka"],
    ["की", "ki"],
    ["के", "ke"],
    ["को", "ko"],
    ["लिए", "liye"],
    ["और", "aur"],
  ];
  return phrases.reduce((textValue, [hindi, roman]) => textValue.split(hindi).join(roman), message);
}

function speakRomanHindi(message) {
  if (!window.speechSynthesis || !message) return;
  const utterance = createUtterance(romanizeHindi(message), "en-IN");
  currentUtterance = utterance;
  speechSynthesis.speak(utterance);
}

async function playBackendTts(message, language = "hi", fallback = null) {
  if (!message) return;
  if (backendTtsUnavailable) {
    if (fallback) fallback();
    return;
  }
  try {
    if (ttsAudio) {
      ttsAudio.pause();
      URL.revokeObjectURL(ttsAudio.src);
    }

    const response = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: message, language }),
    });
    if (!response.ok) throw new Error("TTS request failed");

    const blob = await response.blob();
    ttsAudio = new Audio(URL.createObjectURL(blob));
    await ttsAudio.play();
  } catch (error) {
    backendTtsUnavailable = true;
    console.warn("Hindi TTS fallback failed. Install gTTS and keep internet connected.", error);
    stageCaption.textContent = "Hindi voice unavailable. Using Roman Hindi fallback.";
    if (fallback) fallback();
  }
}

function speak(message, key, force = false) {
  if (!message) return;

  const now = performance.now();
  const speakKey = key || message;
  if (!force && speakKey === lastSpeakKey && now - lastSpeakAt < speechRepeatMs) return;

  if (!window.speechSynthesis) {
    if (containsHindi(message)) playBackendTts(message.replace(/[^\u0900-\u097F\s।,]/g, "").trim(), "hi");
    return;
  }

  // stop old speech instantly
  speechSynthesis.cancel();
  lastSpeakKey = speakKey;
  lastSpeakAt = now;

  const isHindi = languageSelect.value === "hi";

  if (languageSelect.value === "both") {
    const hindiStart = message.search(/[\u0900-\u097F]/);
    if (hindiStart > 0) {
      const englishMessage = message.slice(0, hindiStart).trim();
      const hindiMessage = message.slice(hindiStart).trim();
      const englishUtterance = createUtterance(englishMessage, "en-IN");
      const hindiVoice = findVoice("hi-IN");
      englishUtterance.onend = () => {
        if (hindiVoice) {
          speechSynthesis.speak(createUtterance(hindiMessage, "hi-IN"));
        } else {
          speakRomanHindi(hindiMessage);
        }
      };
      currentUtterance = englishUtterance;
      speechSynthesis.speak(englishUtterance);
      return;
    }
  }

  // English -> Hindi translations
  const hindiMap = {
    "Move left": "बाईं ओर जाएं",
    "Move right": "दाईं ओर जाएं",
    "Go forward": "सीधे आगे बढ़ें",
    "Stop": "रुक जाइए",
    "Obstacle ahead": "आगे बाधा है",
    "Path blocked": "रास्ता बंद है",
    "Safe path ahead": "रास्ता साफ है, आगे बढ़ें",
    "Person detected ahead": "आगे व्यक्ति है",
    "Move slightly left": "थोड़ा बाईं ओर जाएं",
    "Move slightly right": "थोड़ा दाईं ओर जाएं",
    "Person detected ahead. Stop, the path is blocked.":
      "आगे व्यक्ति है। रुक जाइए, रास्ता बंद है।"
  };

  // If Hindi selected → translate
  let finalMessage = message;

  if (false && isHindi && hindiMap[message]) {
    finalMessage = hindiMap[message];
  }

  const utterance = createUtterance(finalMessage, isHindi ? "hi-IN" : "en-IN");

  if (isHindi && containsHindi(finalMessage) && !findVoice("hi-IN")) {
    speakRomanHindi(finalMessage);
    return;
  }

  currentUtterance = utterance;
  speechSynthesis.speak(utterance);
}
function currentDetections() {
  if (scenarioSelect.value !== "auto") return scenarios[scenarioSelect.value] || [];
  const index = Math.floor(frame / 190) % autoOrder.length;
  const base = scenarios[autoOrder[index]];
  return base.map((item, itemIndex) => {
    const sway = Math.sin(frame / 34 + itemIndex) * 0.018;
    return { ...item, x: Math.max(0.04, Math.min(0.84, item.x + sway)) };
  });
}

function zoneOf(item) {
  if (item.zone) return item.zone;
  const center = item.x + item.w / 2;
  if (center < 0.34) return "left";
  if (center > 0.66) return "right";
  return "center";
}

function labelOf(label) {
  if (languageSelect.value === "both") {
    const english = labels.en[label] || labels.en.obstacle;
    const hindi = labels.hi[label] || labels.hi.obstacle;
    return `${english} / ${hindi}`;
  }
  return labels[languageSelect.value][label] || labels[languageSelect.value].obstacle;
}

function analyze(detections) {
  const blockers = detections.filter((item) => !["door", "path", "path_opening"].includes(item.label));
  const blocked = { left: false, center: false, right: false };
  blockers.forEach((item) => {
    blocked[zoneOf(item)] = true;
  });

  const priority = blockers[0] || detections[0] || null;
  if (!priority || ["path", "path_opening"].includes(priority.label)) {
    return {
      direction: "forward",
      severity: "safe",
      key: "forward-clear",
      instruction: text("Safe path ahead. You can continue forward.", "\u0906\u0917\u0947 \u0930\u093e\u0938\u094d\u0924\u093e \u0938\u0941\u0930\u0915\u094d\u0937\u093f\u0924 \u0939\u0948\u0964 \u0906\u092a \u0906\u0917\u0947 \u092c\u0922\u093c \u0938\u0915\u0924\u0947 \u0939\u0948\u0902\u0964"),
      reason: text("The center walking zone is clear.", "\u092c\u0940\u091a \u0915\u093e \u0930\u093e\u0938\u094d\u0924\u093e \u0938\u093e\u092b \u0939\u0948\u0964"),
    };
  }

  if (priority.label === "door") {
    const side = zoneOf(priority) === "right" ? text("right", "\u0926\u093e\u090f\u0902") : text("left", "\u092c\u093e\u090f\u0902");
    return {
      direction: "caution",
      severity: "safe",
      key: `door-${zoneOf(priority)}`,
      instruction: text(`Door detected on your ${side}. Continue carefully.`, `\u0906\u092a\u0915\u0947 ${side} \u0926\u0930\u0935\u093e\u091c\u093e \u092e\u093f\u0932\u093e \u0939\u0948\u0964 \u0938\u093e\u0935\u0927\u093e\u0928\u0940 \u0938\u0947 \u0906\u0917\u0947 \u092c\u0922\u093c\u0947\u0902\u0964`),
      reason: text("A doorway is visible and can be used as a navigation landmark.", "\u0926\u0930\u0935\u093e\u091c\u093e \u0930\u093e\u0938\u094d\u0924\u0947 \u0915\u0940 \u092a\u0939\u091a\u093e\u0928 \u0915\u0947 \u0932\u093f\u090f \u0909\u092a\u092f\u094b\u0917\u0940 \u0938\u0902\u0915\u0947\u0924 \u0939\u0948\u0964"),
    };
  }

  const label = labelOf(priority.label);
  if (blocked.center && (priority.y + priority.h > 0.72 || priority.label === "stairs")) {
    return {
      direction: "stop",
      severity: "critical",
      key: `stop-${priority.label}-${zoneOf(priority)}`,
      instruction: text(`${label} detected ahead. Stop, the path is blocked.`, `\u0906\u0917\u0947 ${label} \u0939\u0948\u0964 \u0930\u0941\u0915\u0947\u0902, \u0930\u093e\u0938\u094d\u0924\u093e \u092c\u0902\u0926 \u0939\u0948\u0964`),
      reason: text("The obstacle is close to the center walking zone.", "\u0930\u0941\u0915\u093e\u0935\u091f \u092c\u0940\u091a \u0915\u0947 \u0930\u093e\u0938\u094d\u0924\u0947 \u0915\u0947 \u092c\u0939\u0941\u0924 \u092a\u093e\u0938 \u0939\u0948\u0964"),
    };
  }

  if (blocked.left && !blocked.center) {
    return {
      direction: "right",
      severity: "warning",
      key: `right-${priority.label}`,
      instruction: text(`${label} detected on the left. Please move right carefully.`, `${label} \u092c\u093e\u0908\u0902 \u0924\u0930\u092b \u0939\u0948\u0964 \u0915\u0943\u092a\u092f\u093e \u0938\u093e\u0935\u0927\u093e\u0928\u0940 \u0938\u0947 \u0926\u093e\u090f\u0902 \u091c\u093e\u090f\u0902\u0964`),
      reason: text("The left side is blocked while the center and right side are open.", "\u092c\u093e\u0908\u0902 \u0924\u0930\u092b \u0930\u093e\u0938\u094d\u0924\u093e \u092c\u0902\u0926 \u0939\u0948, \u092c\u0940\u091a \u0914\u0930 \u0926\u093e\u0908\u0902 \u0924\u0930\u092b \u091c\u0917\u0939 \u0939\u0948\u0964"),
    };
  }

  if (blocked.right && !blocked.center) {
    return {
      direction: "left",
      severity: "warning",
      key: `left-${priority.label}`,
      instruction: text(`${label} detected on the right. Please move slightly left.`, `${label} \u0926\u093e\u0908\u0902 \u0924\u0930\u092b \u0939\u0948\u0964 \u0915\u0943\u092a\u092f\u093e \u0925\u094b\u0921\u093c\u093e \u092c\u093e\u090f\u0902 \u091c\u093e\u090f\u0902\u0964`),
      reason: text("The right side is blocked while the left side is safer.", "\u0926\u093e\u0908\u0902 \u0924\u0930\u092b \u0930\u0941\u0915\u093e\u0935\u091f \u0939\u0948, \u092c\u093e\u0908\u0902 \u0924\u0930\u092b \u0930\u093e\u0938\u094d\u0924\u093e \u0938\u0941\u0930\u0915\u094d\u0937\u093f\u0924 \u0939\u0948\u0964"),
    };
  }

  return {
    direction: "left",
    severity: "warning",
    key: `left-center-${priority.label}`,
    instruction: text(`${label} detected ahead. Please move slightly left for a safer path.`, `\u0906\u0917\u0947 ${label} \u0939\u0948\u0964 \u0938\u0941\u0930\u0915\u094d\u0937\u093f\u0924 \u0930\u093e\u0938\u094d\u0924\u0947 \u0915\u0947 \u0932\u093f\u090f \u0925\u094b\u0921\u093c\u093e \u092c\u093e\u090f\u0902 \u091c\u093e\u090f\u0902\u0964`),
    reason: text("The object is in the center zone, and the left side has more clearance.", "\u0935\u0938\u094d\u0924\u0941 \u092c\u0940\u091a \u092e\u0947\u0902 \u0939\u0948, \u092c\u093e\u0908\u0902 \u0924\u0930\u092b \u091c\u094d\u092f\u093e\u0926\u093e \u091c\u0917\u0939 \u0939\u0948\u0964"),
  };
}

function drawScene(detections, decision) {
  const width = canvas.width;
  const height = canvas.height;
  ctx.clearRect(0, 0, width, height);

  if (backendMode && backendImage.complete && backendImage.naturalWidth > 0) {
    ctx.drawImage(backendImage, 0, 0, width, height);
  } else if (useCamera && video.readyState >= 2) {
    ctx.drawImage(video, 0, 0, width, height);
    drawZones(width, height, decision);
    detections.forEach((item) => drawDetection(item, width, height));
  } else {
    const gradient = ctx.createLinearGradient(0, 0, width, height);
    gradient.addColorStop(0, "#141a1f");
    gradient.addColorStop(0.55, "#26333b");
    gradient.addColorStop(1, "#17201d");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);
    drawDemoWalkway(width, height);
    drawZones(width, height, decision);
    detections.forEach((item) => drawDetection(item, width, height));
  }
}

function drawDemoWalkway(width, height) {
  ctx.fillStyle = "rgba(255,255,255,0.05)";
  ctx.beginPath();
  ctx.moveTo(width * 0.38, height);
  ctx.lineTo(width * 0.47, height * 0.42);
  ctx.lineTo(width * 0.53, height * 0.42);
  ctx.lineTo(width * 0.66, height);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "rgba(255,255,255,0.12)";
  ctx.lineWidth = 3;
  for (let i = 0; i < 8; i += 1) {
    const y = height * (0.48 + i * 0.065);
    ctx.beginPath();
    ctx.moveTo(width * (0.44 - i * 0.012), y);
    ctx.lineTo(width * (0.56 + i * 0.012), y);
    ctx.stroke();
  }
}

function drawZones(width, height, decision) {
  ctx.strokeStyle = "rgba(255,255,255,0.2)";
  ctx.lineWidth = 2;
  ctx.setLineDash([8, 10]);
  ctx.beginPath();
  ctx.moveTo(width * 0.34, 0);
  ctx.lineTo(width * 0.34, height);
  ctx.moveTo(width * 0.66, 0);
  ctx.lineTo(width * 0.66, height);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = decision.severity === "safe" ? "rgba(57, 255, 120, 0.24)" : "rgba(255, 70, 70, 0.24)";
  ctx.fillRect(width * 0.34, height * 0.56, width * 0.32, height * 0.44);
}

function drawDetection(item, width, height) {
  const x = item.x * width;
  const y = item.y * height;
  const w = item.w * width;
  const h = item.h * height;
  const color = ["path", "path_opening", "door"].includes(item.label) ? "#39ff78" : item.label === "stairs" ? "#ff6677" : "#f09b50";
  const label = labelOf(item.label);
  ctx.strokeStyle = color;
  ctx.lineWidth = 4;
  ctx.strokeRect(x, y, w, h);
  ctx.fillStyle = color;
  ctx.fillRect(x, Math.max(0, y - 34), Math.max(150, label.length * 12), 34);
  ctx.fillStyle = "#071013";
  ctx.font = "700 18px system-ui";
  ctx.fillText(`${label} ${Math.round(item.confidence * 100)}%`, x + 10, Math.max(24, y - 11));
}

function backendDetectionsToLocal(detections, width, height) {
  return detections.map((item) => {
    const [x1, y1, x2, y2] = item.bbox;
    return {
      label: item.label,
      confidence: item.confidence,
      zone: item.zone,
      x: x1 / width,
      y: y1 / height,
      w: (x2 - x1) / width,
      h: (y2 - y1) / height,
    };
  });
}

function renderDecision(detections, decision, fps, shouldSpeak = true) {
  instructionText.textContent = decision.instruction;
  explanationText.textContent = decision.reason || "Navigation guidance updated.";
  fpsBadge.textContent = `${Math.round(fps)} FPS`;
  navigationStatus.innerHTML = `<span class="pulse-dot"></span>${running ? (backendMode ? "Backend Live" : "Demo Active") : "Paused"}`;
  directionMeter.querySelector("strong").textContent = String(decision.direction || "ready").toUpperCase();
  directionMeter.dataset.direction = decision.direction || "ready";

  objectList.innerHTML = "";
  if (!detections.length) {
    objectList.innerHTML = "<li>No objects detected.</li>";
  } else {
    detections.forEach((item) => {
      const li = document.createElement("li");
      li.className = "object-row";
      li.innerHTML = `<strong>${labelOf(item.label)}</strong><span>${zoneOf(item)} - ${Math.round(item.confidence * 100)}%</span>`;
      objectList.appendChild(li);
    });
  }

  if (running && shouldSpeak) {
    speak(decision.instruction, decision.key || `${decision.direction}-${decision.instruction}`);
  }
}

function loop(now) {
  if (!running || backendMode) return;
  frame += 1;
  const fps = 1000 / Math.max(16, now - lastFrameTime);
  lastFrameTime = now;
  const detections = currentDetections();
  const decision = analyze(detections);
  drawScene(detections, decision);
  renderDecision(detections, decision, fps);
  if (frame % 60 === 0) {
    NavAssistStore.add({
      type: "guidance",
      instruction: decision.instruction,
      severity: decision.severity,
      direction: decision.direction,
      objects: detections.map((item) => item.label),
    });
  }
  rafId = requestAnimationFrame(loop);
}

function backendUrl() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/navigation`;
}

function sendBackendConfig() {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  socket.send(JSON.stringify({
    type: "config",
    payload: {
      language: languageSelect.value,
      demo_scenario: scenarioSelect.value,
      battery_saver_mode: document.getElementById("batteryToggle").checked,
      voice_only_mode: document.getElementById("voiceOnlyToggle").checked,
      high_contrast_mode: document.getElementById("contrastToggle").checked,
      large_font_mode: document.getElementById("largeTextToggle").checked,
    },
  }));
}

function connectBackend() {
  if (window.location.protocol === "file:") return false;
  socket = new WebSocket(backendUrl());
  socket.onopen = () => {
    backendMode = true;
    stageCaption.textContent = "Backend AI stream active";
    sendBackendConfig();
  };
  socket.onmessage = (event) => {
    const payload = JSON.parse(event.data);
    if (payload.type !== "navigation_frame") return;
    const framePayload = payload.frame;
    const decision = payload.guidance;
    const detections = backendDetectionsToLocal(framePayload.detections || [], framePayload.width || 1280, framePayload.height || 720);
    backendImage.onload = () => drawScene(detections, decision);
    if (framePayload.image) backendImage.src = framePayload.image;
    renderDecision(detections, decision, framePayload.fps || 0, true);
  };
  socket.onerror = () => fallbackToDemo();
  socket.onclose = () => {
    if (running) fallbackToDemo();
  };
  return true;
}

function fallbackToDemo() {
  backendMode = false;
  if (socket) socket.close();
  socket = null;
  stageCaption.textContent = "Demo vision mode";
  lastFrameTime = performance.now();
  rafId = requestAnimationFrame(loop);
}

async function enableCamera() {
  if (stream) {
    stream.getTracks().forEach((track) => track.stop());
    stream = null;
    useCamera = false;
    video.srcObject = null;
    stageCaption.textContent = backendMode ? "Backend AI stream active" : "Demo vision mode";
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
    video.srcObject = stream;
    useCamera = true;
    stageCaption.textContent = "Camera preview with AI overlay";
  } catch (error) {
    stageCaption.textContent = backendMode ? "Backend AI stream active" : "Camera unavailable. Demo vision mode active.";
    useCamera = false;
  }
}

startButton.addEventListener("click", () => {
  if (running) return;
  running = true;
  lastFrameTime = performance.now();
  navigationStatus.innerHTML = '<span class="pulse-dot"></span>Starting';
  const attemptedBackend = connectBackend();
  if (!attemptedBackend) fallbackToDemo();
});

stopButton.addEventListener("click", () => {
  running = false;
  backendMode = false;
  cancelAnimationFrame(rafId);
  if (socket) socket.close();
  socket = null;
  window.speechSynthesis?.cancel();
  if (ttsAudio) ttsAudio.pause();
  navigationStatus.innerHTML = '<span class="pulse-dot"></span>Paused';
});

cameraButton.addEventListener("click", enableCamera);

sosButton.addEventListener("click", async () => {
  const fallbackMessage = text(
    "Emergency alert activated. Please stay calm. Help notification has been saved.",
    "\u0906\u092a\u093e\u0924\u0915\u093e\u0932\u0940\u0928 \u0905\u0932\u0930\u094d\u091f \u0938\u0915\u094d\u0930\u093f\u092f \u0939\u094b \u0917\u092f\u093e \u0939\u0948\u0964 \u0915\u0943\u092a\u092f\u093e \u0936\u093e\u0902\u0924 \u0930\u0939\u0947\u0902\u0964 \u0938\u0939\u093e\u092f\u0924\u093e \u0938\u0942\u091a\u0928\u093e \u0938\u0947\u0935 \u0915\u0930 \u0926\u0940 \u0917\u0908 \u0939\u0948\u0964",
  );
  let message = fallbackMessage;
  try {
    const response = await fetch("/api/sos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language: languageSelect.value, note: "SOS button pressed from frontend" }),
    });
    if (response.ok) {
      const data = await response.json();
      message = data.decision.instruction;
    }
  } catch (error) {
    NavAssistStore.add({ type: "emergency", severity: "critical", instruction: fallbackMessage, objects: [] });
  }
  instructionText.textContent = message;
  explanationText.textContent = text("SOS was manually triggered.", "SOS \u092e\u0948\u0928\u094d\u092f\u0941\u0905\u0932\u0940 \u091a\u093e\u0932\u0942 \u0915\u093f\u092f\u093e \u0917\u092f\u093e\u0964");
  speak(message, `sos-${Date.now()}`, true);
  if (typeof sosDialog.showModal === "function") sosDialog.showModal();
});

closeSos.addEventListener("click", () => sosDialog.close());
languageSelect.addEventListener("change", () => {
  lastSpeakKey = "";
  sendBackendConfig();
});
scenarioSelect.addEventListener("change", () => {
  lastSpeakKey = "";
  sendBackendConfig();
});

document.getElementById("largeTextToggle").addEventListener("change", (event) => {
  document.body.classList.toggle("large-text", event.target.checked);
  sendBackendConfig();
});
document.getElementById("contrastToggle").addEventListener("change", (event) => {
  document.body.classList.toggle("high-contrast", event.target.checked);
  sendBackendConfig();
});
document.getElementById("voiceOnlyToggle").addEventListener("change", (event) => {
  document.body.classList.toggle("voice-only", event.target.checked);
  sendBackendConfig();
});
document.getElementById("batteryToggle").addEventListener("change", (event) => {
  if (event.target.checked && !backendMode) scenarioSelect.value = "clear";
  sendBackendConfig();
});

drawScene([], { severity: "safe" });
