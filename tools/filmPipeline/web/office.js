// Văn phòng 3D của RocesFilm: mỗi phòng ban một nhân viên AI ngồi máy tính.
// Đang làm: gõ phím, màn hình chạy chữ. Xong mỗi bước: nhân viên đứng dậy mang hồ sơ sang Phòng Duyệt, đóng dấu ĐẠT / CHƯA ĐẠT;
// chưa đạt thì người duyệt mang hồ sơ “cần sửa” trả về tận bàn. Có phòng nghỉ, nhãn trạng thái trên đầu, bảng đếm và thông báo nổi.
import * as THREE from 'three';
import { OrbitControls } from '/vendor/OrbitControls.js';

const COLORS = {
  director: 0xa78bfa, research: 0x38bdf8, writer: 0xf472b6, art: 0xfb923c, dop: 0x34d399,
  camera: 0x60a5fa, sound: 0xfacc15, edit: 0xf87171, publish: 0x2dd4bf, review: 0xfbbf24,
};
// vị trí phòng (x, z), cửa hướng về hành lang Phòng Duyệt ở giữa
const ROOMS = {
  research: [-12, -7.5], writer: [-4, -7.5], art: [4, -7.5], dop: [12, -7.5],
  camera: [-12, 7.5], sound: [-4, 7.5], edit: [4, 7.5], publish: [12, 7.5],
  director: [-22, 0], review: [0, 0],
};
const LOUNGE = [20.5, 7.5];
const BAD = ['lỗi', 'chờ bạn', 'chặn'];
const ROOM_W = 7, ROOM_D = 6;
const SKIN = [0xf1c27d, 0xe0ac69, 0xc68642, 0xffdbac, 0x8d5524];

export function createOffice(container, onPick) {
  const W = () => container.clientWidth, H = () => container.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b0a1a);
  scene.fog = new THREE.Fog(0x0b0a1a, 60, 110);
  const camera = new THREE.PerspectiveCamera(42, W() / H(), 0.1, 300);
  camera.position.set(-1, 23, 27);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(-1, 0, 2);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.45;
  controls.minDistance = 10; controls.maxDistance = 75;
  controls.update();

  scene.add(new THREE.HemisphereLight(0xe0e7ff, 0x312e81, 1.25));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(-15, 35, 20);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -35, right: 30, top: 20, bottom: -20, near: 1, far: 90 });
  scene.add(sun);

  const mat = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.75, ...o });
  const box = (w, h, d, m, x = 0, y = 0, z = 0) => {
    const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
    b.position.set(x, y, z); b.castShadow = b.receiveShadow = true; return b;
  };

  // sàn công ty
  const floor = box(58, 0.2, 26, mat(0x1c1a36), -3, -0.1, 0);
  floor.castShadow = false;
  scene.add(floor);
  const grid = new THREE.GridHelper(58, 58, 0x2a2550, 0x1d1a3a);
  grid.position.set(-3, 0.01, 0); grid.scale.z = 26 / 58;
  scene.add(grid);
  // hành lang Phòng Duyệt (dải ngang ở giữa, như sơ đồ)
  scene.add(box(32, 0.04, 3.6, mat(0x4a3412, { emissive: 0x2a1a05 }), 0, 0.02, 0));
  {
    // chữ PHÒNG DUYỆT trên sàn hành lang + logo công ty
    const c = document.createElement('canvas'); c.width = 1024; c.height = 128;
    const g = c.getContext('2d'); g.fillStyle = 'rgba(251,191,36,.55)'; g.font = 'bold 64px system-ui, Segoe UI, sans-serif';
    g.fillText('🕵️ PHÒNG DUYỆT · mọi bước đều qua đây', 30, 86);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(16, 2), new THREE.MeshBasicMaterial({ map: t, transparent: true }));
    m.rotation.x = -Math.PI / 2; m.position.set(-8, 0.05, 0.9); scene.add(m);
  }
  const tex = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };

  function label(text, sub, color) {
    const c = tex(512, 170), t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false }));
    s.scale.set(4.8, 1.6, 1);
    s.userData.draw = (title, line, pct, col) => {
      const g = c.getContext('2d');
      g.clearRect(0, 0, 512, 170);
      g.fillStyle = 'rgba(15,13,35,.88)'; g.strokeStyle = '#' + (col ?? color).toString(16).padStart(6, '0'); g.lineWidth = 5;
      g.beginPath(); g.roundRect(6, 6, 500, 158, 22); g.fill(); g.stroke();
      g.fillStyle = '#fff'; g.font = 'bold 44px system-ui, Segoe UI, sans-serif'; g.fillText(title, 26, 60);
      g.fillStyle = '#c4b5fd'; g.font = '32px system-ui, Segoe UI, sans-serif'; g.fillText(line.slice(0, 30), 26, 106);
      g.fillStyle = '#2a2550'; g.fillRect(26, 126, 460, 16);
      g.fillStyle = '#' + (col ?? color).toString(16).padStart(6, '0'); g.fillRect(26, 126, 460 * Math.max(0, Math.min(1, pct)), 16);
      t.needsUpdate = true;
    };
    s.userData.draw(text, sub, 0);
    return s;
  }

  function textSprite(w, h) {
    const c = tex(256, Math.round(256 * h / w)), t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false }));
    s.scale.set(w, h, 1);
    let last = '';
    s.userData.set = (text, bg, fg = '#fff') => {
      s.visible = !!text;
      if (!text || text + bg === last) return;
      last = text + bg;
      const g = c.getContext('2d');
      g.clearRect(0, 0, c.width, c.height);
      if (bg !== 'transparent') { g.fillStyle = bg; g.beginPath(); g.roundRect(4, 4, c.width - 8, c.height - 8, c.height / 2 - 4); g.fill(); }
      g.fillStyle = fg; g.font = `bold ${Math.round(c.height * 0.5)}px system-ui, Segoe UI, sans-serif`;
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, c.width / 2, c.height / 2 + 2);
      t.needsUpdate = true;
    };
    return s;
  }

  function person(shirt, skin, seated = true, hairColor = 0x1c1917) {
    const p = new THREE.Group(), m = mat(shirt), sk = mat(skin), pants = mat(0x1f2937);
    const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.3, 0.75, 14), m);
    torso.position.y = seated ? 0.98 : 1.18; torso.castShadow = true; p.add(torso);
    const head = new THREE.Group(); head.position.y = seated ? 1.6 : 1.8; p.add(head);
    const skull = new THREE.Mesh(new THREE.SphereGeometry(0.24, 18, 14), sk); skull.castShadow = true; head.add(skull);
    const hair = new THREE.Mesh(new THREE.SphereGeometry(0.255, 18, 10, 0, Math.PI * 2, 0, Math.PI / 2), mat(hairColor));
    hair.rotation.x = -0.25; head.add(hair);
    const arms = [];
    for (const sx of [-1, 1]) {
      const a = new THREE.Group(); a.position.set(0.34 * sx, seated ? 1.28 : 1.48, 0); p.add(a);
      const upper = box(0.14, 0.6, 0.14, m, 0, -0.3, 0); a.add(upper);
      const hand = new THREE.Mesh(new THREE.SphereGeometry(0.08, 10, 8), sk); hand.position.y = -0.62; a.add(hand);
      arms.push(a);
    }
    const legs = [];
    for (const sx of [-1, 1]) {
      const l = new THREE.Group(); l.position.set(0.13 * sx, seated ? 0.62 : 0.8, 0); p.add(l);
      if (seated) { l.add(box(0.17, 0.17, 0.5, pants, 0, 0, 0.25)); l.add(box(0.15, 0.6, 0.15, pants, 0, -0.3, 0.48)); }
      else l.add(box(0.17, 0.8, 0.17, pants, 0, -0.4, 0));
      legs.push(l);
    }
    p.userData = { arms, legs, head, torso };
    return p;
  }

  function screenCanvas() {
    const c = tex(256, 160), t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return { c, t };
  }

  const rooms = {}, pickables = [];
  const glass = new THREE.MeshStandardMaterial({ color: 0x8b5cf6, transparent: true, opacity: 0.14, roughness: 0.1, metalness: 0.2 });

  function makeRoom(key, meta) {
    const [x, z] = ROOMS[key], color = COLORS[key] || 0x8b5cf6;
    const g = new THREE.Group(); g.position.set(x, 0, z); scene.add(g);
    const big = key === 'director', isReview = key === 'review';
    const w = big ? 6 : isReview ? 6 : ROOM_W, d = big ? 11 : isReview ? 3.4 : ROOM_D;
    const tile = box(w, 0.05, d, mat(color, { roughness: 0.9, transparent: true, opacity: 0.28 }), 0, 0.03, 0);
    tile.receiveShadow = true; g.add(tile);
    tile.userData.key = key; pickables.push(tile);
    if (!isReview) {
      // tường kính thấp, chừa cửa phía hành lang
      const doorSide = big ? 1 : (z < 0 ? 1 : -1);
      const wallH = 1.6;
      const walls = big
        ? [[0, -d / 2, w, 0.08], [0, d / 2, w, 0.08], [-w / 2, 0, 0.08, d], [w / 2, -d / 2 + (d / 2 - 1.2) / 2, 0.08, d / 2 - 1.2], [w / 2, d / 2 - (d / 2 - 1.2) / 2, 0.08, d / 2 - 1.2]]
        : [[0, -doorSide * d / 2, w, 0.08], [-w / 2, 0, 0.08, d], [w / 2, 0, 0.08, d],
           [-w / 4 - 0.6, doorSide * d / 2, w / 2 - 1.2, 0.08], [w / 4 + 0.6, doorSide * d / 2, w / 2 - 1.2, 0.08]];
      const trim = new THREE.MeshBasicMaterial({ color });
      for (const [wx, wz, ww, wd] of walls) {
        const m = box(ww, wallH, wd, glass, wx, wallH / 2, wz); m.castShadow = false; g.add(m);
        const edge = new THREE.Mesh(new THREE.BoxGeometry(ww + 0.02, 0.06, wd + 0.02), trim);
        edge.position.set(wx, wallH, wz); g.add(edge);
      }
      // đồ văn phòng: chậu cây, kệ sách
      const pot = new THREE.Group(); pot.position.set(-w / 2 + 0.6, 0, -d / 2 + 0.6); g.add(pot);
      pot.add(box(0.45, 0.45, 0.45, mat(0x78350f), 0, 0.22, 0));
      const leaf = new THREE.Mesh(new THREE.IcosahedronGeometry(0.5, 0), mat(0x16a34a, { flatShading: true }));
      leaf.position.y = 0.85; leaf.castShadow = true; pot.add(leaf);
      const shelf = new THREE.Group(); shelf.position.set(w / 2 - 0.45, 0, -d / 2 + 1.2); g.add(shelf);
      shelf.add(box(0.5, 1.4, 1.4, mat(0x3f3a6b), 0, 0.7, 0));
      for (let i = 0; i < 6; i++) shelf.add(box(0.3, 0.3, 0.16, mat([0xf472b6, 0x60a5fa, 0xfacc15, 0x34d399][i % 4]), -0.05, 0.4 + Math.floor(i / 3) * 0.45, -0.4 + (i % 3) * 0.3));
    }
    // bàn, ghế, máy tính
    const face = 1; // mọi màn hình quay về phía người xem để thấy đang chạy
    const desk = new THREE.Group(); g.add(desk);
    desk.position.set(0, 0, isReview ? -0.2 : big ? -1.5 : -0.4 * face);
    desk.rotation.y = face > 0 ? 0 : Math.PI;
    const wood = mat(0x6b4f3a), metal = mat(0x334155, { metalness: 0.5 });
    desk.add(box(2.2, 0.08, 1, wood, 0, 0.78, 0));
    for (const lx of [-1, 1]) desk.add(box(0.06, 0.78, 0.9, metal, lx * 1.0, 0.39, 0));
    desk.add(box(0.7, 0.03, 0.22, mat(0x111827), 0, 0.835, 0.15)); // bàn phím
    const scr = screenCanvas();
    const monitor = new THREE.Group(); monitor.position.set(0, 0.82, -0.25); desk.add(monitor);
    monitor.add(box(0.08, 0.3, 0.08, metal, 0, 0.15, 0));
    monitor.add(box(1.15, 0.72, 0.06, mat(0x0f172a), 0, 0.62, 0));
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(1.06, 0.64), new THREE.MeshBasicMaterial({ map: scr.t, toneMapped: false }));
    screen.position.set(0, 0.62, 0.035); monitor.add(screen);
    const screenLight = new THREE.PointLight(color, 0, 3); screenLight.position.set(0, 0.7, 0.4); monitor.add(screenLight);
    // ghế + người
    const chair = new THREE.Group(); chair.position.set(0, 0, 0.75); desk.add(chair);
    chair.add(box(0.6, 0.08, 0.55, mat(0x1e293b), 0, 0.5, 0));
    chair.add(box(0.6, 0.7, 0.08, mat(0x1e293b), 0, 0.88, 0.3));
    chair.add(box(0.08, 0.5, 0.08, metal, 0, 0.25, 0));
    const who = person(color, SKIN[Object.keys(ROOMS).indexOf(key) % SKIN.length]);
    who.rotation.y = Math.PI; chair.add(who); who.position.set(0, 0, 0.02);
    // nhãn trạng thái trên đầu + “z Z” khi rảnh
    const bubble = textSprite(1.9, 0.48); bubble.position.set(0, 2.45, 0); who.add(bubble);
    const zz = textSprite(0.9, 0.45); zz.position.set(0.45, 2.1, 0); who.add(zz);
    zz.userData.set('z Z', 'transparent', '#c4b5fd');
    // đèn trạng thái + bảng tên
    const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.22, 16, 12), new THREE.MeshBasicMaterial({ color: 0x64748b }));
    lamp.position.set(isReview ? 3.4 : w / 2 - 0.5, 1.6, isReview ? -1.2 : 0); g.add(lamp);
    const tag = label(`${meta.emoji} ${meta.name}`, 'chờ việc', color);
    // bảng tên đặt ở mép xa của phòng để không che màn hình đang chạy
    if (isReview) tag.position.set(9, 2.2, -0.2);
    else if (big) tag.position.set(0, 4.4, 0);
    else tag.position.set(0, z < 0 ? 2.9 : 2.0, -d / 2 - (z < 0 ? 0 : 0.2));
    g.add(tag);
    if (isReview) {
      // khay hồ sơ + con dấu
      desk.add(box(0.5, 0.12, 0.35, mat(0x92400e), -0.8, 0.88, 0.1));
      const stamp = new THREE.Group(); stamp.position.set(0.75, 0.86, 0.15); desk.add(stamp);
      stamp.add(box(0.18, 0.08, 0.18, mat(0xdc2626), 0, 0.04, 0));
      const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.05, 0.22, 10), wood); handle.position.y = 0.19; stamp.add(handle);
      rooms[key + 'Stamp'] = stamp;
    }
    if (big) {
      // màn hình lớn của Giám đốc: tiến độ 8 phòng
      const wall = screenCanvas();
      wall.c.width = 512; wall.c.height = 300;
      const tv = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 2.4), new THREE.MeshBasicMaterial({ map: wall.t, toneMapped: false }));
      tv.position.set(0, 2.4, -d / 2 + 0.1); g.add(tv);
      rooms.directorWall = wall;
    }
    rooms[key] = { g, who, scr, screenLight, lamp, tag, color, status: 'chờ', task: '', pct: 0, seed: Math.random() * 100, lines: [], meta, desk, bubble, zz, away: 0, redo: 0 };
  }

  // ---------- phòng nghỉ ----------
  {
    const [x, z] = LOUNGE, g = new THREE.Group(); g.position.set(x, 0, z); scene.add(g);
    g.add(box(7, 0.05, 6, mat(0x7c3aed, { roughness: 0.9, transparent: true, opacity: 0.22 }), 0, 0.03, 0));
    const sofa = mat(0x4c1d95);
    g.add(box(3.2, 0.45, 1, sofa, 0, 0.3, 2)); g.add(box(3.2, 0.8, 0.3, sofa, 0, 0.6, 2.45));
    for (const sx of [-1, 1]) g.add(box(0.3, 0.6, 1, sofa, sx * 1.6, 0.4, 2));
    g.add(box(1.6, 0.06, 0.8, mat(0x6b4f3a), 0, 0.45, 0.6));
    for (const lx of [-0.7, 0.7]) g.add(box(0.06, 0.45, 0.06, mat(0x334155), lx, 0.22, 0.6));
    const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.07, 0.14, 12), mat(0xffffff)); cup.position.set(0.3, 0.55, 0.6); g.add(cup);
    // máy pha cà phê
    g.add(box(1.2, 0.9, 0.6, mat(0x3f3a6b), 2.6, 0.45, -2.3));
    g.add(box(0.5, 0.6, 0.4, mat(0x111827, { metalness: 0.6 }), 2.6, 1.2, -2.3));
    const cl = new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 6), new THREE.MeshBasicMaterial({ color: 0x22c55e })); cl.position.set(2.75, 1.35, -2.09); g.add(cl);
    const pot = new THREE.Group(); pot.position.set(-2.9, 0, -2.4); g.add(pot);
    pot.add(box(0.5, 0.5, 0.5, mat(0x78350f), 0, 0.25, 0));
    const leaf = new THREE.Mesh(new THREE.IcosahedronGeometry(0.6, 0), mat(0x16a34a, { flatShading: true })); leaf.position.y = 1; leaf.castShadow = true; pot.add(leaf);
    const lt = label('☕ Phòng nghỉ', 'thư giãn giữa các ca', 0x7c3aed); lt.position.set(0, 2.0, -3.2); g.add(lt);
  }

  // ---------- bảng đếm + thông báo nổi ----------
  if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
  const hud = document.createElement('div');
  hud.style.cssText = 'position:absolute;right:12px;top:12px;background:rgba(15,13,35,.82);border:1px solid #3b3566;border-radius:10px;padding:8px 12px;font:13px system-ui,Segoe UI,sans-serif;color:#e9e5ff;pointer-events:none;line-height:1.6';
  container.appendChild(hud);
  const toast = document.createElement('div');
  toast.style.cssText = 'position:absolute;left:50%;top:14px;transform:translateX(-50%);background:rgba(30,27,75,.92);border:1px solid #a78bfa;border-radius:10px;padding:8px 14px;font:14px system-ui,Segoe UI,sans-serif;color:#fff;pointer-events:none;opacity:0;transition:opacity .4s;white-space:nowrap';
  container.appendChild(toast);
  let toastT = null;
  function say(text) {
    toast.textContent = text; toast.style.opacity = 1;
    clearTimeout(toastT); toastT = setTimeout(() => toast.style.opacity = 0, 3500);
  }
  const dot = c => `<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${c};margin:0 4px 0 10px"></span>`;
  function drawHud() {
    const busy = Object.keys(ROOMS).filter(k => rooms[k] && rooms[k].status === 'đang làm').length;
    hud.innerHTML = `<b>${busy ? '⌨ ' + busy + ' phòng đang làm việc' : '☕ Chưa phòng nào làm'}</b> · ${new Date().toLocaleTimeString('vi-VN')}<br>`
      + dot('#a78bfa') + 'đang làm' + dot('#22c55e') + 'xong' + dot('#64748b') + 'chờ việc' + dot('#ef4444') + 'lỗi / chờ bạn';
  }
  const nameOf = k => rooms[k] ? `${rooms[k].meta.emoji} ${rooms[k].meta.name}` : k;

  // ---------- người đi lại: nộp hồ sơ sang Phòng Duyệt, người duyệt trả hồ sơ cần sửa ----------
  const couriers = [];
  const queue = [];
  const reviewSpot = new THREE.Vector3(0, 0, 1.35);
  function doorOf(key) {
    const [x, z] = ROOMS[key];
    if (key === 'director') return new THREE.Vector3(x + 3.6, 0, z + 2);
    return new THREE.Vector3(x, 0, z + (z < 0 ? ROOM_D / 2 + 0.6 : -ROOM_D / 2 - 0.6));
  }
  function deskOf(key) {
    const r = rooms[key]; const p = new THREE.Vector3(); r.who.getWorldPosition(p); p.y = 0;
    p.x += 1.3;
    return p;
  }
  function route(key) {
    const door = doorOf(key);
    const hall = key === 'director' ? new THREE.Vector3(-6, 0, 1.35) : new THREE.Vector3(door.x, 0, Math.sign(ROOMS[key][1] || 1) * 1.0 + 0.35);
    return [deskOf(key), door, hall, reviewSpot];
  }
  const busyWith = (key, kind) => queue.concat(couriers).some(c => c.key === key && c.kind === kind);
  function sendToReview(key, ok, text) {
    if (!rooms[key]) key = 'director';
    if (busyWith(key, 'deliver')) return;
    if (queue.length > 4) queue.shift();
    queue.push({ key, ok, text, kind: 'deliver' });
  }
  const lastFix = {};
  function returnFix(key) {
    if (!rooms[key] || busyWith(key, 'fix') || Date.now() - (lastFix[key] || 0) < 15000) return;
    lastFix[key] = Date.now();
    if (queue.length > 4) queue.shift();
    queue.push({ key, kind: 'fix' });
  }
  function startCourier() {
    if (couriers.length >= 3 || !queue.length) return;
    const job = queue[0];
    // người duyệt chỉ đi một chuyến một lúc
    if (job.kind === 'fix' && couriers.some(c => c.kind === 'fix')) return;
    queue.shift();
    const { key, kind } = job;
    const r = rooms[key], rv = rooms.review;
    let p, folder, path;
    if (kind === 'deliver') {
      // chính nhân viên của phòng đứng dậy mang hồ sơ đi
      p = person(r.color, SKIN[Object.keys(ROOMS).indexOf(key) % SKIN.length], false);
      folder = box(0.42, 0.06, 0.32, mat(0xfde68a), 0, 1.25, 0.32);
      path = route(key);
      r.away++;
      say(`${nameOf(key)} nộp kết quả cho 🕵️ Phòng Duyệt`);
    } else {
      // người duyệt (tóc bạc) mang hồ sơ “cần sửa” về tận bàn
      p = person(COLORS.review, 0xffdbac, false, 0xd1d5db);
      folder = box(0.42, 0.06, 0.32, mat(0xef4444, { emissive: 0x7f1d1d }), 0, 1.25, 0.32);
      path = route(key).reverse();
      path[0] = rv ? deskOf('review') : reviewSpot;
      if (rv) rv.away++;
      say(`🕵️ Phòng Duyệt trả ${nameOf(key)}: cần sửa`);
    }
    p.add(folder); scene.add(p);
    const bub = textSprite(1.9, 0.42); bub.position.y = 2.55; p.add(bub);
    bub.userData.set(kind === 'deliver' ? '📄 Nộp Phòng Duyệt' : '📄 Cần sửa', kind === 'deliver' ? 'rgba(161,98,7,.9)' : 'rgba(185,28,28,.9)');
    p.position.copy(path[0]);
    couriers.push({ ...job, p, folder, bub, path, i: 1, phase: 'go', wait: 0 });
  }
  function finish(c) {
    scene.remove(c.p); couriers.splice(couriers.indexOf(c), 1);
    const r = rooms[c.kind === 'deliver' ? c.key : 'review'];
    if (r) r.away = Math.max(0, r.away - 1);
  }
  function stepCourier(c, dt, t) {
    const speed = 5.5;
    if (c.phase === 'stamp' || c.phase === 'hand') {
      c.wait -= dt;
      const st = rooms.reviewStamp;
      if (c.phase === 'stamp' && st) st.position.y = 0.86 + Math.max(0, Math.sin((1.4 - c.wait) * 9)) * 0.25;
      c.p.userData.legs[0].rotation.x = c.p.userData.legs[1].rotation.x = 0;
      if (c.wait > 0) return;
      if (c.phase === 'stamp') {
        c.folder.material = mat(c.ok ? 0x22c55e : 0xef4444, { emissive: c.ok ? 0x14532d : 0x7f1d1d });
        flash(c.ok);
        if (c.ok) { say(`✅ Phòng Duyệt: ${nameOf(c.key)} ĐẠT`); c.bub.userData.set('✔ ĐẠT', 'rgba(21,128,61,.9)'); }
        else {
          // nộp lại hồ sơ cho người duyệt, người duyệt sẽ mang bản “cần sửa” về
          c.folder.visible = false; c.bub.userData.set('');
          lastFix[c.key] = 0; returnFix(c.key);
        }
      } else {
        c.folder.visible = false; c.bub.userData.set('');
      }
      c.phase = 'back'; c.path = c.path.slice().reverse(); c.i = 1;
      return;
    }
    const target = c.path[c.i];
    const d = target.clone().sub(c.p.position); d.y = 0;
    const len = d.length();
    if (len < 0.08) {
      c.i++;
      if (c.i >= c.path.length) {
        if (c.phase === 'go') { c.phase = c.kind === 'deliver' ? 'stamp' : 'hand'; c.wait = c.kind === 'deliver' ? 1.4 : 1.0; return; }
        finish(c); return;
      }
      return;
    }
    d.normalize();
    c.p.position.addScaledVector(d, Math.min(len, speed * dt));
    c.p.rotation.y = Math.atan2(d.x, d.z);
    const s = Math.sin(t * 12) * 0.6;
    c.p.userData.legs[0].rotation.x = s; c.p.userData.legs[1].rotation.x = -s;
    const carry = c.folder.visible;
    c.p.userData.arms[0].rotation.x = carry ? -0.9 : -s * 0.6; c.p.userData.arms[1].rotation.x = carry ? -0.9 : s * 0.6;
  }
  let flashT = 0, flashOk = true;
  const flashLight = new THREE.PointLight(0x22c55e, 0, 9); flashLight.position.set(0, 3, 0); scene.add(flashLight);
  function flash(ok) { flashT = 1; flashOk = ok; flashLight.color.set(ok ? 0x22c55e : 0xef4444); }

  // ---------- vẽ màn hình ----------
  const CODE = ['import film', 'review.step(…)', 'llm.call(claude)', 'for shot in scene:', '  prompt = compose()', 'vidiq.keywords()',
    'anchor = lock(face)', 'flow.t2v(prompt)', 'music.compose(mood)', 'capcut.timeline()', 'score >= 7 ?', 'publish.title()'];
  function drawScreen(r, t) {
    const g = r.scr.c.getContext('2d'), st = r.status;
    const col = '#' + r.color.toString(16).padStart(6, '0');
    if (st === 'đang làm') {
      g.fillStyle = '#0b1020'; g.fillRect(0, 0, 256, 160);
      g.font = '13px Consolas, monospace';
      const off = Math.floor(t * 6 + r.seed);
      for (let i = 0; i < 8; i++) {
        g.fillStyle = i === 7 ? '#fff' : ['#a78bfa', '#38bdf8', '#34d399', '#fbbf24'][(off + i) % 4];
        const line = CODE[(off + i) % CODE.length];
        g.fillText(i === 7 ? line.slice(0, Math.floor((t * 14) % (line.length + 4))) + '▌' : line, 10, 18 + i * 15);
      }
      g.fillStyle = col; g.fillRect(0, 136, 256, 24);
      g.fillStyle = '#0b1020'; g.font = 'bold 12px system-ui'; g.fillText((r.task || 'đang làm').slice(0, 34), 8, 152);
      g.fillStyle = 'rgba(255,255,255,.85)'; g.fillRect(200, 140, 50 * r.pct, 6);
    } else if (st === 'xong') {
      g.fillStyle = '#052e16'; g.fillRect(0, 0, 256, 160);
      g.fillStyle = '#22c55e'; g.font = 'bold 72px system-ui'; g.fillText('✓', 100, 98);
      g.font = '14px system-ui'; g.fillText('ĐÃ QUA PHÒNG DUYỆT', 52, 135);
    } else if (['lỗi', 'chờ bạn', 'chặn'].includes(st)) {
      g.fillStyle = Math.floor(t * 2) % 2 ? '#450a0a' : '#7f1d1d'; g.fillRect(0, 0, 256, 160);
      g.fillStyle = '#fecaca'; g.font = 'bold 64px system-ui'; g.fillText('!', 116, 92);
      g.font = '14px system-ui'; g.fillText(st === 'lỗi' ? 'GẶP LỖI' : 'CHỜ BẠN XỬ LÝ', 70, 132);
    } else {
      g.fillStyle = '#0f0d23'; g.fillRect(0, 0, 256, 160);
      g.fillStyle = 'rgba(167,139,250,.5)'; g.font = 'bold 26px system-ui';
      g.fillText('RocesFilm', 62 + Math.sin(t * 0.7 + r.seed) * 30, 88 + Math.cos(t * 0.5 + r.seed) * 22);
    }
    r.scr.t.needsUpdate = true;
  }
  function drawWall(t) {
    const w = rooms.directorWall; if (!w) return;
    const g = w.c.getContext('2d');
    g.fillStyle = '#0f0d23'; g.fillRect(0, 0, 512, 300);
    g.fillStyle = '#c4b5fd'; g.font = 'bold 26px system-ui'; g.fillText('TIẾN ĐỘ 8 PHÒNG', 20, 38);
    const keys = ['research', 'writer', 'art', 'dop', 'camera', 'sound', 'edit', 'publish'];
    keys.forEach((k, i) => {
      const r = rooms[k]; if (!r) return;
      const y = 62 + i * 29;
      g.fillStyle = '#fff'; g.font = '18px system-ui'; g.fillText(r.meta.name.replace(/^\d+\.\s*/, ''), 20, y + 15);
      g.fillStyle = '#2a2550'; g.fillRect(200, y + 2, 290, 16);
      const pct = r.status === 'xong' ? 1 : r.pct;
      g.fillStyle = r.status === 'đang làm' ? (Math.floor(t * 3) % 2 ? '#a78bfa' : '#8b5cf6') : r.status === 'xong' ? '#22c55e' : ['lỗi', 'chờ bạn', 'chặn'].includes(r.status) ? '#ef4444' : '#475569';
      g.fillRect(200, y + 2, 290 * Math.max(pct, r.status === 'đang làm' ? 0.05 : 0), 16);
    });
    w.t.needsUpdate = true;
  }

  // ---------- cập nhật từ app ----------
  let lastReviewLog = null, primed = false;
  const BUBBLE = { 'đang làm': 'rgba(109,40,217,.92)', 'xong': 'rgba(21,128,61,.92)', 'lỗi': 'rgba(185,28,28,.92)', 'chờ bạn': 'rgba(161,98,7,.92)', 'chặn': 'rgba(161,98,7,.92)' };
  function update(meta, state) {
    for (const m of meta) if (!rooms[m.key] && ROOMS[m.key]) makeRoom(m.key, m);
    for (const m of meta) {
      const r = rooms[m.key]; if (!r) continue;
      const s = state[m.key] || { status: 'chờ', task: '' };
      const redo = Number(s.redo) || 0;
      // lần đầu chỉ ghi nhận trạng thái, không diễn lại lịch sử
      if (primed && m.key !== 'review' && m.key !== 'director') {
        if (r.status === 'đang làm' && s.status === 'xong') sendToReview(m.key, true, '');
        if (redo > r.redo) returnFix(m.key);
      }
      r.redo = redo;
      const xy = s.total ? ` ${s.done}/${s.total}` : '';
      r.bubble.userData.set({ 'đang làm': '⌨ Đang làm' + xy, 'xong': '✔ Xong', 'lỗi': '⚠ Lỗi', 'chờ bạn': '✋ Chờ bạn', 'chặn': '⛔ Bị chặn' }[s.status] || '', BUBBLE[s.status]);
      r.status = s.status; r.task = s.task || ''; r.pct = s.total ? s.done / s.total : (s.status === 'xong' ? 1 : 0);
      const sub = s.status === 'đang làm' ? (s.task || 'đang làm') : s.status + (s.total ? ` · ${s.done}/${s.total}` : '') + (s.redo ? ` · sửa ${s.redo} lần` : '');
      const col = s.status === 'xong' ? 0x22c55e : ['lỗi', 'chờ bạn', 'chặn'].includes(s.status) ? 0xef4444 : r.color;
      r.tag.userData.draw(`${m.emoji} ${m.name}`, sub, r.pct, col);
      r.lamp.material.color.set(col === r.color ? (s.status === 'đang làm' ? r.color : 0x64748b) : col);
      r.log = s.log || [];
    }
    // dòng mới trong nhật ký Phòng Duyệt = một hồ sơ vừa được chấm
    const log = (state.review && state.review.log) || [];
    if (lastReviewLog === null) lastReviewLog = log.length ? log[log.length - 1] : '';
    else {
      const idx = log.lastIndexOf(lastReviewLog);
      const fresh = idx >= 0 ? log.slice(idx + 1) : log.slice(-2);
      for (const line of fresh.slice(-3)) {
        const working = meta.map(m => m.key).find(k => k !== 'review' && k !== 'director' && (state[k] || {}).status === 'đang làm');
        if (/ĐẠT/.test(line)) sendToReview(working || 'director', !/CHƯA ĐẠT/.test(line), line);
      }
      if (log.length) lastReviewLog = log[log.length - 1];
    }
    primed = true;
    drawHud();
  }

  // ---------- chọn phòng ----------
  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
  let downAt = null;
  renderer.domElement.addEventListener('pointerdown', e => downAt = [e.clientX, e.clientY]);
  renderer.domElement.addEventListener('pointerup', e => {
    if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    ray.setFromCamera(mouse, camera);
    const hit = ray.intersectObjects(pickables)[0];
    if (hit && onPick) onPick(hit.object.userData.key, rooms[hit.object.userData.key]);
  });

  // ---------- vòng vẽ ----------
  const clock = new THREE.Clock();
  let screenTick = 0, hudTick = 0, alive = true;
  function frame() {
    if (!alive) return;
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.05), t = clock.elapsedTime;
    screenTick += dt;
    const redraw = screenTick > 0.1;
    for (const k in ROOMS) {
      const r = rooms[k]; if (!r) continue;
      const u = r.who.userData, work = r.status === 'đang làm';
      r.who.visible = r.away === 0;
      r.zz.visible = r.status === 'chờ' && k !== 'review';
      if (r.zz.visible) { r.zz.position.y = 2.1 + (t * 0.4 + r.seed) % 1 * 0.5; r.zz.material.opacity = 1 - (t * 0.4 + r.seed) % 1; }
      // phòng đang làm: sàn sáng nhịp nhàng
      r.g.children[0].material.opacity = work ? 0.3 + Math.sin(t * 3) * 0.12 : 0.28;
      if (work) {
        u.arms[0].rotation.x = -1.15 + Math.sin(t * 22 + r.seed) * 0.12;
        u.arms[1].rotation.x = -1.15 + Math.sin(t * 22 + r.seed + 1.7) * 0.12;
        u.head.rotation.x = 0.12 + Math.sin(t * 3 + r.seed) * 0.04;
        u.head.rotation.y = Math.sin(t * 0.9 + r.seed) * 0.15;
        r.screenLight.intensity = 1.2 + Math.sin(t * 8) * 0.3;
        r.lamp.scale.setScalar(1 + Math.sin(t * 6) * 0.15);
      } else {
        const done = r.status === 'xong';
        u.arms[0].rotation.x = u.arms[1].rotation.x = done ? -0.3 : -0.15;
        u.head.rotation.x = done ? -0.15 : Math.sin(t * 0.8 + r.seed) * 0.05;
        u.head.rotation.y = Math.sin(t * 0.4 + r.seed) * 0.4;
        u.torso.scale.y = 1 + Math.sin(t * 1.6 + r.seed) * 0.015;
        r.screenLight.intensity = done ? 0.4 : 0.1;
        r.lamp.scale.setScalar(['lỗi', 'chờ bạn', 'chặn'].includes(r.status) ? 1 + (Math.floor(t * 3) % 2) * 0.4 : 1);
      }
      if (redraw) drawScreen(r, t);
    }
    // Giám đốc ngó theo phòng đang làm
    const dir = rooms.director;
    if (dir) {
      const busy = Object.keys(ROOMS).find(k => rooms[k] && rooms[k].status === 'đang làm' && k !== 'director');
      dir.who.userData.head.rotation.y = busy ? Math.sin(t * 0.6) * 0.6 : 0;
    }
    if (redraw) { drawWall(t); screenTick = 0; }
    if ((hudTick += dt) > 1) { drawHud(); hudTick = 0; }
    startCourier();
    for (const c of couriers.slice()) stepCourier(c, dt, t);
    if (flashT > 0) { flashT -= dt; flashLight.intensity = Math.max(0, flashT) * 40; }
    controls.update();
    renderer.render(scene, camera);
  }
  frame();
  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); camera.aspect = W() / H(); camera.updateProjectionMatrix(); });
  ro.observe(container);
  return {
    update, sendToReview, returnFix,
    destroy() { alive = false; clearTimeout(toastT); ro.disconnect(); renderer.dispose(); container.innerHTML = ''; },
  };
}
