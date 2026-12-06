"""🎞 Phòng Quay phim AI: tạo clip bằng Google Flow trên tài khoản của bạn.

Flow không có API chính thức, nên app gọi công cụ mã nguồn mở gflow-cli (MIT, không thuộc Google):
nó mở Chrome thật với hồ sơ Flow bạn đã đăng nhập, dán prompt, chờ và tải clip về. Mỗi clip trừ credit Flow.
  Cài một lần:  pip install gflow-cli   rồi   playwright install chromium
  Đăng nhập:    nút "Đăng nhập tài khoản Flow" trong 🧰 Công cụ (gflow auth login --profile <tên> --browser chrome)
Hết credit → app DỪNG và báo; bạn đăng nhập tài khoản khác (tên hồ sơ mới) rồi bấm ▶ Chạy hết để làm tiếp.

VIDEO_ENGINE: flow (mặc định) | omni (Gemini Omni Flash qua API, tính tiền theo giây) | manual (bạn tự tạo trên Flow).
"""
import json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time



def env(k, d=""):
    return (os.environ.get(k) or d).strip()


class OutOfCredit(Exception):
    pass


class NeedLogin(Exception):
    pass


class FlowBlocked(Exception):
    """Lỗi Flow mà app không tự sửa được (tài khoản không có Flow, giao diện Flow đổi cần cập nhật gflow-cli, nội dung bị chặn...)."""


# Mã thoát của gflow-cli 0.112 (gflow_cli/errors.py EXIT_CODE_MAP)
RETRY_CODES = {6, 7, 9, 15, 26, 28}          # mạng, định dạng, hết giờ chờ, trình duyệt đóng, lấy nhầm media, đổi chế độ: thử lại
LOGIN_CODES = {3, 8, 12, 14, 38}             # hết phiên / chưa đăng nhập / kẹt màn chọn tài khoản
CREDIT_CODES = {37, 45}                      # thiếu credit
UPDATE_CODES = {23, 25, 31, 36}              # giao diện Flow đổi: cần cập nhật gflow-cli


def gflowCmd():
    """Lệnh gflow: chương trình gflow trên PATH, hoặc chạy qua python -m."""
    exe = env("FLOW_CLI") or shutil.which("gflow")
    if not exe:  # pip cài vào thư mục Scripts cạnh python.exe, có khi không nằm trong PATH
        for d in (os.path.dirname(sys.executable), os.path.join(os.path.dirname(sys.executable), "Scripts")):
            for n in ("gflow.exe", "gflow"):
                if os.path.isfile(os.path.join(d, n)):
                    exe = os.path.join(d, n)
    if exe:
        return [exe]
    try:
        import importlib.util
        if importlib.util.find_spec("gflow_cli"):
            return [sys.executable, "-m", "gflow_cli"]
    except Exception:
        pass
    return None


def run(args, timeout=1800):
    cmd = gflowCmd()
    if not cmd:
        raise FileNotFoundError("Chưa cài gflow-cli. Mở cửa sổ lệnh và chạy: pip install gflow-cli  rồi  playwright install chromium")
    kw = dict(capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # không bật cửa sổ đen
    return subprocess.run(cmd + args, **kw)


_tl = threading.local()  # hồ sơ Flow mà luồng hiện tại đang giữ (khi chạy song song)


def profileArgs():
    p = getattr(_tl, "profile", None) or env("FLOW_PROFILE")
    return ["--profile", p] if p else []


class Pool:
    """Mỗi hồ sơ Flow chỉ chạy được 1 lệnh mỗi lúc (Chromium không mở cùng hồ sơ hai lần), nên mỗi hồ sơ = 1 "thợ".
    Hồ sơ hết credit/lượt thì bỏ khỏi hàng và lệnh chuyển sang hồ sơ khác; hết sạch thì báo OutOfCredit như trước."""
    def __init__(self):
        main = env("FLOW_PROFILE")
        names = [main] if main else []
        if env("FLOW_MULTI_PROFILE", "on").lower() != "off":
            names += [p for p in profiles() if p != main]
        self.names = names or [""]
        self.q = queue.Queue()
        for n in self.names:
            self.q.put(n)
        self.spent = set()
        self.lock = threading.Lock()

    def size(self):
        return len(self.names)

    def run(self, fn):
        if getattr(_tl, "profile", None) is not None:  # đã giữ hồ sơ (gọi lồng nhau)
            return fn()
        while True:
            with self.lock:
                if len(self.spent) >= len(self.names):
                    raise OutOfCredit("mọi hồ sơ Flow đều hết lượt/credit")
            try:
                name = self.q.get(timeout=5)
            except queue.Empty:
                continue  # các hồ sơ đang bận: chờ tiếp (vòng lặp kiểm tra lại xem còn hồ sơ nào không)
            if name in self.spent:
                continue  # hồ sơ đã hết lượt, không trả lại hàng
            _tl.profile = name
            try:
                return fn()
            except OutOfCredit as e:
                with self.lock:
                    self.spent.add(name)
                    left = len(self.names) - len(self.spent)
                if left <= 0:
                    raise
                print(f"   (hồ sơ Flow “{name or 'mặc định'}” hết lượt: {e}; chuyển sang hồ sơ khác)", flush=True)
            finally:
                _tl.profile = None
                if name not in self.spent:
                    self.q.put(name)


_pool = None
_proj = {"dir": None, "name": None}
_projLock = threading.Lock()


def useProject(outDir, name):
    """Cả phim vào MỘT dự án Flow cho mỗi tài khoản (Flow mặc định tạo dự án mới cho mỗi lần vẽ/quay).
    Mã dự án lưu ở output/flow_projects.json theo hồ sơ; tắt bằng FLOW_ONE_PROJECT=off."""
    _proj.update(dir=outDir, name=name)


def projectArgs():
    if not _proj["dir"] or env("FLOW_ONE_PROJECT", "on").lower() == "off":
        return []
    prof = getattr(_tl, "profile", None) or env("FLOW_PROFILE") or "default"
    path = os.path.join(_proj["dir"], "flow_projects.json")
    with _projLock:
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception:
            data = {}
        pid = data.get(prof)
        if not pid:
            try:
                r = run(["project", "create", "--name", ("RocesFilm · " + (_proj["name"] or "phim"))[:80], "--json"] + profileArgs(), timeout=600)
                pid = json.loads(r.stdout[r.stdout.find("{"):]).get("project_id") if r.returncode == 0 else None
            except Exception:
                pid = None
            if not pid:  # không vẽ ra ngoài dự án chung: báo lỗi tạm thời để thử lại sau
                raise ConnectionError(f"chưa tạo được dự án Flow chung cho hồ sơ {prof}, sẽ thử lại")
            data[prof] = pid
            json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"   Dự án Flow chung “{_proj['name']}” cho hồ sơ {prof}: {pid}", flush=True)
    return ["--project", pid]


def forgetProject(pid):
    """Dự án đã bị xóa/không còn: bỏ mã đã lưu để lần sau tạo lại."""
    path = os.path.join(_proj["dir"] or "", "flow_projects.json")
    with _projLock:
        try:
            data = json.load(open(path, encoding="utf-8"))
            json.dump({k: v for k, v in data.items() if v != pid}, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except Exception:
            pass


def pool():
    global _pool
    if _pool is None:
        _pool = Pool()
    return _pool


def resetPool():
    global _pool
    _pool = None


def credits():
    """Số credit Flow còn lại của hồ sơ đang dùng (None nếu không đọc được)."""
    try:
        r = run(["credits", "user", "--json"] + profileArgs(), timeout=300)
    except Exception:
        return None
    if r.returncode == 3:
        raise NeedLogin("Phiên đăng nhập Flow đã hết hạn.")
    try:
        data = json.loads(r.stdout[r.stdout.find("{"):])
        for k in ("credits", "total_credits"):
            if isinstance(data.get(k), (int, float)):
                return data[k]
    except Exception:
        pass
    return None


def hasProfile():
    """Máy đã đăng nhập ít nhất một hồ sơ Flow chưa (False khi gflow báo "No profiles found")."""
    try:
        r = run(["auth", "list"], timeout=120)
    except Exception:
        return True  # không đọc được thì để lệnh tạo ảnh/video tự báo lỗi
    return "no profiles" not in ((r.stdout or "") + (r.stderr or "")).lower()


def profiles():
    """Tên các hồ sơ Flow đã đăng nhập trên máy."""
    try:
        r = run(["auth", "list", "--output", "id"], timeout=120)
        return [l.strip() for l in (r.stdout or "").splitlines() if re.fullmatch(r"[\w-]+", l.strip())]
    except Exception:
        return []


def login(profile):
    """Mở Chrome để bạn đăng nhập tài khoản Google có Flow (bạn tự nhập mật khẩu)."""
    args = ["auth", "login", "--browser", "chrome"] + (["--profile", profile] if profile else [])
    r = run(args, timeout=900)
    print((r.stdout or "") + (r.stderr or ""))
    return r.returncode == 0


def snapDuration(model, seconds):
    s = max(1, round(seconds))
    if model.startswith("veo"):
        return min((4, 6, 8), key=lambda x: (x < s, abs(x - s)))
    if model == "omni-flash":
        return min((4, 6, 8, 10), key=lambda x: (x < s, abs(x - s)))
    return min(15, max(3, s))


def adopt(text, dst):
    """gflow chạy được nhưng ghi ra tệp khác tên (vd Flow trả JPEG cho tên .png → LUCIO.jpg): đưa về đúng dst.
    Ảnh thì đổi sang đúng định dạng của dst bằng Pillow nếu có; không có thì giữ nguyên byte (app tự nhận định dạng theo nội dung)."""
    import glob, re as _re
    cands = []
    for q in _re.findall(r'"local_path"\s*:\s*("(?:[^"\\]|\\.)*")', text):
        try:
            cands.append(json.loads(q))
        except ValueError:
            pass
    cands += [p for p in glob.glob(os.path.splitext(dst)[0] + ".*")
              if os.path.splitext(p)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm")]
    src = next((p for p in cands if os.path.exists(p) and os.path.abspath(p) != os.path.abspath(dst)), None)
    if not src:
        return False
    if os.path.splitext(src)[1].lower() != os.path.splitext(dst)[1].lower() and dst.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        try:
            from PIL import Image
            Image.open(src).save(dst)
            os.remove(src)
            return True
        except Exception:
            pass
    os.replace(src, dst)
    return True


def failed(r, dst, what="video"):
    """Đọc kết quả gflow: ổn thì về; lỗi thì ném đúng loại để gen() quyết định thử lại hay dừng hỏi bạn."""
    text = (r.stdout or "") + (r.stderr or "")
    if r.returncode in (0, 80) and (os.path.exists(dst) or adopt(text, dst)):
        return
    c = r.returncode
    low = text.lower()
    tail = text.strip()[-300:]
    if c in LOGIN_CODES:
        raise NeedLogin(f"Phiên đăng nhập Flow hết hạn hoặc kẹt màn chọn tài khoản (mã {c}).")
    if c in CREDIT_CODES or (c not in (4, 5) and what != "image" and any(w in low for w in ("insufficient credit", "not enough credit"))):
        left = credits()
        raise OutOfCredit(f"còn {left if left is not None else '?'} credit")
    if c == 39:
        raise FlowBlocked("Tài khoản Google này không dùng được Flow (chưa có gói hoặc vùng chưa hỗ trợ). Đăng nhập tài khoản khác.")
    if c in UPDATE_CODES:
        raise FlowBlocked(f"Giao diện Flow vừa đổi, gflow-cli cần cập nhật (mã {c}). Chạy: pip install -U gflow-cli, rồi bấm ▶ Chạy hết.")
    raise GflowError(c, tail)


class GflowError(RuntimeError):
    def __init__(self, code, tail):
        super().__init__(f"gflow lỗi {code}: {tail}")
        self.code = code


SOFTEN = (" Depict it in a restrained, non-graphic, cinematic way: no blood, no gore, no injury detail, violence only implied "
          "through reactions, shadows and sound; all people fully clothed; historical drama tone.")


_plocks = {}
_learn = {"oneRef": False, "noRefs": False, "since": 0}  # đã thấy Flow chỉ chạy khi 1 / 0 ảnh tham chiếu: các lệnh sau làm vậy luôn


def dropRefs(args):
    """i2i → t2i trong cùng dự án chung (bỏ hết ảnh tham chiếu; Phòng Duyệt vẫn so với ảnh tham chiếu khi chấm)."""
    out = []
    skip = False
    for j, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a == "--ref":
            skip = True
            continue
        out.append(a)
    if out[:2] == ["image", "i2i"]:
        out[1] = "t2i"
    return out


def profLock(args):
    """Khóa theo hồ sơ Flow: cùng một hồ sơ không bao giờ chạy hai lệnh gflow cùng lúc (hai thao tác trên một trình duyệt giẫm chân nhau)."""
    name = args[args.index("--profile") + 1] if "--profile" in args else ""
    with _projLock:
        return _plocks.setdefault(name, threading.Lock())


_lastSubmit = {}
_dbRepaired = [0]


def gflowDb():
    """Sổ dữ liệu nội bộ của gflow (gflow.db): GFLOW_CLI_DB_PATH, hoặc GFLOW_CLI_HOME, hoặc thư mục mặc định của gflow-cli."""
    if env("GFLOW_CLI_DB_PATH"):
        return env("GFLOW_CLI_DB_PATH")
    home = env("GFLOW_CLI_HOME")
    if not home:
        if os.name == "nt":
            home = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ffroliva", "gflow-cli")
        elif sys.platform == "darwin":
            home = os.path.expanduser("~/Library/Application Support/gflow-cli")
        else:
            home = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "gflow-cli")
    return os.path.join(home, "gflow.db")


def dbBroken():
    """Kiểm nhanh gflow.db (chỉ đọc). Lỗi "error_unhandled" của gflow không nói rõ nguyên nhân, nên tự soi sổ."""
    import sqlite3
    db = gflowDb()
    if not os.path.exists(db):
        return False
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
        try:
            return con.execute("PRAGMA quick_check").fetchone()[0] != "ok"
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        return "locked" not in str(e).lower()


def repairDb():
    """gflow.db hỏng ("database disk image is malformed", thường do máy ngủ/tắt ngang): cất bản hỏng sang bên, gflow tự tạo sổ mới.
    Trước đây lỗi này trông như "kẹt chọn model" nên đổi dự án hay chờ đều vô ích."""
    db = gflowDb()
    if not os.path.exists(db) or _dbRepaired[0] >= 3:
        return False
    with _projLock:
        if not os.path.exists(db):
            return True
        dst = os.path.join(os.path.dirname(db), f"db_corrupt_{time.strftime('%Y%m%d_%H%M%S')}")
        os.makedirs(dst, exist_ok=True)
        for ext in ("", "-wal", "-shm"):
            if os.path.exists(db + ext):
                os.replace(db + ext, os.path.join(dst, os.path.basename(db) + ext))
        _dbRepaired[0] += 1
    print(f"   (Sổ dữ liệu gflow bị hỏng: đã cất sang {dst}, gflow tự tạo sổ mới rồi vẽ tiếp)", flush=True)
    return True


def pace(args):
    """Giãn nhịp gửi lệnh cho mỗi tài khoản Flow (FLOW_MIN_GAP giây, mặc định 45): gửi dồn dập (~14 ảnh/10 phút) là Flow hãm
    hoặc chặn tài khoản. Gọi trong profLock nên mỗi hồ sơ tự đếm nhịp của mình."""
    try:
        gap = float(env("FLOW_MIN_GAP", "45") or 0)
    except ValueError:
        gap = 45
    key = " ".join(a for k, a in enumerate(args) if k and args[k - 1] == "--profile") or getattr(_tl, "profile", None) or env("FLOW_PROFILE") or "default"
    wait = _lastSubmit.get(key, 0) + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _lastSubmit[key] = time.time()


def gen(args, dst, what, timeout=1800):
    """Chạy gflow với tự xử lý lỗi: mạng/hết giờ → thử lại; giới hạn tốc độ → chờ rồi thử lại, vẫn bị thì coi như hết lượt;
    bị chặn nội dung → làm mềm prompt thử lại; tệp tải lên bị từ chối → đổi sang PNG chuẩn thử lại."""
    args = list(args)
    softened = converted = reproj = False
    stuck = 0  # số lần gflow kẹt khi thao tác bảng cài đặt Flow (exit 1, TimeoutError)
    with _projLock:
        if _learn["oneRef"] or _learn["noRefs"]:
            _learn["since"] += 1
            if _learn["since"] > 25:  # cứ ~25 ảnh thử lại cách đầy đủ (nhiều ảnh tham chiếu): Flow có thể đã hết kẹt
                _learn.update(oneRef=False, noRefs=False, since=0)
                print("   (thử lại cách vẽ đầy đủ với nhiều ảnh tham chiếu)", flush=True)
    if _learn["noRefs"] and args[:2] == ["image", "i2i"]:
        args = dropRefs(args)
    elif _learn["oneRef"]:
        refs = [j for j, a in enumerate(args) if a == "--ref"]
        for j in reversed(refs[1:]):
            del args[j:j + 2]
    for i in range(8):
        with profLock(args):
            pace(args)
            r = run(args, timeout=timeout)
        try:
            failed(r, dst, what)
            res = (r.stdout or "") + (r.stderr or "")
            if stuck >= 2 and "--ref" in args:
                _learn["oneRef"] = True
                print("   (Flow chỉ vẽ được với 1 ảnh tham chiếu: các ảnh sau dùng 1 ảnh tham chiếu luôn)", flush=True)
            elif stuck >= 3 and args[:2] == ["image", "t2i"]:
                _learn["noRefs"] = True
                print("   (Flow chỉ vẽ được khi không kèm ảnh tham chiếu: các ảnh sau vẽ thẳng trong dự án chung)", flush=True)
            return res
        except GflowError as e:
            c = e.code
            if c in RETRY_CODES and i < 3:
                print(f"   (Flow lỗi tạm thời mã {c}, thử lại)", flush=True)
                time.sleep(20 * (i + 1))
                continue
            low = str(e).lower()
            if ("malformed" in low or "databaseerror" in low or ("error_unhandled" in low and dbBroken())) and repairDb():
                continue
            if c == 10 and i < 2:  # Flow (WAF) thấy gửi dồn dập: nghỉ hẳn rồi mới thử, thử liên tục chỉ làm nặng thêm
                print("   (Flow chặn vì gửi quá dày, nghỉ 30 phút rồi thử lại, giữ nguyên dự án)", flush=True)
                time.sleep(1800)
                continue
            if c == 23 and stuck < 5:  # 0.114: giao diện Flow không mở được menu chọn model = kẹt như exit 1
                c = 1
            if c == 1 and stuck < 5 and ("timeout" in low or "select_image_model" in low or "settings" in low or "error_unhandled" in low):
                # gflow kẹt khi chọn model trong bảng cài đặt Flow. Luôn giữ dự án chung (người dùng muốn mọi ảnh trong 1 dự án):
                # chờ 30s thử lại → 1 ảnh tham chiếu → không ảnh tham chiếu (t2i) → chờ 2 phút thử lại lần cuối
                stuck += 1
                refs = [j for j, a in enumerate(args) if a == "--ref"]
                if stuck == 2 and len(refs) > 1:
                    for j in reversed(refs[1:]):
                        del args[j:j + 2]
                    print("   (Flow kẹt khi chọn model ảnh, thử lại với 1 ảnh tham chiếu)", flush=True)
                elif stuck >= 2 and args[:2] == ["image", "i2i"]:
                    args = dropRefs(args)
                    print("   (Flow vẫn kẹt, vẽ không kèm ảnh tham chiếu, vẫn trong dự án chung)", flush=True)
                else:
                    print("   (Flow kẹt khi chọn model ảnh, chờ rồi thử lại)", flush=True)
                # kẹt liên tục thường do Flow đang hãm tốc tài khoản: nghỉ dài dần, KHÔNG tạo dự án mới
                time.sleep(30 if stuck < 3 else 300 if stuck == 3 else 900)
                continue
            if c == 4:  # giới hạn tốc độ hoặc hết lượt trong ngày
                if i < 2:
                    print(f"   (Flow báo giới hạn tốc độ, chờ {90 * (i + 1)}s rồi thử lại)", flush=True)
                    time.sleep(90 * (i + 1))
                    continue
                raise OutOfCredit("hết lượt tạo ảnh hôm nay của tài khoản Flow này" if what == "image" else "Flow báo hết lượt/giới hạn của tài khoản này")
            if c == 5 and not softened:
                softened = True
                print("   (Flow chặn nội dung, làm mềm prompt rồi thử lại)", flush=True)
                k = next(j for j, a in enumerate(args) if j > 1 and not a.startswith("--") and not args[j - 1].startswith("--"))
                args[k] = args[k] + SOFTEN
                continue
            if c == 5:
                raise FlowBlocked("Flow chặn nội dung shot này kể cả khi đã làm mềm prompt. Sửa action/env của shot cho nhẹ hơn, "
                                  "hoặc bấm “Cho qua” để bỏ shot này.")
            if "--project" in args and not reproj and (c == 2 or ("project" in str(e).lower() and
                                                                   any(w in str(e).lower() for w in ("not found", "missing", "deleted", "does not exist")))):
                reproj = True  # dự án chung bị xóa hoặc không thuộc tài khoản này: tạo lại một lần
                j = args.index("--project")
                forgetProject(args[j + 1])
                args = args[:j] + args[j + 2:] + projectArgs()
                continue
            if c == 27 and not converted:
                converted = True
                args = [pngCopy(a) if j and args[j - 1] in ("--ref", "--initial-frame") else a for j, a in enumerate(args)]
                continue
            raise


def pngCopy(path):
    """Ảnh tham chiếu bị Flow từ chối: lưu lại thành PNG chuẩn (RGB, tối đa 2048px) để tải lên lại."""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((2048, 2048))
        out = os.path.join(tempfile.gettempdir(), "rocesfilm_" + os.path.splitext(os.path.basename(path))[0] + ".png")
        im.save(out)
        return out
    except Exception:
        return path


def videoModel():
    model = env("FLOW_MODEL", "omni-1.2-flash")
    if " " in model:  # giá trị cũ kiểu "Veo 3.1 - Quality"
        model = "veo-quality" if "quality" in model.lower() else "veo-fast"
    if model in ("veo-fast", "veo-quality"):  # Google ngừng Veo Fast/Quality từ 05/12/2026
        model = "veo-lite"
    return model


def generateFlow(clip, dst, refs, frame=None):
    return pool().run(lambda: _generateFlow(clip, dst, refs, frame))


def _generateFlow(clip, dst, refs, frame=None):
    """frame có: i2v (ảnh khung đầu giữ đúng bố cục, nhân vật); không có: r2v với ảnh tham chiếu, hoặc t2v."""
    model = videoModel()
    prompt = clip["prompt"] + "\nNo text, no subtitles, no watermark."
    if frame:
        args = ["video", "i2v", "--initial-frame", frame, prompt]
    elif refs and model != "veo-quality":
        args = ["video", "r2v", prompt]
        for r in refs[:7 if model.startswith("omni") else 3]:
            args += ["--ref", r]
    else:
        args = ["video", "t2v", prompt]
    args += ["--model", model, "--duration", str(snapDuration(model, clip["seconds"])), "--aspect", env("FLOW_ASPECT", "16:9"),
             "--out-file", dst, "--json"] + profileArgs() + projectArgs()
    if model.startswith("omni"):  # chỉ Omni có lựa chọn độ phân giải; Veo mà truyền vào thì gflow dừng (exit 11)
        args += ["--resolution", env("VIDEO_RESOLUTION", "720p")]
    n = variants("VIDEO_VARIANTS")
    if n > 1:
        args += ["--count", str(n)]
    keepBest(gen(args, dst, "video"), dst, clip["prompt"], video=True)


def generateImage(prompt, dst, refs=(), aspect="16:9"):
    return pool().run(lambda: _generateImage(prompt, dst, refs, aspect))


def _generateImage(prompt, dst, refs=(), aspect="16:9"):
    """Vẽ 1 ảnh bằng Flow (Nano Banana). refs: ảnh tham chiếu cục bộ (i2i) để giữ đúng nhân vật, bối cảnh.
    Ảnh Flow không trừ credit mà tính theo lượt mỗi ngày."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    args = ["image", "i2i" if refs else "t2i", prompt + "\nNo text, no letters, no watermark.", "--model", env("FLOW_IMAGE_MODEL", "nano2"),
            "--aspect", aspect, "--out-file", dst, "--json"] + profileArgs() + projectArgs()
    for r in list(refs)[:4]:
        args += ["--ref", r]
    n = variants("IMAGE_VARIANTS")
    if n > 1:
        args += ["--count", str(n)]
    keepBest(gen(args, dst, "image", timeout=900), dst, prompt, video=False)


def variants(key):
    """Số bản Flow làm mỗi lần (mặc định 2): chọn bản đẹp hơn rồi mới đưa Phòng Duyệt chấm, đỡ phải vẽ/quay lại.
    Ảnh: tốn gấp đôi lượt ảnh trong ngày. Video: tốn gấp đôi credit."""
    try:
        return max(1, min(4, int(env(key, "2") or 2)))
    except ValueError:
        return 2


def keepBest(text, dst, desc, video):
    """Flow trả nhiều bản: giữ bản tốt nhất ở dst (Claude so sánh), các bản kia cất vào thư mục _khac/ cạnh đó."""
    import glob
    text = text or ""
    stem, ext = os.path.splitext(dst)
    alts = []
    for q in re.findall(r'"local_path"\s*:\s*("(?:[^"\\]|\\.)*")', text):
        try:
            p = json.loads(q)
        except ValueError:
            continue
        if os.path.exists(p) and os.path.abspath(p) != os.path.abspath(dst):
            alts.append(p)
    alts += [p for p in glob.glob(stem + "_[0-9].*") if os.path.splitext(p)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".mp4")]
    alts = list(dict.fromkeys(os.path.abspath(p) for p in alts if os.path.abspath(p) != os.path.abspath(dst)))
    if not alts or not os.path.exists(dst):
        return
    cands = [dst] + alts
    best = 0
    try:
        import llm
        best = llm.pickBest(cands, desc, video)
    except Exception as e:
        print(f"   (không so được các bản, giữ bản 1: {str(e)[:150]})", flush=True)
    keepDir = os.path.join(os.path.dirname(dst), "_khac")
    os.makedirs(keepDir, exist_ok=True)
    if best:
        tmp = dst + ".swap"
        os.replace(dst, tmp)
        if not video and os.path.splitext(cands[best])[1].lower() != ext.lower():
            try:
                from PIL import Image
                Image.open(cands[best]).save(dst)
                os.remove(cands[best])
            except Exception:
                os.replace(cands[best], dst)
        else:
            os.replace(cands[best], dst)
        cands[best] = tmp
    for i, p in enumerate(cands):
        if i == 0 or not os.path.exists(p):
            continue
        base = os.path.basename(stem) + f"_ban{i + 1}" + (os.path.splitext(p)[1] if not p.endswith(".swap") else ext)
        os.replace(p, os.path.join(keepDir, base))
    print(f"   ({len(cands)} bản, chọn bản {best + 1})", flush=True)


def anchorRefs(outDir, clip):
    """Ảnh tham chiếu nhân vật/bối cảnh (output/anchors/<TAG>.png|jpg) để Flow giữ đúng khuôn mặt, trang phục."""
    adir = os.path.join(outDir, "anchors")
    refs = []
    for t in clip.get("tags", []):
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            p = os.path.join(adir, t + ext)
            if os.path.exists(p):
                refs.append(p)
                break
    return refs


def clipsFor(outDir, mode):
    clips = json.load(open(os.path.join(outDir, "clips.json"), encoding="utf-8"))
    if mode == "ch1":
        first = next((c["chapter"] for c in clips if c["chapter"]), "")
        clips = [c for c in clips if c["chapter"] == first]
    return clips


def makeClip(outDir, clip):
    """Tạo 1 clip theo VIDEO_ENGINE. Ném OutOfCredit / NeedLogin để Giám đốc dừng và báo bạn."""
    vdir = os.path.join(outDir, "video")
    os.makedirs(vdir, exist_ok=True)
    dst = os.path.join(vdir, clip["id"] + ".mp4")
    engine = env("VIDEO_ENGINE", "flow")
    if engine == "omni":
        import video
        open(dst, "wb").write(video.generate(clip["prompt"], clip["seconds"], env("VIDEO_RESOLUTION", "720p"), env("FLOW_ASPECT", "16:9")))
        return 0.07 * max(3, clip["seconds"])
    if engine == "manual":
        raise NeedLogin(f"Chế độ tự làm: tạo clip {clip['id']} trên Flow từ output/flow/, lưu thành output/video/{clip['id']}.mp4")
    frame = os.path.join(outDir, "frames", clip["id"] + ".png")
    generateFlow(clip, dst, anchorRefs(outDir, clip), frame if os.path.exists(frame) else None)
    return 0.0


def checkClip(path, clip):
    """Kiểm tra theo quy tắc: có file, không quá nhỏ (clip lỗi thường < 50 KB)."""
    if not os.path.exists(path):
        return ["Chưa có file clip."]
    if os.path.getsize(path) < 50 * 1024:
        return [f"File clip quá nhỏ ({os.path.getsize(path)} byte), có thể bị lỗi khi tải."]
    return []
