#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — görsel ilan okuyucu işçisi (25.12.2026).

Yalnız OCR ortamında (EasyOCR + torch, VPS: /opt/ilan-hatti/ocr-venv) çalışır; hat bunu alt süreç olarak çağırır,
böylece ağır bağımlılıklar hattın kendi Python'una girmez. Ağ erişimi yoktur, yalnız verilen dosyaları okur.

Her görsel İKİ farklı ön işlemle okunur (özgün renkli + 1,5 kat büyütülmüş gri). Hat, telefon numarasını yalnız iki
okumada birebir aynı çıkarsa güvenilir sayar (yanlış numaralı ilan yayınlanmaz).

Kullanım: gorsel_oku_isci.py dosya1.jpg [dosya2.jpg ...]  → stdout: {"dosya1.jpg": {"okuma1": "...", "okuma2": "..."}}
"""
import json, sys


def satirlara_diz(sonuc):
    """EasyOCR kutularını yukarıdan aşağıya, soldan sağa satırlara dizer."""
    kutular = []
    for kutu, metin, guven in sonuc:
        ys = [p[1] for p in kutu]
        xs = [p[0] for p in kutu]
        kutular.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), metin.strip(), guven))
    kutular.sort()
    satirlar, son_y, son_h = [], None, 0
    for y, h, x, metin, _ in kutular:
        if not metin:
            continue
        if son_y is not None and abs(y - son_y) <= max(h, son_h) * 0.5:
            satirlar[-1].append((x, metin))
        else:
            satirlar.append([(x, metin)])
            son_y, son_h = y, h
    return "\n".join(" ".join(m for _, m in sorted(s)) for s in satirlar)


def main(dosyalar):
    import os
    # sıkıştırma bombası: 10 MB'lık dosya çözülünce devasa piksel dizisi olmasın; OpenCV bu sınırı içe aktarımda okur
    os.environ["OPENCV_IO_MAX_IMAGE_PIXELS"] = str(40_000_000)
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 40_000_000
    import cv2
    import easyocr
    okuyucu = easyocr.Reader(["tr", "en"], gpu=False, verbose=False)
    cikti = {}
    for yol in dosyalar:
        try:
            with Image.open(yol) as im:  # yalnız başlık okunur, çözülmeden boyut denetlenir
                if im.size[0] * im.size[1] > 40_000_000:
                    raise ValueError(f"görsel çok büyük ({im.size[0]}x{im.size[1]})")
            g = cv2.imread(yol)
            if g is None:
                raise ValueError("görsel açılamadı")
            h, w = g.shape[:2]
            if max(h, w) > 2400:  # çok büyük görsel belleği şişirmesin
                o = 2400 / max(h, w)
                g = cv2.resize(g, (int(w * o), int(h * o)), interpolation=cv2.INTER_AREA)
            gri = cv2.cvtColor(cv2.resize(g, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC), cv2.COLOR_BGR2GRAY)
            cikti[yol] = {"okuma1": satirlara_diz(okuyucu.readtext(g)), "okuma2": satirlara_diz(okuyucu.readtext(gri))}
        except Exception as e:  # noqa: BLE001 — tek bozuk görsel ötekileri durdurmaz
            cikti[yol] = {"hata": f"{type(e).__name__}: {str(e)[:150]}"}
    print(json.dumps(cikti, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
