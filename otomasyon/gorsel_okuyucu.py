#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — görselle gönderilen ilanın yazısını okur (25.12.2026, Owner: "görsel gönderenleri de görseldeki
yazıları çekip bizim mevcut tasarımımıza döküp paylaşması gerekiyor").

Akış: görsel indirilir (ya da e-posta ekinden gelir) → OCR ortamındaki işçi (gorsel_oku_isci.py) iki okuma yapar →
okunan yazı mesaj metnine eklenir ve AYNI süzgeçten geçer → yayına uygunsa hat kartı kendi tasarımımızla üretir.

Güvenlik:
- Telefon yalnız iki okumada birebir aynıysa güvenilir sayılır (guvenli_teller); değilse hat ilanı bekletir.
- Okunan yazı herkese açık depoya YAZILMAZ: önbellek depo dışında (VPS /opt/ilan-hatti/.ocr_onbellek.json, chmod 600).
- OCR ortamı yoksa (Mac, GitHub) sessizce eski davranışa düşer: görselli mesaj bekletilip bildirilir.
"""
import hashlib, json, os, subprocess, tempfile, urllib.request

KOK = os.path.dirname(os.path.abspath(__file__))
OCR_PY = os.environ.get("ILAN_OCR_PY") or "/opt/ilan-hatti/ocr-venv/bin/python3"
ONBELLEK = os.environ.get("ILAN_OCR_ONBELLEK") or os.path.expanduser("~/.cache/ilan_hatti_ocr.json")
AZAMI_BAYT = 10 * 1024 * 1024
AZAMI_DENEME = 3     # indirme/okuma 3 kez düşerse bir daha denenmez (her turda 5 dakikada bir boşuna çalışmasın)
ISCI_SURE = 900      # saniye; turun toplam 1500 sn sınırına sığar
TUR_AZAMI = 12       # bir turda okunacak en çok görsel (VPS'te görsel başına ~50 sn)


def hazir():
    return os.path.exists(OCR_PY)


def _anahtar(kimlik):
    return hashlib.sha1(str(kimlik).encode("utf-8")).hexdigest()[:20]


def _yukle():
    try:
        return json.load(open(ONBELLEK, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _yaz(d):
    os.makedirs(os.path.dirname(ONBELLEK), exist_ok=True)
    gecici = ONBELLEK + ".tmp"
    with open(os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(gecici, ONBELLEK)


def _indir(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(istek, timeout=30) as r:
        tur = (r.headers.get("Content-Type") or "").lower()
        if not tur.startswith("image/"):
            raise ValueError(f"görsel değil ({tur[:40]})")
        b = r.read(AZAMI_BAYT + 1)
    if len(b) > AZAMI_BAYT:
        raise ValueError("görsel 10 MB'tan büyük")
    return b


def guvenli_iletisim(okuma1, okuma2):
    """İki okumada da birebir aynı çıkan telefonlar (0532 574 50 28) ve e-postalar."""
    import suzgec
    a, b = suzgec.iletisim_bul(okuma1 or ""), suzgec.iletisim_bul(okuma2 or "")
    return sorted(set(a[0]) & set(b[0])), sorted(set(a[1]) & set(b[1]))


def toplu_oku(isler):
    """isler: [(kimlik, url_ya_da_bayt), ...]. Dönüş: {kimlik: {"metin", "teller", "hata"}} (okunamayan için "hata").
    Önbellekte olan yeniden okunmaz; okunmayanlar tek işçi sürecinde (model bir kez yüklenir) okunur."""
    if not isler or not hazir():
        return {}
    onb = _yukle()
    sonuc, bekleyen = {}, []
    for kimlik, kaynak in isler:
        a = _anahtar(kimlik)
        k = onb.get(a)
        if k and ("metin" in k or k.get("deneme", 0) >= AZAMI_DENEME):
            sonuc[kimlik] = k
        elif len(bekleyen) < TUR_AZAMI:  # fazlası sonraki tura kalır (tur 25 dk sınırına sığsın)
            bekleyen.append((kimlik, kaynak, a))
    if not bekleyen:
        return sonuc
    with tempfile.TemporaryDirectory() as dizin:
        dosyalar = {}
        for n, (kimlik, kaynak, a) in enumerate(bekleyen):
            try:
                b = kaynak if isinstance(kaynak, (bytes, bytearray)) else _indir(kaynak)
                yol = os.path.join(dizin, f"g{n}.img")
                open(yol, "wb").write(b)
                dosyalar[yol] = (kimlik, a)
            except Exception as e:  # noqa: BLE001
                k = onb.setdefault(a, {})
                k["deneme"] = k.get("deneme", 0) + 1
                k["hata"] = f"indirilemedi: {type(e).__name__}: {str(e)[:120]}"
                sonuc[kimlik] = k
        if dosyalar:
            try:
                p = subprocess.run([OCR_PY, os.path.join(KOK, "gorsel_oku_isci.py"), *dosyalar], capture_output=True,
                                   text=True, timeout=ISCI_SURE)
                cikti = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
                if p.returncode != 0 and not cikti:
                    raise RuntimeError(f"işçi çıkış {p.returncode}: {p.stderr.strip()[-200:]}")
            except Exception as e:  # noqa: BLE001 — okunamayan görsel eski yoldan bekletilir
                cikti = {yol: {"hata": f"OCR çalışmadı: {type(e).__name__}: {str(e)[:150]}"} for yol in dosyalar}
            for yol, (kimlik, a) in dosyalar.items():
                o = cikti.get(yol) or {"hata": "işçi sonuç vermedi"}
                k = onb.setdefault(a, {})
                if "hata" in o:
                    k["deneme"] = k.get("deneme", 0) + 1
                    k["hata"] = o["hata"]
                else:
                    k.clear()
                    teller, epostalar = guvenli_iletisim(o["okuma1"], o["okuma2"])
                    k.update(metin=o["okuma1"], teller=teller, epostalar=epostalar)
                sonuc[kimlik] = k
    _yaz(onb)
    return sonuc
