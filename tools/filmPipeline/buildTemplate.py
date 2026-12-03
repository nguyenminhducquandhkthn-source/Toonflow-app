import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sampleData import ASSETS, CHAPTERS, SCENES, SHOTS
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter as L

MD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "cinemaLibrary.md")
OUT = sys.argv[1]
N = 1500  # shot rows pre-filled with formulas

# ---------- parse library ----------
lib = []  # (code, group, name_vi, prompt, usage)
group = None
for line in open(MD, encoding="utf-8"):
    m = re.match(r"^##+ (\d+[a-z]?\.) (.+)", line)
    if m: group = m.group(2).strip()
    if line.startswith("| ") and re.match(r"\| [A-Z]{2}-", line):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        code = cells[0]
        if code.startswith("FX-"):
            lib.append((code, group, "", cells[1], ""))
        elif code.startswith("TR-"):
            lib.append((code, group, cells[1], cells[2], ""))
        else:
            lib.append((code, group, cells[1], cells[2], cells[3]))
prefix_groups = {"SZ":"Cỡ cảnh","AN":"Góc máy","MV":"Chuyển động","LS":"Ống kính","DF":"Độ sâu","LT":"Ánh sáng","FX":"FX","SP":"Tốc độ","TR":"Chuyển cảnh"}
codes = {p:[r[0] for r in lib if r[0].startswith(p+"-")] for p in prefix_groups}
print({k:len(v) for k,v in codes.items()}, "total", len(lib))

HDR = Font(bold=True, color="FFFFFF"); HFILL = PatternFill("solid", fgColor="3B2A1A")
AUTO = PatternFill("solid", fgColor="EFE6D8"); EX = PatternFill("solid", fgColor="FFF7E0")
WRAP = Alignment(wrap_text=True, vertical="top")
def header(ws, cols, widths):
    for i,(c,w) in enumerate(zip(cols,widths),1):
        cell = ws.cell(1,i,c); cell.font=HDR; cell.fill=HFILL; cell.alignment=WRAP
        ws.column_dimensions[L(i)].width=w
    ws.freeze_panes="B2"; ws.row_dimensions[1].height=42

wb = Workbook()

# ---------- HUONG_DAN ----------
ws = wb.active; ws.title="HUONG_DAN"
guide = [
"SHEET TEMPLATE PIPELINE PHIM AI (dùng lại cho mỗi phim: tạo bản sao file này)",
"",
"Thứ tự làm việc:",
"1. KEYWORD: dán kết quả vidIQ (từ khóa, điểm, tiêu đề gốc). Chọn 1 tiêu đề ở cột 'Chọn'.",
"2. DAN_Y: chia phim thành chương theo cấu trúc Cold Open → Hồi 1/2/3 → Cliffhanger, ghi thời lượng mục tiêu.",
"3. ASSET_BIBLE: mỗi nhân vật / bối cảnh / đạo cụ một dòng. Cột 'Anchor prompt (EN)' là chuỗi CỐ ĐỊNH, mọi prompt đều chèn nguyên văn.",
"4. CANH: mỗi cảnh một dòng, chọn bối cảnh, công thức (preset) và 'Cách tạo' = Gộp hoặc Tách.",
"5. SHOT_LIST: mỗi micro-shot một dòng. Chỉ điền các ô màu trắng (giây bắt đầu/kết thúc, mã góc máy, nhân vật, hành động...).",
"   Các ô màu be là công thức tự động: thời lượng, prompt ảnh, prompt video, đoạn prompt gộp có mốc thời gian.",
"6. CANH cột 'Prompt Veo gộp' tự ghép tất cả micro-shot của cảnh thành một prompt 8 giây có mốc [00:00-00:02]... dùng khi Cách tạo = Gộp.",
"7. CANVA: tab đã map sẵn để File → Tải xuống → CSV (chỉ tab này) rồi đưa vào Canva → Bulk Create làm storyboard.",
"8. THU_VIEN: toàn bộ mã góc máy / ánh sáng / chuyển động. Thêm mã mới ở cuối bảng và trong tab LISTS là dùng được ngay.",
"",
"Quy tắc chống lặp (xem đầy đủ trong thu_vien_ngon_ngu_dien_anh.md):",
"- Hai shot liền nhau không cùng cỡ cảnh + cùng góc máy. Mỗi cảnh ≥ 3 cỡ cảnh khác nhau.",
"- Mỗi chương ≥ 1 góc lạ (AN-WORM, AN-TOP, AN-THROUGH, AN-REFLECT, MV-FPV, MV-SNORRICAM, DF-SPLIT).",
"- Hành động 1–3s/shot; cảm xúc, tiên tri 4–8s/shot; sau thoại nặng ký chèn khoảng lặng 2–4s.",
"- ANCHOR_TAG giữ nguyên văn trong mọi shot có nhân vật.",
"",
"Mở bằng Google Sheets: tải file lên Google Drive → chuột phải → Mở bằng Google Trang tính. Công thức và danh sách chọn giữ nguyên.",
"Hàng mẫu (nền vàng nhạt) là chương mẫu CH03 'Cuộc hành quân' (7 cảnh, 30 micro-shot, kịch bản trong kich_ban_mau_CH03.md): xóa đi khi làm phim thật.",
]
for i,t in enumerate(guide,1):
    ws.cell(i,1,t)
ws["A1"].font=Font(bold=True,size=14); ws.column_dimensions["A"].width=140

# ---------- KEYWORD ----------
ws = wb.create_sheet("KEYWORD")
header(ws,["Từ khóa (vidIQ)","Lượt tìm/tháng","Cạnh tranh","Điểm vidIQ","Tiêu đề gốc đề xuất","Tiêu đề viết lại","Chọn (x)","Ghi chú"],[30,14,12,12,50,50,9,30])
ws.append(["biblical epic movie","","","","","","",""])
for r in range(2,3):
    for c in range(1,9): ws.cell(r,c).fill=EX

# ---------- DAN_Y ----------
ws = wb.create_sheet("DAN_Y")
header(ws,["Mã chương","Phần","Tên chương","Tóm tắt","Phút bắt đầu","Phút kết thúc","Thời lượng (phút)","Cảm xúc chủ đạo","Góc lạ bắt buộc (mã)","Ghi chú"],[11,16,28,60,11,11,12,20,18,30])
dv_part = DataValidation(type="list", formula1='"Cold Open,Title Card,Hồi 1,Hồi 2,Hồi 3,Cao trào,Cliffhanger"', allow_blank=True)
ws.add_data_validation(dv_part); dv_part.add(f"B2:B300")
for r in range(2,301):
    ws.cell(r,7,f'=IF(OR(E{r}="",F{r}=""),"",F{r}-E{r})').fill=AUTO
for i,ch in enumerate(CHAPTERS):
    r=i+2
    for c,v in zip([1,2,3,4,5,6,8,9],ch): ws.cell(r,c,v).fill=EX

# ---------- LISTS (hidden) ----------
wl = wb.create_sheet("LISTS")
for i,(p,name) in enumerate(prefix_groups.items(),1):
    wl.cell(1,i,name)
    for j,c in enumerate(codes[p],2): wl.cell(j,i,c)
presets = ["Hành quân","Trước trận","Giao chiến","Tiên tri / thần linh","Đối thoại lều / cung điện","Bi kịch / mất mát","Thành thất thủ","Cliffhanger","Tự do"]
pi = len(prefix_groups)+1
wl.cell(1,pi,"Preset")
for j,p in enumerate(presets,2): wl.cell(j,pi,p)
wl.sheet_state="hidden"
def listref(p):
    i = list(prefix_groups).index(p)+1
    return f"=LISTS!${L(i)}$2:${L(i)}${len(codes[p])+1}"

# ---------- THU_VIEN ----------
ws = wb.create_sheet("THU_VIEN")
header(ws,["Mã","Nhóm","Tên","Prompt (EN)","Khi dùng"],[16,30,28,60,40])
for r in lib: ws.append(list(r))
for row in ws.iter_rows(min_row=2):
    for c in row: c.alignment=WRAP
LIBN = len(lib)+1
LK = f"THU_VIEN!$A$2:$D${LIBN}"

# ---------- STYLE ----------
ws = wb.create_sheet("STYLE")
header(ws,["Khóa","Giá trị (sửa theo từng phim nếu cần)"],[22,140])
style = [
("IMG_SUFFIX","epic biblical cinema, shot on ARRI Alexa 65, 35mm anamorphic lens, photorealistic, hyper-detailed weathered textures, real skin texture with sweat and dust, rough linen and worn leather, natural film grain, 8k --ar 16:9"),
("VID_SUFFIX","24fps, cinematic epic film pacing, realistic physics, no face distortion, photorealistic live-action, natural film grain, 16:9"),
("NEGATIVE","plastic skin, cartoon, 3D game render, oversaturated colors, modern objects, flat studio lighting, clean shiny costumes, text, watermark"),
("COMBINED_PREFIX","Cinematic multi-shot sequence, hard cuts between shots, same characters and lighting continuity throughout:"),
]
for k,v in style: ws.append([k,v])
for row in ws.iter_rows(min_row=2):
    for c in row: c.alignment=WRAP
IMG_SUFFIX="STYLE!$B$2"; VID_SUFFIX="STYLE!$B$3"; COMB_PREFIX="STYLE!$B$5"

# ---------- ASSET_BIBLE ----------
ws = wb.create_sheet("ASSET_BIBLE", 3)
header(ws,["ANCHOR_TAG (ID)","Loại","Tên","Giai đoạn / phiên bản","Ngoại hình cố định","Trang phục / chất liệu cố định","Khí chất / dáng","Anchor prompt (EN) – dán nguyên văn","Giọng ElevenLabs (voice_id)","Link ảnh tham chiếu","Ghi chú"],[22,12,20,18,40,40,28,70,22,30,25])
dv_type = DataValidation(type="list", formula1='"Nhân vật,Bối cảnh,Đạo cụ,Sinh vật,Quân đội"', allow_blank=True)
ws.add_data_validation(dv_type); dv_type.add("B2:B500")
ex_assets = ASSETS
for a in ex_assets:
    ws.append(list(a)+["","",""])
for r in range(2,2+len(ex_assets)):
    for c in range(1,12): ws.cell(r,c).fill=EX; ws.cell(r,c).alignment=WRAP
AB = "ASSET_BIBLE!$A$2:$H$500"

# ---------- CANH ----------
wc = wb.create_sheet("CANH", 4)
header(wc,["Mã cảnh","Mã chương","Bối cảnh (ANCHOR_TAG)","Thời điểm","Preset","Cách tạo","Tóm tắt cảnh","Tổng thời lượng (s)","Số micro-shot","Prompt Veo gộp (tự động)","Ghi chú"],[10,10,20,14,22,10,45,12,10,90,25])
dv_pre = DataValidation(type="list", formula1=f"=LISTS!${L(pi)}$2:${L(pi)}${len(presets)+1}", allow_blank=True)
dv_mode = DataValidation(type="list", formula1='"Gộp,Tách"', allow_blank=True)
dv_time = DataValidation(type="list", formula1='"Bình minh,Ban ngày,Giờ vàng,Hoàng hôn,Giờ xanh,Ban đêm"', allow_blank=True)
dv_loc = DataValidation(type="list", formula1="=ASSET_BIBLE!$A$2:$A$500", allow_blank=True)
for dv,rng in [(dv_pre,"E2:E1000"),(dv_mode,"F2:F1000"),(dv_time,"D2:D1000"),(dv_loc,"C2:C1000")]:
    wc.add_data_validation(dv); dv.add(rng)
SH = "SHOT_LIST"
for r in range(2,1001):
    wc.cell(r,8,f'=IF(A{r}="","",SUMIF({SH}!$B$2:$B${N+1},A{r},{SH}!$E$2:$E${N+1}))').fill=AUTO
    wc.cell(r,9,f'=IF(A{r}="","",COUNTIF({SH}!$B$2:$B${N+1},A{r}))').fill=AUTO
    wc.cell(r,10,f'=IF(A{r}="","",IFERROR({COMB_PREFIX}&" Setting: "&IFERROR(VLOOKUP(C{r},ASSET_BIBLE!$A$2:$H$500,8,FALSE),"")&". "&LOOKUP(2,1/({SH}!$B$2:$B${N+1}=A{r}),{SH}!$AB$2:$AB${N+1})&" "&{VID_SUFFIX},""))').fill=AUTO
    wc.cell(r,10).alignment=WRAP
for i,sc in enumerate(SCENES):
    for c,v in zip("ABCDEFG",sc):
        wc[f"{c}{i+2}"]=v; wc[f"{c}{i+2}"].fill=EX

# ---------- SHOT_LIST ----------
ws = wb.create_sheet(SH, 5)
cols = [
("Mã shot",10),("Mã cảnh",9),("Bắt đầu (s)",9),("Kết thúc (s)",9),("Thời lượng (s)",9),
("Cỡ cảnh",11),("Góc máy",12),("Chuyển động",14),("Ống kính",10),("Độ sâu",10),("Ánh sáng",13),("FX",11),("Tốc độ",11),("Chuyển cảnh",11),
("Nhân vật 1 (TAG)",17),("Nhân vật 2 (TAG)",17),("Hành động / biểu cảm (EN)",40),("Bối cảnh / môi trường chuyển động (EN)",36),
("Loại âm thanh",12),("Người nói (TAG)",14),("Thoại / dẫn chuyện",36),("SFX",28),("Lặng sau (s)",9),
("Prompt ẢNH (tự động)",70),("Prompt VIDEO (tự động)",70),("Đoạn gộp có mốc (tự động)",60),("Trạng thái",12),("Ghép dồn theo cảnh (tự động, ẩn)",20),("Link kết quả",30),
]
header(ws,[c for c,_ in cols],[w for _,w in cols])
# columns index helpers
C = {name:L(i) for i,(name,_) in enumerate(cols,1)}
dvs = [("SZ","F"),("AN","G"),("MV","H"),("LS","I"),("DF","J"),("LT","K"),("FX","L"),("SP","M"),("TR","N")]
for p,col in dvs:
    dv = DataValidation(type="list", formula1=listref(p), allow_blank=True)
    ws.add_data_validation(dv); dv.add(f"{col}2:{col}{N+1}")
dv_ch = DataValidation(type="list", formula1="=ASSET_BIBLE!$A$2:$A$500", allow_blank=True)
ws.add_data_validation(dv_ch); dv_ch.add(f"O2:P{N+1}"); 
dv_spk = DataValidation(type="list", formula1="=ASSET_BIBLE!$A$2:$A$500", allow_blank=True)
ws.add_data_validation(dv_spk); dv_spk.add(f"T2:T{N+1}")
dv_aud = DataValidation(type="list", formula1='"NARRATOR,THOẠI,SFX,NHẠC,IM LẶNG"', allow_blank=True)
ws.add_data_validation(dv_aud); dv_aud.add(f"S2:S{N+1}")
dv_st = DataValidation(type="list", formula1='"Chưa làm,Đã có prompt,Đã tạo ảnh,Đã tạo video,Duyệt,Làm lại"', allow_blank=True)
ws.add_data_validation(dv_st); dv_st.add(f"AA2:AA{N+1}")

def lk(col,r): return f'IFERROR(VLOOKUP({col}{r},{LK},4,FALSE),"")'
def ab(col,r): return f'IFERROR(VLOOKUP({col}{r},{AB},8,FALSE),"")'
def first(col,r):
    # full anchor the first time a tag appears in the scene, short tag afterwards
    return (f'IF({col}{r}="","",IF(COUNTIFS($B$1:B{r-1},B{r},$O$1:O{r-1},{col}{r})+COUNTIFS($B$1:B{r-1},B{r},$P$1:P{r-1},{col}{r})=0,{ab(col,r)},{col}{r}))')
def loc(r):   return f'IFERROR(VLOOKUP(IFERROR(VLOOKUP(B{r},CANH!$A$2:$C$1000,3,FALSE),""),{AB},8,FALSE),"")'
for r in range(2,N+2):
    ws[f"E{r}"]=f'=IF(OR(C{r}="",D{r}=""),"",D{r}-C{r})'
    # image prompt
    ws[f"X{r}"]=(f'=IF(A{r}="","",_xlfn.TEXTJOIN(", ",TRUE,{lk("F",r)},{lk("G",r)},{lk("I",r)},{lk("J",r)},'
                 f'{ab("O",r)},{ab("P",r)},Q{r},R{r},{loc(r)},{lk("K",r)},{lk("L",r)},{IMG_SUFFIX}))')
    # video prompt
    ws[f"Y{r}"]=(f'=IF(A{r}="","",_xlfn.TEXTJOIN(". ",TRUE,_xlfn.TEXTJOIN(", ",TRUE,{lk("F",r)},{lk("G",r)},{lk("H",r)}),'
                 f'_xlfn.TEXTJOIN(", ",TRUE,{ab("O",r)},{ab("P",r)},Q{r}),_xlfn.TEXTJOIN(", ",TRUE,R{r},{lk("K",r)},{lk("L",r)}),{lk("M",r)},{VID_SUFFIX}))')
    # combined piece with timestamps
    ws[f"Z{r}"]=(f'=IF(A{r}="","","["&TEXT(C{r}/86400,"mm:ss")&"-"&TEXT(D{r}/86400,"mm:ss")&"] "&'
                 f'_xlfn.TEXTJOIN(", ",TRUE,{lk("F",r)},{lk("G",r)},{lk("H",r)},{lk("I",r)})&": "&'
                 f'_xlfn.TEXTJOIN(", ",TRUE,{first("O",r)},{first("P",r)},Q{r},{lk("K",r)},{lk("L",r)},{lk("M",r)})&".")')
    prev = f"AB{r-1}" if r>2 else '""'
    prevscene = f"B{r-1}" if r>2 else '""'
    ws[f"AB{r}"]=f'=IF(A{r}="","",IF(B{r}={prevscene},{prev}&" "&Z{r},Z{r}))'
    for col in ["E","X","Y","Z","AB"]:
        ws[f"{col}{r}"].fill=AUTO
ws.column_dimensions["AB"].hidden=True

ex_shots = [x[:4]+[None]+x[4:] for x in SHOTS]
for i,s in enumerate(ex_shots):
    r=i+2
    for j,v in enumerate(s):
        col=j+1
        if v is None or col in (24,25,26,28): continue
        ws.cell(r,col,v if v!="" else None)
    ws[f"AA{r}"]="Đã có prompt"
    for c in range(1,30):
        if ws.cell(r,c).fill!=AUTO and L(c) not in ("E","X","Y","Z","AB"): ws.cell(r,c).fill=EX
for row in ws.iter_rows(min_row=2,max_row=len(ex_shots)+1):
    for c in row: c.alignment=WRAP

# ---------- CANVA ----------
wv = wb.create_sheet("CANVA")
cv = ["SHOT","CANH","THOI_LUONG","MAY_QUAY","ANH_SANG","NOI_DUNG","THOAI","SFX","PROMPT"]
header(wv,cv,[10,8,10,40,30,50,40,30,60])
vi = lambda col,r: f'IFERROR(VLOOKUP({SH}!{col}{r},{LK},3,FALSE),"")'
for r in range(2,N+2):
    wv[f"A{r}"]=f'=IF({SH}!A{r}="","",{SH}!A{r})'
    wv[f"B{r}"]=f'=IF({SH}!A{r}="","",{SH}!B{r})'
    wv[f"C{r}"]=f'=IF({SH}!A{r}="","",{SH}!E{r}&"s")'
    wv[f"D{r}"]=f'=IF({SH}!A{r}="","",_xlfn.TEXTJOIN(" · ",TRUE,{vi("F",r)},{vi("G",r)},{vi("H",r)}))'
    wv[f"E{r}"]=f'=IF({SH}!A{r}="","",{vi("K",r)})'
    wv[f"F{r}"]=f'=IF({SH}!Q{r}="","",{SH}!Q{r})'
    wv[f"G{r}"]=f'=IF({SH}!U{r}="","",{SH}!U{r})'
    wv[f"H{r}"]=f'=IF({SH}!V{r}="","",{SH}!V{r})'
    wv[f"I{r}"]=f'=IF({SH}!A{r}="","",{SH}!Y{r})'

wb.move_sheet("LISTS", offset=10)
wb.save(OUT); print("saved", OUT)
