// Hikâye (story) kartı: hazır 1080x1350 ilan kartını 1080x1920 (9:16) hikâye tuvaline yerleştirir.
// Kullanım: node otomasyon/hikaye.mjs <kart.jpg> <hikaye.jpg>
// Güvenli alan (Instagram/Facebook hikâye arayüzü): üstte ~250 px, altta ~340 px boş bırakılır; kart ve yazı arada durur.
// Owner 22.12.2026: yayınlanan her ilan hikâyede de paylaşılır; kartta kod/yazı uydurulmaz, logo ve site adı gerçek varlıktır.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const KOK = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const [, , girdi, cikti] = process.argv;
if (!girdi || !cikti) { console.error('Kullanım: node otomasyon/hikaye.mjs <kart.jpg> <hikaye.jpg>'); process.exit(2); }
const dosya = p => pathToFileURL(path.join(KOK, p)).href;
const UR_EXT = 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF';
const UR_LAT = 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD';
const font = w => ['latin-ext', 'latin'].map(k => `@font-face{font-family:'PoppinsKart';font-weight:${w};src:url(${dosya(`medya/yazi/poppins-${w}-${k}.woff2`)}) format('woff2');unicode-range:${k === 'latin' ? UR_LAT : UR_EXT}}`).join('');
const NAVY = '#14264F', SARI = '#F5B921';
const kart = pathToFileURL(path.resolve(girdi)).href;

const html = `<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>
${font(500)}${font(600)}${font(700)}
*{box-sizing:border-box;margin:0}
body{width:1080px;height:1920px;position:relative;overflow:hidden;font-family:'PoppinsKart',sans-serif;color:#fff;
 background:radial-gradient(circle at 85% 8%,#23407E 0,#14264F 46%,#0C1A38 100%)}
.halka{position:absolute;right:-220px;top:1180px;width:640px;height:640px;border-radius:50%;border:70px solid rgba(245,185,33,.12)}
.halka2{position:absolute;left:-180px;top:210px;width:380px;height:380px;border-radius:50%;background:rgba(255,255,255,.05)}
.ust{position:absolute;left:0;right:0;top:112px;display:flex;align-items:center;justify-content:center;gap:24px}
.ust img{width:104px;height:104px;border-radius:50%;box-shadow:0 0 0 5px ${SARI}}
.ust b{display:block;font-size:44px;font-weight:700;letter-spacing:-.01em}
.ust small{display:block;font-size:27px;font-weight:500;color:#C5D0E6;margin-top:2px}
.kart{position:absolute;left:60px;top:300px;width:960px;height:1200px;border-radius:44px;overflow:hidden;box-shadow:0 40px 90px rgba(0,0,0,.45),0 0 0 6px rgba(255,255,255,.9)}
.kart img{width:100%;height:100%;object-fit:cover;display:block}
.alt{position:absolute;left:0;right:0;top:1566px;text-align:center}
.alt .site{display:inline-block;background:${SARI};color:${NAVY};font-weight:700;font-size:44px;padding:18px 50px;border-radius:60px;box-shadow:0 12px 30px rgba(245,185,33,.35)}
.alt p{margin-top:22px;font-size:30px;font-weight:500;color:#C5D0E6}
</style></head><body>
<div class="halka"></div><div class="halka2"></div>
<div class="ust"><img src="${dosya('medya/logo.png')}" alt=""><div><b>Ankara İş İlanı</b><small>Güncel iş ilanları</small></div></div>
<div class="kart"><img src="${kart}" alt=""></div>
<div class="alt"><span class="site">ankaraisilani.com</span><p>İlanın tamamı ve başvuru sitemizde</p></div>
</body></html>`;

let b;
try { b = await chromium.launch({ channel: 'chrome' }); } catch { b = await chromium.launch(); }
const sayfa = await b.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
const gecici = path.join(KOK, 'otomasyon', `_hikaye_${process.pid}.html`);
fs.writeFileSync(gecici, html);
try {
  await sayfa.goto(pathToFileURL(gecici).href, { waitUntil: 'load' });
  await sayfa.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map(g => g.decode().catch(() => {}))); });
  if (!(await sayfa.evaluate(() => [...document.images].every(g => g.naturalWidth > 0)))) { console.error('HATA: logo ya da kart yüklenmedi'); process.exit(3); }
  await sayfa.screenshot({ path: cikti, type: 'jpeg', quality: 92 });
} finally {
  fs.rmSync(gecici, { force: true });
  await b.close();
}
console.log('hikâye yazıldı:', cikti, fs.statSync(cikti).size, 'bayt');
