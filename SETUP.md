# Dynamic README — Kurulum

Profil README'si `scripts/` altındaki Python dosyalarıyla üretilen dört SVG
karttan oluşuyor. `.github/workflows/dynamic-readme.yml` bunları Türkiye
saatiyle 07:00–00:00 arası her saat :23'te (ve `scripts/` değiştiğinde hemen)
yeniden üretip `github-actions[bot]` adına commit'liyor.

GitHub zamanlanmış çalıştırmaları garanti etmez; yoğun saatlerde bazılarını
geciktirir ya da atlar. Saat başı çalıştırma bu yüzden: biri atlansa bile
kartlar (Spotify, aktivite, gündüz/gece teması) en fazla birkaç saat eski
kalır. Hemen güncellemek için Actions → Dynamic README → **Run workflow**.

## 1) Tek zorunlu adım: Actions'a yazma izni ver

Repo → **Settings → Actions → General → Workflow permissions** →
**"Read and write permissions"** seçeneğini işaretle ve kaydet. Bu olmadan
workflow ürettiği SVG'leri commit'leyemez.

## 2) Kartlar

| Dosya | Script | İçerik |
|---|---|---|
| `bento.svg` | `generate_bento_card.py` | README'nin üstündeki bento: tanıtım, piksel masa + papağan, çalıştıklarım, diller, Spotify, son aktivite, temel yetenekler |
| `skyline.svg` | `generate_history_cards.py` | Kod şehri: son bir yılın her haftası bir bina (yükseklik = katkı) |
| `insights.svg` | `generate_history_cards.py` | Bu hafta (geçen haftayla karşılaştırma), bu yılın en çok commit atılan 5 reposu, 12 başarım rozeti |
| `contrib.svg` | `generate_contrib_card.py` | Katkı takvimi + toplam, şu anki/en uzun seri, en yoğun gün, uçan papağan |

Ortak veri çekme kodu (dil, repo, aktivite, Spotify) `scripts/data.py`
içinde. API'ye ulaşılamazsa kartlar çökmez: token geçersizse public veriye
döner ve Actions'ta uyarı bırakır, katkı kartları da son iyi hallerini korur.

Profil reposuna (`vdnp/vdnp`) yapılan commit'ler takvime, serilere ve
repolara sayılmaz; bot'un otomatik güncellemeleri sonuçları şişirmesin diye.

### Ayarlar (`scripts/generate_bento_card.py` başında)

- `THEME_DAY` / `THEME_NIGHT`: gündüz `pastel`, gece `midnight` (Türkiye
  saati, `DAY_HOURS` = 08–20). Bütün kartlar bu temayı izler. Diğer
  temalar: `aurora`, `nord`, `sunset`, `terminal`.
- `FEATURE`: bento'nun sağ üst kutusu. `pixel` (masa + papağan), `heatmap`,
  `terminal`, `gif` (`assets/bento.gif` koyarsan).
- `LANGS_STYLE`: `bars`, `donut`, `waffle`, `stacked`.
- `CORE_SKILLS`: temel yetenekler listesi.
- Rozet kuralları `generate_history_cards.py` içindeki `compute_badges`
  fonksiyonunda; her hedef tek bir sayı.

## 3) Spotify "Şu An Dinliyorum" (opsiyonel)

Bu artık üçüncü parti bir servise değil, doğrudan senin kendi Spotify
uygulamana bağlanıyor — o yüzden kapanma riski yok, ama tek seferlik bir
kurulum gerekiyor:

1. https://developer.spotify.com/dashboard → **Create app**. İsim/açıklama
   istediğin gibi, **Redirect URI** kutusuna `http://127.0.0.1:8888/callback`
   yaz. Kaydettikten sonra **Client ID** ve **Client Secret**'ı not al.
2. Tarayıcıda şu adresi aç (CLIENT_ID kısmını kendi Client ID'inle değiştir):
   ```
   https://accounts.spotify.com/authorize?client_id=CLIENT_ID&response_type=code&redirect_uri=http://127.0.0.1:8888/callback&scope=user-read-currently-playing%20user-read-recently-played
   ```
   Spotify hesabınla giriş yapıp izin ver. Sayfa hataya düşecek (localhost'ta
   sunucu yok, normal) ama adres çubuğundaki URL'de `?code=...` kısmını
   kopyala.
3. Aşağıdaki komutu **kendi bilgisayarında** çalıştır (CLIENT_ID,
   CLIENT_SECRET, CODE'u kendi değerlerinle değiştir):
   ```bash
   curl -X POST https://accounts.spotify.com/api/token \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d grant_type=authorization_code \
     -d code=CODE \
     -d redirect_uri=http://127.0.0.1:8888/callback \
     -u CLIENT_ID:CLIENT_SECRET
   ```
   Dönen JSON içindeki `refresh_token` değerini kopyala.
4. Repo → **Settings → Secrets and variables → Actions** → şu üç secret'ı
   ekle: `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REFRESH_TOKEN`.

Bu üçü yoksa bento'daki Spotify kutusunda "Spotify bağlı değil" yazar, hiçbir
şey bozulmaz — istediğin zaman kurabilirsin.

## 4) Private repoları dahil etmek (opsiyonel ama önerilir)

Varsayılan `GITHUB_TOKEN` sadece bu reponun kendisini görebiliyor. Bir
`PRIVATE_REPO_PAT` eklersen private repoların da dil dağılımına, aktiviteye,
katkı takvimine ve "bu yılın repoları"na dahil olur:

- Dil dağılımında ve sayılarda sadece toplama katkı olarak sayılır.
- Aktivitede ve repo listesinde private repo adı (ve PR/issue başlığı)
  her zaman **"gizli repo"** olarak maskelenir — gerçek isim veya içerik
  hiçbir zaman yazılmaz.

"Üzerinde çalıştıklarım" kutusu yalnızca public repolardan beslenir.

1. https://github.com/settings/tokens?type=beta → **Generate new token**
   (Fine-grained token).
2. **Resource owner**: kendi hesabın (`vdnp`) — bir organizasyon **değil**.
   Bu önemli: token'ı sadece kendi private repolarını görecek şekilde
   sınırlıyor, herhangi bir organizasyona ait private koda asla erişemiyor.
3. **Repository access** → "All repositories" (ya da sadece istediklerini
   seç).
4. **Permissions** → sadece şunları **Read-only** yap: `Contents` ve
   `Metadata`. Başka hiçbir izin gerekmiyor.
5. Token'ı oluştur, değerini kopyala.
6. Repo → **Settings → Secrets and variables → Actions** → yeni secret:
   `PRIVATE_REPO_PAT` adıyla ekle, değerine token'ı yapıştır.

Fine-grained token'ların süresi dolar. Dolduğunda kartlar public veriyle
çalışmaya devam eder ve Actions çıktısında `GH_PAT ile ... alınamadı`
uyarısı görürsün; yeni token oluşturup secret'ı güncellemen yeterli.

## 5) Ziyaretçi sayacı

`README.md`'deki komarev.com rozeti kurulum istemiyor, direkt çalışır.

---

### İlk çalıştırma

Dosyaları repoya push'ladıktan sonra workflow otomatik tetiklenmeyebilir
(cron'un ilk turu 3 saate kadar sürebilir) — bu yüzden Actions sekmesinden
elle bir kere **Run workflow** demeni öneririm; böylece kartlar gerçek
verinle hemen dolar, yoksa bu pakette gelen (yerel olarak internetsiz
üretilmiş) yedek içerikler görünür kalır.
