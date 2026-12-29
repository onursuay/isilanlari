#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — otomatik ilan hattı (orkestra).

Modlar (varsayılan: hazirlik):
  hazirlik  gelen kutusunu okur, süzer, kararları kaydeder; HİÇBİR ŞEY YAYINLAMAZ (başvuru yolu kapalıyken).
  yayinla   YAYIN_ACIK=1 ise: yayına uygun ilanı siteye ekler, kartı üretir, siteyi yayına alır,
            Facebook + Instagram'da paylaşır, her adımı geri okur.
  sinama    Meta yayın yolunu YAYINLAMADAN sınar: yayınlanmamış Facebook fotoğrafı (sonra silinir) +
            Instagram kapsayıcısı (FINISHED'a kadar, yayınlanmaz).

Gizlilik: depo herkese açık. Durum dosyasına yalnız kimlik/karar/gerekçe yazılır; ilan metni ve iletişim yazılmaz.
Günlük çıktıda yalnız sayılar ve ilan kodları yer alır.
"""
import json, os, re, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bildirim_eposta, form_kaynagi, grup_kaynagi, suzgec, toplayici  # noqa: E402

KOK = toplayici.KOK
ILANLAR = os.path.join(KOK, "veri", "ilanlar.json")
SITE = "https://ankaraisilani.com"


def calistir(cmd, **kw):
    return subprocess.run(cmd, cwd=KOK, check=True, **kw)


def git_yayinla(mesaj, yollar, izlenenler_de=False):
    calistir(["git", "config", "user.name", "ankara-is-ilani-hat"])
    calistir(["git", "config", "user.email", "hat@ankaraisilani.com"])
    calistir(["git", "add", "--"] + yollar)
    if izlenenler_de:
        # _uret.mjs yeni ilanla listede olmayan sayfaları da yeniden yazabiliyor; hepsi aynı committe gider
        calistir(["git", "add", "-u"])
    sonuc = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=KOK)
    if sonuc.returncode == 0:
        return False
    calistir(["git", "commit", "-q", "-m", mesaj])
    kalan = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=KOK,
                           capture_output=True, text=True).stdout.strip()
    if kalan:
        print("  ! commit dışı kalan değişiklik:", kalan.replace("\n", " | "))
    # 19-24.11.2026: commit dışı değişiklik 'pull --rebase'i düşürüyordu; autostash ile hat durmaz
    calistir(["git", "pull", "-q", "--rebase", "--autostash", "origin", "main"])
    calistir(["git", "push", "-q", "origin", "main"])
    return True


def hazirlik():
    durum, kararlar = toplayici.calistir(kuru=True)
    sayac = {"yayinla": 0, "beklet": 0, "reddet": 0}
    for k in kararlar:
        sayac[k["karar"]] += 1
    # yayın kapalıyken yalnız beklet/reddet kalıcılaşır; 'yayinla' adayları açılışta yeniden değerlendirilir
    for k in kararlar:
        if k["karar"] != "yayinla":
            durum["islenen"][k["id"]] = {"karar": k["karar"], "gerekce": k["gerekce"], "iz": k["iz"],
                                         "zaman": k["zaman"], "konusma": k["konusma"]}
    toplayici.durum_yaz(durum)
    print(f"HAZIRLIK: yeni mesaj kararı {len(kararlar)} · yayına uygun {sayac['yayinla']} · bekleyen {sayac['beklet']} · reddedilen {sayac['reddet']}")
    for k in kararlar:
        print(f"  {k['zaman'][:10]} {k['platform']:9} {k['karar']:8} {k['gerekce']}")
    return sayac


def yayinla():
    if os.environ.get("YAYIN_ACIK") != "1":
        raise SystemExit("YAYIN_ACIK=1 değil: yayın kapalı (başvuru yolu hazır değilken hat yayınlamaz).")
    import yayinci
    durum, kararlar = toplayici.calistir(kuru=False)
    # site "İlan Ver" formu (E-Tablo): aynı kurallar; beklet/reddet sonucu hemen Durum sütununa yazılır
    if form_kaynagi.yapilandirildi():
        form = form_kaynagi.yeni_kararlar(durum)
        for k in form:
            if k["karar"] != "yayinla":
                etiket = "bekletildi, ekip kontrol etmeli" if k["karar"] == "beklet" else "reddedildi"
                form_kaynagi.durum_yaz(k["satir"], f"Otomatik: {etiket} ({k['gerekce']})")
                durum["form_islenen"][k["id"]] = {"karar": k["karar"], "gerekce": k["gerekce"], "iz": k["iz"]}
        kararlar += form
    else:
        print("  ! site formu kaynağı yapılandırılmamış (GOOGLE_SA_* / ILAN_SHEET_ID yok), atlandı")
    # Facebook grubu (27.11.2026): beklet/reddet kararı hemen 'Facebook Grubu' sekmesinin Durum sütununa
    for k in kararlar:
        if k["platform"] == "facebook-grubu" and k["karar"] != "yayinla" and "#" not in k["id"]:
            etiket = "bekletildi, ekip kontrol etmeli" if k["karar"] == "beklet" else "reddedildi"
            grup_kaynagi.durum_yaz(k["satir"], f"Otomatik: {etiket} ({k['gerekce']})", k["id"])
    adaylar = [k for k in kararlar if k["karar"] == "yayinla"]
    print(f"YAYIN: {len(adaylar)} yayına uygun ilan")
    for k in kararlar:
        print(f"  {k['zaman'][:10]} {k['platform']:9} {k['karar']:8} {k['gerekce']}")
    durum.setdefault("yayinlanan", {})
    veri = json.load(open(ILANLAR, encoding="utf-8"))
    bekleyen_paylasim(yayinci, durum, veri)  # önceki koşuda sitesi geç açıldığı için paylaşılamayanlar
    # aynı ilan (aynı kişi aynı metni yeniden gönderdi) ikinci kez yayınlanmaz: 24.11.2026 A-1485/A-1486 vakası
    bugun = datetime.now(toplayici.TR).strftime("%Y-%m-%d")
    gorulen = {_imza(i): i["kod"] for i in veri["ilanlar"] if _gun_farki(i.get("tarih"), bugun) <= TEKRAR_GUN}
    tekil = []
    dusen = [(k, k["gerekce"]) for k in kararlar if k["karar"] != "yayinla"]  # yayınlanmayan her mesaj bildirilir
    for k in adaylar:
        onceki = gorulen.get(_imza(k["ilan"]))
        if onceki:
            gerekce = f"aynı ilan zaten yayında ({onceki})"
            eski = next((v for v in veri["ilanlar"] if v["kod"] == onceki), None)
            if eski and tekrar_siraya(durum, eski, k["id"], bugun):
                gerekce += ", yeniden paylaşıma alındı"
            else:
                dusen.append((k, gerekce))
            print(f"  = {k['zaman'][:10]} {k['platform']:9} tekrar ilan: {gerekce}")
            if k["platform"] == "site-formu":
                form_kaynagi.durum_yaz(k["satir"], f"Otomatik: {gerekce}")
                durum["form_islenen"][k["id"]] = {"karar": "reddet", "gerekce": gerekce, "iz": k["iz"]}
            elif k["id"] in durum.get("islenen", {}):
                durum["islenen"][k["id"]].update({"karar": "reddet", "gerekce": gerekce})
                if k["platform"] == "facebook-grubu" and "#" not in k["id"]:
                    grup_kaynagi.durum_yaz(k["satir"], f"Otomatik: reddedildi ({gerekce})", k["id"])
            continue
        gorulen[_imza(k["ilan"])] = "bu koşu"
        tekil.append(k)
    adaylar = tekil
    tekrar_paylas(yayinci, durum, veri)
    linkedin_tamamla(yayinci, durum, veri)
    bildir(durum, dusen)
    if not adaylar:
        # tekrar-ilan "reddet" güncellemesi bellekteydi, dosyaya hiç yazılmıyordu (26.11.2026: 25.11 mesajı
        # durumda "yayinla" görünüp yayınlanmamıştı) → önce diske yaz, sonra gönder
        eposta_tamamla(yayinci, durum, veri)
        toplayici.durum_yaz(durum)
        git_yayinla("Hat: gelen kutusu kararları", ["veri/_hat_durumu.json"])  # beklet/reddet kararları kaybolmasın
        return
    son = max([int(re.sub(r"\D", "", i["kod"])) for i in veri["ilanlar"]] + [int(durum.get("son_kod", 0))])
    yeni = []
    for k in adaylar:
        son += 1
        i = dict(k["ilan"])
        i.update({"kod": f"A-{son}", "aciklama": suzgec.aciklama_kur(k["ilan"]),
                  "kaynak": "site-formu" if k["platform"] == "site-formu" else "hat", "tarih": bugun})
        yeni.append((k, i))
    veri["ilanlar"] = [i for _, i in yeni] + veri["ilanlar"]
    veri["guncelleme"] = bugun
    json.dump(veri, open(ILANLAR, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    durum["son_kod"] = son
    for k, i in yeni:
        gecici = os.path.join(KOK, "veri", f"_kart_{i['kod']}.json")
        json.dump(i, open(gecici, "w", encoding="utf-8"), ensure_ascii=False)
        calistir(["node", "otomasyon/kart.mjs", gecici, f"medya/ilan-{i['kod'].lower()}.jpg"])
        calistir(["node", "otomasyon/kart.mjs", gecici, f"medya/ilan-{i['kod'].lower()}-li.jpg", "yatay"])  # LinkedIn 1200x628
        calistir(["node", "otomasyon/hikaye.mjs", f"medya/ilan-{i['kod'].lower()}.jpg", f"medya/ilan-{i['kod'].lower()}-hikaye.jpg"])  # hikâye 1080x1920
        os.remove(gecici)
    calistir(["node", "_uret.mjs"])
    toplayici.durum_yaz(durum)
    yollar = ["veri/ilanlar.json", "veri/_hat_durumu.json", "medya", "ilan", "guncel-ilanlar.html", "index.html", "genel-ilanlar.html", "sitemap.xml"]
    git_yayinla("Hat: " + ", ".join(i["kod"] for _, i in yeni) + " yayına alındı", yollar, izlenenler_de=True)
    # grup satırına yayınlanan kod(lar) yazılır; Mac taraması bunu görüp gönderiyi grupta onaylar
    grup_kodlari = {}
    for k, i in yeni:
        if k["platform"] == "facebook-grubu":
            grup_kodlari.setdefault((k["satir"], k["id"].split("#")[0]), []).append(i["kod"])
    for (satir, kimlik), kodlar in grup_kodlari.items():
        grup_kaynagi.durum_yaz(satir, "Otomatik: yayınlandı " + ", ".join(kodlar), kimlik)
    for k, i in yeni:
        bilgi = {"mesaj": k["id"], "platform": k["platform"], "satir": k.get("satir"), "iz": k.get("iz"), "deneme": 0}
        sosyal_paylas(yayinci, durum, i, bilgi, deneme=40)
        toplayici.durum_yaz(durum)
    eposta_tamamla(yayinci, durum, veri)
    toplayici.durum_yaz(durum)
    git_yayinla("Hat: yayın kayıtları", ["veri/_hat_durumu.json"])


EPOSTA_HATASI = []  # yeni ilan e-postası gönderilemediyse tur sonunda bildirilir; sonraki koşu yeniden dener


def eposta_tamamla(yayinci, durum, veri):
    """Yayınlanan ve henüz e-postası gitmeyen ilanları Owner'a gönderir (Owner 22.12.2026: Instagram kartı + açıklaması;
    WhatsApp kanalında paylaşmak için). İlk koşuda mevcut yayınlar 'gönderildi' sayılır, geçmiş ilanlar yağmaz.
    Kayıt yalnız ilan kodu tutar. Ortam yoksa (GitHub yedek koşusu) sessizce atlanır."""
    if not bildirim_eposta.yapilandirildi():
        if os.environ.get("ILAN_POSTA_ZORUNLU") == "1":
            EPOSTA_HATASI.append("alıcı/SMTP ortamı yok")
        return
    kayit = durum.setdefault("eposta_gonderilen", {})
    if "_baslangic" not in kayit:
        kayit["_baslangic"] = datetime.now(toplayici.TR).isoformat(timespec="seconds")
        for kod in durum.get("yayinlanan", {}):
            kayit.setdefault(kod, "baslangic")
        print(f"  e-posta bildirimi açıldı: {len(kayit) - 1} mevcut ilan gönderilmiş sayıldı")
        return
    ilanlar = {i["kod"]: i for i in veri["ilanlar"]}
    for kod in list(durum.get("yayinlanan", {})):
        if kod in kayit or kod not in ilanlar:
            continue
        i = ilanlar[kod]
        adres = f"{SITE}/ilan/{suzgec_slug(i['baslik'])}-{kod.lower()}"
        try:
            n = bildirim_eposta.gonder(i, yayinci.paylasim_metni(i, adres, "instagram"), f"{SITE}/medya/ilan-{kod.lower()}.jpg")
            kayit[kod] = datetime.now(toplayici.TR).isoformat(timespec="seconds")
            print(f"  ✓ {kod} e-postası gönderildi ({n} alıcı)")
        except Exception as e:  # noqa: BLE001 — sonraki koşuda yeniden denenir
            EPOSTA_HATASI.append(f"{kod}: {type(e).__name__}: {str(e)[:120]}")


TEKRAR_GUN = 30
TEKRAR_ALANLARI = ("baslik", "ilce", "semt", "kategori", "ucret", "calisma", "vardiya", "servis", "yemek", "sigorta", "tecrube")


def _imza(i):
    return tuple(re.sub(r"\s+", " ", suzgec.ucret_yalin(str(i.get(a) or ""))).strip().casefold() for a in TEKRAR_ALANLARI)


def _gun_farki(tarih, bugun):
    try:
        return (datetime.strptime(bugun, "%Y-%m-%d") - datetime.strptime(tarih, "%Y-%m-%d")).days
    except (TypeError, ValueError):
        return 10 ** 6


BILDIRIM_ENV = "/opt/sosyal-yayin/secrets/env"
BILDIRIM_HATASI = []


def telegram(metin):
    ayar = dict(os.environ)
    if os.path.exists(BILDIRIM_ENV):
        for satir in open(BILDIRIM_ENV, encoding="utf-8").read().splitlines():
            a, _, b = satir.partition("=")
            ayar.setdefault(a.strip(), b.strip().strip("'\""))
    veri = urllib.parse.urlencode({"chat_id": ayar["SOSYAL_TELEGRAM_CHAT_ID"], "text": metin[:4000]}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{ayar['SOSYAL_TELEGRAM_BOT_TOKEN']}/sendMessage", veri, timeout=30)


def bildir(durum, dusen):
    """Yayınlanmayan her mesaj nedeniyle Owner'a bildirilir (17.12.2026): hiçbir ilan sessizce düşmez.
    Depoya yalnız platform + tarih + neden yazılır; gönderen ve metin yalnız bildirimde yer alır."""
    bekleyen = durum.setdefault("bildirilecek", {})
    tam = {}
    for k, gerekce in dusen:
        if k["platform"] == "eposta" and gerekce == "e-posta iş ilanı ifadesi taşımıyor":
            continue  # kutuya düşen İngilizce reklam iletileri
        if k.get("duyuru_cevabi") and k.get("karar") == "reddet":
            continue  # e-posta duyurusuna gelen ilansız cevap (teşekkür, otomatik yanıt): duyuru tarafında izlenir
        bas = f"{k['platform']} · {str(k.get('zaman', ''))[:10]}\nNeden: {gerekce}"
        bekleyen[k["id"]] = bas
        ek = [f"Gönderen: {k['gonderen']}"] if k.get("gonderen") else []
        etiket = "Mesaj (görselden okunan yazı dahil)" if k.get("gorsel") else "Mesaj"
        ek += [f"{etiket}: {k['metin'][:600]}"] if k.get("metin") else []
        tam[k["id"]] = "\n".join([bas] + ek)
    for kimlik, ozet in list(bekleyen.items()):
        try:
            telegram("ANKARA İŞ İLANLARI · yayınlanmayan mesaj\n" + tam.get(kimlik, ozet))
            bekleyen.pop(kimlik)
        except Exception as e:  # noqa: BLE001 — sonraki turda yeniden gönderilir
            BILDIRIM_HATASI.append(type(e).__name__)
    toplayici.durum_yaz(durum)


TEKRAR_PAYLASIM_GUN = 7  # 17.12.2026 Owner: yeniden gönderilen ilan sessizce düşmez, yeniden paylaşılır


def tekrar_siraya(durum, ilan, mesaj, bugun):
    """Yayındaki ilan yeniden gönderildiyse ve son paylaşımın üstünden TEKRAR_PAYLASIM_GUN geçtiyse sıraya alır."""
    kod = ilan["kod"]
    bekleyen = durum.setdefault("tekrar_bekleyen", {})
    if kod in (durum.get("sosyal_bekleyen") or {}) or any(b["kod"] == kod for b in bekleyen.values()):
        return False
    zamanlar = [(durum.get("yayinlanan") or {}).get(kod, {}).get("zaman") or ilan.get("tarih") or ""]
    zamanlar += [v["zaman"] for v in (durum.get("tekrar") or {}).values() if v["kod"] == kod]
    if _gun_farki(max(zamanlar)[:10], bugun) < TEKRAR_PAYLASIM_GUN:
        return False
    bekleyen[mesaj] = {"kod": kod}
    return True


def tekrar_paylas(yayinci, durum, veri):
    """Sıradaki tekrar paylaşımları yapar: aynı ilan sayfası ve kartı, yeni Facebook + Instagram gönderisi.
    Hata veren kanal sonraki koşuda tamamlanır, paylaşılan kanal tekrarlanmaz."""
    bekleyen = durum.get("tekrar_bekleyen") or {}
    ilanlar = {i["kod"]: i for i in veri["ilanlar"]}
    for mesaj, bilgi in list(bekleyen.items()):
        kod = bilgi["kod"]
        if kod not in ilanlar:  # ilan siteden kaldırıldıysa paylaşılmaz
            bekleyen.pop(mesaj)
            continue
        i = ilanlar[kod]
        gorsel = f"{SITE}/medya/ilan-{kod.lower()}.jpg"
        adres = f"{SITE}/ilan/{suzgec_slug(i['baslik'])}-{kod.lower()}"
        for kanal in KANALLAR:
            if bilgi.get(kanal):
                continue
            try:
                bilgi[kanal] = kanala_gonder(yayinci, kanal, i, adres, gorsel)
            except Exception as e:  # noqa: BLE001 — öteki kanal yine denenir
                SOSYAL_HATASI.append(f"{kod} tekrar {kanal}: {type(e).__name__}: {str(e)[:160]}")
        if all(bilgi.get(k) for k in KANALLAR):
            bilgi["zaman"] = datetime.now(toplayici.TR).isoformat(timespec="seconds")
            durum.setdefault("tekrar", {})[mesaj] = bekleyen.pop(mesaj)
            print(f"  ✓ {kod} yeniden paylaşıldı: facebook, instagram, linkedin var")
        toplayici.durum_yaz(durum)


def tekrar(kod, mesaj):
    """Kuraldan önce reddedilmiş tekrar ilanı elle yeniden paylaşır: hat.py tekrar A-1485 <mesaj kimliği>"""
    import yayinci
    durum = toplayici.durum_yukle()
    veri = json.load(open(ILANLAR, encoding="utf-8"))
    ilan = next(v for v in veri["ilanlar"] if v["kod"] == kod)
    if mesaj in durum.get("tekrar", {}):
        raise SystemExit("bu mesaj için yeniden paylaşım zaten yapıldı")
    if mesaj not in durum.get("tekrar_bekleyen", {}) and not tekrar_siraya(
            durum, ilan, mesaj, datetime.now(toplayici.TR).strftime("%Y-%m-%d")):
        raise SystemExit("sıraya alınmadı (sırada var ya da son paylaşım yeni)")
    tekrar_paylas(yayinci, durum, veri)
    git_yayinla(f"Hat (elle): {kod} yeniden paylaşıldı", ["veri/_hat_durumu.json"])
    b = durum.get("tekrar", {}).get(mesaj) or durum["tekrar_bekleyen"].get(mesaj)
    print("TEKRAR:", json.dumps(b, ensure_ascii=False))


HIKAYE = ("hikaye_instagram", "hikaye_facebook")  # Owner 22.12.2026: yayınlanan her ilan hikâyede de paylaşılır
KANALLAR = ("facebook", "instagram", "linkedin")  # Owner 17.12.2026: ilan tüm platformlarda yayınlanır


def kanala_gonder(yayinci, kanal, i, adres, gorsel):
    metin = yayinci.paylasim_metni(i, adres, kanal)
    if kanal == "facebook":
        return yayinci.fb_foto(gorsel, metin).get("link")
    if kanal == "instagram":
        return yayinci.ig_yayinla(yayinci.ig_hazirla(gorsel, metin)).get("link")
    li = gorsel.replace(".jpg", "-li.jpg")  # LinkedIn yatay kart (1200x628)
    try:
        urllib.request.urlopen(urllib.request.Request(li, method="HEAD"), timeout=15)
    except Exception:  # noqa: BLE001 — yatay kart yoksa (eski ilan) dikey karta düşer
        li = gorsel
    return yayinci.li_yayinla(li, metin).get("link")


def linkedin_tamamla(yayinci, durum, veri):
    """'li_bekleyen' sırasındaki (LinkedIn eklenmeden önce yayınlanmış) ilanları yalnız LinkedIn'de paylaşır."""
    ilanlar = {i["kod"]: i for i in veri["ilanlar"]}
    for kod in list(durum.get("li_bekleyen") or []):
        kayit = (durum.get("yayinlanan") or {}).get(kod)
        if kod in ilanlar and kayit is not None and not kayit.get("linkedin"):
            i = ilanlar[kod]
            try:
                kayit["linkedin"] = kanala_gonder(yayinci, "linkedin", i, f"{SITE}/ilan/{suzgec_slug(i['baslik'])}-{kod.lower()}",
                                                  f"{SITE}/medya/ilan-{kod.lower()}.jpg")
                print(f"  ✓ {kod} → linkedin var")
            except Exception as e:  # noqa: BLE001 — sırada kalır, sonraki koşu dener
                SOSYAL_HATASI.append(f"{kod} linkedin: {type(e).__name__}: {str(e)[:160]}")
                continue
        durum["li_bekleyen"].remove(kod)
        toplayici.durum_yaz(durum)


def sosyal_paylas(yayinci, durum, i, bilgi, deneme=40):
    """Site yayındaysa Facebook + Instagram'da paylaşır. Kanal kanal kayıt tutar (27.11.2026): bir kanal hata verirse
    öteki yine denenir, ilan 'sosyal_bekleyen'de kalır ve sonraki koşu YALNIZ eksik kanalı tamamlar; hata tur sonunda
    bildirilir. Aynı ilan iki kez paylaşılmaz: 'yayinlanan' kaydı ya da kanalın gönderi bağlantısı varsa o kanal atlanır."""
    kod = i["kod"]
    bekleyen = durum.setdefault("sosyal_bekleyen", {})
    if kod in durum["yayinlanan"]:
        bekleyen.pop(kod, None)
        return True
    bilgi = bekleyen.get(kod) or bilgi
    bekleyen[kod] = bilgi  # önce kaydet: kesinti olursa sonraki koşu dener
    gorsel = f"{SITE}/medya/ilan-{kod.lower()}.jpg"
    ilan_adresi = f"{SITE}/ilan/{suzgec_slug(i['baslik'])}-{kod.lower()}"
    if not yayinci.url_bekle(gorsel, deneme, 6) or not yayinci.url_bekle(ilan_adresi, deneme, 6, tur="text/html"):
        bilgi["deneme"] = bilgi.get("deneme", 0) + 1
        print(f"  ! {kod}: site henüz yayında değil, sosyal paylaşım sonraki koşuya kaldı (deneme {bilgi['deneme']})")
        if bilgi.get("platform") == "site-formu" and bilgi["deneme"] == 1:
            durum.setdefault("form_islenen", {})[bilgi["mesaj"]] = {"karar": "yayinla", "kod": kod, "iz": bilgi.get("iz"), "sosyal": "bekliyor"}
            form_kaynagi.durum_yaz(bilgi["satir"], f"Otomatik: sitede {kod} olarak eklendi, sosyal paylaşım sonraki koşuda denenecek")
        return False
    for kanal in KANALLAR:
        if bilgi.get(kanal):
            continue
        try:
            bilgi[kanal] = kanala_gonder(yayinci, kanal, i, ilan_adresi, gorsel)
        except Exception as e:  # noqa: BLE001 — öteki kanal yine denenir
            SOSYAL_HATASI.append(f"{kod} {kanal}: {type(e).__name__}: {str(e)[:160]}")
            print(f"  ! {kod} {kanal} paylaşılamadı, sonraki koşuda yeniden denenecek: {str(e)[:160]}")
    if not all(bilgi.get(k) for k in KANALLAR):
        bilgi["deneme"] = bilgi.get("deneme", 0) + 1
        return False
    hikaye_gorsel = f"{SITE}/medya/ilan-{kod.lower()}-hikaye.jpg"
    for k in HIKAYE:  # gönderi çıktıktan sonra hikâye; üç denemede olmazsa 'atlandi' yazılır, ilan yayında sayılır
        if bilgi.get(k):
            continue
        if not yayinci.url_bekle(hikaye_gorsel, 1, 0):  # hikâye kartı olmayan eski ilan
            bilgi[k] = "yok"
            continue
        try:
            bilgi[k] = (yayinci.ig_hikaye if k == "hikaye_instagram" else yayinci.fb_hikaye)(hikaye_gorsel).get("link")
        except Exception as e:  # noqa: BLE001
            bilgi["hikaye_deneme"] = bilgi.get("hikaye_deneme", 0) + 1
            SOSYAL_HATASI.append(f"{kod} {k}: {type(e).__name__}: {str(e)[:160]}")
            print(f"  ! {kod} {k} paylaşılamadı (deneme {bilgi['hikaye_deneme']}): {str(e)[:160]}")
            if bilgi["hikaye_deneme"] >= 3:
                bilgi[k] = "atlandi"
    if not all(bilgi.get(k) for k in HIKAYE):
        return False
    durum["yayinlanan"][kod] = {**{k: bilgi[k] for k in KANALLAR + HIKAYE}, "site": ilan_adresi,
                                "zaman": datetime.now(toplayici.TR).isoformat(timespec="seconds"), "mesaj": bilgi.get("mesaj")}
    bekleyen.pop(kod, None)
    print(f"  ✓ {kod} → facebook, instagram, linkedin var")
    if bilgi.get("platform") == "site-formu":
        durum.setdefault("form_islenen", {})[bilgi["mesaj"]] = {"karar": "yayinla", "kod": kod, "iz": bilgi.get("iz")}
        form_kaynagi.durum_yaz(bilgi["satir"], f"Otomatik: yayınlandı {kod} · {ilan_adresi} · Facebook var · Instagram var · LinkedIn var")
    return True


SOSYAL_HATASI = []  # bu koşuda paylaşılamayan kanallar; tur sonunda hata olarak bildirilir (ilan bekleyende kalır)


def elle(dosya):
    """Ekibin/Owner'ın elle onayladığı (hattın bekletiği) ilanı OTOMATİK yayınla AYNI yoldan geçirir:
    kart → site → Facebook + Instagram (kanal kanal, eksik kanal sonraki koşuda tamamlanır). 27.11.2026.
    Girdi JSON: {"ilan": {...ilan alanları, "aciklama" isteğe bağlı...}, "not": "...",
                 "grup": {"kimlik": "G-…", "satir": 22}}  (grup satırına "Elle yayınlandı" yazılır; grupta ONAYLANMAZ)"""
    girdi = json.load(open(dosya, encoding="utf-8"))
    elle_ilan(girdi)


def elle_ilan(girdi):
    import yayinci
    durum = toplayici.durum_yukle()
    durum.setdefault("yayinlanan", {})
    veri = json.load(open(ILANLAR, encoding="utf-8"))
    bugun = datetime.now(toplayici.TR).strftime("%Y-%m-%d")
    i = dict(girdi["ilan"])
    aktarma = suzgec.AKTARMA.search(" ".join([i.get("aciklama") or "", i.get("ucret") or ""] + list(i.get("maddeler") or [])))
    if aktarma:  # Owner kuralı 29.12.2026: aktarma dili yayına çıkmaz
        raise SystemExit(f"aktarma dili var, yayınlanmadı ({i['baslik']}): {aktarma.group(0)}")
    for v in veri["ilanlar"]:
        if _imza(v) == _imza(i) and _gun_farki(v.get("tarih"), bugun) <= TEKRAR_GUN:
            raise SystemExit(f"aynı ilan zaten yayında ({v['kod']})")
    son = max([int(re.sub(r"\D", "", v["kod"])) for v in veri["ilanlar"]] + [int(durum.get("son_kod", 0))]) + 1
    i.update({"kod": f"A-{son}", "aciklama": i.get("aciklama") or suzgec.aciklama_kur(i), "kaynak": "elle", "tarih": bugun})
    veri["ilanlar"] = [i] + veri["ilanlar"]
    veri["guncelleme"] = bugun
    json.dump(veri, open(ILANLAR, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    durum["son_kod"] = son
    gecici = os.path.join(KOK, "veri", f"_kart_{i['kod']}.json")
    json.dump(i, open(gecici, "w", encoding="utf-8"), ensure_ascii=False)
    calistir(["node", "otomasyon/kart.mjs", gecici, f"medya/ilan-{i['kod'].lower()}.jpg"])
    calistir(["node", "otomasyon/kart.mjs", gecici, f"medya/ilan-{i['kod'].lower()}-li.jpg", "yatay"])  # LinkedIn 1200x628
    calistir(["node", "otomasyon/hikaye.mjs", f"medya/ilan-{i['kod'].lower()}.jpg", f"medya/ilan-{i['kod'].lower()}-hikaye.jpg"])  # hikâye 1080x1920
    os.remove(gecici)
    calistir(["node", "_uret.mjs"])
    toplayici.durum_yaz(durum)
    yollar = ["veri/ilanlar.json", "veri/_hat_durumu.json", "medya", "ilan", "guncel-ilanlar.html", "index.html", "genel-ilanlar.html", "sitemap.xml"]
    git_yayinla(f"Hat (elle): {i['kod']} yayına alındı", yollar, izlenenler_de=True)
    sosyal_paylas(yayinci, durum, i, {"mesaj": "elle-" + i["kod"], "platform": "elle", "deneme": 0}, deneme=40)
    eposta_tamamla(yayinci, durum, veri)
    toplayici.durum_yaz(durum)
    git_yayinla("Hat: yayın kayıtları", ["veri/_hat_durumu.json"])
    g = girdi.get("grup")
    if g:
        grup_kaynagi.durum_yaz(g["satir"], f"Elle yayınlandı {i['kod']} ({girdi.get('not', 'ekip onayı')})", g["kimlik"], ustune=True)
    print(f"ELLE: {i['kod']} {i['baslik']} · {i['ilce']}")


ZAMANLI = os.path.join(KOK, "veri", "zamanli_ilanlar.json")


def zamanli():
    """Owner 22.12.2026: verilen ilanlar günde bir yayınlanır. Kuyruk veri/zamanli_ilanlar.json:
    {"ilanlar": [{"gun": "YYYY-AA-GG", "saat": "SS:DD", "ilan": {...}}]}. Zamanı gelen İLK kayıt tüm kanallardan
    (site, Facebook, Instagram, LinkedIn, hikâyeler) yayınlanır; aynı turda en çok bir ilan çıkar."""
    if not os.path.exists(ZAMANLI):
        return
    kuyruk = json.load(open(ZAMANLI, encoding="utf-8"))
    simdi = datetime.now(toplayici.TR).strftime("%Y-%m-%d %H:%M")
    for k in kuyruk.get("ilanlar", []):
        if f"{k['gun']} {k.get('saat', '10:00')}" > simdi:
            continue
        try:
            elle_ilan({"ilan": k["ilan"], "not": "zamanlı kuyruk"})
        except SystemExit as e:
            if "zaten yayında" not in str(e):
                raise
            print(f"  - zamanlı: {k['ilan']['baslik']} zaten yayında, kuyruktan çıkarıldı")
        kuyruk["ilanlar"].remove(k)
        json.dump(kuyruk, open(ZAMANLI, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        git_yayinla("Hat: zamanlı kuyruk güncellendi", ["veri/zamanli_ilanlar.json"])
        break


def bekleyen_paylasim(yayinci, durum, veri):
    bekleyen = durum.get("sosyal_bekleyen") or {}
    if not bekleyen:
        return
    ilanlar = {i["kod"]: i for i in veri["ilanlar"]}
    for kod, bilgi in list(bekleyen.items()):
        if kod not in ilanlar:  # ilan siteden kaldırıldıysa paylaşılmaz
            print(f"  - {kod}: sitede yok, bekleyen paylaşım kaldırıldı")
            bekleyen.pop(kod)
            continue
        sosyal_paylas(yayinci, durum, ilanlar[kod], bilgi, deneme=5)
    toplayici.durum_yaz(durum)


def suzgec_slug(s):
    tr = {"ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i", "I": "i", "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u",
          "â": "a", "Â": "a", "î": "i", "Î": "i", "û": "u", "Û": "u"}  # _uret.mjs ilanSlug ile aynı
    s = "".join(tr.get(c, c) for c in s).lower()
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", s))


def sinama():
    """Yayınlamadan Meta yolunu doğrular: yayınlanmamış FB fotoğrafı (silinir) + IG kapsayıcı FINISHED."""
    import yayinci
    gorsel = f"{SITE}/medya/ilan-a-1483.jpg"
    metin = "Sınama (yayınlanmayacak)"
    fb = yayinci.fb_foto(gorsel, metin, yayinla=False)
    print("FB yayınlanmamış foto:", "oluştu" if fb.get("id") else "YOK")
    sil = yayinci.fb_sil(fb["id"])
    print("FB sınama fotoğrafı silindi:", sil)
    kid = yayinci.ig_hazirla(gorsel, metin)
    print("IG kapsayıcı FINISHED (yayınlanmadı):", bool(kid))


if __name__ == "__main__":
    mod = sys.argv[1] if len(sys.argv) > 1 else "hazirlik"
    if mod == "elle":
        elle(sys.argv[2])
    elif mod == "tekrar":
        tekrar(sys.argv[2], sys.argv[3])
    else:
        {"hazirlik": hazirlik, "yayinla": yayinla, "sinama": sinama}[mod]()
        if mod == "yayinla":
            zamanli()
    # grup taraması (Mac) bayat ya da hatalıysa tur DÜŞMEZ (öteki kaynaklar çalışıyor); uyarı dosyası VPS
    # çalıştırıcısına bırakılır, o da günde en çok bir kez Telegram'a yazar (27.11.2026)
    uyari = os.environ.get("ILAN_GRUP_UYARI_DOSYA")
    if uyari:
        if toplayici.GRUP_HATASI:
            open(uyari, "w", encoding="utf-8").write(toplayici.GRUP_HATASI)
        elif os.path.exists(uyari):
            os.remove(uyari)
    if SOSYAL_HATASI:  # paylaşılamayan kanal sonraki koşuda yeniden denenir; tur hata verir ki Telegram'a düşsün
        raise SystemExit("SOSYAL PAYLAŞIM: " + " | ".join(SOSYAL_HATASI))
    if toplayici.KUTU_HATASI:
        raise SystemExit("GELEN KUTUSU: " + toplayici.KUTU_HATASI)
    if EPOSTA_HATASI:
        raise SystemExit("İLAN E-POSTASI: " + " | ".join(EPOSTA_HATASI))
    if BILDIRIM_HATASI:
        raise SystemExit("BİLDİRİM GÖNDERİLEMEDİ: " + ", ".join(BILDIRIM_HATASI))
    if toplayici.EPOSTA_HATASI:  # öteki kaynaklar işlendi; e-posta kaynağı düştüyse tur hata verir (VPS bildirir)
        raise SystemExit("E-POSTA KAYNAĞI: " + toplayici.EPOSTA_HATASI)
