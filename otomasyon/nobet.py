#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — saatli paylaşım nöbetçisi (Owner 01.01.2027: 12:00 ve 19:00 paylaşımı aksamayacak).
Yayın turundan AYRI çalışır, yalnız okur (origin/main). Saati geçen dilim dolmamışsa, bir kanal eksikse ya da
sıradaki dilim için aday ve kuyruk kalmamışsa Owner'a e-posta gönderir. Sorun yoksa hiçbir şey göndermez."""
import json
import os
import smtplib
import ssl
import subprocess
import sys
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate

import hat
import kaynak_hesap
import toplayici


def oku(yol):
    r = subprocess.run(["git", "show", f"origin/main:{yol}"], cwd=hat.KOK, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def denetle(ilanlar, durum, kuyruk, havuz, simdi):
    bugun, saat = simdi.strftime("%Y-%m-%d"), simdi.strftime("%H:%M")
    sorun = []
    hedef = sum(saat >= s for s in hat.KAYNAK_SAATLERI)
    cikan = hat.cikan_sayisi(ilanlar, bugun)
    if cikan < hedef:
        sorun.append(f"Bugün saat {saat} itibarıyla {hedef} ilan çıkmış olmalıydı, {cikan} çıktı.")
    for i in ilanlar:
        if i.get("tarih") != bugun:
            continue
        kayit = (durum.get("yayinlanan") or {}).get(i["kod"]) or {}
        eksik = [k for k in hat.KANALLAR + hat.HIKAYE if not kayit.get(k)]
        if eksik:
            sorun.append(f"{i['kod']} {i['baslik']}: eksik kanal {', '.join(eksik)}")
    sinir = simdi - timedelta(days=hat.YEDEK_GUN - 1)
    aday = sum(len(v.get("ilanlar", [])) for v in havuz.values() if v["durum"] == "aday" and toplayici.iso(v["zaman"]) >= sinir)
    if aday + len(kuyruk) < 2:
        sorun.append(f"Yarın için ilan azaldı: kaynak adayı {aday}, kuyrukta {len(kuyruk)}. Günde 2 ilan gerekiyor.")
    return sorun


def posta(sorun, simdi):
    alicilar = [a.strip() for a in os.environ["ILAN_POSTA_ALICI"].split(",") if a.strip()]
    m = EmailMessage()
    m["Subject"] = f"UYARI · Ankara İş İlanı paylaşımı · {simdi:%d.%m %H:%M}"
    m["From"] = f"Ankara İş İlanı <{os.environ['ILAN_SMTP_ADRES']}>"
    m["To"] = ", ".join(alicilar)
    m["Date"] = formatdate(localtime=True)
    m.set_content("\n".join(sorun) + "\n\nSunucu kaydı: /opt/ilan-hatti/cron.log")
    with smtplib.SMTP_SSL(os.environ["ILAN_SMTP_SUNUCU"], int(os.environ.get("ILAN_SMTP_PORT", "465")),
                          context=ssl.create_default_context(), timeout=60) as s:
        s.login(os.environ["ILAN_SMTP_ADRES"], os.environ["ILAN_SMTP_PAROLA"])
        s.send_message(m, to_addrs=alicilar)


def main():
    simdi = datetime.now(toplayici.TR)
    if "--sinama" in sys.argv:
        posta(["DENEME: saatli paylaşım uyarısı bu adresten gelecek. Şu an bir sorun yok, bir şey yapmanız gerekmiyor."], simdi)
        print("NÖBET: deneme e-postası gönderildi")
        return
    try:
        subprocess.run(["git", "fetch", "-q", "origin"], cwd=hat.KOK, check=True, timeout=120)
        sorun = denetle(oku("veri/ilanlar.json")["ilanlar"], oku("veri/_hat_durumu.json"),
                        oku("veri/zamanli_ilanlar.json").get("ilanlar", []), kaynak_hesap.havuz_oku(), simdi)
    except Exception as e:  # noqa: BLE001 — nöbet yapılamıyorsa da haber verilir
        sorun = [f"Nöbet denetimi yapılamadı: {type(e).__name__}"]
    print("NÖBET:", sorun or "sorun yok")
    if sorun and "--kuru" not in sys.argv:
        posta(sorun, simdi)
        print("  uyarı e-postası gönderildi")


if __name__ == "__main__":
    main()
