# Ekran Senkron

**Türkçe** | [English](README.en.md)

**Wallpaper Engine**'de ana monitörde oynayan arka planı **Thermalright USB LCD**'ye (1280×480) canlı ve
hareketli olarak aktaran, yanlardaki boşluklara canlı **CPU / RAM / GPU** paneli çizen Windows tepsi
uygulaması. TRCC gerekmez; ekranla doğrudan USB üzerinden konuşur.

<p align="center">
  <img src="docs/lcd-ornek.png" width="720" alt="LCD görünümü: ortada arka plan, yanlarda sistem paneli">
</p>

## Özellikler

- **Canlı arka plan:** Wallpaper Engine aynı arka planı ekran dışındaki gizli bir pencerede de oynatır;
  uygulama yalnızca o pencereyi yakalar. Masaüstü simgeleri ve açık pencereler görüntüye girmez.
  Arka plan değişince LCD birkaç saniyede değişir.
- **Video arka planlar** FFmpeg ile doğrudan oynatılır.
- **Kırpmadan sığdırma:** 16:9 görüntü LCD'ye tam sığar; boşluklar kenar rengiyle (ya da siyah / bulanık)
  dolar. İstersen "doldur (kırp)" modu.
- **Sistem paneli:** solda işlemci ve RAM, sağda ekran kartı kullanımı ve sıcaklığı (NVIDIA); son 60 saniyenin
  grafikleri, arka plandan alınan vurgu rengi, Bahnschrift yazı tipi.
- **Oyunda döngü:** ana monitörde tam ekran bir oyun açıkken LCD son 6 saniyeyi döngüde oynatır (video çözme
  durur, oyuna yük binmez); oyundan çıkınca canlıya döner.
- **Klipler:** her arka planın 6 saniyelik klibi otomatik kaydedilir (en fazla 200). "Klipler" penceresinden
  önizleyip seçtiğin klibi LCD'de sürekli oynatabilirsin; seçim yeniden başlatmada da kalır.
- Wallpaper Engine sesini kapatır (aynı ses iki kez çalmasın), tek `.exe`, Windows açılışında başlar.

## Nasıl çalışır

| Kaynak | Yöntem |
| --- | --- |
| Sahne / web arka planı | `wallpaper64.exe -control openWallpaper ... -playInWindow` ile gizli pencere + Windows.Graphics.Capture |
| Video arka planı | FFmpeg ile ham kare → Pillow ile JPEG |
| Yakalama olmazsa | `scene.pkg` içindeki katmanlar birleştirilerek durağan görüntü |
| LCD | HID üzerinden JPEG kareleri (aşağıdaki protokol) |

### LCD protokolü

Thermalright'ın kendi yazılımıyla birlikte çalışabilirlik için çıkarıldı (VID `0416`, PID `5302`):

- HID arabirim 0; her rapor 513 bayt (rapor kimliği `0` + 512 bayt veri).
- El sıkışma: `DA DB DC DD`, `[12]=1`; yanıtta cihazın seri numarası.
- Kare: `DA DB DC DD | u32 2 | u16 genişlik | u16 yükseklik | u32 2 | u32 jpeg_uzunluğu` + JPEG, 512 baytlık
  raporlara bölünür.
- Cihaz her kareden sonra ~20 ms çözme süresi ister ve FFmpeg'in mjpeg düzenini çözemez; JPEG'ler Pillow ile
  üretilir.

## Kurulum

Gereksinimler: Windows 10/11, Wallpaper Engine, Thermalright 1280×480 USB LCD, Python 3.13, FFmpeg
(`winget install Gyan.FFmpeg`).

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --noconsole --name "Ekran Senkron" --icon ekran_senkron.ico --hidden-import hid --hidden-import pynvml --collect-all windows_capture --collect-submodules comtypes --collect-submodules pycaw ekran_senkron.pyw
```

`tools\kur.ps1` (yönetici olarak): exe'yi `uygulama\` klasörüne kopyalar, Başlangıç'a ekler ve TRCC'nin
`TRCCAppStartup` görevini devre dışı bırakır (ikisi aynı anda LCD'ye yazamaz). TRCC'yi geri açmak için:

```powershell
Enable-ScheduledTask -TaskName TRCCAppStartup
```

Ayarlar `uygulama\ayarlar.json`, günlük `uygulama\gunluk.log`, klipler `uygulama\klipler\` içinde.

## Tepsi menüsü

Şimdi senkronla · Duraklat · Klipler… · Şu anki 6 saniyeyi kaydet · Her arka planı otomatik kaydet ·
Canlıya dön · LCD görünümü (sığdır kenar rengi / siyah / bulanık, doldur) · Sistem paneli · Günlüğü aç · Çıkış

Belirli bir arka planın klibini adından kaydetmek için:

```powershell
.\.venv\Scripts\python.exe -I tools\record_clip.py "jinx"
```

## Lisans

[MIT](LICENSE). Thermalright, HYTE ve Wallpaper Engine ilgili sahiplerinin markalarıdır; bu proje onlarla
bağlantılı değildir.
