from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.colors import HexColor, Color, white
from pathlib import Path
from reportlab.lib.utils import simpleSplit
pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
F="HeiseiKakuGo-W5"
P=Path("docs/quickstart_windows.pdf")
c=canvas.Canvas(str(P),pagesize=A4,pageCompression=1)
c.setTitle("SOLIDWORKS × Codex 最短セットアップ")
c.setAuthor("Kosuke SOLIDWORKS Codex Bridge")
W,H=A4
INK="#172D45"; BLUE="#125B9F"; PALE="#E9F2FA"; GRAY="#52677B"; GREEN="#1C7655"; BORDER="#CAD9E8"
def text(x,y,t,size=13,color=INK,font=F):
    c.setFillColor(HexColor(color));c.setFont(font,size);c.drawString(x,y,t)
def wrap(x,y,t,size=13,maxw=500,leading=20,color=INK):
    # Japanese wrap by actual width, preserving line breaks.
    for para in t.split("\n"):
        line=""
        for ch in para:
            if pdfmetrics.stringWidth(line+ch,F,size)>maxw and line:
                text(x,y,line,size,color);y-=leading;line=ch
            else:line+=ch
        text(x,y,line,size,color);y-=leading
    return y
def rect(x,y,w,h,fill="#FFFFFF",stroke=BORDER,r=8):
    c.setFillColor(HexColor(fill));c.setStrokeColor(HexColor(stroke));c.roundRect(x,y,w,h,r,fill=1,stroke=1)
def header(n,title,subtitle):
    c.setFillColor(HexColor(INK));c.rect(0,H-115,W,115,stroke=0,fill=1)
    text(38,H-27,"KOSUKE SOLIDWORKS CODEX BRIDGE  /  v0.5.0",10,"#B4D5F1","Helvetica")
    text(38,H-60,title,25,"#FFFFFF")
    text(38,H-87,subtitle,12,"#D6E8F7")
    c.setStrokeColor(HexColor(BORDER));c.line(38,50,W-38,50)
    text(38,29,"Windows x64  |  練習用モデルのみ",9,GRAY)
    text(W-84,29,f"{n} / 3",10,GRAY)
def step(n,y,title,description=None):
    c.setFillColor(HexColor(BLUE));c.circle(52,y+4,13,fill=1,stroke=0)
    c.setFont("Helvetica-Bold",13);c.setFillColor(white);c.drawCentredString(52,y,""+str(n))
    text(76,y,title,17)
    return wrap(76,y-25,description,12.5,W-112,18,GRAY) if description else y-25
def panel(x,y,w,h,title):
    rect(x,y,w,h,"#FFFFFF",BORDER,8)
    c.setFillColor(HexColor("#EFF4F8"));c.roundRect(x,y+h-31,w,31,8,fill=1,stroke=0)
    c.setFillColor(HexColor("#EFF4F8"));c.rect(x,y+h-31,w,10,fill=1,stroke=0)
    text(x+14,y+h-21,title,11,GRAY)
def check(x,y,label):
    c.setStrokeColor(HexColor(GREEN));c.setLineWidth(1.5);c.roundRect(x,y-3,11,11,2,stroke=1,fill=0)
    text(x+18,y,label,13)
def highlight(x,y,w,h,t):
    rect(x,y,w,h,PALE,BORDER,7);wrap(x+13,y+h-22,t,12,w-26,17,BLUE)

header(1,"最短セットアップ","1. ダウンロードして展開する    （ビルド・Git・Python不要）")
y=H-151
step(1,y,"GitHub Actionsを開く")
text(77,y-25,"https://github.com/kosukechun/kosuke-SOLIDWORKS-codex/actions",9.5,BLUE,"Helvetica")
c.linkURL("https://github.com/kosukechun/kosuke-SOLIDWORKS-codex/actions",(76,y-29,W-38,y-12),relative=0)
y-=68
step(2,y,"成功した最新のWindowsビルドを開く")
panel(76,y-130,W-114,100,"GitHub Actions  操作イメージ")
c.setFillColor(HexColor(GREEN));c.circle(94,y-67,7,fill=1,stroke=0)
text(108,y-71,"Windows portable build and verification",12,INK,"Helvetica-Bold")
text(108,y-92,"main  /  Success（緑のチェック）",11,GREEN)
text(108,y-113,"Artifacts  →  kosuke-solidworks-windows-x64",11,BLUE,"Helvetica")
y-=160
step(3,y,"ZIPをダウンロードして展開する","ArtifactsのZIPを展開し、中にある kosuke-solidworks-windows-x64.zip も「すべて展開」。")
panel(76,y-190,W-114,130,"エクスプローラー  操作イメージ")
text(94,y-103,"展開したフォルダ",13)
for idx,t in enumerate(["START_SETUP.cmd","CHECK_CONNECTION.cmd","swbridge.exe","_internal / dist / docs / work"]):
    text(101,y-122-17*idx,t,11,BLUE if idx==0 else GRAY,"Helvetica")
highlight(38,86,W-76,66,"成功した最新版がない場合はここで停止。\n承認済みのビルドPCで配布物を用意してもらってください。")
c.showPage()

header(2,"初回設定","2. SOLIDWORKSを起動。Codexは閉じておく。")
y=H-151
step(4,y,"START_SETUP.cmdをダブルクリック")
panel(76,y-146,W-114,118,"セットアップ画面  操作イメージ")
text(92,y-72,"Kosuke SOLIDWORKS Codex Bridge 0.5.0",11,INK,"Helvetica")
text(92,y-93,"承認済み環境で設定を続けるには YES と入力:",11)
rect(92,y-130,90,23,"#E9F2FA",BORDER,4);text(105,y-123,"YES",12,BLUE,"Helvetica-Bold")
y-=176
step(5,y,"画面の質問に順番に答える")
for yy,label,value in [(y-42,"接続確認","protocol 4 / 接続OK"),(y-88,"テンプレート未設定の場合",".prtdot のフルパスを入力"),(y-134,"アセンブリテンプレート",".asmdot（任意）"),(y-180,"FFmpeg（MP4用・任意）","不要ならEnter"),(y-226,"練習用ファイルの書込許可","YES")]:
    rect(76,yy-18,W-114,39,"#F7FAFC",BORDER,5)
    text(88,yy+5,label,11,GRAY);text(88,yy-11,value,13,INK)
y-=272
step(6,y,"「設定完了」を確認")
highlight(76,y-81,W-114,54,"設定完了\nCodexを起動してください。")
text(38,78,"エラーが出たら実行を停止。会社の許可なしに警告を回避しない。",10,GRAY)
c.showPage()

header(3,"Codexにお願いする","3. チャット欄から初めての部品を作成")
y=H-151
step(7,y,"Codexを起動し、展開したフォルダを開く")
wrap(76,y-26,"ローカルプロジェクトとして選択。Codexのチャット入力欄を開く。",12.5,W-114,18,GRAY)
y-=82
step(8,y,"チャット欄に入力して送信する")
panel(76,y-110,W-114,85,"Codex チャット  操作イメージ")
rect(88,y-96,W-140,40,"#F2F6FA",BORDER,7)
wrap(100,y-72,"solidworks MCP の status を実行して。",13,W-166,18)
y-=141
text(76,y,"次の3項目が表示されることを確認",13,INK)
check(77,y-25,"connected = true")
check(77,y-50,"protocol = 4")
check(77,y-75,"allow_write = true")
y-=111
step(9,y,"次をチャット欄に入力")
rect(76,y-82,W-114,51,PALE,BORDER,7);text(90,y-62,"長方形の箱を作成して",18,BLUE)
y-=111
step(10,y,"SOLIDWORKSで箱を確認する")
# isometric schematic box with labels
X=89; Y=y-102
c.setLineWidth(1.2);c.setStrokeColor(HexColor(BLUE))
def poly(points,fill):
    p=c.beginPath();p.moveTo(*points[0])
    for pt in points[1:]:p.lineTo(*pt)
    p.close();c.setFillColor(HexColor(fill));c.drawPath(p,fill=1,stroke=1)
poly([(X,Y),(X+108,Y),(X+108,Y+44),(X,Y+44)],"#B9DAF2")
poly([(X,Y+44),(X+42,Y+70),(X+150,Y+70),(X+108,Y+44)],"#E0EFFA")
poly([(X+108,Y),(X+150,Y+26),(X+150,Y+70),(X+108,Y+44)],"#83B7DF")
text(X+31,Y-16,"100 mm",10,GRAY,"Helvetica")
text(X+127,Y+31,"30 mm",10,GRAY,"Helvetica")
text(X+33,Y+53,"60 mm",10,GRAY,"Helvetica")
text(273,y-42,"保存ファイル",11,GRAY)
text(273,y-59,"work/demo/first_box.SLDPRT",10,BLUE,"Helvetica")
text(273,y-83,"体積：180,000 mm³",13,INK)
text(273,y-102,"承認済み練習用コピー",10,GRAY)
text(38,68,"※ 図は操作イメージ。実機動作は上の手順で確認してください。",10,GRAY)
c.save()
