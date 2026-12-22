#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — yeni ilan e-postası (Owner 22.12.2026).

Yayınlanan her yeni ilan için Owner'a TEK e-posta: ek = Instagram kartı (JPEG), gövde = Instagram
açıklaması (WhatsApp kanalına olduğu gibi yapıştırılır). Alıcı adresleri ve SMTP parolası depoda DEĞİL, ortam
değişkenindedir (depo herkese açık): ILAN_POSTA_ALICI (virgülle), ILAN_SMTP_SUNUCU/PORT/ADRES/PAROLA.
"""
import os, smtplib, ssl, urllib.request
from email.message import EmailMessage
from email.utils import formatdate, make_msgid


def yapilandirildi():
    return all(os.environ.get(a) for a in ("ILAN_POSTA_ALICI", "ILAN_SMTP_SUNUCU", "ILAN_SMTP_ADRES", "ILAN_SMTP_PAROLA"))


def gonder(ilan, metin, gorsel_url):
    """Gönderilen alıcı sayısını döndürür; hata verirse istisna fırlatır (çağıran kayda geçirir)."""
    alicilar = [a.strip() for a in os.environ["ILAN_POSTA_ALICI"].split(",") if a.strip()]
    adres = os.environ["ILAN_SMTP_ADRES"]
    gorsel = urllib.request.urlopen(gorsel_url, timeout=60).read()
    if len(gorsel) < 5000:
        raise RuntimeError("kart görseli beklenenden küçük, e-posta gönderilmedi")
    yer = ilan["ilce"] + (f" ({ilan['semt']})" if ilan.get("semt") and ilan["semt"] != ilan["ilce"] else "")
    m = EmailMessage()
    m["Subject"] = f"Yeni ilan {ilan['kod']} · {ilan['baslik']} · {yer}"
    m["From"] = f"Ankara İş İlanı <{adres}>"
    m["To"] = ", ".join(alicilar)
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=adres.split("@")[1])
    m.set_content(metin)  # gövde yalnız Instagram açıklaması: kopyala-yapıştır için başka metin yok
    m.add_attachment(gorsel, maintype="image", subtype="jpeg", filename=f"ilan-{ilan['kod'].lower()}.jpg")
    with smtplib.SMTP_SSL(os.environ["ILAN_SMTP_SUNUCU"], int(os.environ.get("ILAN_SMTP_PORT", "465")),
                          context=ssl.create_default_context(), timeout=60) as s:
        s.login(adres, os.environ["ILAN_SMTP_PAROLA"])
        s.send_message(m, to_addrs=alicilar)
    return len(alicilar)
