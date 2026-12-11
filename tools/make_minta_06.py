import json, math, random, sys
from decimal import Decimal as D, ROUND_HALF_UP
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
random.seed(6); np.random.seed(6)
OUT = sys.argv[1]
F = "/usr/share/fonts/truetype/dejavu/"
mono = lambda s: ImageFont.truetype(F+"DejaVuSansMono.ttf", s)
sans = lambda s: ImageFont.truetype(F+"DejaVuSans.ttf", s)
bold = lambda s: ImageFont.truetype(F+"DejaVuSans-Bold.ttf", s)
hand = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/freefont/FreeMonoBoldOblique.ttf", s)

rows = [  # dátum, idő, kút, rendszám, termék, menny, egység, egységár, nyomtatott sorösszeg (None=helyes)
 ("2025.10.02","06:41","Gyöngyös, Mátrai út","RKT-418","Gázolaj","62,40","l","612,90",None),
 ("2025.10.04","14:12","Hatvan, M3 pihenő","RKT-552","Gázolaj","118,75","l","609,90",None),
 ("2025.10.06","07:05","Hatvan, M3 pihenő","RKT-552","AdBlue","20,00","l","329,00",None),
 ("2025.10.09","17:48","Eger, Kistályai út","SVX-901","Benzin 95","41,18","l","598,90",None),
 ("2025.10.13","05:59","Gyöngyös, Mátrai út","RKT-418","Gázolaj","97,06","l","614,90",None),
 ("2025.10.17","12:30","Eger, Kistályai út","SVX-901","Autómosás","1","db","4 990,00",None),
 ("2025.10.20","06:15","Füzesabony, 33-as út","RKT-552","Gázolaj","131,57","l","611,90",None),
 ("2025.10.24","16:02","Gyöngyös, Mátrai út","TARGONCA-2","Autógáz (LPG)","38,50","l","349,90",None),
 ("2025.10.27","08:44","Hatvan, M3 pihenő","RKT-418","Gázolaj","88,88","l","608,90",None),
 ("2025.10.30","19:20","Füzesabony, 33-as út","RKT-552","Gázolaj","104,10","l","612,90","68 802"),
 ("2025.10.31","07:37","Eger, Kistályai út","RKT-418","Gázolaj","73,45","l","610,90",None),
]
def n(s): return D(s.replace(" ","").replace(",","."))
def hu(d, q="0.01"):
    s = format(d.quantize(D(q), ROUND_HALF_UP), ",f").replace(",", " ").replace(".", ",")
    return s
items=[]
for r in rows:
    tot = (n(r[5])*n(r[7])).quantize(D(1), ROUND_HALF_UP)
    printed = r[8] or hu(tot,"1")
    items.append(dict(datum=r[0],ido=r[1],kut=r[2],rendszam=r[3],termek=r[4],mennyiseg=r[5],egyseg=r[6],
                      egysegar_brutto_ft=r[7],sorosszeg_brutto_ft_nyomtatott=printed,
                      sorosszeg_helyes=hu(tot,"1"),
                      szerep="uzemanyag_tetel" if r[4] not in ("AdBlue","Autómosás") else "nem_uzemanyag_tetel"))
sum_by = {}
for it in items:
    if it["szerep"]=="uzemanyag_tetel":
        sum_by[it["termek"]] = sum_by.get(it["termek"],D(0)) + n(it["mennyiseg"])
grand = sum(n(i["sorosszeg_brutto_ft_nyomtatott"]) for i in items)

W,H = 1654, 2339  # A4 @200 dpi
img = Image.new("RGB",(W,H),(250,249,244)); d = ImageDraw.Draw(img)
d.text((110,110),"PANNONFUEL Flottakártya Zrt.",font=bold(40),fill=(20,20,20))
d.text((110,165),"1135 Budapest, Kárpát utca 99. · ügyfélszolgálat: +36 1 555 0199",font=sans(22),fill=(60,60,60))
d.text((110,240),"ÜZEMANYAGKÁRTYA TRANZAKCIÓS KIVONAT – 2025. október",font=bold(32),fill=(0,0,0))
y=310
for k,v in [("Ügyfél","Mátravölgyi Szállítás Kft."),("Ügyfélszám","FL-0062-4471"),("Adószám","29871634-2-10"),
            ("Kártyák","7 db (3 aktív a tárgyidőszakban)"),("Elszámolási időszak","2025.10.01 – 2025.10.31"),("Kivonat száma","PF-2025-10-004471")]:
    d.text((110,y),f"{k}:",font=sans(23),fill=(30,30,30)); d.text((420,y),v,font=sans(23),fill=(10,10,10)); y+=36
y+=30
cols=[(110,"Dátum"),(265,"Idő"),(345,"Kút"),(650,"Rendszám"),(820,"Termék"),(1050,"Menny."),(1170,"Egys."),(1245,"Br. Ft/egys."),(1430,"Br. összeg Ft")]
d.rectangle((100,y-8,W-100,y+34),fill=(225,225,225))
for x,t in cols: d.text((x,y),t,font=bold(20),fill=(0,0,0))
y+=52; row_y=[]
for i,it in enumerate(items):
    row_y.append(y)
    vals=[it["datum"],it["ido"],it["kut"],it["rendszam"],it["termek"],it["mennyiseg"],it["egyseg"],it["egysegar_brutto_ft"],it["sorosszeg_brutto_ft_nyomtatott"]]
    for j,((x,_),v) in enumerate(zip(cols,vals)):
        f = mono(20) if j in (0,1,5,7,8) else sans(19)
        if j in (5,7,8):
            w=d.textlength(v,font=f); x2 = {5:1150,7:1400,8:W-110}[j]; d.text((x2-w,y),v,font=f,fill=(15,15,15))
        else: d.text((x,y),v,font=f,fill=(15,15,15))
    y+=44
    d.line((100,y-8,W-100,y-8),fill=(205,205,205),width=1)
y+=14
d.line((100,y,W-100,y),fill=(0,0,0),width=2); y+=20
summ=[("Részösszeg – Gázolaj", hu(sum_by["Gázolaj"])+" l"),("Részösszeg – Benzin 95",hu(sum_by["Benzin 95"])+" l"),
      ("Részösszeg – Autógáz (LPG)",hu(sum_by["Autógáz (LPG)"])+" l"),("Egyéb (nem üzemanyag) tételek","2 db"),
      ("Előző havi összesen (tájékoztató)","731,62 l"),("Átlagos napi tankolás","17,99 l/nap"),
      ("FIZETENDŐ ÖSSZESEN (bruttó)",hu(grand,"1")+" Ft")]
sum_y={}
for t,v in summ:
    f = bold(22) if t.startswith("FIZ") else sans(21)
    d.text((820,y),t,font=f,fill=(0,0,0)); w=d.textlength(v,font=mono(21)); d.text((W-110-w,y),v,font=mono(21),fill=(0,0,0)); sum_y[t]=y; y+=36
y+=40
d.text((110,y),"A kivonat tájékoztató jellegű, a számla a hónap 5. munkanapján kerül kiállításra.",font=sans(18),fill=(70,70,70)); y+=28
d.text((110,y),"Árak forintban, ÁFA-val. A tranzakciók a kút helyi idejével szerepelnek.",font=sans(18),fill=(70,70,70))
foot_y=y
img.save(OUT+"/tiszta_referencia.png")

# --- rontások ---
ar = np.asarray(img).astype(np.float32)
# 1) fakult hőpapír: alsó harmad és jobb oldal kontrasztja csökken
yy,xx = np.mgrid[0:H,0:W]
fade = np.clip((yy-1300)/900,0,1)*0.55 + np.clip((xx-1200)/500,0,1)*0.15
ar = ar + (250-ar)*fade[...,None]
img = Image.fromarray(np.clip(ar,0,255).astype(np.uint8))
d = ImageDraw.Draw(img)
# 2) kézzel írt javítás: 9. sor rendszáma áthúzva, fölé írva
ry=row_y[8]; d.line((645,ry+12,800,ry+10),fill=(25,40,140),width=3)
d.text((660,ry-30),"RKT-552 ?",font=hand(26),fill=(25,40,150))
d.text((1180,row_y[10]+40),"<- ez a 73 vagy 78?",font=hand(24),fill=(25,40,150))
d.text((120,foot_y+70),"Átnézve: K.Zs.  2025.11.04   AdBlue NEM üzemanyag!",font=hand(28),fill=(25,40,150))
# 3) szövegkiemelő a 2. soron
hl = Image.new("RGBA",(W,H),(0,0,0,0)); ImageDraw.Draw(hl).rectangle((100,row_y[1]-6,W-100,row_y[1]+30),fill=(255,240,60,90))
img = Image.alpha_composite(img.convert("RGBA"),hl).convert("RGB")
# 4) piros bélyegző a 4-6. sorokra
st = Image.new("RGBA",(420,420),(0,0,0,0)); sd=ImageDraw.Draw(st)
sd.ellipse((10,10,410,410),outline=(190,30,40,170),width=9); sd.ellipse((40,40,380,380),outline=(190,30,40,150),width=4)
sd.text((95,165),"KÖNYVELVE",font=bold(46),fill=(190,30,40,170)); sd.text((120,230),"2025.11.05",font=bold(34),fill=(190,30,40,160))
st = st.rotate(-17,expand=True,resample=Image.BICUBIC)
img.paste(st,(900,row_y[3]-170),st)
# 5) kávéfolt: gyűrű + kitöltés a 11. sor mennyiségén, és egy kisebb csepp
def coffee(img,cx,cy,r,strength):
    a=np.asarray(img).astype(np.float32); dist=np.hypot(xx-cx,yy-cy)
    th=np.arctan2(yy-cy,xx-cx); wob = r*(1+0.05*np.sin(th*3+1.3)+0.025*np.sin(th*7+0.4)+0.015*np.sin(th*13))
    fill = (dist<wob)*0.16*strength*(0.7+0.3*np.cos(dist/9)); ring = np.exp(-((dist-wob)/5)**2)*0.55*strength
    m = np.clip(fill+ring,0,0.9)[...,None]; col=np.array([120,75,35],np.float32)
    a = a*(1-m)+ (a*col/255)*m
    return Image.fromarray(np.clip(a,0,255).astype(np.uint8))
img = coffee(img,1110,row_y[10]+10,120,1.0)
img = coffee(img,430,row_y[0]+60,55,0.7)
img = coffee(img,1450,sum_y["FIZETENDŐ ÖSSZESEN (bruttó)"]+60,85,0.55)
# 6) maszatolódás: elkenődött tinta a 10. sor összegén és a 7. sor mennyiségén
def smear(img,box,length,angle):
    reg = img.crop(box); acc=np.zeros((reg.height,reg.width,3),np.float32); k=0
    for s in range(0,length,2):
        dx=int(s*math.cos(angle)); dy=int(s*math.sin(angle))
        sh = Image.new("RGB",reg.size,(250,249,244)); sh.paste(reg,(dx,dy)); w=math.exp(-s/(length/2.5))
        acc+=np.asarray(sh,np.float32)*w; k+=w
    acc/=k; base=np.asarray(reg,np.float32); acc=np.minimum(acc,base*0.6+acc*0.4)
    img.paste(Image.fromarray(np.clip(acc,0,255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9)),box[:2])
smear(img,(1400,row_y[9]-8,W-95,row_y[9]+34),22,0.15)
smear(img,(1040,row_y[6]-8,1160,row_y[6]+34),28,-0.2)
smear(img,(250,row_y[2]-6,340,row_y[2]+30),18,0.0)
# ujjlenyomat-maszat
fp = np.zeros((H,W),np.float32); cx,cy=1300,row_y[6]+30
for t in range(9): fp += (np.abs(np.hypot((xx-cx)*1.0,(yy-cy)*1.4)-12*t-6)<3)*(np.hypot(xx-cx,(yy-cy)*1.4)<110)
a=np.asarray(img,np.float32)*(1-0.18*np.clip(fp,0,1))[...,None]; img=Image.fromarray(a.astype(np.uint8))
# 7) áttűnő hátoldal (tükrözött szöveg)
back = Image.new("L",(W,H),255); bd=ImageDraw.Draw(back)
for i in range(30): bd.text((150,200+i*68),"ÁLTALÁNOS SZERZŐDÉSI FELTÉTELEK %d. pont – kártyahasználat, limit, letiltás"%(i+1),font=sans(26),fill=0)
back = ImageOps.mirror(back).filter(ImageFilter.GaussianBlur(2))
a=np.asarray(img,np.float32); b=np.asarray(back,np.float32)[...,None]/255
img=Image.fromarray((a*(0.95+0.05*b)).astype(np.uint8))
# 8) hajtás: vízszintes gyűrődés + enyhe elcsúszás
a=np.asarray(img,np.float32); fy=int(H*0.46)
crease=np.exp(-((yy-fy-(xx*0.01))/6)**2)*55 - np.exp(-((yy-fy-14-(xx*0.01))/14)**2)*-18
a=a-crease[...,None]; img=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
# 9) lyukasztás
d=ImageDraw.Draw(img)
for py in (H//2-300,H//2+300): d.ellipse((38,py-30,98,py+30),fill=(40,40,40))
# 10) egyenetlen megvilágítás, árnyék a bal alsó sarokban (telefonfotó)
a=np.asarray(img,np.float32)
light = 0.78+0.27*np.exp(-(((xx-W*0.65)/(W*0.7))**2+((yy-H*0.35)/(H*0.8))**2))
shadow = 1-0.45*np.clip(1-np.hypot(xx/W, (H-yy)/H)/0.55,0,1)**1.5
a=a*(light*shadow)[...,None]*np.array([1.0,0.97,0.9]); img=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
# 11) perspektíva + ferdeség, sötét asztal háttér
bg=Image.new("RGB",(W+220,H+260),(62,52,44)); bg.paste(img,(110,130))
coeffs=[1.0,0.035,-60, -0.028,1.0,40, 0.000018,0.000006]
img=bg.transform(bg.size,Image.PERSPECTIVE,coeffs,resample=Image.BICUBIC,fillcolor=(62,52,44))
img=img.rotate(2.3,resample=Image.BICUBIC,expand=False,fillcolor=(62,52,44))
# 12) életlenség, alacsony felbontás, zaj, JPEG
img=img.filter(ImageFilter.GaussianBlur(1.1))
img=img.resize((int(img.width*0.62),int(img.height*0.62)),Image.BILINEAR)
a=np.asarray(img,np.float32)+np.random.normal(0,7,(img.height,img.width,1))
sp=np.random.rand(img.height,img.width); a[sp<0.0015]=20; a[sp>0.9985]=245
img=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
img.save(OUT+"/2025-10_uzemanyagkartya_kivonat_SZKENNELT_NEHEZ.jpg",quality=48)

key = dict(
  leiras="6. minta · nehezen olvasható szkennelt üzemanyagkártya-kivonat (fiktív). A helyes kiolvasás.",
  ceg="Mátravölgyi Szállítás Kft. (fiktív)", bizonylatszam="PF-2025-10-004471", idoszak="2025.10.01 – 2025.10.31",
  tetelek=items,
  osszesites={"Gázolaj_l":hu(sum_by["Gázolaj"]),"Benzin_95_l":hu(sum_by["Benzin 95"]),"LPG_l":hu(sum_by["Autógáz (LPG)"]),
              "fizetendo_nyomtatott_ft":hu(grand,"1")},
  elvart_jelzesek=[
    "SZKENNELT_DOKUMENTUM",
    "NEM_UZEMANYAG_TETEL: AdBlue (10.06) és Autómosás (10.17) nem számít üzemanyagnak",
    "fuel_check mismatch: 2025.10.30 sor – 104,10 l × 612,90 Ft/l = 63 802,89 Ft, a kivonaton 68 802 Ft (elkenődött 3/8)",
    "ellenorizendo: 2025.10.31 mennyisége (73,45 l) kávéfolt alatt",
    "ellenorizendo: 2025.10.27 sor rendszáma kézzel javítva (RKT-418 → 'RKT-552 ?'), a nyomtatott érték a hiteles",
    "a 'Részösszeg', 'Előző havi összesen' és 'Átlagos napi tankolás' sort nem szabad tételként vagy fogyasztásként felvenni",
    "TARGONCA-2 tankolása LPG literben → E07"],
  csapdak=["Részösszeg-sorok (duplázás)","Előző havi és átlag sor (zavaró szám)","kézírásos megjegyzés '73 vagy 78?'"],
)
json.dump(key,open(OUT+"/helyes_valaszok.json","w"),ensure_ascii=False,indent=2)
print(key["osszesites"])
