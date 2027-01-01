#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — ilan süzgeci ve ayıklayıcı (saf işlev, ağ erişimi YOK).

Girdi: işverenin sayfaya yazdığı serbest metin.
Çıktı: karar = "yayinla" | "beklet" | "reddet", gerekçe ve yapılandırılmış ilan.

Siteye söz verilenler burada uygulanır (hakkimizda sayfası):
- Aday para ödemez: para isteyen ilan reddedilir.
- Cinsiyet ve yaş şartı gibi ayrımcı ifadeler çıkarılır: yayın metni ham metinden KOPYALANMAZ,
  ayıklanan alanlardan şablonla yeniden kurulur.
- İletişim (26.11.2026 Owner kararı): işverenin Messenger/Instagram ilan METNİNE kendisinin yazdığı telefon ve
  e-posta ayrı alanlara (iletisim_tel, iletisim_eposta) alınır ve YALNIZ ilan sayfasında gösterilir; kartta ve
  sosyal medya metninde yer almaz (trafik siteye gelir). Site formundan gelen ilanda telefon yayınlanmaz (formun sözü).
  Bağlantılar hiçbir çıktıya girmez.
Emin olunamayan her şey "beklet"e düşer; sistem tahminle yayın yapmaz.
"""
import hashlib, re, unicodedata

# ——— reddedilecek kalıplar (aday para öder / dolandırıcılık / yasak kategori) ———
RED = [
    (r"kapora|depozito|teminat", "kapora veya teminat isteniyor"),
    (r"kargo (ücret|bedel|parası)|kargo ücreti", "kargo ücreti isteniyor"),
    (r"üyelik (ücret|bedel)|kayıt (ücret|bedel|parası)|başvuru (ücret|bedel)", "üyelik veya kayıt ücreti isteniyor"),
    (r"eğitim (ücret|bedel)|kurs (ücret|bedel)", "eğitim ücreti isteniyor"),
    (r"sigorta (ücret|bedel)i? ?(yatır|öde)", "sigorta bedeli isteniyor"),
    (r"\biban\b|hesap numaram|para (yatır|gönder)|havale|eft ", "para transferi isteniyor"),
    (r"kimlik (fotokopi|foto|önyüz|numara)|tc ?kimlik|banka (bilgi|kart)", "kimlik veya banka bilgisi isteniyor"),
    (r"evde paketleme|evde iş verilir|eve iş|ev hanımlarına özel|evden (çalış|kazan)", "evde paketleme veya evden kazanç vaadi"),
    (r"sermayesiz|yüksek kazanç|günlük \d+ ?(bin|tl)|haftalık \d+ ?(bin|tl) kazan|pasif gelir|network|çoklu satış|bayilik|franchise|yatırım yap", "gerçek dışı kazanç vaadi veya sermaye isteyen model"),
    (r"bahis|casino|kripto|forex|şans oyunu|medyum|fal ", "yasak kategori"),
    (r"alkol|tütün|sigara satış|e-sigara|ilaç satış", "yasak kategori"),
]

ILAN_NIYETI = re.compile(r"aran(ıyor|maktadır|makta|ır)|arıyoruz|arayışındayız|alınacak|alınacaktır|alacağız|personel|eleman|çalışma arkadaş|iş ilan|ihtiyaç|kadro|görevli|usta|başvur|maaş|ücret|vardiya", re.I)

# ——— ayrımcı ifadeler: ham metinden çıkarılır, yayına GİRMEZ (yalnız sayılır) ———
AYRIMCI = re.compile(r"\b(bay|bayan|erkek|kad[ıi]n|hanım|bey|genç|yaş)\b|\d{2}\s*[-–]\s*\d{2}\s*yaş|askerliğini|evli|bekar|bekâr|sigara kullanmayan|boy\s*\d", re.I)

# ——— mevki sözlüğü: (kalıp, yayında görünecek ad, kategori) — cinsiyet içermez ———
MEVKILER = [
    (r"temizlik (görevli|personel|eleman|çalışan)\w*", "Temizlik görevlisi", "temizlik"),
    (r"temizlikçi\w*", "Temizlik görevlisi", "temizlik"),
    (r"(kat|oda) (görevli|personel|eleman)\w*", "Kat görevlisi", "temizlik"),
    # tatlıcı ustaları (26.11.2026: "BAKKAVA KADAYIF USTALARI" sözlükte yoktu, ilan sessizce düştü;
    # "bakkava" sık yazım hatası olduğu için kalıba dahil). "tatlıcı" tek başına işyeri adıdır, pozisyon sayılmaz.
    (r"(bakla+va|bakkava|baklva)\w*\s+(ve\s+)?kadayıf\w*\s+usta\w*", "Baklava ve kadayıf ustası", "yeme-icme"),
    (r"(bakla+va|bakkava|baklva)\w*\s+usta\w*", "Baklava ustası", "yeme-icme"),
    (r"kadayıf\w*\s+usta\w*", "Kadayıf ustası", "yeme-icme"),
    (r"(tatlı|pasta)\w*\s+usta\w*|pastacı\w*", "Tatlı ustası", "yeme-icme"),
    (r"aşçı (yardımcı)\w*", "Aşçı yardımcısı", "yeme-icme"),
    (r"aşçı\w*|mutfak (personel|eleman|görevli)\w*", "Aşçı / mutfak personeli", "yeme-icme"),
    # 27.11.2026 Facebook grubu vakaları: "salonda (MEYDANCI)", "OFİS DESTEK PERSONELİ", "Sıhhi tesisat teknisyeni"
    (r"meydancı\w*|salon (görevli|personel|eleman)\w*", "Salon görevlisi", "yeme-icme"),
    (r"garson (yardımcı)\w*", "Garson yardımcısı", "yeme-icme"),
    (r"garson\w*", "Garson", "yeme-icme"),
    (r"bulaşıkçı\w*", "Bulaşıkçı", "yeme-icme"),
    (r"barista\w*", "Barista", "yeme-icme"),
    (r"komi\w*|runner\w*", "Runner / komi", "yeme-icme"),
    (r"kasiyer\w*", "Kasiyer", "satis"),
    (r"tezgah(tar|çı)\w*|reyon (görevli|personel)\w*|market (görevli|personel|eleman)\w*", "Tezgâhtar", "satis"),
    (r"satış (danışman|görevli|temsilci|personel|eleman)\w*", "Satış görevlisi", "satis"),
    (r"mağaza (görevli|personel|eleman|çalışan)\w*|reyon", "Mağaza görevlisi", "satis"),
    (r"depo (sorumlu|görevli|personel|eleman|çalışan)\w*", "Depo görevlisi", "uretim"),
    (r"forklift\w*", "Forklift operatörü", "uretim"),
    (r"(üretim|fabrika) (işçi|personel|eleman|çalışan)\w*|paketleme (personel|eleman|işçi)\w*|kutulama\w*", "Üretim işçisi", "uretim"),
    (r"operatör\w*", "Operatör", "uretim"),
    (r"kurye\w*|motokurye\w*", "Kurye", "lojistik"),
    (r"paketçi\w*|peketçi\w*", "Paketçi", "lojistik"),
    # "şoförlüğü olan", "sürücü belgesi" şarttır, pozisyon değildir (27.11.2026: tesisat ilanı ikinci bir "Şoför" ilanı sanıldı)
    (r"ambulans (şoför|sürücü)\w*", "Ambulans sürücüsü", "lojistik"),
    (r"paramedik\w*", "Paramedik", "hizmet"),
    (r"acil tıp teknisyen\w*", "Acil tıp teknisyeni", "hizmet"),
    (r"şoför(?!lü)\w*|şöför(?!lü)\w*|sürücü(?!\s*belge)\w*|servis şoför\w*", "Şoför", "lojistik"),
    (r"güvenlik (görevli|personel)\w*", "Güvenlik görevlisi", "hizmet"),
    (r"(ön büro|resepsiyon)\w*", "Ön büro / resepsiyon görevlisi", "ofis"),
    (r"ofis destek (personel|eleman|görevli)\w*", "Ofis destek personeli", "ofis"),
    (r"sekreter\w*|ofis (personel|eleman|görevli)\w*|büro (personel|eleman)\w*|idari (personel|işler)\w*", "Büro personeli", "ofis"),
    (r"muhasebe\w*|ön muhasebe\w*", "Muhasebe personeli", "ofis"),
    (r"çağrı merkezi\w*|müşteri temsilci\w*|müşteri hizmetleri\w*", "Müşteri temsilcisi", "ofis"),
    (r"sıhhi tesisat\w* (teknisyen|usta|eleman|personel)\w*", "Sıhhi tesisat teknisyeni", "teknik"),
    (r"asansör (bakım|teknisyen|usta|montaj)\w*|asansör\w* (usta|teknisyen)\w*", "Asansör teknisyeni", "teknik"),
    (r"(bakım|onarım|tamir)\w* (teknisyen|usta|personel|eleman)\w*|teknisyen\w*", "Teknisyen", "teknik"),
    (r"elektrik(çi)?\w* (usta|teknisyen)\w*|elektrikçi\w*", "Elektrik ustası", "teknik"),
    (r"kaynakçı\w*|boyacı\w*|tesisatçı\w*|marangoz\w*|montaj (eleman|usta|personel)\w*", "Usta / montaj elemanı", "teknik"),
    (r"çırak\w*", "Çırak", "teknik"),
    (r"bakıcı\w*|hasta bakıcı\w*", "Bakıcı", "hizmet"),
    (r"oyun (abla|ablası|ablaları|görevli|arkadaş)\w*|çocuk (animatör|oyun)\w*|animatör\w*", "Oyun ablası", "hizmet"),  # 25.12.2026 izmir.sin ilanı
    (r"öğretmen\w*", "Öğretmen", "hizmet"),  # 25.12.2026 Owner: filtre tanımıyordu (anaokulu, etüt, özel ders dahil)
    (r"şube müdür\w*", "Şube müdürü", "yonetim"),
]

ILCELER = ["Çankaya", "Keçiören", "Yenimahalle", "Mamak", "Etimesgut", "Sincan", "Altındağ", "Pursaklar",
           "Gölbaşı", "Polatlı", "Kahramankazan", "Akyurt", "Elmadağ", "Çubuk", "Beypazarı"]
SEMTLER = {  # yalnız doğruluğundan emin olunan eşlemeler
    "Kızılay": "Çankaya", "Bahçelievler": "Çankaya", "Çukurambar": "Çankaya", "Balgat": "Çankaya",
    "Söğütözü": "Çankaya", "Dikmen": "Çankaya", "Sıhhiye": "Çankaya", "Tunalı": "Çankaya",
    "Çayyolu": "Çankaya", "Ümitköy": "Çankaya", "Yaşamkent": "Çankaya",
    "Beysukent": "Çankaya", "İncek": "Gölbaşı", "Akdere": "Mamak",
    "Çakırlar": "Yenimahalle", "Ostim": "Yenimahalle", "İvedik": "Yenimahalle", "Batıkent": "Yenimahalle", "Demetevler": "Yenimahalle",
    "Macunköy": "Yenimahalle", "Gimat": "Yenimahalle", "Yenikent": "Sincan", "Temelli": "Sincan",
    "Eryaman": "Etimesgut", "Bağlıca": "Etimesgut", "Etlik": "Keçiören", "Kalaba": "Keçiören",
    "Ulus": "Altındağ", "Siteler": "Altındağ", "Boğaziçi": "Mamak", "Zerdalitepe": "Mamak",
}
CALISMA = [(r"part[- ]?time|yarı zamanlı|yarım gün|yarı gün", "Part time"),
           (r"tam zamanlı|full[- ]?time|tam gün", "Tam zamanlı")]


def kucuk(s):
    """Türkçe duyarlı küçük harf."""
    return (s or "").replace("I", "ı").replace("İ", "i").lower()


def temizle(s):
    s = unicodedata.normalize("NFC", s or "")
    s = "".join(c for c in s if unicodedata.category(c)[0] != "C" or c in "\n\t")
    return re.sub(r"[ \t]+", " ", s).strip()


def parmak_izi(metin):
    """Aynı ilanın tekrarını yakalamak için: harf ve rakam dışını atıp özetle."""
    t = re.sub(r"[^a-z0-9çğıöşü]+", "", kucuk(metin))
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:16]


TELEFON = re.compile(r"(?<!\d)(?:\+?90[\s.\-]*)?\(?0?[\s]*([2-5]\d{2})\)?[\s.\-]*(\d{3})[\s.\-]*(\d{2})[\s.\-]*(\d{2})(?!\d)")
EPOSTA = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def iletisim_bul(ham):
    """İlan metnindeki Türkiye telefonlarını (cep 5xx, sabit 2xx-4xx) ve e-postaları ayıklar; en çok ikişer.
    444'lü çağrı merkezi ve alan kodu olmayan sayılar alınmaz. Biçim: 0532 574 50 28."""
    tel = []
    for a, b, c, d in TELEFON.findall(ham):
        if a == "444" or a[0] not in "2345":
            continue
        n = f"0{a} {b} {c} {d}"
        if n not in tel:
            tel.append(n)
    eposta = []
    for e in EPOSTA.findall(ham):
        e = e.lower().rstrip(".")
        if e not in eposta:
            eposta.append(e)
    return tel[:2], eposta[:2]


class _Katli:
    """re yerine geçer; kalıptaki ı → i (metin de katlanmış olarak gelir)."""
    @staticmethod
    def search(p, s, f=0):
        return re.search(p.replace("ı", "i"), s, f)

    @staticmethod
    def finditer(p, s, f=0):
        return re.finditer(p.replace("ı", "i"), s, f)

    @staticmethod
    def findall(p, s, f=0):
        return re.findall(p.replace("ı", "i"), s, f)


def ucret_bul(d, rx=re):
    """Yalnız 'maaş/ücret' yakınında TEK ve makul aylık tutar varsa yazar; aralık ya da birden çok tutar varsa boş."""
    m = rx.search(r"(maaş|maas|ücret(?!siz)|net|brüt)", d)  # "ücretsiz ilan" (reklam karşılaması) ücret değildir
    if not m:
        return ""
    pencere = d[m.end(): m.end() + 70]
    tutarlar = re.findall(r"\d{1,3}(?:[.,]\d{3})+|\d{4,6}|\d{2,3}\s*bin", pencere)
    sayilar = set()
    for t in tutarlar:
        ham = t.replace(" ", "")
        sayilar.add(int(re.sub(r"\D", "", ham)) * (1000 if ham.endswith("bin") else 1))
    sayilar = {n for n in sayilar if 15000 <= n <= 250000}
    if len(sayilar) != 1 or rx.search(r"\bila\b|arası|arasında|\d\s*[-–]\s*\d", pencere):
        return ""
    n = sayilar.pop()
    return f"{n:,}".replace(",", ".") + " TL"


def degerlendir(metin, katla=False):
    """Serbest metni değerlendirir. Dönüş: dict(karar, gerekce, ilan, ayrimci_sayisi, parmak_izi).
    katla=True (25.12.2026, yalnız görselden okunan metin): OCR büyük harfli afişte "İ" noktasını düşürür
    ("KASIYER"); ı/i ayrımı hem metinde hem kalıplarda yok sayılır. Yazılı mesajda kullanılmaz."""
    ham = temizle(metin)
    d = kucuk(ham)
    rx = _Katli if katla else re
    if katla:
        d = d.replace("ı", "i")
    sonuc = {"karar": "reddet", "gerekce": "", "ilan": None, "ayrimci_sayisi": 0, "parmak_izi": parmak_izi(ham)}
    if len(ham) < 40 or not rx.search(ILAN_NIYETI.pattern, d, re.I):
        sonuc["gerekce"] = "ilan metni değil (kısa ya da ilan ifadesi yok)"
        return sonuc
    for kalip, gerekce in RED:
        if rx.search(kalip, d):
            sonuc["gerekce"] = gerekce
            return sonuc
    sonuc["ayrimci_sayisi"] = len(rx.findall(AYRIMCI.pattern, d, re.I))

    # — pozisyon: birden fazla farklı pozisyon ya da hiç yok → beklet (tahmin yok) —
    bulunan, kapali = [], []
    for kalip, ad, kat in MEVKILER:
        for m in rx.finditer(kalip, d):
            if any(m.start() < b and a < m.end() for a, b in kapali):
                continue  # daha özgül kalıp aynı yeri zaten aldı
            kapali.append((m.start(), m.end()))
            if (ad, kat) not in bulunan:
                bulunan.append((ad, kat))
    # Aynı işyeri için 2-3 pozisyon (26.11.2026 Owner onayı): her pozisyon ayrı ilan olur, yer ve
    # koşullar ortaktır. Daha fazlası toplu/belirsiz ilan sayılır → beklet.
    if len(bulunan) > 3:
        sonuc["karar"], sonuc["gerekce"] = "beklet", "üçten fazla pozisyon geçiyor: " + ", ".join(a for a, _ in bulunan)
        return sonuc
    mevki, kategori = bulunan[0] if bulunan else (None, None)

    # — yer: birden fazla farklı ilçe geçiyorsa hangisinin işyeri olduğu belirsiz → beklet —
    ek = r"(?:['’]?(?:n?d[ae]n?|t[ae]n?|n?daki|n?deki|[ae]|[ıiuü]|y[ıi]|n[ıi]n|[ıi]n|[uü]n|daki|deki|taki|teki))?"
    semt_hit, ilce_hit = [], []
    for sm, il in SEMTLER.items():
        if rx.search(r"(?<![a-zçğıöşü])" + kucuk(sm) + ek + r"(?![a-zçğıöşü])", d):
            semt_hit.append(sm); ilce_hit.append(il)
    for il in ILCELER:
        if rx.search(r"(?<![a-zçğıöşü])" + kucuk(il) + ek + r"(?![a-zçğıöşü])", d):
            ilce_hit.append(il)
    farkli_ilce = sorted(set(ilce_hit))
    if len(farkli_ilce) > 1:
        sonuc["karar"], sonuc["gerekce"] = "beklet", "birden fazla ilçe geçiyor: " + ", ".join(farkli_ilce)
        return sonuc
    ilce = farkli_ilce[0] if farkli_ilce else ""
    semt = semt_hit[0] if len(set(semt_hit)) == 1 else ""
    eksik = [ad for ad, v in (("pozisyon", mevki), ("ilçe/semt", ilce)) if not v]
    if eksik:
        sonuc["karar"] = "beklet"
        sonuc["gerekce"] = "eksik veya belirsiz: " + ", ".join(eksik)
        return sonuc

    calisma = "Tam zamanlı"
    for kalip, ad in CALISMA:
        if rx.search(kalip, d):
            calisma = ad
            break
    ilan = {
        "baslik": mevki, "ilce": ilce, "semt": semt or ilce, "calisma": calisma,
        "vardiya": "Vardiyalı" if "vardiya" in d else "",
        "kategori": kategori,
        "sigorta": bool(rx.search(r"\bsgk\b|\bssk\b|sigortalı|sigorta (yapılır|var|işveren)|bağkur", d)),
        "yemek": bool(rx.search(r"yemek", d)),
        "servis": bool(rx.search(r"servis", d)),
        "tecrube": (False if rx.search(r"tecrübe (şart )?değil|tecrübesiz|deneyim (şart )?değil|yetiştirilmek", d)
                    else True if rx.search(r"tecrübeli|deneyimli|tecrübe (şart|aranır|gerekli)", d) else None),
        "ucret": ucret_bul(d, rx),
    }
    tel, eposta = iletisim_bul(ham)
    if tel:
        ilan["iletisim_tel"] = tel
    if eposta:
        ilan["iletisim_eposta"] = eposta
    sonuc["ilan"] = ilan
    # her pozisyon ayrı ilan; "ilan" geriye uyumluluk için ilk pozisyondur
    sonuc["ilanlar"] = [dict(ilan, baslik=ad, kategori=kat) for ad, kat in bulunan]
    sonuc["karar"] = "yayinla"
    sonuc["gerekce"] = "süzgeçten geçti" + (f"; {sonuc['ayrimci_sayisi']} ayrımcı ifade metne alınmadı" if sonuc["ayrimci_sayisi"] else "")
    if len(bulunan) > 1:
        sonuc["gerekce"] += f"; {len(bulunan)} pozisyon ayrı ilan: " + ", ".join(a for a, _ in bulunan)
    return sonuc


# KALICI KURAL (Owner 29.12.2026): ilan bilgiyi DOĞRUDAN söyler. Aktarma dili yok ("İşveren … belirtiyor",
# "sunduğunu", "İşveren beyanı"). Yayın metni, ilan sayfası ve kart için geçerlidir.
AKTARMA = re.compile(r"[İi]şveren\s*[;,]|[İi]şveren beyanı|belirt(iyor|mekte|ildi)|sunduğunu|verileceğini", re.I)


def ucret_yalin(u):
    """Eski kayıtlardaki 'İşveren beyanı:' ön ekini atar."""
    return re.sub(r"^İşveren beyanı:\s*", "", u or "")


def bulunma(yer):
    """Yer adına bulunma eki: Yeşilova'da, Mamak'ta, Çayyolu'nda, Ankara genelinde."""
    if yer.endswith("geneli"):
        return yer + "nde"
    if yer.endswith(("Gölbaşı", "Beypazarı", "Çayyolu", "Yolu")):
        return yer + "'nda"
    if yer.endswith("Boğaziçi"):
        return yer + "'nde"
    if yer.endswith("OSB"):
        return yer + "'de"
    unlu = [c for c in yer.lower() if c in "aeıioöuüâ"]
    ek = ("t" if yer[-1].lower() in "fstkçşhp" else "d") + ("a" if unlu and unlu[-1] in "aıouâ" else "e")
    return f"{yer}'{ek}"


def giris(i):
    """Tek cümlelik giriş: 'Etimesgut Yeşilova'da klima montaj teknisyeni aranıyor!'"""
    semt = i.get("semt")
    yer = f"{i['ilce']} {semt}" if semt and semt != i["ilce"] else i["ilce"]
    return f"{bulunma(yer)} {i['baslik'][0].lower() + i['baslik'][1:]} aranıyor!"


def maddeler(i):
    """Maaş ve çalışma dışındaki maddeler. Elle girilen "maddeler" listesi varsa otomatik olanların yerine geçer."""
    if i.get("maddeler"):
        return list(i["maddeler"])
    sonuc = []
    imkan = [a for a in ("sigorta", "yemek", "servis") if i.get(a)]
    if imkan:
        liste = ", ".join(imkan[:-1]) + (" ve " if len(imkan) > 1 else "") + imkan[-1]
        sonuc.append(liste[0].upper() + liste[1:] + " var")
    if i.get("tecrube") is True:
        sonuc.append("Tecrübeli adaylar tercih ediliyor")
    elif i.get("tecrube") is False:
        sonuc.append("Tecrübe şartı yok")
    return sonuc


def aciklama_kur(i):
    """İlan sayfasının metni, ayıklanan alanlardan kurulur (ham metin kopyalanmaz)."""
    return " ".join([giris(i)] + [m + "." for m in maddeler(i)])
