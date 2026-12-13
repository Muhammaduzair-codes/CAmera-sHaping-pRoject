const videoElement = document.getElementById('input-video');
const canvasElement = document.getElementById('output-canvas');
const canvasCtx = canvasElement.getContext('2d');

let currentMode = 1;
let thermalMode = false;
let show3DPrism = false; // Start in 2D mode by default!
let showNumbers = true;
let frameCount = 0;
let lastFpsTime = performance.now();
let fps = 60;

// Gesture state variables
let snapPinched = false;
let lastSnapTime = 0;
let clapContact = false;
let lastClapTime = 0;
let waveHistory = [];
let lastWaveTime = 0;
let notificationMsg = "";
let notificationTime = 0;

// Shape detection & smoothing state
let activeShapeType = "quad";
let prevShapeType = "quad";
let lastShapeNotifyTime = 0;
let prevCircle = null;
let prevHeart = null;
let frozenShapes = [];
let latestRenderableShape = null;

// UI Elements
const fpsEl = document.getElementById('fps-counter');
const handsCountEl = document.getElementById('hands-count');
const shapeNameEl = document.getElementById('shape-name');
const modeNameEl = document.getElementById('mode-name');
const modeBtns = document.querySelectorAll('.btn-group button[data-mode]');
const btn3D = document.getElementById('btn-3d');
const thermalBtn = document.getElementById('btn-thermal');
const freezeBtn = document.getElementById('btn-freeze');
const clearBtn = document.getElementById('btn-clear');
const snapshotBtn = document.getElementById('btn-snapshot');
const guideBtn = document.getElementById('btn-guide');
const closeGuideBtn = document.getElementById('btn-close-guide');
const guidePanel = document.getElementById('guide-panel');
const cameraStatusEl = document.getElementById('camera-status');
const cameraStatusTextEl = document.getElementById('camera-status-text');

const modeNames = {
  1: "1: STRIPES",
  2: "2: HALFTONE",
  3: "3: NEON GLOW",
  4: "4: THERMAL WARP"
};

// Mode buttons event listeners
modeBtns.forEach(btn => {
  btn.addEventListener('click', () => {
    modeBtns.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentMode = parseInt(btn.dataset.mode);
    modeNameEl.textContent = modeNames[currentMode];
  });
});

thermalBtn.addEventListener('click', () => {
  thermalMode = !thermalMode;
  thermalBtn.classList.toggle('active-thermal', thermalMode);
});

if (btn3D) {
  btn3D.addEventListener('click', () => {
    show3DPrism = !show3DPrism;
    btn3D.classList.toggle('active', show3DPrism);
  });
}

if (freezeBtn) {
  freezeBtn.addEventListener('click', () => {
    if (latestRenderableShape) {
      frozenShapes.push({
        ...latestRenderableShape,
        points: latestRenderableShape.points.map(p => ({ x: p.x, y: p.y })),
        anchors: latestRenderableShape.anchors ? latestRenderableShape.anchors.map(p => ({ x: p.x, y: p.y })) : [],
        is3D: show3DPrism,
        mode: currentMode
      });
    }
  });
}

if (clearBtn) {
  clearBtn.addEventListener('click', () => {
    frozenShapes = [];
  });
}

snapshotBtn.addEventListener('click', () => {
  const link = document.createElement('a');
  link.download = `cyber_ar_${Date.now()}.png`;
  link.href = canvasElement.toDataURL();
  link.click();
});

function toggleGuidePanel() {
  if (!guidePanel) return;
  const isHidden = guidePanel.classList.toggle('hidden');
  if (guideBtn) guideBtn.classList.toggle('active', !isHidden);
}

if (guideBtn) guideBtn.addEventListener('click', toggleGuidePanel);
if (closeGuideBtn) closeGuideBtn.addEventListener('click', toggleGuidePanel);

// Keypress controls
window.addEventListener('keydown', (e) => {
  if (e.key >= '1' && e.key <= '4') {
    const btn = document.querySelector(`button[data-mode="${e.key}"]`);
    if (btn) btn.click();
  } else if (e.key.toLowerCase() === 'f') {
    thermalBtn.click();
  } else if (e.key.toLowerCase() === 's') {
    snapshotBtn.click();
  } else if (e.key.toLowerCase() === 'b') {
    if (btn3D) btn3D.click();
    else show3DPrism = !show3DPrism;
  } else if (e.key === ' ' || e.key.toLowerCase() === 'r') {
    e.preventDefault();
    if (freezeBtn) freezeBtn.click();
  } else if (e.key.toLowerCase() === 'c') {
    if (clearBtn) clearBtn.click();
  } else if (e.key === '?' || e.key === '/') {
    toggleGuidePanel();
  }
});

// Draw Dashed Line helper
function drawDashedLine(ctx, p1, p2) {
  ctx.save();
  ctx.setLineDash([8, 6]);
  ctx.strokeStyle = "rgba(240, 240, 240, 0.7)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(p1.x, p1.y);
  ctx.lineTo(p2.x, p2.y);
  ctx.stroke();
  ctx.restore();
}

// Draw Target Brackets & Sleek Low-Opacity Translucent Coordinates
function drawTargetBrackets(ctx, x, y, size = 8) {
  ctx.save();
  ctx.strokeStyle = "#00f3ff";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  // Small corner brackets
  ctx.moveTo(x - size, y - size / 2); ctx.lineTo(x - size, y - size); ctx.lineTo(x - size / 2, y - size);
  ctx.moveTo(x + size / 2, y - size); ctx.lineTo(x + size, y - size); ctx.lineTo(x + size, y - size / 2);
  ctx.moveTo(x - size, y + size / 2); ctx.lineTo(x - size, y + size); ctx.lineTo(x - size / 2, y + size);
  ctx.moveTo(x + size / 2, y + size); ctx.lineTo(x + size, y + size); ctx.lineTo(x + size, y + size / 2);
  ctx.stroke();

  // Small size, short length, low-opacity translucent coordinates
  if (showNumbers) {
    ctx.globalAlpha = 0.35; // Reduced opacity
    ctx.fillStyle = "#e0f7fc";
    ctx.font = "9px 'Share Tech Mono', monospace"; // Small font size
    const shortText = `${Math.floor(x / 10)},${Math.floor(y / 10)}`; // Short length
    ctx.fillText(shortText, x + 6, y - 4);
  }
  ctx.restore();
}

// Render Pattern Canvas
function createPatternCanvas(mode, width, height, timeFrame) {
  const pCanvas = document.createElement('canvas');
  pCanvas.width = width;
  pCanvas.height = height;
  const pCtx = pCanvas.getContext('2d');

  if (mode === 1) {
    // Stripes
    const stripeW = 25;
    const offset = (timeFrame * 4) % (stripeW * 2);
    for (let x = -height; x < width + height; x += stripeW * 2) {
      pCtx.fillStyle = '#00f3ff';
      pCtx.beginPath();
      pCtx.moveTo(x + offset, 0);
      pCtx.lineTo(x + stripeW + offset, 0);
      pCtx.lineTo(x + stripeW - height + offset, height);
      pCtx.lineTo(x - height + offset, height);
      pCtx.closePath();
      pCtx.fill();
    }
  } else if (mode === 2) {
    // Halftone Polka Dots
    pCtx.fillStyle = "#120826";
    pCtx.fillRect(0, 0, width, height);
    const spacing = 24;
    const radius = 8 + Math.sin(timeFrame * 0.1) * 3;
    for (let y = spacing / 2; y < height; y += spacing) {
      for (let x = spacing / 2; x < width; x += spacing) {
        pCtx.fillStyle = `hsl(${(x + y + timeFrame * 5) % 360}, 100%, 65%)`;
        pCtx.beginPath();
        pCtx.arc(x, y, radius, 0, Math.PI * 2);
        pCtx.fill();
      }
    }
  } else if (mode === 3) {
    // Neon Gradient
    const grad = pCtx.createLinearGradient(0, 0, width, height);
    grad.addColorStop(0, '#ff007f');
    grad.addColorStop(0.5, '#7000ff');
    grad.addColorStop(1, '#00f3ff');
    pCtx.fillStyle = grad;
    pCtx.fillRect(0, 0, width, height);
  } else if (mode === 4) {
    pCtx.fillStyle = '#ff0055';
    pCtx.fillRect(0, 0, width, height);
  }
  return pCanvas;
}

// Detect Hand Gestures (Snap, Clap, Wave)
function detectGestures(hands, w, h) {
  const now = performance.now();
  if (!hands || hands.length === 0) {
    snapPinched = false;
    clapContact = false;
    return;
  }

  // 1. SNAP GESTURE (Finger Snap)
  if (now - lastSnapTime > 600) {
    hands.forEach(hand => {
      const wrist = hand[0];
      const thumbTip = hand[4];
      const indexTip = hand[8];
      const middleTip = hand[12];
      const middleMcp = hand[9];

      const hSize = Math.hypot((wrist.x - middleMcp.x) * w, (wrist.y - middleMcp.y) * h) || 50;
      const dTm = Math.hypot((thumbTip.x - middleTip.x) * w, (thumbTip.y - middleTip.y) * h) / hSize;
      const dTi = Math.hypot((thumbTip.x - indexTip.x) * w, (thumbTip.y - indexTip.y) * h) / hSize;
      const minDist = Math.min(dTm, dTi);

      if (minDist < 0.45) {
        snapPinched = true;
      } else if (snapPinched) {
        if (minDist > 0.65) {
          // Snap triggered!
          const btn = document.querySelector(`button[data-mode="${(currentMode % 4) + 1}"]`);
          if (btn) btn.click();
          notificationMsg = `⚡ SNAP DETECTED: Shader Mode ${(currentMode % 4) + 1}`;
          notificationTime = now;
          lastSnapTime = now;
          snapPinched = false;
        }
      }
    });
  }

  // 2. CLAP GESTURE (Convert 2D to 3D until second clap is made)
  if (hands.length >= 2) {
    const h1 = hands[0];
    const h2 = hands[1];
    const dWrist = Math.hypot((h1[0].x - h2[0].x) * w, (h1[0].y - h2[0].y) * h);
    const dPalm = Math.hypot((h1[9].x - h2[9].x) * w, (h1[9].y - h2[9].y) * h);
    const minHandDist = Math.min(dWrist, dPalm);

    if (minHandDist < 80) {
      if (!clapContact && (now - lastClapTime > 700)) {
        clapContact = true;
        show3DPrism = !show3DPrism;
        if (btn3D) btn3D.classList.toggle('active', show3DPrism);
        const shapeStr = show3DPrism ? "Converted 2D to 3D Hologram" : "Converted 3D back to 2D Surface";
        notificationMsg = `👏 CLAP DETECTED: ${shapeStr}`;
        notificationTime = now;
        lastClapTime = now;
      }
    } else if (minHandDist > 120) {
      clapContact = false;
    }
  } else {
    clapContact = false;
  }

  // 3. WAVE GESTURE (Hand moving side-to-side)
  if (now - lastWaveTime > 1000) {
    const hand = hands[0];
    const wrist = hand[0];
    const tips = [hand[8], hand[12], hand[16], hand[20]];
    const avgTipDist = tips.reduce((acc, t) => acc + Math.hypot((t.x - wrist.x) * w, (t.y - wrist.y) * h), 0) / 4;

    if (avgTipDist > 80) { // Open hand posture
      const palmX = hand[9].x * w;
      waveHistory.push({ time: now, x: palmX });
      waveHistory = waveHistory.filter(item => now - item.time <= 750);

      if (waveHistory.length >= 5) {
        let dxs = [];
        for (let i = 1; i < waveHistory.length; i++) {
          let dx = waveHistory[i].x - waveHistory[i - 1].x;
          if (Math.abs(dx) > 10) dxs.push(dx);
        }
        let flips = 0;
        for (let i = 1; i < dxs.length; i++) {
          if ((dxs[i] > 0 && dxs[i - 1] < 0) || (dxs[i] < 0 && dxs[i - 1] > 0)) flips++;
        }

        if (flips >= 2) {
          showNumbers = !showNumbers;
          const statusStr = showNumbers ? "VISIBLE" : "REMOVED";
          notificationMsg = `👋 WAVE DETECTED: Numbers ${statusStr}`;
          notificationTime = now;
          lastWaveTime = now;
          waveHistory = [];
        }
      }
    }
  }
}

function distPt(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function buildCirclePoints(cx, cy, radius, numPts = 64) {
  const pts = [];
  for (let i = 0; i < numPts; i++) {
    const a = (i / numPts) * Math.PI * 2;
    pts.push({ x: cx + radius * Math.cos(a), y: cy + radius * Math.sin(a) });
  }
  return pts;
}

function buildHeartPoints(cx, cy, scale, numPts = 72) {
  const pts = [];
  for (let i = 0; i < numPts; i++) {
    const t = (i / numPts) * Math.PI * 2;
    const x = Math.pow(Math.sin(t), 3);
    const y = -(13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)) / 16;
    pts.push({ x: cx + scale * x, y: cy + scale * y });
  }
  return pts;
}

function detectSingleHandSpecial(lm, w, h) {
  const p = (idx) => ({ x: lm[idx].x * w, y: lm[idx].y * h });
  const p0 = p(0), p2 = p(2), p3 = p(3), p4 = p(4);
  const p5 = p(5), p6 = p(6), p7 = p(7), p8 = p(8);
  const p9 = p(9), p12 = p(12), p16 = p(16), p20 = p(20);

  const hSize = Math.max(20, distPt(p0, p9));
  const dTi = distPt(p4, p8) / hSize;
  const dLoop = distPt(p3, p6) / hSize;
  const dDipIp = distPt(p3, p7) / hSize;
  const dIdx = distPt(p8, p0) / hSize;
  const dMid = distPt(p12, p0) / hSize;
  const dRing = distPt(p16, p0) / hSize;
  const dPinky = distPt(p20, p0) / hSize;

  const tiThresh = (activeShapeType === "circle" || activeShapeType === "heart") ? 0.50 : 0.42;

  if (dTi < tiThresh && dIdx > 0.80) {
    const othersCurled = (dMid < 1.32 && dRing < 1.22 && dPinky < 1.15);
    const tipsUp = (p8.y < p5.y + 0.12 * hSize) && (p4.y < p2.y + 0.12 * hSize);
    const crossed = ((p4.x - p8.x) * (p2.x - p5.x)) <= 0.03 * hSize * hSize;

    if (othersCurled && tipsUp && (crossed || dDipIp < 0.26 || dLoop < 0.30)) {
      const cx = 0.5 * (p4.x + p8.x);
      const botY = Math.max(p4.y, p8.y) + 0.08 * hSize;
      const scale = Math.max(28, 0.48 * hSize);
      const cy = botY - 1.0625 * scale;
      return {
        type: "heart",
        cx,
        cy,
        scale,
        anchors: [p4, p8, { x: cx, y: cy - 0.3125 * scale }]
      };
    }

    const loopThresh = activeShapeType === "circle" ? 0.20 : 0.25;
    if (dLoop >= loopThresh) {
      const loopPts = [p2, p3, p4, p8, p7, p6, p5];
      const cx = loopPts.reduce((s, pt) => s + pt.x, 0) / loopPts.length;
      const cy = loopPts.reduce((s, pt) => s + pt.y, 0) / loopPts.length;
      const center = { x: cx, y: cy };
      const meanR = loopPts.reduce((s, pt) => s + distPt(pt, center), 0) / loopPts.length;
      const radius = Math.max(24, meanR * 1.08);
      return {
        type: "circle",
        cx,
        cy,
        radius,
        anchors: [p4, p8, p6, p3]
      };
    }
  }
  return null;
}

function detectTwoHandSpecial(hl, hr, w, h) {
  const pl = (idx) => ({ x: hl[idx].x * w, y: hl[idx].y * h });
  const pr = (idx) => ({ x: hr[idx].x * w, y: hr[idx].y * h });

  const wl = pl(0), ml = pl(9);
  const wr = pr(0), mr = pr(9);
  const avgHSize = Math.max(20, 0.5 * (distPt(wl, ml) + distPt(wr, mr)));

  const lIdx = pl(8), rIdx = pr(8);
  const lMid = pl(12), rMid = pr(12);
  const dIdxTop = distPt(lIdx, rIdx) / avgHSize;
  const dMidTop = distPt(lMid, rMid) / avgHSize;

  let lTop, rTop, lArchY, rArchY, lOuterX, rOuterX, dTop;
  if (dIdxTop <= dMidTop * 1.15) {
    lTop = lIdx; rTop = rIdx;
    lArchY = Math.min(pl(6).y, pl(7).y);
    rArchY = Math.min(pr(6).y, pr(7).y);
    lOuterX = pl(6).x; rOuterX = pr(6).x;
    dTop = dIdxTop;
  } else {
    lTop = lMid; rTop = rMid;
    lArchY = Math.min(pl(10).y, pl(11).y);
    rArchY = Math.min(pr(10).y, pr(11).y);
    lOuterX = pl(10).x; rOuterX = pr(10).x;
    dTop = dMidTop;
  }

  const lThumb = pl(4), rThumb = pr(4);
  const dThumbs = distPt(lThumb, rThumb) / avgHSize;
  const dWrists = distPt(wl, wr) / avgHSize;
  const spanKnuckles = distPt(pl(5), pr(5)) / avgHSize;
  const spanPips = distPt(pl(6), pr(6)) / avgHSize;
  const horizSpan = Math.max(spanKnuckles, spanPips);

  const topThresh = (activeShapeType === "circle" || activeShapeType === "heart") ? 0.85 : 0.72;
  const botThresh = (activeShapeType === "circle" || activeShapeType === "heart") ? 0.90 : 0.76;
  const wristThresh = activeShapeType === "heart" ? 1.10 : 0.95;

  if (dTop < topThresh && horizSpan > 0.55) {
    const midTop = { x: 0.5 * (lTop.x + rTop.x), y: 0.5 * (lTop.y + rTop.y) };
    const avgArchY = 0.5 * (lArchY + rArchY);
    const cleftDepth = (midTop.y - avgArchY) / avgHSize;

    const hasHeartBottom = (dThumbs < botThresh) || (dWrists < wristThresh);
    const cleftThresh = activeShapeType === "heart" ? 0.00 : 0.04;
    if (hasHeartBottom) {
      const botPt = dThumbs <= dWrists
        ? { x: 0.5 * (lThumb.x + rThumb.x), y: 0.5 * (lThumb.y + rThumb.y) }
        : { x: 0.5 * (wl.x + wr.x), y: 0.5 * (wl.y + wr.y) };
      const vertSpan = (botPt.y - avgArchY) / avgHSize;
      if (vertSpan > 0.40 && cleftDepth > cleftThresh) {
        const cx = 0.5 * (midTop.x + botPt.x);
        const heightPx = Math.max(44, botPt.y - avgArchY);
        const widthPx = Math.max(44, Math.abs(rOuterX - lOuterX));
        const scale = 0.5 * (heightPx / 1.81 + widthPx / 2.0);
        const cy = botPt.y - 1.0625 * scale;
        return {
          type: "heart",
          cx,
          cy,
          scale,
          anchors: [
            { x: lOuterX, y: lArchY },
            { x: rOuterX, y: rArchY },
            midTop,
            botPt
          ]
        };
      }
    }

    if (dThumbs < botThresh) {
      const botPt = { x: 0.5 * (lThumb.x + rThumb.x), y: 0.5 * (lThumb.y + rThumb.y) };
      const vertSpan = (botPt.y - midTop.y) / avgHSize;
      if (vertSpan > 0.45) {
        const cx = 0.5 * (midTop.x + botPt.x);
        const cy = 0.5 * (midTop.y + botPt.y);
        const vertR = 0.5 * Math.max(32, botPt.y - midTop.y);
        const horizR = 0.5 * Math.max(32, Math.abs(pr(5).x - pl(5).x));
        const radius = 0.5 * (vertR + horizR);
        return {
          type: "circle",
          cx,
          cy,
          radius,
          anchors: [midTop, botPt, pl(5), pr(5)]
        };
      }
    }
  }
  return null;
}

function drawPolygonShape(ctx, shapeObj, is3D, frozen) {
  if (!shapeObj || !shapeObj.points || shapeObj.points.length < 3) return;
  const pts = shapeObj.points;
  const mode = shapeObj.mode || currentMode;
  const patternCanvas = createPatternCanvas(mode, 400, 400, frameCount);
  const pattern = ctx.createPattern(patternCanvas, 'repeat');

  const drawClosedPath = (points, dx = 0, dy = 0) => {
    ctx.beginPath();
    ctx.moveTo(points[0].x + dx, points[0].y + dy);
    for (let i = 1; i < points.length; i++) {
      ctx.lineTo(points[i].x + dx, points[i].y + dy);
    }
    ctx.closePath();
  };

  if (is3D) {
    const dx = shapeObj.depthDx || 28;
    const dy = shapeObj.depthDy || -28;
    ctx.save();
    drawClosedPath(pts, dx, dy);
    ctx.fillStyle = pattern;
    ctx.globalAlpha = 0.45;
    ctx.fill();
    ctx.strokeStyle = shapeObj.type === "heart" ? "#ff66cc" : "#00f3ff";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Extrusion depth ribs
    const step = Math.max(1, Math.floor(pts.length / 8));
    for (let i = 0; i < pts.length; i += step) {
      drawDashedLine(ctx, pts[i], { x: pts[i].x + dx, y: pts[i].y + dy });
    }
    ctx.restore();
  }

  ctx.save();
  drawClosedPath(pts);
  ctx.fillStyle = pattern;
  ctx.globalAlpha = 0.85;
  ctx.fill();

  ctx.globalAlpha = 1.0;
  ctx.strokeStyle = frozen ? "#96ff96" : (shapeObj.type === "heart" ? "#ff7ae6" : "#ffffff");
  ctx.lineWidth = 2.2;
  ctx.stroke();
  ctx.restore();

  if (shapeObj.type === "circle") {
    const cx = shapeObj.cx, cy = shapeObj.cy, r = shapeObj.radius;
    ctx.save();
    ctx.strokeStyle = frozen ? "#96ff96" : "#00f3ff";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(cx - 8, cy); ctx.lineTo(cx + 8, cy);
    ctx.moveTo(cx, cy - 8); ctx.lineTo(cx, cy + 8);
    ctx.stroke();
    drawDashedLine(ctx, { x: cx, y: cy }, { x: cx + r, y: cy });
    ctx.restore();
    [
      { x: cx - r, y: cy - r }, { x: cx + r, y: cy - r },
      { x: cx + r, y: cy + r }, { x: cx - r, y: cy + r }
    ].forEach(pt => drawTargetBrackets(ctx, pt.x, pt.y, 7));
  } else if (shapeObj.type === "heart") {
    (shapeObj.anchors || []).forEach(pt => drawTargetBrackets(ctx, pt.x, pt.y, 8));
  } else {
    pts.forEach(pt => drawTargetBrackets(ctx, pt.x, pt.y, 10));
  }
}

// Process Results from MediaPipe Hands
function onResults(results) {
  if (cameraStatusEl && !cameraStatusEl.classList.contains('hidden')) {
    cameraStatusEl.classList.add('hidden');
  }
  frameCount++;
  const now = performance.now();
  if (now - lastFpsTime >= 1000) {
    fps = Math.round((frameCount * 1000) / (now - lastFpsTime));
    fpsEl.textContent = fps;
    frameCount = 0;
    lastFpsTime = now;
  }

  const w = canvasElement.width;
  const h = canvasElement.height;

  canvasCtx.save();
  canvasCtx.clearRect(0, 0, w, h);

  // Draw Camera image
  canvasCtx.drawImage(results.image, 0, 0, w, h);

  // Full Screen Thermal Shader filter
  if (thermalMode) {
    const imgData = canvasCtx.getImageData(0, 0, w, h);
    const d = imgData.data;
    for (let i = 0; i < d.length; i += 4) {
      const avg = (d[i] + d[i+1] + d[i+2]) / 3;
      d[i] = Math.min(255, avg * 1.8);
      d[i+1] = Math.max(0, 255 - avg * 2);
      d[i+2] = Math.min(255, (255 - avg) * 1.5);
    }
    canvasCtx.putImageData(imgData, 0, 0);
  }

  const hands = results.multiHandLandmarks;
  handsCountEl.textContent = hands ? hands.length : 0;

  // Run Real-time Gesture Detection
  detectGestures(hands, w, h);

  // Render Frozen Shapes
  frozenShapes.forEach(fs => drawPolygonShape(canvasCtx, fs, fs.is3D, true));

  let quadPts = null;
  let rawSpecial = null;

  if (hands && hands.length >= 2) {
    const h1 = hands[0];
    const h2 = hands[1];
    const [lHand, rHand] = h1[0].x < h2[0].x ? [h1, h2] : [h2, h1];

    rawSpecial = detectTwoHandSpecial(lHand, rHand, w, h)
      || detectSingleHandSpecial(lHand, w, h)
      || detectSingleHandSpecial(rHand, w, h);

    quadPts = [
      { x: lHand[8].x * w, y: lHand[8].y * h },
      { x: rHand[8].x * w, y: rHand[8].y * h },
      { x: rHand[4].x * w, y: rHand[4].y * h },
      { x: lHand[4].x * w, y: lHand[4].y * h }
    ];
  } else if (hands && hands.length === 1) {
    const lm = hands[0];
    rawSpecial = detectSingleHandSpecial(lm, w, h);

    const pIndex = { x: lm[8].x * w, y: lm[8].y * h }; // Index Fingertip (8)
    const pThumb = { x: lm[4].x * w, y: lm[4].y * h }; // Thumb Tip (4)

    // Shape strictly controlled by Thumb Tip and Index Fingertip
    quadPts = [
      pIndex,
      { x: pThumb.x, y: pIndex.y },
      pThumb,
      { x: pIndex.x, y: pThumb.y }
    ];
  } else {
    prevCircle = null;
    prevHeart = null;
    activeShapeType = "quad";
  }

  let renderShape = null;
  if (rawSpecial) {
    if (rawSpecial.type !== activeShapeType) {
      if (rawSpecial.type === "circle") prevCircle = null;
      if (rawSpecial.type === "heart") prevHeart = null;
    }
    activeShapeType = rawSpecial.type;
    const alpha = 0.45;
    if (rawSpecial.type === "circle") {
      if (!prevCircle) prevCircle = { cx: rawSpecial.cx, cy: rawSpecial.cy, r: rawSpecial.radius };
      else {
        prevCircle.cx = alpha * rawSpecial.cx + (1 - alpha) * prevCircle.cx;
        prevCircle.cy = alpha * rawSpecial.cy + (1 - alpha) * prevCircle.cy;
        prevCircle.r = alpha * rawSpecial.radius + (1 - alpha) * prevCircle.r;
      }
      const r = Math.max(20, prevCircle.r);
      renderShape = {
        type: "circle",
        cx: prevCircle.cx,
        cy: prevCircle.cy,
        radius: r,
        points: buildCirclePoints(prevCircle.cx, prevCircle.cy, r),
        anchors: rawSpecial.anchors,
        depthDx: Math.max(18, r * 0.35),
        depthDy: -Math.max(18, r * 0.35)
      };
    } else if (rawSpecial.type === "heart") {
      if (!prevHeart) prevHeart = { cx: rawSpecial.cx, cy: rawSpecial.cy, s: rawSpecial.scale };
      else {
        prevHeart.cx = alpha * rawSpecial.cx + (1 - alpha) * prevHeart.cx;
        prevHeart.cy = alpha * rawSpecial.cy + (1 - alpha) * prevHeart.cy;
        prevHeart.s = alpha * rawSpecial.scale + (1 - alpha) * prevHeart.s;
      }
      const s = Math.max(24, prevHeart.s);
      renderShape = {
        type: "heart",
        cx: prevHeart.cx,
        cy: prevHeart.cy,
        scale: s,
        points: buildHeartPoints(prevHeart.cx, prevHeart.cy, s),
        anchors: rawSpecial.anchors,
        depthDx: Math.max(18, s * 0.30),
        depthDy: -Math.max(18, s * 0.30)
      };
    }
  } else if (quadPts) {
    activeShapeType = "quad";
    prevCircle = null;
    prevHeart = null;
    renderShape = {
      type: "quad",
      points: quadPts,
      depthDx: Math.round((quadPts[1].x - quadPts[0].x) * 0.25),
      depthDy: -Math.round(h * 0.16)
    };
  }

  latestRenderableShape = renderShape;

  if (activeShapeType !== prevShapeType && (activeShapeType === "circle" || activeShapeType === "heart")) {
    if (now - lastShapeNotifyTime > 1200) {
      notificationMsg = activeShapeType === "circle" ? "⭕ CIRCLE (O) DETECTED" : "❤️ HEART SHAPE DETECTED";
      notificationTime = now;
      lastShapeNotifyTime = now;
    }
  }
  prevShapeType = activeShapeType;

  if (shapeNameEl) {
    if (activeShapeType === "circle") shapeNameEl.textContent = show3DPrism ? "3D CIRCLE (O)" : "CIRCLE (O)";
    else if (activeShapeType === "heart") shapeNameEl.textContent = show3DPrism ? "3D HEART" : "HEART";
    else shapeNameEl.textContent = show3DPrism ? "3D PRISM" : "2D QUAD";
  }

  // Draw Surface Pattern for active shape
  if (renderShape) {
    drawPolygonShape(canvasCtx, renderShape, show3DPrism, false);
  }

  // Draw Hand Landmarks & Dashed Construction Lines
  if (hands) {
    let allPoints = [];
    hands.forEach(hand => {
      [0, 4, 8, 12, 20].forEach(idx => {
        const pt = { x: hand[idx].x * w, y: hand[idx].y * h };
        allPoints.push(pt);
        drawTargetBrackets(canvasCtx, pt.x, pt.y);
      });
    });

    for (let i = 0; i < allPoints.length - 1; i++) {
      drawDashedLine(canvasCtx, allPoints[i], allPoints[i+1]);
    }
  }

  // Draw Notification OSD Banner
  if (notificationMsg && (now - notificationTime < 2000)) {
    canvasCtx.save();
    canvasCtx.font = "14px 'Orbitron', sans-serif";
    const textMetrics = canvasCtx.measureText(notificationMsg);
    const bw = textMetrics.width + 30;
    const bh = 32;
    const bx = (w - bw) / 2;
    const by = 30;

    canvasCtx.fillStyle = "rgba(16, 20, 32, 0.85)";
    canvasCtx.strokeStyle = "#00f3ff";
    canvasCtx.lineWidth = 1;
    canvasCtx.beginPath();
    canvasCtx.roundRect(bx, by, bw, bh, 6);
    canvasCtx.fill();
    canvasCtx.stroke();

    canvasCtx.fillStyle = "#00f3ff";
    canvasCtx.fillText(notificationMsg, bx + 15, by + 21);
    canvasCtx.restore();
  }

  canvasCtx.restore();
}

// Initialize MediaPipe Hands
const hands = new Hands({
  locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`
});

hands.setOptions({
  maxNumHands: 2,
  modelComplexity: 1,
  minDetectionConfidence: 0.5,
  minTrackingConfidence: 0.5
});

hands.onResults(onResults);

// Setup Camera Stream
const camera = new Camera(videoElement, {
  onFrame: async () => {
    await hands.send({ image: videoElement });
  },
  width: 1280,
  height: 720
});

camera.start().catch((err) => {
  console.error("Camera initialization failed:", err);
  if (cameraStatusEl && cameraStatusTextEl) {
    cameraStatusEl.classList.remove('hidden');
    cameraStatusEl.classList.add('error');
    const isFileProtocol = window.location.protocol === 'file:';
    cameraStatusTextEl.textContent = isFileProtocol
      ? "Camera requires HTTPS or localhost. Serve via a local server (python -m http.server) or GitHub Pages."
      : `Camera unavailable (${err?.message || "permission denied"}). Allow webcam access or run python main.py.`;
  }
});
