<div align="center">

<img src="docs/media/visuopy-banner.png" alt="VisuoPy — Görsel uyaran hazırlama, ölçme ve toplu işleme aracı" width="100%" />

<br />

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TS-61DAFB?logo=react&logoColor=0B0E16)](https://react.dev/)
[![Tailwind CSS v4](https://img.shields.io/badge/Styling-Tailwind%20CSS%20v4-38BDF8?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Tauri v2](https://img.shields.io/badge/Desktop-Tauri%20v2-FFC131?logo=tauri&logoColor=0B0E16)](https://v2.tauri.app/)
[![Models](https://img.shields.io/badge/Model%20Catalog%20v2-17%20%C4%B0zinli%20Yerel%20AI-7C83FF)](#model-kataloğu-v2-17-i̇zinli-yerel-yapay-zekâ-modeli)
[![i18n](https://img.shields.io/badge/Dil-TR%20%7C%20EN-9D7BFF)](#dil-desteği-ve-tema-sistemi)

**[English](README.md) · [Türkçe](README.tr.md)**

[Önayarlar Rehberi](#önayarlar-sistemi-nasıl-kullanılır) · [Senaryo Motoru Rehberi](#senaryo-motoru-scenario-runner-nasıl-kullanılır) · [Görsel Vitrin](#görsel-vitrin) · [Mimari](#mimari) · [Modüller](#çalışma-alanı-modülleri-16-panel) · [Hızlı Başlangıç](#hızlı-başlangıç)

</div>

---

<p align="center">
  <img src="docs/media/01-hero-scenario-studio.png" alt="VisuoPy Senaryo Stüdyosu düğüm akış şeması" width="100%" />
</p>

VisuoPy, parçalanmış uyaran hazırlama betiklerini ve genel amaçlı görsel düzenleyicileri tek bir çatı altında toplar. **Qt'den tamamen bağımsız Python bilimsel çekirdeği** (`domain/`, `application/`, `backend_api/`) ile **React 19 + TypeScript + Tauri v2** arayüzü sayesinde aynı kod tabanı yerel masaüstü penceresi, Tauri v2 yerel kabuğu, tek kökenli web sunucusu veya başsız REST/WebSocket API olarak çalışır.

---

## Temel Prensipler

| İlke | Pratikte Anlamı |
|---|---|
| **Tekrarlanabilir Psikofizik** | Açık optik ve ekran birimleri (`CIE L*`, `RMS kontrast`, `cpd`, `PPD`, `cd/m²`, `ms`), deterministik CPU ölçümleri, tohumlanabilir (seeded) dönüşümler ve dışa aktarılabilir `CSV`/`XLSX` kayıtları. |
| **Yerel Öncelikli & Satır İçi Model Kapısı** | **17 isteğe bağlı yapay zekâ modelinin** tamamı açık lisanslıdır (`MIT` / `Apache-2.0`). Temel araçlar hiç model indirmeden çevrimdışı çalışır; AI özellikleri eksikse sessizce hata vermek yerine kilitli görünür ve doğrudan panelden indirilebilir. |
| **Akış Şeması + İzole Python Stüdyosu** | Araçları **Senaryo Stüdyosu**'nda görsel düğümlerle bağlayıp ön doğrulamadan geçirebilir veya **Python Stüdyosu**'nda izole alt süreç, CodeMirror 6, `suite.*` SDK ve kalıcı betik kütüphanesiyle kendi deney betiklerinizi çalıştırabilirsiniz. |
| **Tek Kod Tabanı, 4 Çalışma Modu** | Katı katman ayrımı (`domain/`, `application/`, `backend_api/`, `ui/`) sayesinde kod tekrarı olmadan Masaüstü (`python main.py`), HMR Geliştirme, Tauri v2, Web (`--mode web`) ve API (`--mode api`) modları desteklenir. |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> Önayarlar Sistemi Nasıl Kullanılır?

**Önayarlar (Presets)**, özenle kalibre ettiğiniz optik ve işleme parametrelerini isimlendirilmiş, tekrar kullanılabilir konfigürasyonlar halinde aktif **Kullanıcı Profili** içinde saklar. Böylece deneyler, oturumlar ve toplu işlem hatları arasında ayarları tekrar tekrar girmek gerekmez.

| Adım | İşlem | Sonuç |
|---:|---|---|
| **1** | **Ayarla ve Önizle** | Desteklenen herhangi bir aracı (ör. **Uyaran Düzenleyici**) *Tekli* modda açın, bir referans uyaran yükleyin ve canlı metrikleri izleyerek parametreleri (`CIE L*`, `RMS kontrast`, uzamsal frekans, gamma vb.) ayarlayın. |
| **2** | **Profile Kaydet** | **Önayarı Kaydet** butonuna tıklayın, açıklayıcı bir ad girin (ör. `Lab_L50_RMS012`) ve onaylayın. Parametre sözlüğü temiz JSON olarak yerelde saklanır. |
| **3** | **Tekrar Kullan ve Yönet** | Üst açılır menüden istediğiniz zaman geri çağırın, gereksiz olanları tek tıkla silin veya **Kullanıcı Profilleri** ve farklı bilgisayarlar arasında dışa aktarın. |
| **4** | **Senaryo Adımlarına Bağla** | **Senaryo Stüdyosu**'nda uyumlu bir düğümü seçip **Adım Önayarı** listesinden kaydedilmiş önayarı atayın; düğüm rozeti güncellenir ve parametreler doğrudan JSON zincirine yazılır. |

<p align="center">
  <img src="docs/media/demo-presets-workflow.gif" alt="Uyaran Düzenleyiciden Senaryo Stüdyosuna adım adım Önayarlar akışı" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-presets-demo.mp4"><strong>▶ Önayarlar Demo MP4 Videosunu İzle (1280×800 · H.264 · ~372 KB)</strong></a>
</p>

| Senaryo Stüdyosu İçinde Kayıtlı Önayar Kullanımı | Desteklenen Araçlar ve Taşınabilirlik |
|---|---|
| <img src="docs/media/08-presets-workflow.png" alt="Senaryo Stüdyosu düğümüne uygulanmış önayar" width="100%" /> | **Desteklenen araçlar:** `Uyaran Düzenleyici`, `Boyutlandırıcı`, `Yeniden Adlandırıcı`, `Görsel Analizör`, `Akıllı Stüdyo`, `Kalite İyileştirici (IQE)` ve `YZ Sınıflandırma`.<br/><br/>**Taşınabilirlik:** Profillere bağlı saklanır ve **Ayarlar → ZIP Yedek / JSON Dışa Aktar** paketine dahil edilir; standart uyaran reçetelerini ekip arkadaşlarıyla paylaşmak kolaylaşır. |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> Senaryo Motoru (Scenario Runner) Nasıl Kullanılır?

**Senaryo Motoru** (**Senaryo Stüdyosu**), birden çok VisuoPy aracını ara klasör yönetimi, alan kuralı doğrulaması ve satır içi yapay zekâ model kapılarıyla tek bir toplu boru hattına bağlar.

| Adım | İşlem | Sonuç |
|---:|---|---|
| **1** | **Klasörleri Seç ve Düğümleri Diz** | **Girdi** ve **Çıktı** klasörlerini belirleyin. **Akış Şeması** görünümünde araç ekleyin, sürükleyip sıralayın veya bağlantılar üzerindeki `+` ile araya adım ekleyin. İsterseniz **Liste** görünümüne geçin. |
| **2** | **Adım Önayarlarını Bağla** | Herhangi bir düğüme tıklayarak **Seçili Adım Ayarları** bölümünü açın, parametreleri düzenleyin veya kayıtlı bir önayarı (ör. `Lab_L50_RMS012`) doğrudan bağlayın. |
| **3** | **Temizlenmiş JSON Zincirini İncele** | Sağ denetim paneli backend'e gönderilecek **Temizlenmiş Adım Zinciri** JSON çıktısını canlı olarak gösterir; gizli varsayılan değer kalmaz. |
| **4** | **Doğrula ve Ön Kontrol (Pre-Flight)** | **Senaryoyu Doğrula** ile sıra kurallarını, parametre tiplerini ve model hazırlığını denetleyin. **Senaryoyu Çalıştır** tıklandığında açılan **Ön Kontrol** penceresi girdi görsel sayısını, adım sayısını ve hazırlık durumunu gösterir. |
| **5** | **Çalıştır ve Denetle** | Onayladığınızda tüm adımlar arka planda sırayla çalışır (`100%` ilerleme çubuğu); `stop_on_error` korumasıyla hata durumunda durur ve ara çıktılar/raporlar çıktı klasöründe saklanır. |

<p align="center">
  <img src="docs/media/demo-scenario-runner.gif" alt="Klasör seçiminden Ön Kontrol ve tamamlanmaya Senaryo Motoru akışı" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-scenario-runner.mp4"><strong>▶ Senaryo Motoru Demo MP4 Videosunu İzle (1280×800 · H.264 · ~445 KB)</strong></a>
</p>

| Toplu Çalıştırma Öncesi Ön Kontrol Penceresi | Birleştirilebilir Araçlar ve Kurallar |
|---|---|
| <img src="docs/media/09-scenario-preflight.png" alt="Senaryo Stüdyosu çalıştırma öncesi Ön Kontrol penceresi" width="100%" /> | **7 birleştirilebilir araç:** `Boyutlandırıcı`, `Yeniden Adlandırıcı`, `Uyaran Düzenleyici`, `Görsel Analizör`, `Kalite İyileştirici (IQE)`, `Akıllı Stüdyo` ve `YZ Sınıflandırma`.<br/><br/>**Yerleşik güvenlik kuralları:**<br/>• `YZ Sınıflandırma` klasör ayırma güvenliği için yalnızca son adımda kullanılabilir.<br/>• Eksik yerel AI modelleri işlem başlamadan önce kilitli olarak uyarır.<br/>• `stop_on_error` herhangi bir adımda hata olursa hattı güvenli şekilde durdurur. |

---

## Etkileşimli Tur ve Tanıtım Videosu

### Arayüz Turu (Animasyonlu Önizleme)

<p align="center">
  <img src="docs/media/demo-workbench-tour.gif" alt="VisuoPy modüllerinin animasyonlu turu" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-walkthrough.mp4"><strong>▶ Tam MP4 Tanıtım Videosunu İndir / İzle (1280×800 · H.264 · ~1.0 MB)</strong></a>
</p>

### Canlı Etkileşim: Görünüm Değişimi ve Kalibre Renk Paletleri

<p align="center">
  <img src="docs/media/demo-live-editing.gif" alt="Akış Şeması, Liste görünümü ve tema paleti geçişleri" width="92%" />
</p>

---

## Görsel Vitrin

| | |
|---|---|
| <img src="docs/media/02-stimulus-editor.png" alt="Uyaran Düzenleyici canlı bölünmüş önizleme" width="100%" /><br/>**Uyaran Düzenleyici** — Sentetik Gabor yönelim ızgarası üzerinde canlı bölünmüş perde önizlemesi; `CIE L*`, `RMS kontrast`, `Gamma`, uzamsal frekans (Butterworth / PPD) ve 9 görme bilimi filtresi. | <img src="docs/media/03-visual-analyzer.png" alt="Görsel Analizör metrikleri ve uzamsal düzen" width="100%" /><br/>**Görsel Analizör** — 24 deterministik optik/istatistiksel metrik + isteğe bağlı AI duygu, sahne, OCR/altyazı, derinlik, bakış fiksasyonu, benzerlik ve Florence-2 koordinat-boyut analizi (`CSV`/`XLSX`). |
| <img src="docs/media/04-python-studio.png" alt="Python Stüdyosu Fourier Faz Karıştırma" width="100%" /><br/>**Python Stüdyosu** — İzole Python çalışma zamanında yerleşik *Fourier Faz Karıştırma (Phase Scrambling)* şablonu, canlı `matplotlib` radyal genlik doğrulama grafiği ve tablo çıktısı. | <img src="docs/media/05-vision-calculator.png" alt="Görme Hesaplayıcısı kontrast ve Gamma LUT eğrisi" width="100%" /><br/>**Görme Hesaplayıcısı** — Michelson/Weber kontrast (`cd/m²`), ortam ışığı uygunluğu (`lux`), PPD / görsel açı (`57.3 cm` kuralı), kare zamanlaması / gecikme testi ve etkileşimli Gamma LUT eğrisi. |
| <img src="docs/media/06-model-manager.png" alt="Model Yöneticisi 17 yerel yapay zekâ modeli" width="100%" /><br/>**Model Yöneticisi** — 17 izinli Hugging Face ve ONNX modelini disk boyutu, ilgili paneller, açtığı özellik anahtarları ve lisans bilgileriyle listeleyen isteğe bağlı katalog. | <img src="docs/media/07-theme-studio.png" alt="Tema Stüdyosu kalibre renk paletleri" width="100%" /><br/>**Görünüm ve Tema Stüdyosu** — 6 kalibre palet (*Cortical V1*, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray %18*), 3 yüzey dokusu, köşe geometrisi, ikon renklendirmesi ve 3 katmanlı ince arka plan hareketleri. |

---

## Mimari

VisuoPy katı bir **Qt'den bağımsız bilimsel çekirdek** mimarisi izler. Sayısal algoritmalar ve domain kuralları hiçbir arayüz veya HTTP kütüphanesine bağımlı değildir.

```mermaid
flowchart LR
    subgraph UI["Arayüz · ui/ (React 19 + TS + Tailwind v4)"]
        Shell["Tauri v2 / Masaüstü Penceresi / Web Tarayıcı"]
        Views["16 Çalışma Paneli + Canlı Önizleme + CodeMirror 6"]
        Client["Tip Güvenli REST + WebSocket İstemcisi"]
    end

    subgraph API["Köprü · backend_api/ (FastAPI)"]
        Server["server.py (SPA + API + no-store varlıklar)"]
        Jobs["JobManager & Asenkron Olay Akışı"]
        Runners["Araç Çalıştırıcıları + İzole Python Alt Süreci"]
    end

    subgraph App["Orkestrasyon · application/"]
        Services["Ayarlar · Profiller · Önayarlar · Senaryolar · Model Önbelleği"]
        Contracts["Doğrulanmış Senaryo Şema Sözleşmeleri"]
    end

    subgraph Core["Saf Bilimsel Çekirdek · domain/ & infrastructure/"]
        Domain["Metrikler · Uzamsal Düzen · SF/LAB · Morph · Akıllı Stüdyo · IQE"]
        Catalog["Model Kataloğu v2 (17 İzinli Model + Kapı Kuralları)"]
        Infra["Donanım / GPU Tespiti · Ekran & Gecikme Tahmincileri"]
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
├── main.py                      # Birleşik başlatıcı (desktop, tauri, web, api)
├── backend_api/                 # FastAPI + WebSocket sunucu, iş yöneticisi, runner ve profiller
├── domain/                      # Qt-bağımsız saf bilimsel algoritmalar ve model kataloğu
│   ├── morph/                   # İşaret noktası tespiti, Delaunay üçgenleme, bükme, harmanlama
│   ├── smart_studio/            # Arka plan kaldırma, derinlik bulanıklığı (DoF), tuval sığdırma, OpenCV/LaMa silme
│   └── use_cases/               # Metrikler, spatial_layout, SF/LAB/nöro boru hatları, senaryo doğrulama, IQE
├── application/                 # Arayüzden bağımsız orkestrasyon servisleri ve sözleşmeler
│   ├── contracts/               # Senaryo veri şemaları
│   └── services/                # Hesaplayıcı, önayarlar, profiller, senaryolar, ayarlar, model önbelleği
├── infrastructure/              # Donanım probları, ekran/gecikme tahmincileri, olay veriyolu
├── utils/                       # Paylaşılan Qt-bağımsız config, güvenli JSON ve çevrimdışı HF yardımcıları
├── ui/                          # React 19 + TypeScript + Tailwind v4 arayüz + Tauri v2 kabuğu
│   ├── public/                  # SVG amblem, PWA manifesti, çoklu çözünürlüklü ikonlar
│   ├── src/
│   │   ├── api/                 # Tip güvenli REST/WebSocket istemcisi
│   │   ├── components/          # Kabuk, dikey menü, logo, harmonik ikonlar, tuval ve önayarlar
│   │   ├── context/             # Global çalışma alanı durumu, işler, loglar, profiller, tercihler
│   │   ├── hooks/               # Yeniden kullanılabilir hook'lar (imleç ışıması, varsayılan klasörler)
│   │   ├── i18n/                # Tam 2 dilli yerelleştirme (tr / en)
│   │   └── views/               # 16 çalışma paneli
│   └── src-tauri/               # Tauri v2 yerel masaüstü kabuğu, .ico/.png ikonlar ve sidecar ayarları
├── docs/
│   └── media/                   # Ekran görüntüleri, animasyonlu GIF'ler ve MP4 tanıtım videosu
├── scripts/                     # İlerideki PyInstaller sidecar ve Windows NSIS paketleme betikleri
├── tests/                       # Backend, bilimsel algoritma, sınır ve API testleri
├── DESIGN.md                    # Optik çalışma masası UI/UX tasarım sistemi
├── pyrightconfig.json           # Statik tip kontrolü yapılandırması
├── requirements-base.txt        # Ortak Python bağımlılıkları
├── requirements.txt             # CPU Python profili
└── requirements-gpu-nvidia.txt  # NVIDIA CUDA Python profili
```

---

## Çalışma Alanı Modülleri (16 Panel)

### Çalışma Alanı
1. **Senaryo Stüdyosu** — **Akış Şeması** ve **Liste** görünümlü çok adımlı boru hattı oluşturucu; sürükleyerek sıralama, adım bazlı önayarlar, alan kuralı doğrulaması, model hazırlık kontrolü, JSON paylaşımı ve `stop_on_error`.
2. **Python Stüdyosu** — İzole alt süreçte çalışan Python ortamı, yerleşik `suite.*` SDK, kalıcı Betik Kütüphanesi, CodeMirror 6 editörü, Konsol / Figürler / Tablo sekmeleri ve 8 hazır şablon (*Fourier Faz Karıştırma*, *Görsel Karmaşıklık*, *Foveal–Periferal Keskinlik* vb.).

### Görsel ve Uyaran Düzenleme
3. **Uyaran Düzenleyici** — Optik normalizasyon (`CIE L*`, `RMS kontrast`, gamma, doygunluk, RGB ofsetleri, bulanık/keskin), kenar boşluğu (padding), Butterworth uzamsal frekans filtreleri (Mod 0 + fiziksel PPD/cpd), 9 görme bilimi filtresi, sıralı işlem hattı ve canlı bölünmüş önizleme.
4. **Akıllı Stüdyo** — Yüksek doğruluklu arka plan kaldırma (`BiRefNet` 1024px / `BiRefNet HR` 2048px), derinlik güdümlü arka plan bulanıklığı (`Depth Anything V2` DoF), maske fırçalı canlı silme (`OpenCV Telea/NS`, `LaMa ONNX`) ve tuval sığdırma.
5. **Kalite İyileştirici (IQE)** — Süper çözünürlük, kör gürültü giderme ve birleşik netleştirme/gürültü giderme (`PFT-SR`, `Restormer`, `SCUNet`, `SwinIR`) ve canlı öncesi/sonrası karşılaştırma.
6. **Morph Stüdyosu** — Statik PNG dizileri ve dinamik MP4/GIF (ping-pong) çıktıları, canlı α oynatma önizlemesi, eşleştirilmiş işaret noktası editörü, hizalama ve Poisson harmanlama.
7. **Boyutlandırıcı** — Bilimsel ve ekran boyutu önayarları, en-boy oranı kilidi, hızlı döndürme açıları ve toplu format dönüşümü.
8. **Yeniden Adlandırıcı** — Kural tabanlı ve Excel/CSV destekli toplu yeniden adlandırma, uzantı filtreleri, şablon oluşturucu ve geri alma (undo).

### Analiz ve Yapay Zekâ
9. **Görsel Analizör** — 24 deterministik optik/istatistiksel metrik + isteğe bağlı AI duygu, sahne, OCR/altyazı, koordinat-boyut analizi, serbest sorgulu konumlandırma, derinlik/şekil-zemin, insan bakış fiksasyonu, DINOv2 benzerlik/kümeleme ve hatırlanabilirlik modülleri (`CSV`/`XLSX` çıktı).
10. **YZ Sınıflandırma** — Kural oluşturucu, Excel sayfa/sütun eşleştirme, `SigLIP 2` sıfır atış etiketleme, `RT-DETRv2` nesne tespiti, önizleme (dry-run) ve CSV çıktısı.
11. **Hash ve Tekilleştirme** — `MD5`/`SHA-256` ve algısal hash (`pHash`) ile kopya tespiti, küçük resimler ve onaylı toplu taşıma/silme.
12. **Görme Hesaplayıcısı** — PPD, görsel açı (`57.3 cm` kuralı), eksantriklik, kare süresi, giriş gecikmesi, 3 sn kare düşürme testi, Michelson/Weber kontrastı, ortam ışığı uygunluğu (`lux`), Gamma LUT eğrisi ve dışa aktarılabilir geçmiş.

### Sistem
13. **Model Yöneticisi** — 17 izinli Hugging Face ve ONNX modelini panel amaçları, disk boyutları, lisans bilgileri ve önbellek yönetimiyle sunan isteğe bağlı katalog.
14. **Kullanıcı Profilleri** — İsteğe bağlı parola korumalı çoklu profil geçişi, araştırma not defterleri, kullanım geçmişi ve önayar/senaryo taşınabilirliği.
15. **Ayarlar** — Aranabilir 3 sekmeli ayarlar (*Genel ve İşleme*, *Görünüm ve Davranış*, çakışma kontrollü *Klavye Kısayolları*), ZIP yedekleme/geri yükleme, JSON içe/dışa aktarma ve geçici önbellek temizliği.
16. **Hakkında** — Çalışma zamanı/GPU/ONNX tanılama, tıklanabilir veri klasörleri, kütüphane ve lisans bilgileri.

---

## Model Kataloğu v2 (17 İzinli Yerel Yapay Zekâ Modeli)

Tüm yapay zekâ modelleri **tamamen isteğe bağlıdır** ve yalnızca kullanıcı **Model Yöneticisi**'nden veya ilgili paneldeki kilit rozetinden açıkça indirdiğinde kurulur. Katalog yalnızca açık ve izinli lisansları (`MIT` / `Apache-2.0`) içerir.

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

> **Not:** Ağırlıkları yeniden dağıtmadan veya ticari/yayın amaçlı kullanmadan önce her modelin kendi Hugging Face kartındaki veri kümesi ve kullanım koşullarını kontrol edin.

---

## Dil Desteği ve Tema Sistemi

- **Diller:** Türkçe (`tr`), İngilizce (`en`) — üst çubuktan sayfa yenilenmeden anlık geçiş.
- **Tema Motoru:** Koyu / Açık + Yüksek Kontrast modu, **6 kalibre vurgu paleti** (*Cortical V1* varsayılan, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray %18*), **3 yüzey dokusu** (*Düz Mat*, *Buzlu Cam*, *Likit Cam*), köşe yuvarlama, renkli/monokrom ikon seçimi, parlama yoğunluğu, yazı ölçeği ve 3 katmanlı ince arka plan hareketi (*Kapalı*, *Işık Dalgaları*, *Sinaptik*, *Her İkisi*).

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

### 3. Uygulamayı başlatın

| Mod | Komut | Açıklama |
|---|---|---|
| **Masaüstü (varsayılan)** | `python main.py` | Backend + derlenmiş arayüzü masaüstü uygulama penceresinde açar |
| **Geliştirme (HMR)** | `python main.py --dev` | FastAPI + Vite canlı yenileme sunucusuyla başlatır |
| **Yerel Tauri v2** | `python main.py --mode tauri` | Rust/Tauri v2 masaüstü kabuğunu çalıştırır |
| **Web Sunucusu** | `python main.py --mode web --host 0.0.0.0 --port 8000` | SPA + REST/WebSocket API'yi tek adreste sunar |
| **Yalnızca API** | `python main.py --mode api --port 8765` | Başsız (headless) FastAPI backend'i çalıştırır |

Otomatik pencere açılmasını istemezseniz `--no-browser` parametresini ekleyebilirsiniz.

---

## Geliştirme ve Doğrulama

```bash
# Backend ve bilimsel test paketi
pytest tests

# Statik tip kontrolü (backend)
pyright domain/use_cases/model_catalog.py backend_api main.py

# Arayüz tip kontrolü ve üretim derlemesi
npm --prefix ui run typecheck
npm --prefix ui run build
```

---

## Paketleme ve Yol Haritası

Kurulum paketi (Windows `.exe` / NSIS) araçları ilerideki sürümler için `scripts/` ve `ui/src-tauri/` altında ayrı tutulmaktadır. Backend'in ayrık bir FastAPI servisi, arayüzün ise standart bir React SPA olması sayesinde proje **masaüstü**, **Tauri v2**, **kendi sunucunuzda web** ve **sunucu destekli mobil / PWA** dağıtımlarına doğrudan uyumludur.

---

<div align="center">
  <img src="ui/public/visuopy-logo.svg" alt="VisuoPy Harmonic Psi" width="24" height="24" />
  <br />
  <sub>Harmonic Ψ tasarım sistemi <a href="DESIGN.md">DESIGN.md</a> dosyasında belgelenmiştir · Ekran görüntülerindeki test uyaranları %100 sentetik ve özgündür.</sub>
</div>
