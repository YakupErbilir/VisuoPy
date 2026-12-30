<div align="center">

<img src="docs/media/visuopy-banner.png" alt="VisuoPy: Görsel uyaran hazırlama, ölçme ve toplu işleme aracı" width="100%" />

<br />

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TS-61DAFB?logo=react&logoColor=0B0E16)](https://react.dev/)
[![Tailwind CSS v4](https://img.shields.io/badge/Styling-Tailwind%20CSS%20v4-38BDF8?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Tauri v2](https://img.shields.io/badge/Desktop-Tauri%20v2-FFC131?logo=tauri&logoColor=0B0E16)](https://v2.tauri.app/)
[![Models](https://img.shields.io/badge/Model%20Catalog%20v2-17%20%C4%B0zinli%20Yerel%20AI-7C83FF)](#model-kataloğu-v2-17-yerel-yapay-zekâ-modeli)
[![i18n](https://img.shields.io/badge/Dil-TR%20%7C%20EN-9D7BFF)](#dil-desteği-ve-temalar)

**[English](README.md) · [Türkçe](README.tr.md)**

[Önayarlar Rehberi](#önayarlar-nasıl-kullanılır) · [Senaryo Motoru Rehberi](#senaryo-motoru-nasıl-kullanılır) · [Ekran Görüntüleri](#ekran-görüntüleri) · [Mimari](#mimari) · [Modüller](#modüller-16-panel) · [Kaynaklar](#akademik-kaynaklar) · [Hızlı Başlangıç](#hızlı-başlangıç)

</div>

---

<p align="center">
  <img src="docs/media/01-hero-scenario-studio.png" alt="VisuoPy Senaryo Stüdyosu akış şeması" width="100%" />
</p>

VisuoPy, görsel uyaranları hazırlama, normalleştirme, ölçme ve toplu işleme için geliştirilmiş bir masaüstü ve web aracıdır. Qt'den bağımsız Python backend (`domain/`, `application/`, `backend_api/`) ve React 19 + TypeScript + Tailwind CSS v4 + Tauri v2 frontend (`ui/`) kullanır. Aynı kod tabanı masaüstü penceresi, Tauri v2 kabuğu, tek kökenli web sunucusu veya başsız FastAPI servisi olarak çalışır.

---

## Özet

| Alan | Detay |
|---|---|
| **Birimler ve ölçümler** | Optik ve ekran birimleri (`CIE L*`, `RMS kontrast`, `cpd`, `PPD`, `cd/m²`, `ms`), deterministik CPU ölçümleri, tohumlanabilir dönüşümler ve `CSV`/`XLSX` çıktıları. |
| **İsteğe bağlı yerel AI** | **17 yapay zekâ modelinin** tamamı açık lisanslıdır (`MIT` / `Apache-2.0`). Temel araçlar model indirmeden çevrimdışı çalışır; eksik AI modelleri yalnızca bağlı kontrolü kilitler ve satır içinden indirilebilir. |
| **Akışlar ve kodlama** | **Senaryo Stüdyosu**'nda görsel düğümlerle toplu işlem hattı kurabilir veya **Python Stüdyosu**'nda izole alt süreç, CodeMirror 6, `suite.*` SDK ve kayıtlı betik kütüphanesiyle özel kod çalıştırabilirsiniz. |
| **Çalışma modları** | Masaüstü (`python main.py`), HMR geliştirme (`--dev`), Tauri v2 (`--mode tauri`), Web (`--mode web`) ve yalnızca API (`--mode api`). |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> Önayarlar Nasıl Kullanılır?

Önayarlar, araç parametrelerini isimlendirerek aktif **Kullanıcı Profili** içinde saklar; oturumlar ve toplu işlemler arasında ayarları tekrar girmek gerekmez.

| Adım | İşlem | Sonuç |
|---:|---|---|
| **1** | **Ayarla ve önizle** | Desteklenen bir aracı (ör. **Uyaran Düzenleyici**) *Tekli* modda açın, görsel yükleyin ve parametreleri (`CIE L*`, `RMS kontrast`, uzamsal frekans, gamma vb.) canlı önizlemeyle ayarlayın. |
| **2** | **Profile kaydet** | **Önayarı Kaydet** düğmesine tıklayın, bir ad girin (ör. `Lab_L50_RMS012`) ve **Kaydet**'e basın. Parametreler yerelde JSON olarak saklanır. |
| **3** | **Tekrar kullan veya sil** | Daha sonraki oturumlarda üst listeden geri yükleyin, çöp kutusu simgesiyle silin veya profiller ve bilgisayarlar arasında dışa aktarın. |
| **4** | **Senaryo Stüdyosu'na bağla** | **Senaryo Stüdyosu**'nda uyumlu bir düğümü seçin ve **Adım Önayarı** listesinden seçiminizi yapın. Düğüm önayar adını gösterir ve ilgili parametreleri JSON zincirine yazar. |

<p align="center">
  <img src="docs/media/demo-presets-workflow.gif" alt="Uyaran Düzenleyiciden Senaryo Stüdyosuna Önayarlar akışı" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-presets-demo.mp4"><strong>Önayarlar MP4 Videosu (1280×800 · H.264 · ~372 KB)</strong></a>
</p>

| Senaryo Düğümüne Uygulanmış Önayar | Desteklenen Araçlar ve Dışa Aktarma |
|---|---|
| <img src="docs/media/08-presets-workflow.png" alt="Senaryo Stüdyosu düğümüne uygulanmış önayar" width="100%" /> | **Desteklenen araçlar:** `Uyaran Düzenleyici`, `Boyutlandırıcı`, `Yeniden Adlandırıcı`, `Görsel Analizör`, `Akıllı Stüdyo`, `Kalite İyileştirici (IQE)` ve `YZ Sınıflandırma`.<br/><br/>**Dışa aktarma:** Profile göre saklanır ve **Ayarlar → ZIP Yedek / JSON Dışa Aktar** paketine dahil edilir. |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> Senaryo Motoru Nasıl Kullanılır?

**Senaryo Stüdyosu**, bir görsel klasöründe birden çok aracı sırayla çalıştırır ve ara çıktıları bir sonraki adıma otomatik aktarır.

| Adım | İşlem | Sonuç |
|---:|---|---|
| **1** | **Klasörleri seç ve düğüm ekle** | **Girdi** ve **Çıktı** klasörlerini belirleyin. **Akış Şeması** görünümünde araç ekleyin, sürükleyerek sıralayın veya bağlantılardaki `+` ile araya adım ekleyin. Kompakt düzen için **Liste** görünümüne geçin. |
| **2** | **Ayarla veya önayar bağla** | Bir düğüme tıklayıp **Seçili Adım Ayarları** bölümünü açın, parametreleri düzenleyin veya kayıtlı bir önayarı (ör. `Lab_L50_RMS012`) seçin. |
| **3** | **JSON çıktısını kontrol et** | Sağ panel, backend'e gönderilecek **Temizlenmiş Adım Zinciri** JSON verisini gösterir. |
| **4** | **Doğrula ve Ön Kontrol** | **Senaryoyu Doğrula** ile adım sırasını, parametre tiplerini ve AI model durumunu denetleyin. **Senaryoyu Çalıştır**, görsel sayısını, adım sayısını ve hazırlık durumunu gösteren **Ön Kontrol** penceresini açar. |
| **5** | **Çalıştır ve incele** | **Onayla ve Çalıştır** ile tüm adımları arka planda sırayla çalıştırın; hata durumunda `stop_on_error` durdurur ve raporlar çıktı klasörüne yazılır. |

<p align="center">
  <img src="docs/media/demo-scenario-runner.gif" alt="Klasör seçiminden Ön Kontrol ve tamamlanmaya Senaryo Motoru akışı" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-scenario-runner.mp4"><strong>Senaryo Motoru MP4 Videosu (1280×800 · H.264 · ~445 KB)</strong></a>
</p>

| Ön Kontrol Penceresi | Araçlar ve Kurallar |
|---|---|
| <img src="docs/media/09-scenario-preflight.png" alt="Senaryo Stüdyosu Ön Kontrol penceresi" width="100%" /> | **7 araç:** `Boyutlandırıcı`, `Yeniden Adlandırıcı`, `Uyaran Düzenleyici`, `Görsel Analizör`, `Kalite İyileştirici (IQE)`, `Akıllı Stüdyo` ve `YZ Sınıflandırma`.<br/><br/>**Kurallar:**<br/>• `YZ Sınıflandırma` alt klasörlere ayırma yaptığı için yalnızca son adım olabilir.<br/>• Eksik AI modelleri çalışmaya başlamadan ön kontrolde durdurulur.<br/>• `stop_on_error` hata anında zinciri durdurur ve ara dosyaları diskte bırakır. |

---

## Tanıtım Videosu ve Animasyonlar

<p align="center">
  <img src="docs/media/demo-workbench-tour.gif" alt="VisuoPy modüllerinin animasyonlu turu" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-walkthrough.mp4"><strong>Tam Tanıtım Videosu MP4 (1280×800 · H.264 · ~1.0 MB)</strong></a>
</p>

### Görünüm ve Tema Geçişleri

<p align="center">
  <img src="docs/media/demo-live-editing.gif" alt="Akış Şeması, Liste görünümü ve tema paleti geçişleri" width="92%" />
</p>

---

## Ekran Görüntüleri

| | |
|---|---|
| <img src="docs/media/02-stimulus-editor.png" alt="Uyaran Düzenleyici canlı bölünmüş önizleme" width="100%" /><br/>**Uyaran Düzenleyici:** Sentetik Gabor ızgarasında bölünmüş perde önizlemesi; `CIE L*`, `RMS kontrast`, `Gamma`, Butterworth/PPD uzamsal frekans ve 9 görme filtresi. | <img src="docs/media/03-visual-analyzer.png" alt="Görsel Analizör metrikleri ve uzamsal düzen" width="100%" /><br/>**Görsel Analizör:** 24 deterministik metrik + isteğe bağlı AI sahne, duygu, OCR/altyazı, koordinat düzeni, konumlandırma, derinlik, bakış, benzerlik ve hatırlanabilirlik modülleri (`CSV`/`XLSX`). |
| <img src="docs/media/04-python-studio.png" alt="Python Stüdyosu Fourier Faz Karıştırma" width="100%" /><br/>**Python Stüdyosu:** İzole Python çalışma zamanında yerleşik *Faz Karıştırma* şablonu, `matplotlib` radyal genlik grafiği ve tablo çıktısı. | <img src="docs/media/05-vision-calculator.png" alt="Görme Hesaplayıcısı kontrast ve Gamma LUT eğrisi" width="100%" /><br/>**Görme Hesaplayıcısı:** Michelson/Weber kontrast (`cd/m²`), ortam ışığı kontrolü (`lux`), PPD / görsel açı (`57.3 cm` kuralı), kare süresi / gecikme testi ve Gamma LUT eğrisi. |
| <img src="docs/media/06-model-manager.png" alt="Model Yöneticisi 17 yerel yapay zekâ modeli" width="100%" /><br/>**Model Yöneticisi:** Disk boyutu, ilgili paneller, açtığı özellik anahtarları ve lisans bilgileriyle isteğe bağlı 17 model kataloğu. | <img src="docs/media/07-theme-studio.png" alt="Tema Stüdyosu renk paletleri" width="100%" /><br/>**Görünüm ve Tema:** 6 vurgu paleti (*Cortical V1*, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray %18*), 3 yüzey dokusu, köşe yuvarlama, ikon renklendirme ve arka plan hareketleri. |

---

## Mimari

Algoritma ve servis katmanları Qt bağımlılığı içermez; HTTP veya arayüz kodunu içe aktarmaz.

```mermaid
flowchart LR
    subgraph UI["Arayüz · ui/ (React 19 + TS + Tailwind v4)"]
        Shell["Tauri v2 / Masaüstü Penceresi / Tarayıcı"]
        Views["16 Panel + Önizleme + CodeMirror 6"]
        Client["Tipli REST + WebSocket İstemcisi"]
    end

    subgraph API["API · backend_api/ (FastAPI)"]
        Server["server.py (SPA + REST/WS)"]
        Jobs["JobManager & İlerleme Akışı"]
        Runners["Araç Çalıştırıcıları + Python Alt Süreci"]
    end

    subgraph App["Servisler · application/"]
        Services["Ayarlar · Profiller · Önayarlar · Senaryolar · Model Önbelleği"]
        Contracts["Senaryo Şema Sözleşmeleri"]
    end

    subgraph Core["Çekirdek · domain/ & infrastructure/"]
        Domain["Metrikler · Uzamsal Düzen · SF/LAB · Morph · Akıllı Stüdyo · IQE"]
        Catalog["Model Kataloğu v2 (17 Model + Kapı Kuralları)"]
        Infra["GPU Tespiti · Ekran & Gecikme Tahmincileri"]
    end

    Views --> Client
    Shell --> Views
    Client <--> Server
    Server --> Jobs --> Runners
    Runners --> Services --> Domain
    Services --> Catalog
    Contracts --> Runners
    Infra --> Services
```

### Dizin Yapısı

```text
.
├── main.py                      # Giriş noktası (desktop, tauri, web, api)
├── backend_api/                 # FastAPI + WebSocket sunucu, iş yöneticisi, runner ve profiller
├── domain/                      # Qt-bağımsız algoritmalar ve model kataloğu
│   ├── morph/                   # İşaret noktaları, Delaunay üçgenleme, bükme, harmanlama
│   ├── smart_studio/            # Arka plan kaldırma, derinlik bulanıklığı (DoF), tuval sığdırma, OpenCV/LaMa
│   └── use_cases/               # Metrikler, spatial_layout, SF/LAB/nöro, senaryo doğrulama, IQE
├── application/                 # Arayüzden bağımsız servisler ve sözleşmeler
│   ├── contracts/               # Senaryo veri şemaları
│   └── services/                # Hesaplayıcı, önayarlar, profiller, senaryolar, ayarlar, model önbelleği
├── infrastructure/              # Donanım probları, ekran/gecikme tahmincileri, olay veriyolu
├── utils/                       # Config yöneticisi, JSON güvenliği, çevrimdışı HF yardımcıları
├── ui/                          # React 19 + TypeScript + Tailwind v4 arayüz + Tauri v2 kabuğu
│   ├── public/                  # SVG amblem, PWA manifesti, çoklu boyut ikonlar
│   ├── src/
│   │   ├── api/                 # Tipli REST/WebSocket istemcisi
│   │   ├── components/          # Kabuk, dikey menü, logo, ikonlar, tuval ve önayarlar
│   │   ├── context/             # Global durum, işler, loglar, profiller, tercihler
│   │   ├── hooks/               # React hook'ları
│   │   ├── i18n/                # Yerelleştirme (tr / en)
│   │   └── views/               # 16 çalışma paneli
│   └── src-tauri/               # Tauri v2 masaüstü kabuğu, ikonlar ve sidecar ayarları
├── assets/                      # Uygulama ikonları (visuopy.ico, visuopy.png)
├── docs/media/                  # Ekran görüntüleri, GIF'ler, MP4 videolar ve banner
├── scripts/                     # PyInstaller sidecar spec & NSIS paketleme betiği
├── tests/                       # Backend, algoritma, sınır ve API testleri
├── DESIGN.md                    # Arayüz token ve yerleşim belgesi
├── pyrightconfig.json           # Statik tip kontrolü yapılandırması
├── requirements-base.txt        # Ortak Python bağımlılıkları
├── requirements.txt             # CPU Python profili
└── requirements-gpu-nvidia.txt  # NVIDIA CUDA Python profili
```

---

## Modüller (16 Panel)

### Çalışma Alanı
1. **Senaryo Stüdyosu:** **Akış Şeması** ve **Liste** görünümlü çok adımlı boru hattı oluşturucu; sürükleyerek sıralama, adım önayarları, doğrulama, ön kontrol, JSON paylaşımı ve `stop_on_error`.
2. **Python Stüdyosu:** İzole alt süreçte Python çalışma zamanı, `suite.*` SDK, kayıtlı Betik Kütüphanesi, CodeMirror 6 editörü, Konsol / Figürler / Tablo sekmeleri ve 8 şablon (*Faz Karıştırma*, *Görsel Karmaşıklık*, *Foveal–Periferal Keskinlik* vb.).

### Görsel ve Uyaran Düzenleme
3. **Uyaran Düzenleyici:** `CIE L*`, `RMS kontrast`, gamma, doygunluk, RGB ofsetleri, bulanık/keskin, padding, Butterworth uzamsal frekans (Mod 0 ve fiziksel PPD/cpd), 9 görme filtresi, sıralı hat ve bölünmüş canlı önizleme.
4. **Akıllı Stüdyo:** Arka plan kaldırma (`BiRefNet` 1024px / `BiRefNet HR` 2048px), derinlik bulanıklığı (`Depth Anything V2`), maske fırçalı silme (`OpenCV Telea/NS`, `LaMa ONNX`) ve tuval sığdırma.
5. **Kalite İyileştirici (IQE):** Süper çözünürlük, kör gürültü giderme ve netleştirme/gürültü giderme (`PFT-SR`, `Restormer`, `SCUNet`, `SwinIR`) ile öncesi/sonrası karşılaştırma.
6. **Morph Stüdyosu:** Statik PNG dizileri ve dinamik MP4/GIF (ping-pong) çıktıları, canlı α oynatma, eşleştirilmiş işaret noktası editörü, hizalama ve Poisson harmanlama.
7. **Boyutlandırıcı:** Boyut önayarları, en-boy kilidi, döndürme açıları ve toplu format dönüşümü.
8. **Yeniden Adlandırıcı:** Kural tabanlı ve Excel/CSV toplu yeniden adlandırma, uzantı filtreleri, şablon oluşturucu ve geri alma.

### Analiz ve Yapay Zekâ
9. **Görsel Analizör:** 24 deterministik metrik + isteğe bağlı AI duygu, sahne, OCR/altyazı, koordinat/boyut düzeni, serbest sorgulu konumlandırma, derinlik/şekil-zemin, bakış fiksasyonu, DINOv2 benzerlik/kümeleme ve hatırlanabilirlik modülleri, EXIF yön düzeltme ve `CSV`/`XLSX` çıktı.
10. **YZ Sınıflandırma:** Kural oluşturucu, Excel sayfa/sütun eşleştirme, `SigLIP 2` etiketleme, `RT-DETRv2` nesne tespiti, önizleme (dry-run) ve CSV çıktısı.
11. **Hash ve Tekilleştirme:** `MD5`/`SHA-256` ve algısal hash (`pHash`) ile kopya tespiti, küçük resimler ve onaylı taşıma/silme.
12. **Görme Hesaplayıcısı:** PPD, görsel açı (`57.3 cm` kuralı), eksantriklik, kare süresi, giriş gecikmesi, 3 sn kare düşürme testi, Michelson/Weber kontrastı, ortam ışığı kontrolü (`lux`), Gamma LUT eğrisi ve dışa aktarılabilir geçmiş.

### Sistem
13. **Model Yöneticisi:** Panel kullanımı, disk boyutu, lisans notu ve önbellek silme içeren isteğe bağlı 17 model kataloğu.
14. **Kullanıcı Profilleri:** İsteğe bağlı parola korumalı profiller, notlar, kullanım geçmişi ve önayar/senaryo dışa aktarma.
15. **Ayarlar:** Aranabilir 3 sekmeli ayarlar (*Genel ve İşleme*, *Görünüm ve Davranış*, çakışma kontrollü *Klavye Kısayolları*), ZIP yedek/geri yükleme, JSON içe/dışa aktarma ve geçici önbellek temizliği.
16. **Hakkında:** Çalışma zamanı/GPU/ONNX bilgisi, tıklanabilir veri klasörleri, kütüphane ve lisans özeti.

---

## Model Kataloğu v2 (17 Yerel Yapay Zekâ Modeli)

Tüm yapay zekâ modelleri isteğe bağlıdır ve yalnızca **Model Yöneticisi**'nden veya satır içi kilit rozetinden indirildiğinde kurulur.

| Kategori | Model | Depo / Dosya | Lisans | Tahmini Boyut | Paneller |
|---|---|---|---|---:|---|
| Analiz | **SigLIP 2 Base (Patch16-224)** | `google/siglip2-base-patch16-224` | `Apache-2.0` | ~820 MB | Analizör, YZ Sınıflandırma |
| Analiz | **RT-DETRv2 R50vd (COCO)** | `PekingU/rtdetr_v2_r50vd` | `Apache-2.0` | ~175 MB | Analizör, YZ Sınıflandırma |
| Analiz | **HSEmotion AffectNet-8 + V/A (ONNX)** | `sb-ai-lab/EmotiEffLib-enet-b0-8-va-mtl` | `Apache-2.0` | ~16 MB | Analizör |
| Analiz | **PerceptCLIP Emotions** | `PerceptCLIP/PerceptCLIP_Emotions` | `MIT / Model Kartını Kontrol Et` | ~610 MB | Analizör |
| Analiz | **Florence-2 Base (Caption + OCR + Bölge)** | `florence-community/Florence-2-base` | `MIT` | ~460 MB | Analizör |
| Analiz | **Grounding DINO Tiny** | `IDEA-Research/grounding-dino-tiny` | `Apache-2.0` | ~690 MB | Analizör |
| Analiz | **Depth Anything V2 Small** | `depth-anything/Depth-Anything-V2-Small-hf` | `Apache-2.0` | ~99 MB | Analizör, Akıllı Stüdyo |
| Analiz | **DINOv2 Small** | `facebook/dinov2-small` | `Apache-2.0` | ~88 MB | Analizör |
| Analiz | **DeepGaze IIE** | `matthias-k/DeepGaze` | `MIT` | ~380 MB | Analizör |
| Analiz | **PerceptCLIP Memorability** | `PerceptCLIP/PerceptCLIP_Memorability` | `MIT / Model Kartını Kontrol Et` | ~610 MB | Analizör |
| Akıllı Stüdyo | **BiRefNet General (1024px)** | `ZhengPeng7/BiRefNet` | `MIT` | ~440 MB | Akıllı Stüdyo |
| Akıllı Stüdyo | **BiRefNet HR (2048px)** | `ZhengPeng7/BiRefNet_HR` | `MIT` | ~440 MB | Akıllı Stüdyo |
| Akıllı Stüdyo | **LaMa Inpainting (ONNX)** | `Carve/LaMa-ONNX` | `Apache-2.0` | ~205 MB | Akıllı Stüdyo |
| IQE | **PFT-SR (Süper Çözünürlük)** | `Hoshino-Yumetsuki/PFT-SR-pretrained_models` | `Apache-2.0 / Model Kartını Kontrol Et` | ~220 MB | Kalite İyileştirici (IQE) |
| IQE | **Restormer (Denoise / Deblur)** | `deepinv/Restormer` | `MIT` | ~105 MB | Kalite İyileştirici (IQE) |
| IQE | **SCUNet (Kör Gürültü Giderme)** | `deepinv/scunet` | `Apache-2.0` | ~72 MB | Kalite İyileştirici (IQE) |
| IQE | **SwinIR (Görüntü Restorasyonu)** | `deepinv/swinir` | `Apache-2.0` | ~95 MB | Kalite İyileştirici (IQE) |

> Ağırlıkları veya türetilmiş veri kümelerini paylaşmadan önce her modelin kendi Hugging Face kartındaki veri kümesi ve kullanım koşullarını kontrol edin.

---

## Dil Desteği ve Temalar

- **Diller:** Türkçe (`tr`), İngilizce (`en`), üst çubuktan anlık geçiş.
- **Temalar:** Koyu / Açık + Yüksek Kontrast, **6 vurgu paleti** (*Cortical V1*, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray %18*), **3 yüzey dokusu** (*Düz Mat*, *Buzlu Cam*, *Likit Cam*), köşe yuvarlama, ikon renklendirme, parlama yoğunluğu, yazı ölçeği ve arka plan hareketleri.

---

## Hızlı Başlangıç

### 1. Python bağımlılıklarını kurun

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -U pip
pip install -r requirements.txt
```

NVIDIA CUDA hızlandırması için:

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements-gpu-nvidia.txt
```

### 2. Arayüzü kurun ve derleyin

```bash
npm --prefix ui install
npm --prefix ui run build
```

### 3. Çalıştırın

| Mod | Komut | Açıklama |
|---|---|---|
| **Masaüstü (varsayılan)** | `python main.py` | FastAPI + derlenmiş arayüzü masaüstü penceresinde başlatır |
| **Geliştirme (HMR)** | `python main.py --dev` | FastAPI + Vite geliştirme sunucusunu açar |
| **Tauri v2** | `python main.py --mode tauri` | Rust/Tauri v2 masaüstü kabuğunu çalıştırır |
| **Web Sunucusu** | `python main.py --mode web --host 0.0.0.0 --port 8000` | SPA + REST/WebSocket API'yi tek adreste sunar |
| **Yalnızca API** | `python main.py --mode api --port 8765` | Başsız FastAPI backend'i çalıştırır |

Otomatik pencere açılmasını istemezseniz `--no-browser` ekleyin.

---

## Geliştirme ve Kontroller

```bash
# Backend testleri
pytest tests

# Statik tip kontrolü (backend)
pyright domain/use_cases/model_catalog.py backend_api main.py

# Arayüz tip kontrolü ve derleme
npm --prefix ui run typecheck
npm --prefix ui run build
```

---

## Akademik Kaynaklar

VisuoPy ile hazırlanan veya analiz edilen verileri yayımlarken deney hattınızda kullandığınız ilgili model ve yöntem makalelerine atıf yapmanız önerilir.

### Yerel Yapay Zekâ Modelleri ve Eğitim Veri Kümeleri

- **SigLIP 2:** Tschannen, M., Gritsenko, A., Wang, X., Naeem, M. F., Alabdulmohsin, I., Parthasarathy, N., Evans, T., Beyer, L., Xia, Y., Mustafa, B., Hénaff, O., Harmsen, J., Steiner, A., & Zhai, X. (2025). *SigLIP 2: Multilingual Vision-Language Encoders with Improved Semantic Understanding, Localization, and Dense Features*. arXiv:2502.14786.
- **RT-DETRv2:** Lv, W., Zhao, Y., Chang, Q., Huang, K., Wang, G., & Liu, Y. (2024). *RT-DETRv2: Improved Baseline with Bag-of-Freebies for Real-Time Detection Transformer*. arXiv:2407.17140.
- **HSEmotion / EmotiEffLib:** Savchenko, A. V. (2022). *HSEmotion: High-speed emotion recognition library*. *Software Impacts*, 14, 100433. doi:10.1016/j.simpa.2022.100433.
- **AffectNet (veri kümesi):** Mollahosseini, A., Hasani, B., & Mahoor, M. H. (2019). *AffectNet: A Database for Facial Expression, Valence, and Arousal Computing in the Wild*. *IEEE Transactions on Affective Computing*, 10(1), 18–31.
- **PerceptCLIP (Duygu ve Hatırlanabilirlik):** Zalcher, A., Wasserman, N., Beliy, R., Heinimann, O., & Irani, M. (2025). *Don't Judge Before You CLIP: A Unified Approach for Perceptual Tasks*. *Transactions on Machine Learning Research (TMLR)*.
- **LaMem (hatırlanabilirlik veri kümesi):** Khosla, A., Raju, A., Torralba, A., & Oliva, A. (2015). *Understanding and Predicting Image Memorability at a Large Scale*. *ICCV 2015*.
- **Florence-2:** Xiao, B., Wu, H., Xu, W., Dai, X., Hu, H., Lu, Y., Zeng, M., Liu, C., & Yuan, L. (2024). *Florence-2: Advancing a Unified Representation for a Variety of Vision Tasks*. *CVPR 2024* (arXiv:2311.06242).
- **Grounding DINO:** Liu, S., Zeng, Z., Ren, T., Li, F., Zhang, H., Yang, J., Jiang, Q., Li, C., Yang, J., Su, H., Zhu, J., & Zhang, L. (2024). *Grounding DINO: Marrying DINO with Grounded Pre-Training for Open-Set Object Detection*. *ECCV 2024* (arXiv:2303.05499).
- **Depth Anything V2:** Yang, L., Kang, B., Huang, Z., Zhao, Z., Xu, X., Feng, J., & Zhao, H. (2024). *Depth Anything V2*. *NeurIPS 2024* (arXiv:2406.09414).
- **DINOv2:** Oquab, M., Darcet, T., Moutakanni, T., Vo, H., Szafraniec, M., Khalidov, V., Fernandez, P., Haziza, D., Massa, F., El-Nouby, A., et al. (2024). *DINOv2: Learning Robust Visual Features without Supervision*. *Transactions on Machine Learning Research (TMLR)* (arXiv:2304.07193).
- **DeepGaze IIE:** Linardos, A., Kümmerer, M., Press, O., & Bethge, M. (2021). *DeepGaze IIE: Calibrated prediction in and out-of-domain for state-of-the-art saliency modeling*. *ICCV 2021*.
- **BiRefNet (General & HR):** Zheng, P., Gao, D., Fan, D.-P., Liu, L., Laaksonen, J., Ouyang, W., & Sebe, N. (2024). *Bilateral Reference for High-Resolution Dichotomous Image Segmentation*. *CAAI Artificial Intelligence Research* (arXiv:2401.03407).
- **LaMa Inpainting:** Suvorov, R., Logacheva, E., Mashikhin, A., Remizova, A., Ashukha, A., Silvestrov, A., Kong, N., Goka, H., Park, K., & Lempitsky, V. (2022). *Resolution-robust Large Mask Inpainting with Fourier Convolutions*. *WACV 2022* (arXiv:2109.07161).
- **PFT-SR:** Long, W., Zhou, X., Zhang, L., & Gu, S. (2025). *Progressive Focused Transformer for Single Image Super-Resolution*. *CVPR 2025*.
- **Restormer:** Zamir, S. W., Arora, A., Khan, S., Hayat, M., Khan, F. S., & Yang, M.-H. (2022). *Restormer: Efficient Transformer for High-Resolution Image Restoration*. *CVPR 2022*.
- **SCUNet:** Zhang, K., Li, Y., Liang, J., Cao, J., Zhang, Y., Tang, H., Fan, D.-P., Timofte, R., & Van Gool, L. (2023). *Practical Blind Denoising via Swin-Conv-UNet and Data Synthesis*. *Machine Intelligence Research*, 20, 822–836.
- **SwinIR:** Liang, J., Cao, J., Sun, G., Zhang, K., Van Gool, L., & Timofte, R. (2021). *SwinIR: Image Restoration Using Swin Transformer*. *ICCVW 2021*.

### Psikofizik ve Görüntü İşleme Yöntemleri

- **Uzamsal frekans ve 1/f istatistiği:** Field, D. J. (1987). *Relations between the statistics of natural images and the response properties of cortical cells*. *Journal of the Optical Society of America A*, 4(12), 2379–2394.
- **Bant sınırlı kontrast:** Peli, E. (1990). *Contrast in complex images*. *Journal of the Optical Society of America A*, 7(10), 2032–2040.
- **Görsel belirginlik (Saliency):** Itti, L., Koch, C., & Niebur, E. (1998). *A model of saliency-based visual attention for rapid scene analysis*. *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 20(11), 1254–1259.
- **Renk zenginliği (Colorfulness):** Hasler, D., & Süsstrunk, S. E. (2003). *Measuring colourfulness in natural images*. *Proceedings of SPIE 5007*, 87–95.
- **Fourier faz karıştırma:** Oppenheim, A. V., & Lim, J. S. (1981). *The importance of phase in signals*. *Proceedings of the IEEE*, 69(5), 529–541.
- **Görsel karmaşıklık (Feature Congestion):** Rosenholtz, R., Li, Y., & Nakano, L. (2007). *Measuring visual clutter*. *Journal of Vision*, 7(2):17.
- **Poisson harmanlama (Morph Stüdyosu):** Pérez, P., Gangnet, M., & Blake, A. (2003). *Poisson image editing*. *ACM Transactions on Graphics (SIGGRAPH 2003)*, 22(3), 313–318.
- **Klasik doldurma (OpenCV Telea / Navier–Stokes):** Telea, A. (2004). *An image inpainting technique based on the fast marching method*. *Journal of Graphics Tools*, 9(1), 23–34. Bertalmío, M., Bertozzi, A. L., & Sapiro, G. (2001). *Navier-Stokes, fluid dynamics, and image and video inpainting*. *CVPR 2001*.

---

## Paketleme

Windows kurulum betikleri (`.exe` / NSIS) `scripts/` ve `ui/src-tauri/` altındadır.

---

<div align="center">
  <img src="ui/public/visuopy-logo.svg" alt="VisuoPy" width="22" height="22" />
  <br />
  <sub>Arayüz token ve yerleşim belgesi: <a href="DESIGN.md">DESIGN.md</a> · Ekran görüntülerindeki görseller sentetiktir.</sub>
</div>
