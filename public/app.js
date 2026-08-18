// Radio Mosquito — buzzy client
(async () => {
  const audio = document.getElementById('player');
  const playBtn = document.getElementById('play');
  const playGlyph = document.getElementById('playGlyph');
  const npTitle = document.getElementById('npTitle');
  const npArtist = document.getElementById('npArtist');
  const skipBtn = document.getElementById('skip');
  const shareBtn = document.getElementById('share');
  const swatEl = document.getElementById('swatCount');
  const swarmEl = document.getElementById('swarm');
  const skipCountEl = document.getElementById('skipCount');
  const modalAbout = document.getElementById('modalAbout');

  let tracks = [];
  try {
    tracks = await (await fetch('tracks.json')).json();
  } catch (e) {
    npTitle.textContent = '⚠️ non riesco a caricare la playlist';
    return;
  }

  // Shuffle order that persists per session
  const order = shuffle([...Array(tracks.length).keys()]);
  let ptr = 0;

  function shuffle(a) {
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }

  function currentTrack() { return tracks[order[ptr % order.length]]; }

  function loadTrack(autoplay = true) {
    const t = currentTrack();
    audio.src = t.src;
    npTitle.textContent = t.title;
    npArtist.textContent = `${t.artist} · ${t.year}`;
    document.title = `🦟 ${t.title} — Radio Mosquito`;
    if (autoplay) audio.play().catch(() => {
      playGlyph.textContent = '▶';
      playBtn.classList.remove('playing');
    });
  }

  function nextTrack() { ptr++; loadTrack(true); }

  audio.addEventListener('ended', nextTrack);
  audio.addEventListener('playing', () => {
    playGlyph.textContent = '❚❚';
    playBtn.classList.add('playing');
  });
  audio.addEventListener('pause', () => {
    playGlyph.textContent = '▶';
    playBtn.classList.remove('playing');
  });

  // First interaction = load + play
  playBtn.addEventListener('click', () => {
    if (!audio.src) { loadTrack(true); return; }
    if (audio.paused) audio.play(); else audio.pause();
  });

  // ============ SKIP (1 per hour) ============
  const SKIP_COOLDOWN_MS = 60 * 60 * 1000;
  function lastSkip() { return parseInt(localStorage.getItem('rm.lastSkip') || '0'); }
  function updateSkip() {
    const remain = Math.max(0, SKIP_COOLDOWN_MS - (Date.now() - lastSkip()));
    if (remain > 0) {
      skipBtn.disabled = true;
      const mins = Math.ceil(remain / 60000);
      skipCountEl.textContent = `(fra ${mins}m)`;
    } else {
      skipBtn.disabled = false;
      skipCountEl.textContent = '';
    }
  }
  skipBtn.addEventListener('click', () => {
    if (Date.now() - lastSkip() < SKIP_COOLDOWN_MS) return;
    localStorage.setItem('rm.lastSkip', String(Date.now()));
    updateSkip();
    nextTrack();
    triggerSplat(skipBtn.getBoundingClientRect());
  });
  updateSkip();
  setInterval(updateSkip, 30000);

  // ============ SHARE ============
  shareBtn.addEventListener('click', async () => {
    const url = location.origin + location.pathname;
    const text = "🦟 Radio Mosquito — l'unica radio che ti tiene sveglio";
    if (navigator.share) {
      try { await navigator.share({title: 'Radio Mosquito', text, url}); } catch {}
    } else {
      try { await navigator.clipboard.writeText(url); shareBtn.textContent = '✓ link copiato'; setTimeout(() => shareBtn.textContent = '✉️ manda una Zanz', 1800); } catch {}
    }
  });

  // ============ CURSOR SWARM ============
  const mini = [];
  const N_MINI = 3;
  for (let i = 0; i < N_MINI; i++) {
    const el = document.createElement('div');
    el.className = 'mini-zanz';
    el.textContent = '🦟';
    el.style.left = '50%'; el.style.top = '50%';
    swarmEl.appendChild(el);
    mini.push({el, x: window.innerWidth/2, y: window.innerHeight/2, tx: 0, ty: 0, delay: 0.05 + i*0.08});
  }
  let mouseX = window.innerWidth/2, mouseY = window.innerHeight/2;
  window.addEventListener('mousemove', (e) => { mouseX = e.clientX; mouseY = e.clientY; });
  window.addEventListener('touchmove', (e) => { if (e.touches[0]) { mouseX = e.touches[0].clientX; mouseY = e.touches[0].clientY; } });

  function animateSwarm() {
    mini.forEach((m, i) => {
      // Erratic mosquito flight — target with jitter
      m.tx = mouseX + Math.sin(Date.now()/(300+i*100)) * (30 + i*15);
      m.ty = mouseY + Math.cos(Date.now()/(350+i*80))  * (30 + i*15);
      m.x += (m.tx - m.x) * m.delay;
      m.y += (m.ty - m.y) * m.delay;
      m.el.style.transform = `translate(${m.x - 7}px, ${m.y - 7}px)`;
    });
    requestAnimationFrame(animateSwarm);
  }
  animateSwarm();

  // ============ SWAT ============
  let swatCount = parseInt(localStorage.getItem('rm.swat') || '0');
  function renderSwat() { swatEl.textContent = String(swatCount).padStart(4, '0'); }
  renderSwat();

  document.body.addEventListener('click', (e) => {
    // If click near a mini mosquito, kill it (respawn after 5s)
    mini.forEach((m) => {
      const dx = e.clientX - m.x;
      const dy = e.clientY - m.y;
      if (Math.hypot(dx, dy) < 24 && m.el.style.opacity !== '0') {
        m.el.style.opacity = '0';
        triggerSplat({left: m.x-25, top: m.y-25});
        swatCount++;
        localStorage.setItem('rm.swat', String(swatCount));
        renderSwat();
        setTimeout(() => { m.el.style.opacity = '1'; }, 5000);
      }
    });
  });

  function triggerSplat(rect) {
    const s = document.createElement('div');
    s.className = 'splat';
    s.textContent = '💥';
    s.style.left = (rect.left ?? rect.x ?? 0) + 'px';
    s.style.top = (rect.top ?? rect.y ?? 0) + 'px';
    s.style.fontSize = '40px';
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 600);
  }

  // ============ ABOUT MODAL ============
  document.getElementById('about').addEventListener('click', (e) => {
    e.preventDefault();
    modalAbout.classList.add('open');
  });
  document.getElementById('closeAbout').addEventListener('click', () => {
    modalAbout.classList.remove('open');
  });
  modalAbout.addEventListener('click', (e) => {
    if (e.target === modalAbout) modalAbout.classList.remove('open');
  });

  // ============ KONAMI CODE → BONUS ============
  const konami = ['ArrowUp','ArrowUp','ArrowDown','ArrowDown','ArrowLeft','ArrowRight','ArrowLeft','ArrowRight','b','a'];
  let seq = [];
  window.addEventListener('keydown', (e) => {
    seq.push(e.key.toLowerCase());
    if (seq.length > konami.length) seq.shift();
    if (JSON.stringify(seq) === JSON.stringify(konami.map(k => k.toLowerCase()))) {
      alert('🦟 CHEAT MODE ATTIVATO\n\nZanz è impressionato.\n\n(In arrivo: whack-a-mole. Per ora: goditi il pitch shift a manetta.)');
      seq = [];
    }
  });

  // ============ WHATS PLAYING VISIBILITY (mobile hint) ============
  audio.addEventListener('waiting', () => { npTitle.textContent = '~ caricando la zanzara ~'; });
  audio.addEventListener('error', () => { npTitle.textContent = '⚠️ zanzara persa in volo'; });

})();
