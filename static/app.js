// Range slider-ийн утгыг харуулах
document.querySelectorAll('input[type=range][data-out]').forEach(r => {
  const o = document.getElementById(r.dataset.out);
  const upd = () => { if (o) o.textContent = r.value; };
  r.addEventListener('input', upd); upd();
});

function confirmDelete() { return confirm('Устгах уу?'); }

// ---------------- Баяр хүргэх дэлгэц ----------------
function confetti(el, n = 80) {
  const colors = ['#58c27d', '#1cb0f6', '#ffc800', '#ff6b6b', '#8e6cf0', '#ff9600'];
  for (let i = 0; i < n; i++) {
    const s = document.createElement('i');
    s.style.left = Math.random() * 100 + '%';
    s.style.background = colors[i % colors.length];
    s.style.animationDelay = Math.random() * 0.6 + 's';
    s.style.animationDuration = 1.8 + Math.random() * 1.5 + 's';
    s.style.transform = `rotate(${Math.random() * 360}deg)`;
    el.appendChild(s);
  }
}
function closeCelebrate() {
  const c = document.getElementById('celebrate');
  if (c) { c.classList.add('out'); setTimeout(() => c.remove(), 250); }
}
const cel = document.getElementById('confetti');
if (cel) confetti(cel);

function toast(text) {
  const t = document.createElement('div');
  t.className = 'toast'; t.textContent = text;
  document.body.appendChild(t);
  setTimeout(() => t.classList.add('show'), 10);
  setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 300); }, 2600);
}

// ---------------- AI хүсэлт ----------------
async function callAI(url, target, body, btn) {
  const out = document.getElementById(target);
  out.innerHTML = '<div class="loading"><span></span><span></span><span></span> Сэтгэлч бодож байна… (30-60 сек)</div>';
  if (btn) btn.disabled = true;
  try {
    const res = await fetch(url, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body || {}),
    });
    const data = await res.json();
    out.innerHTML = '<div class="md">' + data.html + '</div>';
    return data;
  } catch (e) {
    out.innerHTML = '<p class="warn">Сервертэй холбогдож чадсангүй.</p>';
  } finally {
    if (btn) btn.disabled = false;
  }
}
document.querySelectorAll('button[data-ai]').forEach(b => {
  b.addEventListener('click', () => callAI(b.dataset.ai, b.dataset.target, {}, b));
});

function thoughtRecord() {
  const btn = document.getElementById('t-send');
  btn.addEventListener('click', async () => {
    const v = id => document.getElementById(id).value;
    const data = await callAI('/api/ai/reframe', 'ai-thought', {
      situation: v('t-situation'), thought: v('t-thought'), emotion: v('t-emotion'),
      intensity: v('t-intensity'), balanced: v('t-balanced'),
    }, btn);
    if (data && data.xp) toast(`+${data.xp} XP · Бодлоо цэгцэллээ!`);
    if (data && data.crisis) {
      document.getElementById('t-crisis').innerHTML = document.getElementById('crisis-tpl').innerHTML;
    }
  });
}

function stressPlan() {
  const btn = document.getElementById('s-send');
  btn.addEventListener('click', () => {
    const stressors = [...document.querySelectorAll('#stressors input:checked')].map(i => i.value);
    callAI('/api/ai/stress', 'ai-stress', {
      audience: btn.dataset.audience, stressors, details: document.getElementById('s-details').value,
    }, btn);
  });
}

// ---------------- Алхам алхмаар асуулт (хичээл шиг) ----------------
function stepper(formId, finishLabel, autoAdvance = false) {
  const form = document.getElementById(formId);
  const steps = [...form.querySelectorAll('.step')];
  const next = document.getElementById('next'), prev = document.getElementById('prev');
  const prog = document.getElementById('prog'), qc = document.getElementById('qcount');
  let i = 0;

  const answered = s => {
    const req = s.querySelector('input[required]');
    return !req || !!s.querySelector('input:checked');
  };
  const show = () => {
    steps.forEach((s, k) => s.classList.toggle('on', k === i));
    prev.style.visibility = i ? 'visible' : 'hidden';
    next.textContent = i === steps.length - 1 ? finishLabel : 'Үргэлжлүүлэх';
    next.disabled = !answered(steps[i]);
    prog.style.width = (i / steps.length * 100) + '%';
    if (qc) qc.textContent = `${i + 1}/${steps.length}`;
    window.scrollTo({top: 0, behavior: 'smooth'});
  };
  const go = () => {
    if (!answered(steps[i])) return;
    if (i === steps.length - 1) { prog.style.width = '100%'; form.submit(); return; }
    i++; show();
  };
  form.addEventListener('change', e => {
    next.disabled = !answered(steps[i]);
    if (autoAdvance && e.target.type === 'radio') setTimeout(go, 280);
  });
  next.addEventListener('click', go);
  prev.addEventListener('click', () => { if (i) { i--; show(); } });
  document.addEventListener('keydown', e => {
    if (e.target.tagName === 'TEXTAREA') return;
    if (e.key === 'Enter') { e.preventDefault(); go(); }
    const n = parseInt(e.key, 10);
    if (n >= 1) {
      const opt = steps[i].querySelectorAll('input[type=radio]')[n - 1];
      if (opt) { opt.checked = true; opt.dispatchEvent(new Event('change', {bubbles: true})); }
    }
  });
  show();
}

// Дасгалын алхмуудыг тэмдэглэх
function stepChecklist() {
  const boxes = [...document.querySelectorAll('#steplist input')];
  const prog = document.getElementById('prog'), hint = document.getElementById('done-hint');
  const upd = () => {
    const n = boxes.filter(b => b.checked).length;
    prog.style.width = (n / boxes.length * 100) + '%';
    hint.textContent = n === boxes.length ? 'Гайхалтай! Бүх алхмыг хийлээ 🎉' : `${n}/${boxes.length} алхам`;
  };
  boxes.forEach(b => b.addEventListener('change', upd)); upd();
}

// ---------------- Амьсгалын дасгал ----------------
function breathing(pattern) {
  const circle = document.getElementById('circle'), phase = document.getElementById('phase'),
        count = document.getElementById('count'), cyc = document.getElementById('cycles');
  let timer = null, cycles = 0;
  const stop = () => {
    clearTimeout(timer); timer = null;
    phase.textContent = 'Бэлэн үү?'; count.textContent = '';
    circle.style.transition = 'transform 1s ease'; circle.style.transform = 'scale(1)';
  };
  const run = (i, sec) => {
    const [label, dur] = pattern[i];
    if (sec === dur) {
      phase.textContent = label;
      circle.style.transition = `transform ${dur}s linear`;
      if (/ав/i.test(label)) circle.style.transform = 'scale(1.45)';
      if (/гарга/i.test(label)) circle.style.transform = 'scale(1)';
    }
    count.textContent = sec;
    timer = setTimeout(() => {
      if (sec > 1) return run(i, sec - 1);
      const ni = (i + 1) % pattern.length;
      if (ni === 0) cyc.textContent = `${++cycles} давталт хийлээ`;
      run(ni, pattern[ni][1]);
    }, 1000);
  };
  document.getElementById('bstart').onclick = () => { if (!timer) run(0, pattern[0][1]); };
  document.getElementById('bstop').onclick = stop;
}

// ---------------- Шугаман график ----------------
function drawLines(id, series, maxY) {
  const c = document.getElementById(id);
  if (!c) return;
  const data = JSON.parse(c.dataset.series || '[]');
  if (!data.length) return;
  const dpr = window.devicePixelRatio || 1;
  const W = c.clientWidth, H = c.height;
  c.width = W * dpr; c.height = H * dpr; c.style.height = H + 'px';
  const g = c.getContext('2d'); g.scale(dpr, dpr);
  const pad = {l: 28, r: 12, t: 10, b: 24};
  const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
  const x = i => pad.l + (data.length === 1 ? iw / 2 : i * iw / (data.length - 1));
  const y = v => pad.t + ih - v / maxY * ih;
  g.font = '700 11px Nunito, system-ui'; g.fillStyle = '#afafaf'; g.strokeStyle = '#efefef';
  for (let v = 0; v <= maxY; v += maxY / 5) {
    g.beginPath(); g.moveTo(pad.l, y(v)); g.lineTo(W - pad.r, y(v)); g.stroke();
    g.fillText(Math.round(v), 4, y(v) + 4);
  }
  const step = Math.ceil(data.length / 8);
  data.forEach((d, i) => { if (i % step === 0) g.fillText(d.d, x(i) - 14, H - 6); });
  series.forEach(([k, col]) => {
    g.strokeStyle = col; g.lineWidth = 4; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath();
    data.forEach((d, i) => i ? g.lineTo(x(i), y(d[k])) : g.moveTo(x(i), y(d[k])));
    g.stroke();
    g.fillStyle = '#fff'; g.lineWidth = 3;
    data.forEach((d, i) => { g.beginPath(); g.arc(x(i), y(d[k]), 5, 0, 7); g.fill(); g.stroke(); });
  });
}
