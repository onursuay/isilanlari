#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ankara İş İlanı — yayıncı: Facebook sayfası + Instagram (organik paylaşım, REKLAM DEĞİL).

Her yayın geri okunur (permalink / durum); "gönderildi" ≠ "yayında". Jeton yalnız ortam değişkeninden
(META_SAYFA_TOKEN, yalnız sayfa jetonu) okunur ve hiçbir yere yazdırılmaz.
Bulutta (GitHub Actions) çalışır; yerel Claude oturumunun reklam kapısı bu dosyayı çalıştırmaz.
"""
import json, os, re, time, urllib.parse, urllib.request
import suzgec
from datetime import datetime, timedelta, timezone

SAYFA_ID = "106370611224653"
IG_ID = "17841449612901396"
SURUM = "v21.0"
SITE = "https://ankaraisilani.com"
LI_SAYFA = "urn:li:organization:85396970"  # LinkedIn şirket sayfası "Ankara İş İlanları" (17.12.2026)
LI_DOSYA = "/opt/ilan-hatti/secrets/linkedin.json"


def _li_jeton():
    """Erişim anahtarını sunucudaki sır dosyasından okur, süresi dolmuşsa yeniler. Hiçbir değer yazdırılmaz."""
    yol = os.environ.get("ILAN_LI_DOSYA", LI_DOSYA)
    c = json.load(open(yol, encoding="utf-8"))
    bitis = datetime.fromisoformat(c["access_expires_at"].replace("Z", "+00:00"))
    if bitis - datetime.now(timezone.utc) > timedelta(days=3):
        return c["access_token"]
    govde = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": c["refresh_token"],
                                    "client_id": c["client_id"], "client_secret": c["client_secret"]}).encode()
    y = json.load(urllib.request.urlopen("https://www.linkedin.com/oauth/v2/accessToken", govde, timeout=30))
    c["access_token"] = y["access_token"]
    c["refresh_token"] = y.get("refresh_token", c["refresh_token"])
    c["access_expires_at"] = (datetime.now(timezone.utc) + timedelta(seconds=y["expires_in"])).isoformat()
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(c, f)
    return c["access_token"]


def _li(yol, jeton, govde=None):
    """LinkedIn REST çağrısı → (yanıt, başlıklar). Hata metnine anahtar girmez."""
    basliklar = {"Authorization": "Bearer " + jeton, "LinkedIn-Version": "202611", "X-Restli-Protocol-Version": "2.0.0",
                 "Content-Type": "application/json"}
    istek = urllib.request.Request("https://api.linkedin.com/rest/" + yol,
                                   json.dumps(govde).encode() if govde is not None else None, basliklar)
    try:
        r = urllib.request.urlopen(istek, timeout=60)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LinkedIn {yol.split('?')[0]}: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:200]}")
    ham = r.read()
    return (json.loads(ham) if ham else {}), r.headers


def li_metin(metin):
    """LinkedIn metin biçiminde özel anlamı olan işaretleri kaçışlar ('#' etiket olarak kalır)."""
    return re.sub(r"([\\|{}@\[\]()<>*_~])", r"\\\1", metin)


def li_yayinla(gorsel_url, metin):
    """Şirket sayfasına görselli gönderi; dönen kimlikle bağlantı verir."""
    jeton = _li_jeton()
    y, _ = _li("images?action=initializeUpload", jeton, {"initializeUploadRequest": {"owner": LI_SAYFA}})
    yukleme, gorsel = y["value"]["uploadUrl"], y["value"]["image"]
    if not (urllib.parse.urlparse(yukleme).hostname or "").endswith(".linkedin.com"):
        raise RuntimeError("LinkedIn yükleme adresi beklenmeyen bir sunucu")
    veri = urllib.request.urlopen(gorsel_url, timeout=60).read()
    # Content-Type verilmezse urllib form verisi başlığı ekler
    try:
        urllib.request.urlopen(urllib.request.Request(
            yukleme, veri, {"Authorization": "Bearer " + jeton, "Content-Type": "image/jpeg"}, method="PUT"), timeout=120)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LinkedIn görsel yükleme: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:200]}")
    _, h = _li("posts", jeton, {
        "author": LI_SAYFA, "commentary": li_metin(metin), "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "content": {"media": {"id": gorsel, "altText": metin.split("\n")[0][:120]}},
        "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False})
    kimlik = h.get("x-restli-id")
    if not kimlik:
        raise RuntimeError("LinkedIn gönderi kimliği dönmedi")
    return {"id": kimlik, "link": f"https://www.linkedin.com/feed/update/{kimlik}/"}


def _jeton():
    t = os.environ.get("META_SAYFA_TOKEN", "").strip()
    if not t:
        raise SystemExit("META_SAYFA_TOKEN yok")
    return t


def _graph(yol, alanlar=None, yontem="GET"):
    alanlar = dict(alanlar or {})
    alanlar["access_token"] = _jeton()
    adres = f"https://graph.facebook.com/{SURUM}/{yol}"
    try:
        if yontem == "GET":
            return json.load(urllib.request.urlopen(adres + "?" + urllib.parse.urlencode(alanlar)))
        istek = urllib.request.Request(adres, urllib.parse.urlencode(alanlar).encode(), method=yontem)
        return json.load(urllib.request.urlopen(istek))
    except urllib.error.HTTPError as e:
        govde = e.read().decode("utf-8", "ignore")
        try:
            h = json.loads(govde).get("error", {})
            raise RuntimeError(f"Graph {yontem} {yol}: {h.get('code')}/{h.get('error_subcode')} {h.get('message')}")
        except ValueError:
            raise RuntimeError(f"Graph {yontem} {yol}: HTTP {e.code}")


def url_bekle(adres, deneme=40, aralik=6, tur="image"):
    """Adresin sitede yayında olmasını bekler (HTTP 200 + beklenen tür: görsel için 'image', sayfa için 'text/html').
    24.11.2026: ilan SAYFASI da 'image' türüyle denetleniyordu, HTML hiç geçemediği için sosyal paylaşım hep atlanıyordu."""
    for _ in range(deneme):
        try:
            r = urllib.request.urlopen(adres)
            if r.status == 200 and tur in (r.headers.get("Content-Type") or ""):
                return True
        except Exception:
            pass
        time.sleep(aralik)
    return False


TAKIP = "Güncel iş ilanlarından anında haberdar olmak için beğenmeyi ve takip etmeyi unutmayın! ❤️👍"  # Owner, 29.12.2026


def paylasim_metni(i, ilan_adresi, kanal="facebook"):
    """Facebook/Instagram/LinkedIn metni, KALICI Owner kalıbı (29.12.2026): başlık · takip çağrısı · tek cümle giriş ·
    maddeler · bağlantı · etiketler · yapay zekâ ibaresi. Aktarma dili YOK. Telefon, e-posta ve işveren adı YOK
    (iletişim yalnız ilan sayfasında); iş vaadi YOK."""
    yer = f"{i['ilce']}" + (f" ({i['semt']})" if i.get("semt") and i["semt"] != i["ilce"] else "")
    satirlar = [f"{i['baslik']} · {yer}", TAKIP, "", suzgec.giris(i), ""]
    if i.get("ucret"):
        satirlar.append(f"• Maaş: {suzgec.ucret_yalin(i['ucret'])}")
    satirlar.append(f"• Çalışma: {i['calisma']}" + (f" · {i['vardiya']}" if i.get("vardiya") else ""))
    satirlar += [f"• {m}" for m in suzgec.maddeler(i)]
    cagri = "İletişim ve başvuru için" if i.get("iletisim_tel") else "Başvuru ve ayrıntılar için"
    satirlar += ["", "Maaş ve çalışma koşulları işverene aittir.", "", f"{cagri}: {ilan_adresi}", "", ""]
    etiketler = ["#ankaraişilanı", "#ankara", "#işilanı", "#elemanaranıyor", "#işarayanlar"]
    if not i["ilce"].startswith("Ankara"):  # "Ankara geneli" ilanında ilçe etiketi kurulmaz (27.11.2026)
        etiketler.append("#" + re.sub(r"\s+", "", i["ilce"].lower().replace("İ", "i").replace("I", "ı")) + "işilanları")
    # Kart fotoğrafları yapay zekâ üretimi insan görseli: ibare YALNIZ metinde, hashtag'lerden sonra son satır
    # (Owner 27.08.2026 ve 22.12.2026; görselin üzerine yazılmaz).
    return "\n".join(satirlar) + " ".join(etiketler) + "\n\n*Bu görsel yapay zeka araçları ile oluşturulmuştur."


def fb_foto(gorsel_url, metin, yayinla=True):
    """Facebook sayfasına fotoğraflı gönderi. yayinla=False → yalnız yöneticilerin gördüğü yayınlanmamış gönderi (sınama)."""
    r = _graph(f"{SAYFA_ID}/photos", {"url": gorsel_url, "caption": metin, "published": "true" if yayinla else "false"}, "POST")
    foto_id = r.get("id")
    try:  # gönderi oluştu; okuma hatası "paylaşılmadı" sayılmasın (yeniden deneme çift paylaşım yapardı, 27.11.2026)
        okuma = _graph(foto_id, {"fields": "id,link,created_time,page_story_id"})
    except RuntimeError:
        okuma = {}
    return {"id": foto_id, "link": okuma.get("link") or (f"https://www.facebook.com/{foto_id}" if foto_id else None),
            "gonderi": okuma.get("page_story_id")}


def fb_sil(nesne_id):
    return _graph(nesne_id, {}, "DELETE")


def ig_hazirla(gorsel_url, metin, bekle_sn=90, hikaye=False):
    """Instagram medya kapsayıcısı oluşturur ve FINISHED olana kadar bekler (yayınlamaz). hikaye=True: 9:16 hikâye."""
    alan = {"image_url": gorsel_url, "media_type": "STORIES"} if hikaye else {"image_url": gorsel_url, "caption": metin}
    k = _graph(f"{IG_ID}/media", alan, "POST")
    for _ in range(bekle_sn // 4):
        d = _graph(k["id"], {"fields": "status_code"})
        if d.get("status_code") == "FINISHED":
            return k["id"]
        if d.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError("Instagram kapsayıcı hatası: " + str(d))
        time.sleep(4)
    raise RuntimeError("Instagram kapsayıcı zaman aşımı")


def ig_hikaye(gorsel_url):
    """Instagram hikâyesi (24 saat): kapsayıcı FINISHED → yayın → geri okuma. 22.12.2026: her ilan hikâyede de paylaşılır."""
    kap = ig_hazirla(gorsel_url, "", hikaye=True)
    son = None
    for _ in range(6):  # FINISHED sonrası bile "Media ID is not available" (9007) dönebilir: kısa beklemeyle yeniden dene
        try:
            k = ig_yayinla(kap)
            return {"id": k["id"], "link": k["link"]}
        except RuntimeError as e:
            son = e
            if "9007" not in str(e) and "not available" not in str(e):
                raise
            time.sleep(8)
    raise son


def fb_hikaye(gorsel_url):
    """Facebook sayfası fotoğraf hikâyesi: yayınlanmamış fotoğraf yüklenir, sonra hikâyeye çevrilir."""
    f = _graph(f"{SAYFA_ID}/photos", {"url": gorsel_url, "published": "false"}, "POST")
    s = _graph(f"{SAYFA_ID}/photo_stories", {"photo_id": f["id"]}, "POST")
    kimlik = s.get("post_id") or s.get("id")
    if not kimlik:
        raise RuntimeError("Facebook hikâye kimliği dönmedi: " + str(s)[:120])
    return {"id": kimlik, "link": f"https://www.facebook.com/{SAYFA_ID}/stories"}


def ig_yayinla(kapsayici_id):
    s = _graph(f"{IG_ID}/media_publish", {"creation_id": kapsayici_id}, "POST")
    try:  # yayın oldu; okuma hatası "paylaşılmadı" sayılmasın (27.11.2026)
        okuma = _graph(s["id"], {"fields": "id,permalink,timestamp"})
    except RuntimeError:
        okuma = {}
    return {"id": s["id"], "link": okuma.get("permalink") or f"instagram:{s['id']}"}
