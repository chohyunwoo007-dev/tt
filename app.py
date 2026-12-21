import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="맛드라이브 3D: 반응속도 탁구", layout="wide")
st.title("맛드라이브 3D: 반응속도 탁구")

game_html = """
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<style>
  body {
    margin: 0;
    background: #0f141c;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    font-family: 'Malgun Gothic', sans-serif;
    color: white;
    user-select: none;
    overflow: hidden;
  }
  canvas {
    background: radial-gradient(circle at 50% 25%, #1d283a 0%, #0d121a 100%);
    border-radius: 14px;
    box-shadow: 0 12px 40px rgba(0,0,0,0.7);
    cursor: none;
    width: min(960px, 100vw); height: auto; touch-action: none;
  }
  #mobileControls { width: min(960px, 100vw); box-sizing: border-box; display: grid; grid-template-columns: repeat(5,minmax(0,1fr)); gap: 7px; padding: 8px 5px 10px; }
  #mobileControls button { min-height: 48px; border: 2px solid rgba(255,255,255,.7); border-radius: 10px; color: white; background: #26364b; font-size: clamp(12px,3vw,17px); font-weight: bold; touch-action: manipulation; }
  #mobileControls button.active { outline: 3px solid #fff; filter: brightness(1.35); }
  #btnDrive { background: #a83b22 !important; } #btnCut { background: #17658c !important; }
  #btnSpinL, #btnSpinR { background: #51418b !important; } #btnHit { background: #19783d !important; }
</style>
</head>
<body>
<canvas id="game" width="960" height="680"></canvas>
<div id="mobileControls" aria-label="모바일 조작 버튼">
<button id="btnDrive" type="button">↑ 드라이브</button><button id="btnCut" type="button">↓ 커트</button>
<button id="btnSpinL" type="button">← 스핀</button><button id="btnSpinR" type="button">→ 스핀</button>
<button id="btnHit" type="button">타격 / 서브</button></div>
<script>
const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d');
const W = canvas.width, H = canvas.height;

// 웹 오디오 합성 사운드
let audioCtx = null;
function initAudio() {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') audioCtx.resume();
}
function playSound(freqStart, freqEnd, duration, vol = 0.25) {
  if (!audioCtx) return;
  const osc = audioCtx.createOscillator();
  const gain = audioCtx.createGain();
  osc.type = 'sine';
  const now = audioCtx.currentTime;
  osc.frequency.setValueAtTime(freqStart, now);
  osc.frequency.exponentialRampToValueAtTime(freqEnd, now + duration);
  gain.gain.setValueAtTime(vol, now);
  gain.gain.exponentialRampToValueAtTime(0.001, now + duration);
  osc.connect(gain);
  gain.connect(audioCtx.destination);
  osc.start(now);
  osc.stop(now + duration);
}

// 탁구공이 라켓에 맞는 짧고 경쾌한 타격음
function playHitSound(power = 1) {
  if (!audioCtx) return;
  const now = audioCtx.currentTime;
  const osc = audioCtx.createOscillator();
  const gain = audioCtx.createGain();
  osc.type = 'triangle';
  osc.frequency.setValueAtTime(720 * power, now);
  osc.frequency.exponentialRampToValueAtTime(240 * power, now + 0.075);
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(0.30, now + 0.006);
  gain.gain.exponentialRampToValueAtTime(0.001, now + 0.085);
  osc.connect(gain);
  gain.connect(audioCtx.destination);
  osc.start(now);
  osc.stop(now + 0.09);
}

// 방향키 상태 추적
const keys = { ArrowUp: false, ArrowDown: false, ArrowLeft: false, ArrowRight: false };

// 좌우 키를 한 번 누를 때마다 손잡이의 길이 방향 축을 기준으로 정확히 한 바퀴 회전
const racketSpin = { angle: 0, direction: 1, active: false };
window.addEventListener('keydown', e => {
  if (e.key in keys) {
    if (!keys[e.key] && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      racketSpin.angle = 0;
      racketSpin.direction = e.key === 'ArrowLeft' ? -1 : 1;
      racketSpin.active = true;
    }
    keys[e.key] = true;
    e.preventDefault();
  }
});
window.addEventListener('keyup', e => {
  if (e.key in keys) keys[e.key] = false;
});

// 3D -> 2D 원근 투영
const TABLE_HALF_W = 1.0;
const TABLE_LEN = 1.0;
const NET_H = 0.14;
const GRAVITY = 0.00068;

function project(x, y, z) {
  const camZ = -1.95;
  const camY = 1.25;
  const fov = 720;
  const dist = Math.max(0.3, z - camZ);
  const scale = fov / dist;
  const sx = W / 2 + x * scale;
  const sy = H * 0.10 + (camY - y) * scale;
  return { x: sx, y: sy, s: scale };
}

// 네트를 넘으면서도 목표 지점에 정확히 착탄하도록 tTotal까지 보정
function launchBallToTarget(targetX, targetZ, vzMag, spinX, topspin, minNetClear = 0.04) {
  const tx = Math.max(-0.84, Math.min(0.84, targetX));
  const tz = ball.z < 0.5
    ? Math.max(0.60, Math.min(0.88, targetZ))
    : Math.max(0.12, Math.min(0.40, targetZ));

  const dz = tz - ball.z;
  const vz = vzMag * Math.sign(dz);
  const tTotal = Math.max(16, Math.abs(dz / vz));
  const gEff = Math.max(0.00032, GRAVITY + topspin);

  // 기본 포물선 수직 속도
  let vy = (ball.r - ball.y + 0.5 * gEff * tTotal * tTotal) / tTotal;

  // 네트(z = 0.5) 통과 시 낮으면 중력(gEff)을 살짝 키워서라도 목표 지점에 꼭 떨어지게 맞춤
  const tNet = (0.5 - ball.z) / vz;
  if (tNet > 0 && tNet < tTotal) {
    const yAtNet = ball.y + vy * tNet - 0.5 * gEff * tNet * tNet;
    const desiredY = NET_H + ball.r + minNetClear;
    if (yAtNet < desiredY) {
      const addVy = (desiredY - yAtNet) / tNet;
      vy += addVy;
    }
  }

  const vx = (tx - ball.x - 0.5 * spinX * tTotal * tTotal) / tTotal;

  ball.vx = vx;
  ball.vy = vy;
  ball.vz = vz;
  ball.spinX = spinX;
  ball.topspin = topspin;
  ball.targetX = tx;
  ball.targetZ = tz;
}

const DIFFS = {
  easy: {
    name: '초급',
    aiSpeed: 0.015,
    aiReach: 0.18,
    aiPower: [0.012, 0.014],
    aiSpin: 0.00025,
    driveChance: 0.15,
    missChance: 0.22,
    color: '#2878d2'
  },
  normal: {
    name: '중급',
    aiSpeed: 0.032,
    aiReach: 0.22,
    aiPower: [0.015, 0.018],
    aiSpin: 0.00055,
    driveChance: 0.40,
    missChance: 0.08,
    color: '#dc821e'
  },
  hard: {
    name: '고급',
    aiSpeed: 0.068,
    aiReach: 0.28,
    aiPower: [0.018, 0.021],
    aiSpin: 0.0009,
    driveChance: 0.65,
    missChance: 0.01,
    color: '#c83232'
  }
};

let state = 'menu';
let currentDiff = 'normal';
let playerScore = 0, aiScore = 0, pointsPlayed = 0;
let serveTurn = 'player', winnerText = '';
let feedback = '', feedbackColor = '#fff', feedbackTimer = 0;
let victoryStartedAt = 0;
let hitWindowStart = 0, aiServeDelay = 0;

let mx = W / 2, my = H * 0.72;
const player = { x: 0, y: 0.22, z: 0.0, vx: 0, vy: 0, px: 0, swing: 0 };
const ai = { x: 0, y: 0.22, z: 1.0, swing: 0 };

// 라켓에 공이 맞을 때 나타나는 시각 효과
const hitEffects = [];

function spawnHitEffect(x, y, z, color = '#fff2a8', power = 1) {
  hitEffects.push({
    x, y, z, color, power,
    life: 1,
    particles: Array.from({ length: 9 }, (_, i) => {
      const angle = (Math.PI * 2 * i) / 9;
      return {
        angle,
        speed: 0.035 + Math.random() * 0.035,
        size: 2 + Math.random() * 2
      };
    })
  });
}

const ball = {
  x: 0, y: 0.26, z: 0.1,
  prevZ: 0.1,
  vx: 0, vy: 0, vz: 0,
  spinX: 0, topspin: 0,
  targetX: 0, targetZ: 0.75,
  r: 0.034, inPlay: false, lastHitter: null,
  shotType: 'normal',
  trail: [],
  bouncesOnTarget: 0
};

const btns = [
  { key: 'easy', label: '초급 (EASY)', x: W/2 - 135, y: 300, w: 270, h: 60, color: '#2878d2' },
  { key: 'normal', label: '중급 (NORMAL)', x: W/2 - 135, y: 375, w: 270, h: 60, color: '#dc821e' },
  { key: 'hard', label: '고급 (HARD)', x: W/2 - 135, y: 450, w: 270, h: 60, color: '#c83232' }
];

function resetBall(server) {
  ball.x = 0; ball.y = 0.28;
  ball.vx = 0; ball.vy = 0; ball.vz = 0;
  ball.spinX = 0; ball.topspin = 0;
  ball.inPlay = false; ball.lastHitter = null; ball.shotType = 'normal'; ball.trail = [];
  ball.bouncesOnTarget = 0;
  ball.z = server === 'player' ? 0.12 : 0.88;
  ball.prevZ = ball.z;
}

function showMsg(txt, color) {
  feedback = txt; feedbackColor = color; feedbackTimer = 65;
}

function startGame(key) {
  currentDiff = key;
  playerScore = 0; aiScore = 0; pointsPlayed = 0;
  serveTurn = 'player';
  resetBall('player');
  state = 'playing';
}

function scorePoint(scorer, customMsg) {
  if (scorer === 'player') {
    playerScore++; playSound(500, 900, 0.2, 0.25); showMsg(customMsg || '득점! (+1)', '#32ff64');
  } else {
    aiScore++; playSound(320, 140, 0.25, 0.25); showMsg(customMsg || '실점...', '#ff5a5a');
  }
  pointsPlayed++;
  if (playerScore >= 11 && playerScore - aiScore >= 2) { state = 'gameover'; winnerText = '플레이어 승리!'; victoryStartedAt = performance.now(); }
  else if (aiScore >= 11 && aiScore - playerScore >= 2) { state = 'gameover'; winnerText = 'AI 승리!'; }

  if (playerScore >= 10 && aiScore >= 10) serveTurn = serveTurn === 'player' ? 'ai' : 'player';
  else if (pointsPlayed % 2 === 0) serveTurn = serveTurn === 'player' ? 'ai' : 'player';
  resetBall(serveTurn);
}

function updatePointer(e) {
  const rect = canvas.getBoundingClientRect();
  mx = (e.clientX - rect.left) * W / rect.width;
  my = (e.clientY - rect.top) * H / rect.height;
}
canvas.addEventListener('pointermove', updatePointer);

function getPlayerShotSpin(mult = 1.0) {
  let spinX = 0;
  if (keys.ArrowLeft && !keys.ArrowRight) spinX = -0.00080 * mult;
  else if (keys.ArrowRight && !keys.ArrowLeft) spinX = 0.00080 * mult;
  return spinX;
}

function handleHit() {
  initAudio();
  if (state === 'menu') {
    for (const b of btns) {
      if (mx >= b.x && mx <= b.x + b.w && my >= b.y && my <= b.y + b.h) {
        playHitSound(1.0); startGame(b.key); return;
      }
    }
  } else if (state === 'gameover') {
    state = 'menu';
  } else if (state === 'playing') {
    player.swing = 1.0;

    // 1. 플레이어 서브
    if (!ball.inPlay && serveTurn === 'player') {
      const spinX = getPlayerShotSpin(1.0);
      const targetX = Math.max(-0.75, Math.min(0.75, player.x * 0.55));
      const targetZ = 0.72 + Math.random() * 0.14;

      ball.inPlay = true; ball.lastHitter = 'player'; ball.bouncesOnTarget = 0;
      spawnHitEffect(ball.x, ball.y, ball.z, '#fff2a8', 1.0);

      if (keys.ArrowUp) {
        ball.shotType = 'drive';
        launchBallToTarget(targetX, targetZ, 0.0175, spinX, 0.00050, 0.04);
        playSound(820, 190, 0.11, 0.34);
        showMsg(spinX !== 0 ? '횡회전 드라이브 서브!' : '드라이브 서브!', '#ff7b54');
      } else if (keys.ArrowDown) {
        ball.shotType = 'cut';
        launchBallToTarget(targetX, 0.62 + Math.random() * 0.08, 0.013, spinX, -0.00020, 0.07);
        playHitSound(0.9);
        showMsg(spinX !== 0 ? '횡회전 커트 서브!' : '커트 서브!', '#66d9ff');
      } else {
        ball.shotType = 'normal';
        launchBallToTarget(targetX, targetZ, 0.0155, spinX, 0.00018, 0.045);
        playSound(520, 220, 0.07);
        showMsg(spinX !== 0 ? '횡회전 서브!' : '서브!', '#fff');
      }
      return;
    }

    // 2. 랠리 중 타격 (실제 라켓 크기 히트박스)
    if (ball.inPlay && ball.lastHitter === 'ai' && ball.z < 0.45) {
      if (ball.bouncesOnTarget < 1) {
        showMsg('노바운드! 바운드 후 치세요!', '#ffaa33');
        return;
      }
      const dx = Math.abs(ball.x - player.x);
      const dy = Math.abs(ball.y - player.y);
      if (dx < 0.24 && dy < 0.26) {
        spawnHitEffect(ball.x, ball.y, ball.z,
          ball.shotType === 'drive' ? '#ff7043' : (ball.shotType === 'cut' ? '#70dcff' : '#fff2a8'),
          ball.shotType === 'drive' ? 1.35 : 1.0);
        const rt = hitWindowStart > 0 ? Math.floor(performance.now() - hitWindowStart) : 400;

        let timingTag = 'GOOD';
        let timingColor = '#fff';
        let powerMult = 1.0;
        let spinMult = 1.0;

        if (rt < 280) {
          timingTag = 'PERFECT';
          timingColor = '#ffd700';
          powerMult = 1.18;
          spinMult = 1.3;
        } else if (rt > 550) {
          timingTag = 'LATE';
          timingColor = '#aaaaaa';
          powerMult = 0.85;
          spinMult = 0.7;
        }

        const wasDrive = ball.shotType === 'drive';
        const spinX = getPlayerShotSpin(spinMult);
        const spinLabel = spinX < 0 ? '좌회전 ' : (spinX > 0 ? '우회전 ' : '');
        const targetX = Math.max(-0.78, Math.min(0.78, player.x * 0.45 + (Math.random() - 0.5) * 0.35));

        if (keys.ArrowDown) {
          ball.shotType = 'cut';
          const targetZ = timingTag === 'PERFECT' ? 0.60 + Math.random() * 0.08 : 0.65 + Math.random() * 0.10;
          launchBallToTarget(targetX, targetZ, 0.0135 * Math.min(1.06, powerMult), spinX, -0.00020 * spinMult, 0.08);
          playHitSound(0.9);
          showMsg(`${timingTag}! ${spinLabel}커트 ${rt}ms`, timingTag === 'PERFECT' ? '#ffd700' : '#66d9ff');
        } else if (keys.ArrowUp || wasDrive) {
          ball.shotType = 'drive';
          const baseSpd = wasDrive ? 0.020 : 0.018;
          launchBallToTarget(targetX, 0.72 + Math.random() * 0.14, baseSpd * powerMult, spinX, 0.00056 * spinMult, 0.04);
          playHitSound(1.25);
          if (wasDrive) showMsg(`${timingTag}! ${spinLabel}카운터! ${rt}ms`, '#ffd700');
          else showMsg(`${timingTag}! ${spinLabel}드라이브! ${rt}ms`, timingColor === '#ffd700' ? '#ffd700' : '#ff7b54');
        } else {
          ball.shotType = 'normal';
          launchBallToTarget(targetX, 0.70 + Math.random() * 0.14, 0.016 * powerMult, spinX, 0.00018, 0.05);
          playSound(520, 220, 0.07);
          showMsg(`${timingTag}! ${spinLabel}${rt}ms`, timingColor);
        }

        ball.lastHitter = 'player';
        ball.bouncesOnTarget = 0;
        hitWindowStart = 0;
      }
    }
  }
}

canvas.addEventListener('pointerdown', e => { updatePointer(e); initAudio(); handleHit(); });

// 모바일: 구질과 스핀 버튼을 눌러 선택하고 타격/서브 버튼으로 실행
function toggleControl(buttonId, key, exclusiveKeys) {
  const button = document.getElementById(buttonId);
  button.addEventListener('click', () => {
    const next = !keys[key];
    const ids = {ArrowUp:'btnDrive', ArrowDown:'btnCut', ArrowLeft:'btnSpinL', ArrowRight:'btnSpinR'};
    exclusiveKeys.forEach(other => { keys[other] = false; document.getElementById(ids[other]).classList.remove('active'); });
    keys[key] = next; button.classList.toggle('active', next);
    if (next && (key === 'ArrowLeft' || key === 'ArrowRight')) {
      racketSpin.angle = 0; racketSpin.direction = key === 'ArrowLeft' ? -1 : 1; racketSpin.active = true;
    }
  });
}
toggleControl('btnDrive','ArrowUp',['ArrowDown']);
toggleControl('btnCut','ArrowDown',['ArrowUp']);
toggleControl('btnSpinL','ArrowLeft',['ArrowRight']);
toggleControl('btnSpinR','ArrowRight',['ArrowLeft']);
document.getElementById('btnHit').addEventListener('click', () => { initAudio(); handleHit(); });

// 3D 탁구채 그리기
function drawRacket(p, rubberColor, sideColor, isPlayer) {
  const pos = project(p.x, p.y, p.z);
  const scale = pos.s * 0.125;
  ctx.save();
  ctx.translate(pos.x, pos.y);

  const tilt = (isPlayer ? p.vx * 3.5 : 0) + (isPlayer ? -p.swing * 0.45 : p.swing * 0.45);

  // 손잡이의 긴 방향(라켓 목에서 손잡이 끝으로 이어지는 선)을 축으로 회전.
  // 화면에서는 라켓 면이 정면→옆면→뒷면→옆면→정면 순서로 보이도록 폭을 압축한다.
  ctx.rotate(tilt);
  const spinAngle = isPlayer ? racketSpin.angle : 0;

  // 드라이브는 활활 타오르는 불꽃, 커트는 푸른 에너지 오라
  const driveAura = isPlayer && keys.ArrowUp;
  const cutAura = isPlayer && keys.ArrowDown;
  const now = performance.now();

  if (driveAura || cutAura) {
    const auraColor = driveAura ? '#ff4a12' : '#28bfff';
    const pulse = 0.72 + Math.sin(now * 0.025) * 0.20;
    ctx.save();
    ctx.globalAlpha = pulse;
    ctx.shadowColor = auraColor;
    ctx.shadowBlur = driveAura ? 34 : 22;
    ctx.strokeStyle = auraColor;
    ctx.lineWidth = scale * 0.22;
    ctx.beginPath();
    ctx.ellipse(0, scale * 0.08, scale * 1.02, scale * 1.12, 0, 0, Math.PI * 2);
    ctx.stroke();

    if (driveAura) {
      // 불꽃은 항상 화면 위쪽으로 솟구치게 표현
      for (let i = 0; i < 19; i++) {
        const baseAngle = (i / 19) * Math.PI * 2;
        const bx = Math.cos(baseAngle) * scale * 0.78;
        const by = scale * 0.08 + Math.sin(baseAngle) * scale * 0.78;
        const phase = (now * 0.0022 + i * 0.173) % 1;
        const rise = scale * (0.28 + phase * 0.48);
        const sway = Math.sin(now * 0.012 + i * 1.7) * scale * 0.13;
        const tipX = bx + sway;
        const tipY = by - rise;

        const flame = ctx.createLinearGradient(bx, by, tipX, tipY);
        flame.addColorStop(0, '#ff2500');
        flame.addColorStop(0.38, '#ff5a0a');
        flame.addColorStop(0.72, '#ffb51b');
        flame.addColorStop(1, 'rgba(255,238,130,0)');
        ctx.fillStyle = flame;
        ctx.beginPath();
        ctx.moveTo(bx - scale * 0.105, by);
        ctx.quadraticCurveTo(bx - scale * 0.19 + sway, by - rise * 0.48, tipX, tipY);
        ctx.quadraticCurveTo(bx + scale * 0.16 + sway, by - rise * 0.42, bx + scale * 0.105, by);
        ctx.closePath();
        ctx.fill();
      }

      // 불티도 아래로 떨어지지 않고 위로 날아오르며 사라짐
      for (let i = 0; i < 25; i++) {
        const phase = (now * 0.0014 + i * 0.137) % 1;
        const angle = i * 2.399;
        const startX = Math.cos(angle) * scale * 0.72;
        const startY = scale * 0.08 + Math.sin(angle) * scale * 0.72;
        const sx = startX + Math.sin(now * 0.009 + i) * scale * 0.12;
        const sy = startY - phase * scale * 0.95;
        ctx.globalAlpha = (1 - phase) * 0.95;
        ctx.fillStyle = i % 4 === 0 ? '#fff6b0' : (i % 2 ? '#ffb323' : '#ff4b13');
        ctx.shadowColor = '#ff5a0a';
        ctx.shadowBlur = scale * 0.20;
        ctx.beginPath();
        ctx.arc(sx, sy, scale * (0.025 + 0.035 * (1 - phase)), 0, Math.PI * 2);
        ctx.fill();
      }

    } else {
      // 커트: 라켓 둘레를 휘감는 선명한 푸른 물결/서리 에너지
      ctx.save();
      ctx.globalAlpha = 0.95;
      ctx.lineWidth = scale * 0.13;
      ctx.lineCap = 'round';
      ctx.shadowColor = '#35caff';
      ctx.shadowBlur = 25;
      for (let ribbon = 0; ribbon < 3; ribbon++) {
        ctx.strokeStyle = ribbon === 0 ? '#e0fbff' : (ribbon === 1 ? '#35caff' : '#1674ff');
        ctx.beginPath();
        for (let j = 0; j <= 48; j++) {
          const t = j / 48 * Math.PI * 2;
          const a = t + now * (ribbon % 2 ? 0.006 : -0.005) + ribbon * 1.7;
          const radius = scale * (0.88 + 0.10 * Math.sin(t * 3 + now * 0.012 + ribbon));
          const x = Math.cos(a) * radius;
          const y = scale * 0.08 + Math.sin(a) * radius * 1.08;
          if (j === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
      // 차가운 물방울과 얼음빛 파편
      for (let i = 0; i < 15; i++) {
        const a = now * -0.006 + i * Math.PI * 2 / 15;
        const r = scale * (0.92 + 0.12 * Math.sin(now * 0.01 + i));
        const fx = Math.cos(a) * r;
        const fy = scale * 0.08 + Math.sin(a) * r * 1.05;
        ctx.fillStyle = i % 2 ? '#65dfff' : '#efffff';
        ctx.beginPath();
        ctx.arc(fx, fy, scale * (0.035 + 0.025 * (0.5 + 0.5 * Math.sin(now * 0.02 + i))), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
    ctx.restore();
  }

  const pitch = isPlayer ? (1 - p.swing * 0.35) : (1 - p.swing * 0.25);
  ctx.scale(1, pitch);

  const handleW = scale * 0.34;
  const handleH = scale * 1.15;
  ctx.fillStyle = '#c88c50';
  ctx.beginPath();
  ctx.roundRect(-handleW/2, scale * 0.65, handleW, handleH, handleW * 0.3);
  ctx.fill();
  ctx.strokeStyle = '#6e4722';
  ctx.lineWidth = Math.max(1.5, scale * 0.04);
  ctx.stroke();

  ctx.fillStyle = '#8b5a2b';
  ctx.fillRect(-handleW/2 + 2, scale * 0.9, handleW - 4, handleH * 0.12);

  // 손잡이는 회전축이므로 그대로 두고, 라켓 머리만 축 회전에 맞춰 옆면처럼 얇아졌다가 뒤집힌다.
  const faceWidth = Math.max(0.035, Math.abs(Math.cos(spinAngle)));
  ctx.save();
  ctx.scale(faceWidth, 1);

  ctx.fillStyle = sideColor;
  ctx.beginPath();
  ctx.ellipse(0, scale * 0.08, scale * 0.88, scale * 0.95, 0, 0, Math.PI * 2);
  ctx.fill();

  const grad = ctx.createRadialGradient(-scale*0.25, -scale*0.25, scale*0.1, 0, 0, scale*0.95);
  grad.addColorStop(0, Math.cos(spinAngle) < 0 ? '#333333' : (isPlayer ? '#ff4a4a' : '#4a4a4a'));
  grad.addColorStop(1, Math.cos(spinAngle) < 0 ? '#111111' : rubberColor);
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.ellipse(0, 0, scale * 0.86, scale * 0.92, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle = '#e8d8b8';
  ctx.lineWidth = Math.max(2, scale * 0.055);
  ctx.stroke();
  ctx.restore();

  ctx.restore();
}

function drawTable3D() {
  const fl = project(-TABLE_HALF_W, 0, 0);
  const fr = project(TABLE_HALF_W, 0, 0);
  const bl = project(-TABLE_HALF_W, 0, TABLE_LEN);
  const br = project(TABLE_HALF_W, 0, TABLE_LEN);

  ctx.fillStyle = '#0c3b6b';
  ctx.beginPath();
  ctx.moveTo(fl.x, fl.y);
  ctx.lineTo(fr.x, fr.y);
  ctx.lineTo(fr.x, fr.y + 18);
  ctx.lineTo(fl.x, fl.y + 18);
  ctx.closePath();
  ctx.fill();

  const tGrad = ctx.createLinearGradient(0, bl.y, 0, fl.y);
  tGrad.addColorStop(0, '#124e8a');
  tGrad.addColorStop(1, '#1e7ad1');
  ctx.fillStyle = tGrad;
  ctx.beginPath();
  ctx.moveTo(fl.x, fl.y);
  ctx.lineTo(fr.x, fr.y);
  ctx.lineTo(br.x, br.y);
  ctx.lineTo(bl.x, bl.y);
  ctx.closePath();
  ctx.fill();

  ctx.strokeStyle = '#f5f8ff';
  ctx.lineWidth = 3.5;
  ctx.stroke();

  const cf = project(0, 0, 0);
  const cb = project(0, 0, TABLE_LEN);
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(cf.x, cf.y);
  ctx.lineTo(cb.x, cb.y);
  ctx.stroke();
}

function drawNet3D() {
  const nlB = project(-TABLE_HALF_W - 0.08, 0, 0.5);
  const nrB = project(TABLE_HALF_W + 0.08, 0, 0.5);
  const nlT = project(-TABLE_HALF_W - 0.08, NET_H, 0.5);
  const nrT = project(TABLE_HALF_W + 0.08, NET_H, 0.5);

  ctx.fillStyle = 'rgba(220, 230, 245, 0.30)';
  ctx.beginPath();
  ctx.moveTo(nlB.x, nlB.y);
  ctx.lineTo(nrB.x, nrB.y);
  ctx.lineTo(nrT.x, nrT.y);
  ctx.lineTo(nlT.x, nlT.y);
  ctx.closePath();
  ctx.fill();

  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.moveTo(nlT.x, nlT.y);
  ctx.lineTo(nrT.x, nrT.y);
  ctx.stroke();

  ctx.strokeStyle = '#9aa8b8';
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(nlB.x, nlB.y); ctx.lineTo(nlT.x, nlT.y);
  ctx.moveTo(nrB.x, nrB.y); ctx.lineTo(nrT.x, nrT.y);
  ctx.stroke();
}

function update() {
  // 타격 이펙트의 확산과 페이드아웃
  for (let i = hitEffects.length - 1; i >= 0; i--) {
    hitEffects[i].life -= 0.055;
    if (hitEffects[i].life <= 0) hitEffects.splice(i, 1);
  }

  if (state !== 'playing') return;
  const d = DIFFS[currentDiff];

  const targetX = Math.max(-1.6, Math.min(1.6, (mx - W / 2) / (W * 0.28)));
  const targetY = Math.max(0.04, Math.min(0.68, 0.04 + (H - my) / H * 0.65));

  player.x += (targetX - player.x) * 0.22;
  player.y += (targetY - player.y) * 0.22;
  player.vx = player.x - player.px;
  player.px = player.x;

  if (player.swing > 0) player.swing = Math.max(0, player.swing - 0.12);
  if (ai.swing > 0) ai.swing = Math.max(0, ai.swing - 0.12);

  if (racketSpin.active) {
    racketSpin.angle += 0.22 * racketSpin.direction;
    if (Math.abs(racketSpin.angle) >= Math.PI * 2) {
      racketSpin.angle = 0;
      racketSpin.active = false;
    }
  }

  // AI 서브
  if (!ball.inPlay && serveTurn === 'ai') {
    aiServeDelay++;
    ai.x += (0 - ai.x) * 0.08;
    if (aiServeDelay > 45) {
      ball.inPlay = true; ball.lastHitter = 'ai'; ball.shotType = 'normal';
      ball.bouncesOnTarget = 0;
      const spd = d.aiPower[0] + Math.random() * (d.aiPower[1] - d.aiPower[0]);
      const tX = (Math.random() - 0.5) * 1.1;
      const tZ = 0.18 + Math.random() * 0.18;
      const spinX = (Math.random() - 0.5) * d.aiSpin * 2;
      launchBallToTarget(tX, tZ, spd, spinX, 0.00018, 0.045);
      ai.swing = 1.0;
      aiServeDelay = 0;
      playSound(520, 220, 0.07);
    }
  }

  if (ball.inPlay) {
    if (ball.shotType !== 'normal') {
      ball.trail.push({ x: ball.x, y: ball.y, z: ball.z });
      if (ball.trail.length > 9) ball.trail.shift();
    } else ball.trail = [];

    ball.prevZ = ball.z;

    ball.vx += ball.spinX;
    ball.vy -= (GRAVITY + ball.topspin);
    ball.x += ball.vx;
    ball.y += ball.vy;
    ball.z += ball.vz;

    // 1. 공이 첫 바운드(bouncesOnTarget === 0) 전에는 무조건 탁구대 안에 떨어지도록 좌표 보정!
    if (ball.bouncesOnTarget === 0) {
      if (ball.x > 0.90) { ball.x = 0.90; ball.vx = -Math.abs(ball.vx) * 0.25; ball.spinX = 0; }
      if (ball.x < -0.90) { ball.x = -0.90; ball.vx = Math.abs(ball.vx) * 0.25; ball.spinX = 0; }

      if (ball.lastHitter === 'player' && ball.z > 0.90) {
        ball.z = 0.90;
        ball.vz = 0;
        ball.vy = Math.min(ball.vy, -0.015); // 탁구대 안쪽으로 수직 낙하
      } else if (ball.lastHitter === 'ai' && ball.z < 0.10) {
        ball.z = 0.10;
        ball.vz = 0;
        ball.vy = Math.min(ball.vy, -0.015); // 탁구대 안쪽으로 수직 낙하
      }
    }

    // 2. 네트 판정 (살짝 걸리는 건 통과)
    const crossedNet = (ball.prevZ < 0.5 && ball.z >= 0.5) || (ball.prevZ > 0.5 && ball.z <= 0.5);
    if (crossedNet) {
      if (ball.y < NET_H * 0.72) {
        playSound(180, 90, 0.14, 0.35);
        if (ball.lastHitter === 'player') scorePoint('ai', '네트 걸림! 실점');
        else scorePoint('player', 'AI 네트 걸림! 득점 (+1)');
        return;
      } else if (ball.y < NET_H + ball.r * 0.6) {
        ball.vz *= 0.90;
        ball.y = Math.max(ball.y, NET_H + ball.r * 0.3);
        playSound(380, 240, 0.06, 0.22);
        showMsg('네트 스침!', '#ffd700');
      }
    }

    // 3. 탁구대 바운드 판정
    if (ball.y <= ball.r) {
      ball.y = ball.r;
      if (ball.shotType === 'cut') {
        ball.vy = Math.abs(ball.vy) * 0.62;
        ball.vz *= 0.68;
      } else {
        ball.vy = Math.abs(ball.vy) * 0.78;
      }
      if (ball.vy > 0.004) playSound(300, 120, 0.05, 0.18);

      if (ball.lastHitter === 'player' && ball.z > 0.5) {
        ball.bouncesOnTarget++;
        if (ball.bouncesOnTarget >= 2) {
          scorePoint('player', 'AI 놓침! 득점 (+1)');
          return;
        }
      } else if (ball.lastHitter === 'ai' && ball.z < 0.5) {
        ball.bouncesOnTarget++;
        if (ball.bouncesOnTarget === 1 && hitWindowStart === 0) {
          hitWindowStart = performance.now();
        }
        if (ball.bouncesOnTarget >= 2) {
          scorePoint('ai', '투바운드! 실점');
          return;
        }
      }
    }

    // 4. 플레이어 라켓 자동 리턴 (히트박스 축소)
    if (
      ball.lastHitter === 'ai' &&
      ball.bouncesOnTarget >= 1 &&
      ball.z <= 0.12 &&
      ball.z >= -0.02 &&
      Math.abs(ball.x - player.x) < 0.17 &&
      Math.abs(ball.y - player.y) < 0.20
    ) {
      if (ball.shotType === 'drive') {
        scorePoint('ai', '블록 실패! 클릭해서 치세요!');
        return;
      } else {
        const tX = Math.max(-0.78, Math.min(0.78, player.x * 0.45 + (Math.random() - 0.5) * 0.3));
        const spinX = getPlayerShotSpin(1.0);
        launchBallToTarget(tX, 0.72 + Math.random() * 0.14, 0.016, spinX, 0.00018, 0.05);
        ball.lastHitter = 'player';
        ball.bouncesOnTarget = 0;
        ball.shotType = 'normal';
        player.swing = 0.7;
        spawnHitEffect(ball.x, ball.y, ball.z, '#fff2a8', 1.0);
        hitWindowStart = 0;
        playHitSound(1.0); showMsg('GOOD!', '#fff');
      }
    }

    // 5. AI 이동 & 타격
    const aiTarget = ball.vz > 0 ? ball.x : 0;
    if (ai.x < aiTarget - 0.02) ai.x += d.aiSpeed;
    else if (ai.x > aiTarget + 0.02) ai.x -= d.aiSpeed;
    ai.x = Math.max(-TABLE_HALF_W, Math.min(TABLE_HALF_W, ai.x));

    if (ball.lastHitter === 'player' && ball.bouncesOnTarget >= 1 && ball.z >= 0.72 && Math.abs(ball.x - ai.x) < d.aiReach) {
      if (Math.random() < d.missChance) {
        scorePoint('player', 'AI 실수! 득점 (+1)');
        return;
      }

      const doesDrive = Math.random() < d.driveChance;
      ball.shotType = doesDrive ? 'drive' : 'normal';
      const baseP = d.aiPower[0] + Math.random() * (d.aiPower[1] - d.aiPower[0]);
      const spd = doesDrive ? baseP * 1.12 : baseP;
      const tX = (Math.random() - 0.5) * (currentDiff === 'hard' ? 1.35 : 1.05);
      const tZ = 0.16 + Math.random() * 0.22;
      const spinX = (Math.random() - 0.5) * d.aiSpin * (doesDrive ? 2.2 : 1.4);
      const topspin = doesDrive ? 0.00050 : 0.00018;

      spawnHitEffect(ball.x, ball.y, ball.z, doesDrive ? '#ff7043' : '#b9d7ff',
        doesDrive ? 1.3 : 0.95);
      launchBallToTarget(tX, tZ, spd, spinX, topspin, 0.045);
      ball.lastHitter = 'ai';
      ball.bouncesOnTarget = 0;
      ai.swing = 1.0;
      hitWindowStart = 0;
      if (doesDrive) {
        playHitSound(1.2);
        showMsg('상대 드라이브! 바운드 후 클릭!', '#ff5a5a');
      } else playHitSound(0.95);
    }

    // 6. 득실 판정 (버그 수정: 바운드 안 된 채 넘어가면 친 사람이 아웃/실점!)
    if (ball.z < -0.15) {
      if (ball.bouncesOnTarget === 0 && ball.lastHitter === 'ai') {
        scorePoint('player', 'AI 아웃! 득점 (+1)');
      } else {
        scorePoint('ai', '놓침! 실점');
      }
    } else if (ball.z > 1.15) {
      if (ball.bouncesOnTarget === 0 && ball.lastHitter === 'player') {
        scorePoint('ai', '아웃! 실점');
      } else {
        scorePoint('player', 'AI 놓침! 득점 (+1)');
      }
    }
  }
}

function drawHitEffects() {
  hitEffects.forEach(effect => {
    const p = project(effect.x, effect.y, effect.z);
    const progress = 1 - effect.life;
    const radius = (10 + progress * 42) * effect.power * p.s / 500;
    ctx.save();
    ctx.globalAlpha = Math.max(0, effect.life);

    // 중앙의 짧은 빛 번쩍임
    const glow = ctx.createRadialGradient(p.x, p.y, 1, p.x, p.y, radius * 1.8);
    glow.addColorStop(0, '#ffffff');
    glow.addColorStop(0.35, effect.color);
    glow.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(p.x, p.y, radius * 1.8, 0, Math.PI * 2);
    ctx.fill();

    // 바깥으로 튀는 작은 파편
    effect.particles.forEach(particle => {
      const distance = progress * particle.speed * p.s * 2.2;
      const px = p.x + Math.cos(particle.angle) * distance;
      const py = p.y + Math.sin(particle.angle) * distance;
      ctx.fillStyle = effect.color;
      ctx.beginPath();
      ctx.arc(px, py, particle.size * effect.life, 0, Math.PI * 2);
      ctx.fill();
    });

    ctx.restore();
  });
}

function draw() {
  ctx.clearRect(0, 0, W, H);
  drawTable3D();

  if (state !== 'menu') drawRacket(ai, '#1c1c1c', '#a07040', false);

  const drawBallObj = () => {
    const sh = project(ball.x, 0, ball.z);
    const shR = Math.max(3, ball.r * sh.s * (1 - Math.min(0.6, ball.y * 0.9)));
    ctx.fillStyle = 'rgba(0,0,0,0.4)';
    ctx.beginPath();
    ctx.ellipse(sh.x, sh.y, shR, shR * 0.4, 0, 0, Math.PI * 2);
    ctx.fill();

    if (ball.shotType !== 'normal' && ball.inPlay) {
      const rgb = ball.shotType === 'drive' ? '255, 65, 40' : '80, 200, 255';
      ball.trail.forEach((t, i) => {
        const tp = project(t.x, t.y, t.z);
        const a = (i + 1) / ball.trail.length;
        ctx.fillStyle = `rgba(${rgb}, ${a * 0.5})`;
        ctx.beginPath();
        ctx.arc(tp.x, tp.y, Math.max(2, ball.r * tp.s * a), 0, Math.PI * 2);
        ctx.fill();
      });
    }

    const bp = project(ball.x, ball.y, ball.z);
    const br = Math.max(3, ball.r * bp.s);
    const bGrad = ctx.createRadialGradient(bp.x - br*0.3, bp.y - br*0.3, br*0.1, bp.x, bp.y, br);
    if (ball.shotType === 'drive') {
      bGrad.addColorStop(0, '#fff080'); bGrad.addColorStop(0.5, '#ff4528'); bGrad.addColorStop(1, '#aa1500');
    } else if (ball.shotType === 'cut') {
      bGrad.addColorStop(0, '#e0faff'); bGrad.addColorStop(0.5, '#40c4ff'); bGrad.addColorStop(1, '#006699');
    } else {
      bGrad.addColorStop(0, '#fff4cc'); bGrad.addColorStop(0.6, '#ffa500'); bGrad.addColorStop(1, '#cc6600');
    }
    ctx.fillStyle = bGrad;
    ctx.beginPath();
    ctx.arc(bp.x, bp.y, br, 0, Math.PI * 2);
    ctx.fill();
  };

  if (state !== 'menu' && ball.z >= 0.5) drawBallObj();
  drawNet3D();
  if (state !== 'menu' && ball.z < 0.5) drawBallObj();

  if (state !== 'menu') drawRacket(player, '#d92626', '#d4a373', true);
  drawHitEffects();

  if (state === 'menu') {
    ctx.fillStyle = 'rgba(0,0,0,0.62)';
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#ffd700'; ctx.font = 'bold 44px Malgun Gothic'; ctx.textAlign = 'center';
    ctx.fillText('맛드라이브 3D 탁구', W/2, 185);
    ctx.fillStyle = '#e0e8f5'; ctx.font = '22px Malgun Gothic';
    ctx.fillText('난이도를 선택하세요', W/2, 240);
    for (const b of btns) {
      ctx.fillStyle = b.color;
      ctx.fillRect(b.x, b.y, b.w, b.h);
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 2.5;
      ctx.strokeRect(b.x, b.y, b.w, b.h);
      ctx.fillStyle = '#fff'; ctx.font = 'bold 22px Malgun Gothic';
      ctx.fillText(b.label, W/2, b.y + 37);
    }
    ctx.fillStyle = '#ffd700';
    ctx.beginPath(); ctx.arc(mx, my, 6, 0, Math.PI * 2); ctx.fill();
    return;
  }

  ctx.textAlign = 'center';
  ctx.fillStyle = '#fff'; ctx.font = 'bold 40px Malgun Gothic';
  ctx.fillText(`${aiScore}  :  ${playerScore}`, W/2, 50);
  ctx.fillStyle = '#ffd700'; ctx.font = '18px Malgun Gothic';
  ctx.fillText(serveTurn === 'player' ? '서브: 나 (클릭)' : '서브: AI', W/2, 78);
  ctx.fillStyle = '#b4c8dc'; ctx.textAlign = 'left';
  ctx.fillText(`난이도: ${DIFFS[currentDiff].name}`, 28, 38);

  const spinTxt = keys.ArrowLeft ? '축회전 ' : (keys.ArrowRight ? '축회전 ' : '');
  const shotTxt = keys.ArrowUp ? '드라이브(↑)' : (keys.ArrowDown ? '커트(↓)' : '일반');
  const indicatorColor = keys.ArrowUp ? '#ff7b54' : (keys.ArrowDown ? '#66d9ff' : '#e0e8f5');
  ctx.fillStyle = 'rgba(0,0,0,0.45)';
  ctx.fillRect(24, H - 78, 220, 42);
  ctx.fillStyle = indicatorColor; ctx.font = 'bold 18px Malgun Gothic';
  ctx.fillText(`대기 구질: ${spinTxt}${shotTxt}`, 36, H - 51);

  if (feedbackTimer > 0) {
    ctx.textAlign = 'center'; ctx.fillStyle = feedbackColor; ctx.font = 'bold 28px Malgun Gothic';
    ctx.fillText(feedback, W/2, 138);
    feedbackTimer--;
  }

  ctx.textAlign = 'center'; ctx.fillStyle = '#ffd8a8'; ctx.font = '15px Malgun Gothic';
  ctx.fillText('방향키+클릭 → ↑:드라이브 / ↓:커트 / ←·→:라켓 축 1회전 | 빠른 타이밍(PERFECT)일수록 구질·스핀 강화!', W/2, H - 16);

  if (state === 'gameover') {
    const elapsed = (performance.now() - victoryStartedAt) / 1000;
    const won = winnerText === '플레이어 승리!';
    ctx.fillStyle = 'rgba(0,0,0,0.76)';
    ctx.fillRect(0, 0, W, H);

    if (won) {
      // 승리 시 반짝이는 광선과 폭죽 파티클
      const cx = W / 2, cy = H / 2 - 30;
      for (let i = 0; i < 28; i++) {
        const a = i * Math.PI * 2 / 28 + elapsed * 0.65;
        const inner = 65 + 10 * Math.sin(elapsed * 4 + i);
        const outer = 175 + 18 * Math.sin(elapsed * 3 + i * 0.7);
        ctx.strokeStyle = i % 2 ? 'rgba(255,190,40,0.65)' : 'rgba(255,245,170,0.8)';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(a) * inner, cy + Math.sin(a) * inner);
        ctx.lineTo(cx + Math.cos(a) * outer, cy + Math.sin(a) * outer);
        ctx.stroke();

        const px = cx + Math.cos(a + elapsed * 0.3) * (190 + 25 * Math.sin(elapsed * 2 + i));
        const py = cy + Math.sin(a + elapsed * 0.3) * (125 + 20 * Math.cos(elapsed * 2 + i));
        ctx.fillStyle = i % 3 ? '#ffd84a' : '#ffffff';
        ctx.beginPath();
        ctx.arc(px, py, 2.5 + 1.5 * Math.sin(elapsed * 5 + i), 0, Math.PI * 2);
        ctx.fill();
      }

      const bounce = Math.sin(elapsed * 5) * 8;
      ctx.save();
      ctx.translate(0, bounce);
      ctx.shadowColor = '#ff9f1c';
      ctx.shadowBlur = 32;
      ctx.fillStyle = '#ffd700';
      ctx.font = 'bold 54px Malgun Gothic';
      ctx.fillText('🏆 플레이어 승리!', W / 2, H / 2 - 18);
      ctx.restore();

      ctx.fillStyle = '#fff4c2';
      ctx.font = 'bold 20px Malgun Gothic';
      ctx.fillText('PERFECT MATCH!', W / 2, H / 2 + 35);
    } else {
      ctx.fillStyle = '#ff7777';
      ctx.font = 'bold 44px Malgun Gothic';
      ctx.fillText(winnerText, W / 2, H / 2 - 20);
    }

    ctx.fillStyle = '#fff';
    ctx.font = '22px Malgun Gothic';
    ctx.fillText('클릭하여 난이도 선택으로 돌아가기', W / 2, H / 2 + 85);
  }
}

function loop() {
  update();
  draw();
  requestAnimationFrame(loop);
}
loop();
</script>
</body>
</html>
"""

components.html(game_html, height=790)
