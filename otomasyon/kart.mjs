// İlan kartı üretici: bir ilan kaydından 1080x1350 (4:5) JPEG üretir.
// Kullanım: node otomasyon/kart.mjs <ilan.json> <cikti.jpg>
// 🔴 TEK STANDART (Owner 22.12.2026): tasarım otomasyon/kart_referans/standart_A-1490.png dosyasına birebir uyar;
// bu tasarımın dışına çıkılmaz (açık tema, lacivert + sarı, sektör fotoğrafı, 2x2 bilgi kutusu, yan haklar, çağrı paneli).
// Tasarım 896x1120 birimde kurulur, 1080x1350 çıktı ölçek katsayısıyla alınır.
// Telefon, e-posta, işveren adı, yaş ve cinsiyet kartta ASLA yer almaz.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const KOK = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const [, , girdi, cikti, bicim] = process.argv;
const YATAY = bicim === 'yatay'; // LinkedIn: 1200x628 (1,91:1), resmî önerilen yatay ölçü
if (!girdi || !cikti) { console.error('Kullanım: node otomasyon/kart.mjs <ilan.json> <cikti.jpg>'); process.exit(2); }
const i = JSON.parse(fs.readFileSync(girdi, 'utf8'));
const dosya = p => pathToFileURL(path.join(KOK, p)).href;
const kac = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
// kreatif üstü yazıda noktalama olmaz: iki nokta, parantez, virgül ve nokta temizlenir (rakam içi nokta kalır)
const duz = s => String(s ?? '').replace(/[():;,!?]/g, ' ').replace(/(?<!\d)\.|\.(?!\d)/g, ' ').replace(/\s+/g, ' ').trim();
const trBuyuk = s => s.toLocaleUpperCase('tr-TR');
const baslikHarf = s => s.replace(/(^|\s)(\S)(\S*)/g, (t, b, a, r) => (/^[A-ZÇĞİÖŞÜ]{2,5}$/.test(a + r) ? t : (b && (a + r).toLowerCase() === 've') ? b + 've' : b + a.toLocaleUpperCase('tr-TR') + r.toLocaleLowerCase('tr-TR')));

const yer = (i.semt && i.semt !== i.ilce) ? `${i.ilce} ${i.semt}` : i.ilce;
const ucretHam = (i.ucret || '').replace(/^İşveren beyanı:\s*/i, '');
const imkan = [i.sigorta && 'Sigorta', i.yemek && 'Yemek', i.servis && 'Servis'].filter(Boolean);
const SEKTOR = { 'yeme-icme': 'Yeme İçme', satis: 'Satış ve Mağaza', temizlik: 'Temizlik', uretim: 'Üretim ve Depo',
  lojistik: 'Lojistik', hizmet: 'Hizmet', ofis: 'Ofis ve Büro', teknik: 'Teknik', yonetim: 'Yönetim' };
// kategori → fotoğraf dosyası (otomasyon/kart_foto/<ad>.jpg); bulunamazsa genel.jpg
const FOTO = { 'yeme-icme': 'yeme-icme', satis: 'satis', temizlik: 'temizlik', uretim: 'uretim', lojistik: 'lojistik',
  hizmet: 'hizmet', ofis: 'ofis', teknik: 'teknik', yonetim: 'ofis' };
const AYLAR = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];
const tarihYazi = (t) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(t || ''); return m ? `${+m[3]} ${AYLAR[+m[2] - 1]}` : ''; };
const telVar = Array.isArray(i.iletisim_tel) && i.iletisim_tel.length > 0;

const IK = {
  konum: '<svg viewBox="0 0 48 48"><path d="M24 4C15.7 4 9 10.5 9 18.6 9 29.5 24 43 24 43s15-13.5 15-24.4C39 10.5 32.3 4 24 4z" fill="#F5B921"/><circle cx="24" cy="18.5" r="6" fill="#14264F"/><ellipse cx="24" cy="43" rx="14" ry="3.2" fill="#F5B921"/></svg>',
  calisma: '<svg viewBox="0 0 48 48"><circle cx="19" cy="19" r="14" fill="none" stroke="#F5B921" stroke-width="4"/><path d="M19 10v9.5l6 3.5" fill="none" stroke="#14264F" stroke-width="3.6" stroke-linecap="round"/><rect x="24" y="27" width="22" height="16" rx="3" fill="#14264F"/><path d="M30 27v-2.500a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2V27" fill="none" stroke="#14264F" stroke-width="3"/><rect x="24" y="33.500" width="22" height="2.200" fill="#F5B921"/></svg>',
  ucret: '<svg viewBox="0 0 48 48"><rect x="5" y="11" width="35" height="27" rx="6" fill="#14264F"/><path d="M9 11l24-6a3 3 0 0 1 4 3v3" fill="none" stroke="#14264F" stroke-width="3.4" stroke-linecap="round"/><rect x="30" y="21" width="16" height="11" rx="4" fill="#14264F" stroke="#fff" stroke-width="2"/><circle cx="36" cy="26.5" r="2" fill="#F5B921"/><text x="17" y="31.5" font-family="PoppinsKart" font-weight="700" font-size="17" fill="#F5B921" text-anchor="middle">₺</text></svg>',
  tecrube: '<svg viewBox="0 0 48 48"><path d="M22 5l5.2 10.7 11.8 1.6-8.6 8.2 2.1 11.7L22 31.8 11.5 37.2l2.1-11.7L5 17.3l11.8-1.6z" fill="#14264F"/><path d="M22 14.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z" fill="#F5B921"/><path d="M39 4v7M35.5 7.5h7" stroke="#F5B921" stroke-width="2.6" stroke-linecap="round"/></svg>',
  sektor: '<svg viewBox="0 0 48 48"><rect x="8" y="12" width="22" height="30" rx="3" fill="#14264F"/><rect x="30" y="22" width="11" height="20" rx="2" fill="#F5B921"/><g fill="#F5B921"><rect x="13" y="17" width="4" height="4"/><rect x="21" y="17" width="4" height="4"/><rect x="13" y="26" width="4" height="4"/><rect x="21" y="26" width="4" height="4"/></g><rect x="17" y="35" width="6" height="7" fill="#F5B921"/></svg>',
  tarih: '<svg viewBox="0 0 48 48"><rect x="6" y="9" width="36" height="33" rx="6" fill="#14264F"/><rect x="6" y="9" width="36" height="9" rx="4" fill="#F5B921"/><g stroke="#14264F" stroke-width="3.4" stroke-linecap="round"><path d="M15 5v8M33 5v8"/></g><g fill="#fff"><rect x="12" y="24" width="6" height="5" rx="1"/><rect x="21" y="24" width="6" height="5" rx="1"/><rect x="30" y="24" width="6" height="5" rx="1"/><rect x="12" y="32" width="6" height="5" rx="1"/><rect x="21" y="32" width="6" height="5" rx="1"/></g></svg>',
};
const kutular = [
  ['Konum', baslikHarf(yer), IK.konum],
  ['Çalışma', baslikHarf(i.calisma + (i.vardiya ? ' ' + i.vardiya : '')), IK.calisma],
  ...(ucretHam ? [['Maaş', baslikHarf(ucretHam.replace(/\s*\(.*\)$/, '')).replace(/\bTl\b/, 'TL'), IK.ucret]] : []),
  ...(i.tecrube === false ? [['Tecrübe', 'Şart Değil', IK.tecrube]] : i.tecrube === true ? [['Tecrübe', 'Tercih Edilir', IK.tecrube]] : []),
];
// kutu sayısı dörde, sektör ve yayın tarihi ile tamamlanır (eksik alan olsa da kart boş kalmaz)
for (const ek of [['Sektör', SEKTOR[i.kategori], IK.sektor], ['Yayın Tarihi', tarihYazi(i.tarih), IK.tarih]]) {
  if (kutular.length < 4 && ek[1]) kutular.push(ek);
}
const cagri = telVar
  ? ['İşverenin telefonu sitemizde', 'Profildeki bağlantıdan ilana geçip arayın']
  : ['Başvuru formu sitemizde', 'Profildeki bağlantıdan ilana geçip başvurun'];
const IK_TEL = '<svg viewBox="0 0 48 48" fill="none" stroke="#F5B921" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"><path d="M40.5 33.4v5.2a3.5 3.5 0 0 1-3.8 3.5 34.6 34.6 0 0 1-15.1-5.4 34.1 34.1 0 0 1-10.5-10.5A34.6 34.6 0 0 1 5.7 10.9 3.5 3.5 0 0 1 9.2 7.100h5.200a3.500 3.500 0 0 1 3.500 3c.2 1.600.600 3.100 1.200 4.700a3.500 3.500 0 0 1-.8 3.700L16.300 20.700a28 28 0 0 0 10.500 10.500l2.200-2.200a3.500 3.500 0 0 1 3.700-.8c1.500.6 3.100 1 4.700 1.200a3.500 3.500 0 0 1 3.100 3.500z" fill="#F5B921" stroke="none"/><path d="M30 8.500a12 12 0 0 1 9.500 9.500M30 15a6 6 0 0 1 3.500 3.500" stroke-width="3"/></svg>';
const IK_FORM = '<svg viewBox="0 0 48 48" fill="none" stroke="#F5B921" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"><path d="M28 5H12a4 4 0 0 0-4 4v30a4 4 0 0 0 4 4h24a4 4 0 0 0 4-4V17z"/><path d="M28 5v12h12M17 29l5 5 9-10"/></svg>';

// 25.12.2026 Owner kararı (22.12'yi değiştirir): pozisyona uygun fotoğraf; eşleşme ya da dosya yoksa STANDART figür (personel.jpg).
// Eşleşme yalnız ilan başlığından yapılır (kategoriye güvenilmez: "yeme-icme" içinde garson da aşçı da var); sıra önemlidir.
const POZISYON_FOTO = [
  [/acil tıp|paramedik|ambulans/i, 'saglik'],  // 01.01.2027: sağlık fotoğrafı eklendi; 'teknisyen' kalıbından önce kalmalı
  [/ev yardımcı|yatılı yardımcı|ev işleri/i, 'ev-yardimcisi'], [/vale|otopark/i, 'vale'], [/ürün çekim|\bmodel\b|manken/i, 'model'],
  [/tanıtım|danışman/i, 'danisman'],
  [/bulaşık/i, 'bulasikci'], [/aşçı|mutfak|kebap|döner|pide|lahmacun|pizza|izgara/i, 'asci'], [/barista/i, 'barista'], [/baklava|kadayıf|tatlı|pasta/i, 'tatli-usta'],
  [/garson|salon|komi|runner|restoran personeli/i, 'yeme-icme'], [/kasiyer/i, 'kasiyer'],
  [/host|hostes|ön büro|resepsiyon/i, 'hizmet'],
  [/kuruyemiş|tezgâh|tezgah|satış|mağaza|market|reyon/i, 'satis'], [/temizlik|kat görevlisi/i, 'temizlik'],
  [/kurye/i, 'kurye'], [/şoför|şöför|sürücü/i, 'sofor'], [/depo|forklift|paketçi|peketçi/i, 'lojistik'],
  [/üretim|operatör|fabrika|kutulama|paketleme/i, 'uretim'], [/ofis|büro|muhasebe|müşteri temsilcisi|sekreter/i, 'ofis'],
  [/tesisat|elektrik|asansör|teknisyen|montaj|kaynak|boyacı|tamir|onarım|bakım|sanayi|klima|sıvacı|alçı|doğrama|demirci|tornacı|kalıpçı|marangoz/i, 'teknik'],  // yalın 'usta'/'çırak' bilerek YOK: meslek belli değilse ortak figür
  [/güvenlik/i, 'guvenlik'], [/bakıcı|hemşire|hasta/i, 'bakici'], [/oyun abla|animatör/i, 'oyun-ablasi'], [/öğretmen/i, 'ogretmen'],
];
const fotoAd = (POZISYON_FOTO.find(([re]) => re.test(i.baslik || '')) || [null, 'personel'])[1];
let fotoYol = `otomasyon/kart_foto/${fotoAd}.jpg`;
if (!fs.existsSync(path.join(KOK, fotoYol))) fotoYol = 'otomasyon/kart_foto/personel.jpg';
console.log('kart fotoğrafı:', path.basename(fotoYol));
if (!fs.existsSync(path.join(KOK, fotoYol))) fotoYol = 'otomasyon/kart_foto/genel.jpg';
if (!fs.existsSync(path.join(KOK, fotoYol))) { console.error('HATA: sektör fotoğrafı yok:', fotoYol); process.exit(5); }

const UR_EXT = 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF';
const UR_LAT = 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD';
const font = (w) => ['latin-ext', 'latin'].map(k => `@font-face{font-family:'PoppinsKart';font-weight:${w};src:url(${dosya(`medya/yazi/poppins-${w}-${k}.woff2`)}) format('woff2');unicode-range:${k === 'latin' ? UR_LAT : UR_EXT}}`).join('');
const NAVY = '#12284C', SARI = '#F5B400';
const fotoYolu = process.env.KART_FOTO || path.join(KOK, fotoYol); // KART_FOTO: deneme için fotoğraf yolu // 22.12.2026: yol 'medya/kategori' idi, orada yalnız ofis.jpg vardı; öteki kartlar çanta simgesiyle çıkıyordu
const fotoVar = fs.existsSync(fotoYolu);
const IKON = {
  konum: `<svg viewBox="0 0 48 48"><path d="M24 4c-7.7 0-14 6-14 13.6C10 28 24 42 24 42s14-14 14-24.4C38 10 31.700 4 24 4z" fill="${NAVY}"/><circle cx="24" cy="17.500" r="5.500" fill="#fff"/><ellipse cx="24" cy="43" rx="10" ry="3" fill="${SARI}"/></svg>`,
  calisma: `<svg viewBox="0 0 48 48"><circle cx="19" cy="19" r="14" fill="none" stroke="${SARI}" stroke-width="4"/><path d="M19 10v9l6 3.500" fill="none" stroke="${NAVY}" stroke-width="3.500" stroke-linecap="round"/><rect x="26" y="29" width="20" height="15" rx="3" fill="${NAVY}"/><path d="M32 29v-3h8v3" fill="none" stroke="${NAVY}" stroke-width="3"/></svg>`,
  ucret: `<svg viewBox="0 0 48 48"><rect x="4" y="10" width="40" height="30" rx="7" fill="${NAVY}"/><path d="M4 18h40" stroke="${SARI}" stroke-width="3.500"/><rect x="28" y="23" width="17" height="11" rx="5" fill="#fff"/><circle cx="34" cy="28.500" r="2.500" fill="${SARI}"/></svg>`,
  tecrube: `<svg viewBox="0 0 48 48"><path d="M24 4l5.800 12.200 13.200 1.700-9.700 9.200 2.500 13.200L24 33.700 12.200 40.300l2.500-13.200L5 17.900l13.200-1.700z" fill="${NAVY}"/><path d="M24 15l2.600 5.500 6 .8-4.400 4.200 1.100 6L24 28.600 18.700 31.500l1.100-6-4.400-4.200 6-.8z" fill="${SARI}"/></svg>`,
  sektor: `<svg viewBox="0 0 48 48"><rect x="6" y="14" width="36" height="26" rx="4" fill="${NAVY}"/><path d="M17 14v-4h14v4" fill="none" stroke="${NAVY}" stroke-width="4"/><rect x="6" y="24" width="36" height="4" fill="${SARI}"/></svg>`,
  tarih: `<svg viewBox="0 0 48 48"><rect x="6" y="9" width="36" height="33" rx="5" fill="${NAVY}"/><rect x="6" y="9" width="36" height="9" rx="4" fill="${SARI}"/><rect x="13" y="25" width="7" height="6" fill="#fff"/><rect x="25" y="25" width="7" height="6" fill="#fff"/></svg>`,
};
const kutuIkon = { 'Konum': 'konum', 'Çalışma': 'calisma', 'Maaş': 'ucret', 'Tecrübe': 'tecrube', 'Sektör': 'sektor', 'Yayın tarihi': 'tarih' };
const etiketYaz = (e) => e;
const degerYaz = (d) => String(d).split(' ').map((k, n) => k && !(n > 0 && k.toLowerCase() === 've') ? k[0].toLocaleUpperCase('tr') + k.slice(1) : k).join(' ');
const tel = '<svg viewBox="0 0 24 24" fill="none" stroke="#F5B400" stroke-width="1.800" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.900v3a2 2 0 0 1-2.200 2 19.800 19.800 0 0 1-8.600-3.100 19.500 19.500 0 0 1-6-6A19.800 19.800 0 0 1 2.100 4.200 2 2 0 0 1 4.100 2h3a2 2 0 0 1 2 1.700c.1.900.4 1.800.7 2.700a2 2 0 0 1-.5 2.100L8 9.800a16 16 0 0 0 6 6l1.300-1.300a2 2 0 0 1 2.100-.5c.9.300 1.800.6 2.700.7a2 2 0 0 1 1.700 2z"/><path d="M15 5a6 6 0 0 1 4 4M15 1.500A9.500 9.500 0 0 1 22.500 9"/></svg>';
const form = '<svg viewBox="0 0 24 24" fill="none" stroke="#F5B400" stroke-width="1.800" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M9 14l2 2 4-4"/></svg>';
const kategoriIkonu = `<svg viewBox="0 0 48 48" fill="none" stroke="#F5B400" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="14" width="36" height="26" rx="4"/><path d="M17 14v-4h14v4M6 25h36"/></svg>`;
const cssYatay = `
body{width:1200px;height:628px;background:linear-gradient(180deg,#FFFFFF,#EEF2F8);font-family:'PoppinsKart',sans-serif;color:${NAVY};position:relative;overflow:hidden}
.daire{position:absolute;right:-170px;top:-230px;width:560px;height:560px;border-radius:50%;background:${NAVY}}
.daire2,.cizgi{display:none}
.ust{position:absolute;left:56px;top:34px;display:flex;align-items:center;gap:18px}
.ust img{width:84px;height:84px;border-radius:50%;box-shadow:0 0 0 4px #F2C94C,0 6px 14px rgba(18,40,76,.25)}
.ust b{display:block;font-size:26px;font-weight:700}
.ust small{display:block;font-size:19px;font-weight:500;color:#5C6B82}
.rozet{position:absolute;left:380px;top:46px;background:${SARI};color:${NAVY};font-weight:700;font-size:20px;padding:9px 24px;border-radius:30px;text-transform:uppercase}
.foto{position:absolute;left:700px;top:50px;width:440px;height:270px;border-radius:24px;border:7px solid #fff;box-shadow:0 14px 30px rgba(18,40,76,.28);overflow:hidden;background:${NAVY}}
.foto img{width:100%;height:100%;object-fit:cover;display:block}
.foto.ikon{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:#fff;font-size:28px;font-weight:600}
.foto.ikon svg{width:100px;height:100px}
.baslik{position:absolute;left:56px;top:140px;width:610px;height:186px;display:flex;align-items:center}
h1{font-weight:700;line-height:1.07;letter-spacing:-.02em;text-transform:uppercase;color:${NAVY};width:100%}
.izgara{position:absolute;left:56px;top:350px;width:1088px;display:grid;grid-template-columns:repeat(${kutular.length || 1},minmax(0,1fr));gap:16px}
.kutu{height:92px;background:#fff;border:2px solid #DCE3EE;border-radius:18px;padding:0 18px;display:flex;align-items:center;gap:14px;box-shadow:0 5px 12px rgba(18,40,76,.08)}
.kutu svg{flex:none;width:44px;height:44px}
.kutu span{display:block;font-size:17px;font-weight:500;color:#4F5F78}
.kutu strong{display:block;margin-top:1px;font-size:25px;font-weight:700;line-height:1.1}
.haklar{position:absolute;left:56px;top:462px;width:1088px;display:flex;align-items:center;gap:12px}
.haklar b{font-size:20px;font-weight:700;margin-right:4px}
.haklar i{font-style:normal;font-size:19px;font-weight:600;padding:7px 18px;border-radius:24px;background:#E4E9F1}
.haklar i:nth-of-type(2n){background:#FBEBB9}
.panel{display:none}
.kutu strong{white-space:nowrap}
.kutu > div{min-width:0;flex:1}
.alt{position:absolute;left:0;right:0;bottom:0;height:88px;background:${NAVY};border-top:5px solid ${SARI};padding:0 56px;display:flex;align-items:center;justify-content:space-between;color:#fff;gap:24px}
.alt b{font-size:30px;font-weight:700;color:#fff}
.alt span{font-size:21px;font-weight:500}
.alt em{font-style:normal;font-weight:700;color:${SARI}}
.cta{font-size:24px;font-weight:700;color:${SARI}}
`;
const html = `<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>
${font(500)}${font(600)}${font(700)}
*{box-sizing:border-box;margin:0}
body{width:1080px;height:1350px;background:linear-gradient(180deg,#FFFFFF,#EEF2F8);font-family:'PoppinsKart',sans-serif;color:${NAVY};position:relative;overflow:hidden}
.daire{position:absolute;right:-250px;top:-300px;width:760px;height:760px;border-radius:50%;background:${NAVY}}
.daire2{position:absolute;left:600px;top:-70px;width:250px;height:190px;border-radius:40px;background:#E6EAF1}
.cizgi{position:absolute;left:845px;top:215px;width:360px;height:3px;background:${SARI};transform:rotate(48deg);transform-origin:left}
.ust{position:absolute;left:96px;top:84px;display:flex;align-items:center;gap:26px}
.ust img{width:132px;height:132px;border-radius:50%;box-shadow:0 0 0 5px #F2C94C,0 8px 20px rgba(18,40,76,.25)}
.ust b{display:block;font-size:38px;font-weight:700}
.ust small{display:block;font-size:27px;font-weight:500;color:#5C6B82;margin-top:2px}
.rozet{position:absolute;left:630px;top:112px;background:${SARI};color:${NAVY};font-weight:700;font-size:33px;padding:16px 38px;border-radius:40px;box-shadow:0 8px 20px rgba(245,180,0,.35);text-transform:uppercase}
.foto{position:absolute;left:586px;top:262px;width:408px;height:362px;border-radius:30px;border:9px solid #fff;box-shadow:0 18px 40px rgba(18,40,76,.28);overflow:hidden;background:${NAVY}}
.foto img{width:100%;height:100%;object-fit:cover;display:block}
.foto.ikon{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px;color:#fff;font-size:38px;font-weight:600}
.foto.ikon svg{width:150px;height:150px}
.baslik{position:absolute;left:96px;top:300px;width:470px;height:300px;display:flex;align-items:center}
h1{font-weight:700;line-height:1.07;letter-spacing:-.02em;text-transform:uppercase;color:${NAVY};width:100%}
.izgara{position:absolute;left:96px;top:664px;width:888px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px}
.kutu > div{min-width:0;flex:1}
.kutu{height:124px;background:#fff;border:2px solid #DCE3EE;border-radius:22px;padding:0 30px;display:flex;align-items:center;gap:26px;box-shadow:0 6px 16px rgba(18,40,76,.08)}
.kutu svg{flex:none;width:64px;height:64px}
.kutu span{display:block;font-size:27px;font-weight:500;color:#4F5F78}
.kutu strong{display:block;margin-top:2px;font-size:38px;font-weight:700;line-height:1.1}
.haklar{position:absolute;left:96px;top:966px;width:888px;display:flex;align-items:center;gap:20px}
.haklar b{font-size:31px;font-weight:700;margin-right:6px}
.haklar i{font-style:normal;font-size:30px;font-weight:600;padding:12px 28px;border-radius:30px;background:#E4E9F1}
.haklar i:nth-of-type(2n){background:#FBEBB9}
.panel{position:absolute;left:96px;top:1062px;width:888px;height:134px;border-radius:20px;background:${NAVY};display:flex;align-items:center;gap:30px;padding:0 38px}
.panel svg{flex:none;width:74px;height:74px}
.panel b{display:block;font-size:40px;font-weight:700;color:${SARI};line-height:1.15}
.panel span{display:block;margin-top:4px;font-size:27px;font-weight:500;color:#fff}
.alt{position:absolute;left:0;right:0;bottom:0;height:104px;background:${NAVY};border-top:6px solid ${SARI};padding:0 96px;display:flex;align-items:center;justify-content:space-between;color:#fff}
.alt b{font-size:42px;font-weight:700}
.alt span{font-size:28px;font-weight:500}
.alt em{font-style:normal;font-weight:700;color:${SARI}}
${YATAY ? cssYatay : ''}</style></head><body>
<div class="daire2"></div><div class="daire"></div><div class="cizgi"></div>
<div class="ust"><img src="${dosya('medya/logo.png')}" alt=""><div><b>Ankara İş İlanı</b><small>Güncel İlan</small></div></div>
<div class="rozet">Eleman aranıyor</div>
<div class="baslik"><h1>${kac(duz(i.baslik).toLocaleUpperCase('tr'))}</h1></div>
${fotoVar ? `<div class="foto"><img src="${pathToFileURL(fotoYolu).href}" alt=""></div>` : `<div class="foto ikon">${kategoriIkonu}<div>${kac(duz(SEKTOR[i.kategori] || 'Güncel ilan'))}</div></div>`}
<div class="izgara">${kutular.map(([e, d]) => `<div class="kutu">${IKON[kutuIkon[e]] || IKON.sektor}<div><span>${kac(duz(etiketYaz(e)))}</span><strong>${kac(duz(degerYaz(d)))}</strong></div></div>`).join('')}</div>
${imkan.length ? `<div class="haklar"><b>Yan Haklar</b>${imkan.map(x => `<i>✓ ${kac(x)}</i>`).join('')}</div>` : ''}
<div class="panel">${telVar ? tel : form}<div><b>${kac(duz(cagri[0]))}</b><span>${kac(duz(cagri[1]))}</span></div></div>
<div class="alt">${YATAY ? `<div class="cta">${kac(duz(cagri[0]))}</div>` : ''}<b>ankaraisilani.com</b>${i.kod && i.kod !== 'TASLAK' ? `<span>İlan kodu <em>${kac(i.kod)}</em></span>` : ''}</div>
</body></html>`;

let b;
try { b = await chromium.launch({ channel: 'chrome' }); } catch { b = await chromium.launch(); }
const sayfa = await b.newPage({ viewport: YATAY ? { width: 1200, height: 628 } : { width: 1080, height: 1350 }, deviceScaleFactor: 1 });
const gecici = path.join(KOK, 'otomasyon', `_kart_${process.pid}.html`);
fs.writeFileSync(gecici, html);
try {
  await sayfa.goto(pathToFileURL(gecici).href, { waitUntil: 'load' });
  await sayfa.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map(g => g.decode().catch(() => {}))); });
  const logoTamam = await sayfa.evaluate(() => document.images[0].naturalWidth > 0);
  // başlık: en büyük yazı boyutu (en çok 3 satır, sütuna sığar)
  await sayfa.evaluate(() => {
    const h = document.querySelector('h1'), kap = document.querySelector('.baslik');
    let f = 112; if (document.body.clientWidth > 1100) f = 84; h.style.fontSize = f + 'px';
    while (f > 40 && (h.scrollWidth > kap.clientWidth + 1 || h.getBoundingClientRect().height > kap.clientHeight || h.scrollHeight > kap.clientHeight)) { f -= 2; h.style.fontSize = f + 'px'; }
    // kelime ortadan bölünmesin
    const kelimeGen = [...h.textContent.split(' ')].length;
    h.dataset.f = f; h.dataset.k = kelimeGen;
  });
  // Owner 22.12.2026: kutulardaki değer ve etiket HER ZAMAN tek satırda; sığmazsa yazı küçülür, alt satıra inmez
  await sayfa.evaluate((yatay) => {
    for (const x of document.querySelectorAll('.kutu strong, .kutu span')) {
      x.style.whiteSpace = 'nowrap'; x.style.fontSize = '';
      const kap = x.parentElement; let f = parseFloat(getComputedStyle(x).fontSize);
      while (f > 12 && x.scrollWidth > kap.clientWidth + 1) { f -= 1; x.style.fontSize = f + 'px'; }
    }
  }, YATAY);
  if (await sayfa.evaluate(() => [...document.querySelectorAll('.kutu')].some(k => k.getBoundingClientRect().right > document.body.clientWidth - 40 || k.scrollHeight > k.clientHeight + 1 || [...k.querySelectorAll('strong,span')].some(x => x.getClientRects().length > 1 || x.scrollWidth > x.parentElement.clientWidth + 1)))) {
    console.error('HATA: kutuda yazı sığmıyor ya da alt satıra iniyor'); process.exit(5);
  }
  const tasma = await sayfa.evaluate(() => {
    const h = document.querySelector('h1'), kap = document.querySelector('.baslik');
    return h.scrollWidth > kap.clientWidth + 1 || h.getBoundingClientRect().height > kap.clientHeight + 1;
  });
  if (tasma) { console.error('HATA: başlık alana sığmıyor'); process.exit(4); }
  if (!logoTamam) { console.error('HATA: logo yüklenmedi'); process.exit(3); }
  await sayfa.screenshot({ path: cikti, type: 'jpeg', quality: 92 });
} finally {
  fs.rmSync(gecici, { force: true });
  await b.close();
}
console.log('kart yazıldı:', cikti, fs.statSync(cikti).size, 'bayt');
