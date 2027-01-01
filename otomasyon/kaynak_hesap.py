#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — kaynak Instagram hesaplarından ilan toplayıcı (Owner 01.01.2027). YALNIZ OKUR, yayınlamaz.

Resmi Business Discovery ile kaynak hesapların son gönderileri okunur (yalnız işletme/üretici hesapları), görseldeki
yazı okunur, ilan süzgecinden geçenler aday havuzuna yazılır. Yayını hat.py kaynak_yayinla() yapar: kaynak görsel
KOPYALANMAZ, ayıklanan alanlardan kendi kartımız üretilir.

Havuz depo DIŞINDADIR (VPS: /opt/ilan-hatti/.kaynak_havuz.json); telefon ve okunan yazı herkese açık depoya girmez.
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gorsel_okuyucu, suzgec, toplayici  # noqa: E402

HESAPLAR = ("ankaraisilanlari_", "ankara.ilanlari", "ankaraisilanlarin")
HAVUZ = os.environ.get("ILAN_KAYNAK_HAVUZ") or os.path.expanduser("~/.cache/ilan_kaynak_havuz.json")
TAZE_GUN = 3          # daha eski gönderiden ilan alınmaz (dolmuş ilan riski)
SAKLA_GUN = 30        # havuz kaydı bu süre sonunda silinir
ADET = 25             # hesap başına okunan son gönderi
# kaynak hesaplarda görülebilecek, bizim yayınlamadığımız işler ve hesabın kendi reklamı
UYGUNSUZ = re.compile(r"\bkons\b|konsomatris|gazino|pavyon|masöz|masaj|eskort|escort|ilan (ver(mek|in|ebilirsiniz)|fiyat|ücret)|reklam ver|takip(çi)? ?hilesi|çekiliş"
                      # iş ARAYAN kişinin gönderisi ilan değildir; 18 yaş altı çağrısı otomatik yayınlanmaz
                      r"|iş ar[ıi]yorum|işi ar[ıi]yorum|temizliğine gidiyorum"
                      r"|(?<!\d)1[4-7] ?[-–] ?\d{2} ?yaş|(?<!\d)1[4-7] ya[şs]")


def havuz_oku():
    try:
        return json.load(open(HAVUZ, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def havuz_yaz(d):
    os.makedirs(os.path.dirname(HAVUZ) or ".", exist_ok=True)
    with open(os.open(HAVUZ + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(HAVUZ + ".tmp", HAVUZ)


def hesap_oku(hesap, jeton):
    alan = f"business_discovery.username({hesap}){{biography,media.limit({ADET}){{id,media_type,timestamp,caption,media_url}}}}"
    d = toplayici.al(toplayici.IG_ID, {"fields": alan}, jeton)["business_discovery"]
    return d.get("biography", ""), d.get("media", {}).get("data", [])


def eleme_nedeni(metin):
    """Uygunsuz iş ve dolandırıcılık kalıpları metnin hem özgün hem ı/i katlanmış hâlinde aranır: görsel okuma
    büyük "İ" noktasını düşürdüğünde tek geçiş kalıbı kaçırır."""
    duz = suzgec.kucuk(metin)
    for d, katli in ((duz, False), (duz.replace("ı", "i"), True)):
        cevir = (lambda p: p.replace("ı", "i")) if katli else (lambda p: p)
        if re.search(cevir(UYGUNSUZ.pattern), d):
            return "uygunsuz iş ya da sayfanın kendi reklamı"
        for kalip, gerekce in suzgec.RED:
            if re.search(cevir(kalip), d):
                return gerekce
    return None


def aday_cikar(aciklama, ocr, teller, epostalar, hesap_tel=(), hesap_eposta=()):
    """Bir gönderiden yayınlanabilir ilanları döndürür: (ilanlar, None) ya da ([], neden).
    İletişim yalnız gönderi metninde yazılıysa ya da görselin iki okumasında aynı çıktıysa güvenilir;
    hesabın kendi numarası işveren numarası sayılmaz."""
    # görselden okunan yazıda satır sonu, iki sözcüklü eleme kalıplarını ("yüksek kazanç") bölüyor
    metin = " ".join(f"{aciklama or ''} {ocr or ''}".split())
    neden = eleme_nedeni(metin)
    if neden:
        return [], neden
    s = toplayici.degerlendir("kaynak-hesap", metin)
    if s["karar"] != "yayinla" and ocr:
        s = toplayici.degerlendir("kaynak-hesap", metin, katla=True)
        if s["karar"] == "reddet" and s["gerekce"].startswith("ilan metni değil"):
            s = toplayici.degerlendir("kaynak-hesap", "iş ilanı\n" + metin, katla=True)
    if s["karar"] != "yayinla":
        return [], s["gerekce"]
    yazili_tel, yazili_eposta = suzgec.iletisim_bul(aciklama or "")
    guvenli_tel = (set(yazili_tel) | set(teller or [])) - set(hesap_tel)
    guvenli_eposta = (set(yazili_eposta) | set(epostalar or [])) - set(hesap_eposta)
    ilanlar = []
    for ham in s.get("ilanlar") or [s["ilan"]]:
        i = {k: v for k, v in ham.items() if k not in ("iletisim_tel", "iletisim_eposta")}
        tel = [t for t in ham.get("iletisim_tel") or [] if t in guvenli_tel]
        eposta = [e for e in ham.get("iletisim_eposta") or [] if e in guvenli_eposta]
        if tel:
            i["iletisim_tel"] = tel
        if eposta:
            i["iletisim_eposta"] = eposta
        if tel or eposta:
            ilanlar.append(i)
    if not ilanlar:
        return [], "güvenilir telefon ya da e-posta yok"
    return ilanlar, None


def hesap_epostalari(bio, gonderiler):
    """Sayfanın kendi e-postaları: biyografide yazan ya da üç ve daha çok gönderide tekrar eden adres."""
    sayac = {}
    for g in gonderiler:
        for e in set(suzgec.iletisim_bul(g.get("caption") or "")[1]) | set(g.get("epostalar") or []):
            sayac[e] = sayac.get(e, 0) + 1
    return set(suzgec.iletisim_bul(bio or "")[1]) | {e for e, n in sayac.items() if n >= 3}


def hesap_numaralari(bio, gonderiler):
    """Sayfanın kendi numaraları: biyografide yazan ya da üç ve daha çok gönderide tekrar eden numara."""
    sayac = {}
    for g in gonderiler:
        for t in set(suzgec.iletisim_bul(g.get("caption") or "")[0]) | set(g.get("teller") or []):
            sayac[t] = sayac.get(t, 0) + 1
    return set(suzgec.iletisim_bul(bio or "")[0]) | {t for t, n in sayac.items() if n >= 3}


def topla(jeton, simdi=None):
    """Yeni ve taze gönderileri okuyup havuza yazar. Dönüş: (okunamayan hesaplar, yeni aday sayısı, yeni elenen sayısı)."""
    simdi = simdi or datetime.now(toplayici.TR)
    havuz = havuz_oku()
    sinir = simdi - timedelta(days=TAZE_GUN)
    okunamayan, yeni, bio = [], [], {}
    for hesap in HESAPLAR:
        try:
            bio[hesap], gonderiler = hesap_oku(hesap, jeton)
        except (RuntimeError, KeyError, OSError) as e:
            okunamayan.append(f"{hesap}: {str(e)[:150]}")
            continue
        for g in gonderiler:
            if g["id"] not in havuz and toplayici.iso(g["timestamp"]) >= sinir and g.get("media_url"):
                yeni.append(dict(g, hesap=hesap))
    yeni.sort(key=lambda g: g["timestamp"], reverse=True)
    okunan = gorsel_okuyucu.toplu_oku([(g["id"], g["media_url"]) for g in yeni])
    for g in yeni:
        o = okunan.get(g["id"])
        if not o or "metin" not in o:
            continue  # bu turun okuma sınırına takıldı ya da okunamadı: sonraki tur yeniden dener
        havuz[g["id"]] = {"hesap": g["hesap"], "zaman": g["timestamp"], "caption": g.get("caption", ""),
                          "ocr": o["metin"], "teller": o.get("teller") or [], "epostalar": o.get("epostalar") or [],
                          "durum": "yeni"}
    aday = elenen = 0
    for hesap in HESAPLAR:
        kayitlar = [v for v in havuz.values() if v["hesap"] == hesap]
        numaralar = hesap_numaralari(bio.get(hesap), kayitlar)
        adresler = hesap_epostalari(bio.get(hesap), kayitlar)
        for v in kayitlar:
            if v["durum"] != "yeni":
                continue
            ilanlar, neden = aday_cikar(v["caption"], v["ocr"], v["teller"], v["epostalar"], numaralar, adresler)
            if ilanlar:
                v.update(durum="aday", ilanlar=ilanlar)
                aday += 1
            else:
                v.update(durum="elendi", neden=neden)
                elenen += 1
    eski = (simdi - timedelta(days=SAKLA_GUN))
    havuz_yaz({k: v for k, v in havuz.items() if toplayici.iso(v["zaman"]) >= eski})
    return okunamayan, aday, elenen


if __name__ == "__main__":
    jeton = os.environ.get("META_SAYFA_TOKEN") or toplayici.jeton_oku()
    okunamayan, aday, elenen = topla(jeton)
    print(f"KAYNAK: yeni aday {aday} · elenen {elenen}" + (f" · OKUNAMAYAN {okunamayan}" if okunamayan else ""))
    if okunamayan:
        raise SystemExit("KAYNAK HESAP OKUNAMADI: " + " | ".join(okunamayan))
