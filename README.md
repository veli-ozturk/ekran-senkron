# Ekran Senkron

Wallpaper Engine'de ana monitörde oynayan arka planı Thermalright USB LCD'ye (1280×480,
VID 0416 / PID 5302) canlı olarak aktaran tepsi uygulaması. TRCC gerekmez.

## Nasıl çalışır

| Arka plan türü | Yöntem |
| --- | --- |
| Sahne / web | Wallpaper Engine aynı arka planı ekran dışındaki gizli bir pencerede de oynatır (`-playInWindow`); pencere Windows.Graphics.Capture ile yakalanır. Masaüstü, simgeler ve diğer pencereler görüntüye girmez. |
| Video (.mp4 vb.) | FFmpeg ile kod çözülür, kareler LCD'ye akıtılır. |
| Yakalama başarısızsa | Sahne dosyasındaki katmanlar birleştirilip durağan görüntü gösterilir. |

Görüntü LCD'ye kırpılmadan sığdırılır; boşluklar kenar rengiyle doldurulur (tepsi menüsünden
siyah, bulanık ya da "doldur (kırp)" seçilebilir). Gizli pencere açıkken Wallpaper Engine'in
sesi kapatılır (aynı ses iki kez çalmasın).

## LCD protokolü (TRCC'den çıkarıldı)

- HID arabirim 0; her rapor 513 bayt (rapor kimliği 0 + 512 bayt).
- El sıkışma: `DA DB DC DD` + `[12]=1`; yanıtta seri numarası.
- Kare: `DA DB DC DD | u32 2 | u16 1280 | u16 480 | u32 2 | u32 jpeg_uzunluğu` + JPEG, 512'lik raporlara bölünür.
- Cihaz kare başına ~20 ms çözme süresi ister; JPEG'ler Pillow ile üretilmeli (FFmpeg'in mjpeg düzenini çözemiyor).

## Kurulum

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --noconsole --name "Ekran Senkron" --icon ekran_senkron.ico --hidden-import hid --collect-all windows_capture --collect-submodules comtypes --collect-submodules pycaw ekran_senkron.pyw
```

`tools\kur.ps1` (yönetici): exe'yi `uygulama\` klasörüne kopyalar, Başlangıç'a ekler ve TRCC'nin
`TRCCAppStartup` görevini devre dışı bırakır (ikisi aynı anda LCD'ye yazamaz). TRCC'yi geri açmak için:

```powershell
Enable-ScheduledTask -TaskName TRCCAppStartup
```

Ayarlar `uygulama\ayarlar.json`, günlük `uygulama\gunluk.log`.
