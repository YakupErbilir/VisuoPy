"""Python Lab script library persistence, built-in scientific templates, and isolated runner."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from application.services.config_paths_service import get_config_dir
from backend_api.job_manager import JobManager

_LIBRARY_LOCK = threading.RLock()
_REPO_ROOT = Path(__file__).resolve().parent.parent

BUILTIN_PYTHON_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl_analyze_csv",
        "category": "analysis",
        "tags": ["analyzer", "csv", "histogram"],
        "title_tr": "Toplu Optik Analiz + Histogram",
        "title_en": "Batch Optical Analysis + Histogram",
        "title_ku": "Analîza Optîkî ya Komî + Histogram",
        "desc_tr": "Tüm görsellerin L*, RMS kontrast ve frekans eğimini ölçer; CSV kaydedip L* dağılım grafiği çizer.",
        "desc_en": "Measures L*, RMS contrast, and SF slope across all images; saves CSV and plots an L* histogram.",
        "desc_ku": "Ji bo hemû wêneyan L*, kontrasta RMS û SF dipîve; CSV tomar dike û grafîka L* çêdike.",
        "code": """# Hazır değişkenler: input_dir, output_dir, files, current_file, params, suite, np, cv2, pd, Image, plt
rows = []
if not files:
    print("Girdi klasöründe veya tekil dosyada görsel bulunamadı.")
else:
    for i, path in enumerate(files):
        img = suite.load(path)
        stats = suite.analyze(img, ["luminance", "rms_contrast", "sf_slope", "entropy"])
        rows.append({"file": path.name, **stats})
        suite.progress(i + 1, len(files), path.name)

    df = pd.DataFrame(rows)
    out_csv = suite.save_table(df, "optical_summary.csv")
    print(f"{len(df)} görsel analiz edildi -> {out_csv}")

    lum_col = next((c for c in df.columns if "L" in c or "Lum" in c), None)
    if lum_col and plt is not None:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.hist(df[lum_col].dropna(), bins=min(12, max(4, len(df))), color="#2F81F7", edgecolor="#0D0F12")
        ax.set_title(f"Dağılım: {lum_col}")
        ax.set_xlabel(lum_col)
        ax.set_ylabel("Frekans")
        suite.show(fig, title=f"{lum_col} Histogram")
        plt.close(fig)
""",
    },
    {
        "id": "tpl_normalize_batch",
        "category": "stimulus",
        "tags": ["editor", "resize", "cie-lab"],
        "title_tr": "Parlaklık Normalizasyonu + Boyutlandırma",
        "title_en": "Luminance Normalization + Resize",
        "title_ku": "Normalîzekirina Ronahiyê + Mezinahî",
        "desc_tr": "Görselleri hedef CIE L* parlaklığına getirip kare boyuta kırparak output_dir içine kaydeder.",
        "desc_en": "Normalizes images to target CIE L* and resizes them into output_dir.",
        "desc_ku": "Wêneyan li gorî CIE L* diguherîne û mezinahiya wan eyar dike.",
        "code": """target_lum = float(params.get("lum_target", 55.0))
target_size = int(params.get("size", 512))

for i, path in enumerate(files):
    img = suite.load(path)
    edited = suite.edit(img, do_lum=True, auto_lum=False, lum_val=target_lum)
    resized = suite.resize(edited, width=target_size, height=target_size, method="crop")
    saved = suite.save(resized, f"{path.stem}_{target_size}.png")
    if i == 0:
        suite.show(resized, title=f"Örnek: {saved.name}")
    suite.progress(i + 1, len(files), saved.name)

print(f"Tamamlandı: {len(files)} görsel -> {output_dir}")
""",
    },
    {
        "id": "tpl_gabor_generator",
        "category": "generator",
        "tags": ["gabor", "psychophysics", "synthetic"],
        "title_tr": "Gabor Uyaran Üreteci (4 Yönelim)",
        "title_en": "Gabor Stimulus Generator (4 Orientations)",
        "title_ku": "Çêkerê Gaborê (4 Araste)",
        "desc_tr": "Girdi klasörü gerekmeden 0°, 45°, 90° ve 135° Gabor uyaranları üretip PNG olarak kaydeder.",
        "desc_en": "Generates 0°, 45°, 90°, and 135° Gabor gratings without needing input images.",
        "desc_ku": "Bêyî wêneyên têketinê uyaranên Gabor ên 0°, 45°, 90° û 135° çêdike.",
        "code": """size = int(params.get("size", 256))
sigma = float(params.get("sigma", 38.0))
freq = float(params.get("freq", 0.055))
angles = params.get("angles", [0, 45, 90, 135])

coords = np.linspace(-size / 2, size / 2, size)
X, Y = np.meshgrid(coords, coords)
envelope = np.exp(-(X**2 + Y**2) / (2 * sigma**2))

rows = []
for i, deg in enumerate(angles):
    theta = np.deg2rad(deg)
    xr = X * np.cos(theta) + Y * np.sin(theta)
    grating = 0.5 + 0.5 * envelope * np.cos(2 * np.pi * freq * xr)
    u8 = np.clip(grating * 255.0, 0, 255).astype(np.uint8)
    bgr = cv2.cvtColor(u8, cv2.COLOR_GRAY2BGR)
    out_path = suite.save(bgr, f"gabor_{int(deg):03d}.png")
    suite.show(bgr, title=f"Gabor {deg}°")
    rows.append({"angle_deg": deg, "sigma": sigma, "freq": freq, "file": out_path.name})
    suite.progress(i + 1, len(angles), f"{deg}°")

suite.save_table(rows, "gabor_manifest.csv")
print(f"{len(angles)} Gabor uyaranı üretildi -> {output_dir}")
""",
    },
    {
        "id": "tpl_contrast_split",
        "category": "sorting",
        "tags": ["rms", "filter", "split"],
        "title_tr": "RMS Kontrast Eşiğine Göre Ayırma",
        "title_en": "Split Dataset by RMS Contrast Threshold",
        "title_ku": "Dabeşkirina li gorî Kontrasta RMS",
        "desc_tr": "Görselleri ölçülen RMS kontrast değerine göre high_contrast / low_contrast alt klasörlerine ayırır.",
        "desc_en": "Sorts images into high_contrast / low_contrast subfolders based on measured RMS contrast.",
        "desc_ku": "Wêneyan li gorî kontrasta RMS dixe peldankên high_contrast / low_contrast.",
        "code": """threshold = float(params.get("min_rms", 0.15))
rows = []

for i, path in enumerate(files):
    img = suite.load(path)
    st = suite.analyze(img, ["rms_contrast", "luminance"])
    rms = float(st.get("RMS_Contrast", 0.0) or 0.0)
    bucket = "high_contrast" if rms >= threshold else "low_contrast"
    suite.save(img, f"{bucket}/{path.name}")
    rows.append({"file": path.name, "bucket": bucket, "RMS_Contrast": rms})
    suite.progress(i + 1, len(files), f"{path.name} -> {bucket}")

df = pd.DataFrame(rows)
suite.save_table(df, "contrast_split.csv")
print(df["bucket"].value_counts().to_dict() if not df.empty else "Görsel yok.")
""",
    },
    {
        "id": "tpl_single_fft",
        "category": "analysis",
        "tags": ["fft", "spectrum", "single"],
        "title_tr": "Tekil Görsel 2D FFT Spektrumu",
        "title_en": "Single Image 2D FFT Spectrum",
        "title_ku": "Spektruma 2D FFT ya Wêneyekê",
        "desc_tr": "Seçili ilk görselin 2D Fourier log-güç spektrumunu ve RGB histogramını yan yana çizer.",
        "desc_en": "Plots the 2D Fourier log-power spectrum alongside the RGB histogram of the first image.",
        "desc_ku": "Spektruma 2D FFT û histograma RGB ya wêneya yekem li kêleka hev çêdike.",
        "code": """if current_file is None:
    print("Önce bir girdi görseli veya klasör seçin.")
else:
    bgr = suite.load(current_file)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    fshift = np.fft.fftshift(np.fft.fft2(gray))
    mag = np.log1p(np.abs(fshift))

    suite.show(bgr, title=f"Kaynak: {current_file.name}")

    if plt is not None:
        fig, axes = plt.subplots(1, 2, figsize=(9, 3.8))
        axes[0].imshow(mag, cmap="inferno")
        axes[0].set_title("2D FFT Log-Güç Spektrumu")
        axes[0].axis("off")

        for ch_idx, col in enumerate(("b", "g", "r")):
            hist = cv2.calcHist([bgr], [ch_idx], None, [256], [0, 256])
            axes[1].plot(hist, color=col, linewidth=1.2)
        axes[1].set_title("RGB Histogram")
        axes[1].set_xlim(0, 255)
        suite.show(fig, title=f"Spektrum & Histogram — {current_file.name}")
        plt.close(fig)

    stats = suite.analyze(bgr, ["luminance", "rms_contrast", "sf_slope", "entropy"])
    suite.show_table([{"file": current_file.name, **stats}], title="Ölçümler")
""",
    },
    {
        "id": "tpl_phase_scrambling",
        "category": "perception",
        "tags": ["phase-scramble", "fft", "control-stimulus"],
        "title_tr": "Faz Karıştırma (Kontrol Uyaranı & FFT)",
        "title_en": "Phase Scrambling (Control Stimuli & FFT)",
        "title_ku": "Tevlihevkirina Fazê (Kontrol & FFT)",
        "desc_tr": "Düşük düzey spektrumu koruyarak farklı koherans seviyelerinde fazı karıştırılmış kontrol uyaranları üretir ve FFT eşleşmesini grafikle doğrular.",
        "desc_en": "Generates Fourier phase-scrambled control stimuli across coherence levels while preserving the amplitude spectrum and verifying radial FFT match.",
        "desc_ku": "Bi parastina spektruma FFT re stimulûsên kontrolê yên bi fazên tevlihev çêdike û hevberkirinê piştrast dike.",
        "code": """# ---------------------------------------------------------------------------
# 1) FAZ KARIŞTIRMA (FOURIER PHASE SCRAMBLING) — KONTROL UYARANI ÜRETECİ
# Amaç: Nesne/yüz algısı ve EEG/fMRI deneylerinde görselin düşük düzey
#       uzamsal frekans enerjisini (amplitude spectrum) sabit tutarken
#       anlamsal yapıyı (faz bilgisini) kontrollü biçimde bozmak.
# Parametreler (JSON Params ile değiştirilebilir):
#   {"coherences": [1.0, 0.6, 0.3, 0.0], "seed": 42}
# ---------------------------------------------------------------------------
coherences = params.get("coherences", [1.0, 0.6, 0.3, 0.0])
seed = int(params.get("seed", 42))
rng = np.random.default_rng(seed)

def radial_spectrum(gray_f32):
    # 2B FFT genlik spektrumunu radyal (uzamsal frekans) 1B profile indirger
    fshift = np.fft.fftshift(np.fft.fft2(gray_f32))
    amp = np.abs(fshift)
    h, w = amp.shape
    cy, cx = h // 2, w // 2
    yy, xx = np.ogrid[:h, :w]
    r = np.hypot(yy - cy, xx - cx).astype(np.int32)
    max_r = min(cy, cx)
    mask = r < max_r
    sums = np.bincount(r[mask].ravel(), weights=amp[mask].ravel(), minlength=max_r)
    cnts = np.maximum(1, np.bincount(r[mask].ravel(), minlength=max_r))
    return sums / cnts

def make_hermitian_random_phase(h, w, generator):
    # Ters FFT'nin reel çıkması için faz matrisinde eşlenik simetri şarttır
    noise = generator.normal(size=(h, w))
    return np.angle(np.fft.fft2(noise))

def scramble_phase_rgb(bgr_u8, coherence, rand_phase):
    # Tüm RGB kanallarına AYNI faz kayması uygulanır -> yapay renk lekeleri oluşmaz
    rgb = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    out = np.empty_like(rgb)
    for c in range(3):
        fft = np.fft.fft2(rgb[:, :, c])
        amp = np.abs(fft)
        orig_phase = np.angle(fft)
        # Dairesel (vektörel) faz harmanlama: koherans 1=orijinal, 0=tamamen karışık
        z = coherence * np.exp(1j * orig_phase) + (1.0 - coherence) * np.exp(1j * rand_phase)
        mixed_phase = np.angle(z)
        rec = np.real(np.fft.ifft2(amp * np.exp(1j * mixed_phase)))
        out[:, :, c] = np.clip(rec, 0.0, 1.0)
    return cv2.cvtColor((out * 255.0).astype(np.uint8), cv2.COLOR_RGB2BGR)

def basic_stats(bgr_u8):
    lab = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2Lab).astype(np.float32)
    l_star = float(np.mean(lab[:, :, 0]) * (100.0 / 255.0))
    gray = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    return l_star, float(np.std(gray))

if current_file is None:
    print("Önce bir girdi görseli veya klasör seçin.")
else:
    src_bgr = suite.load(current_file)
    h, w = src_bgr.shape[:2]
    rand_phase = make_hermitian_random_phase(h, w, rng)
    ref_gray = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    ref_spec = radial_spectrum(ref_gray)

    rows = []
    strip_imgs = []
    spectra = {}
    for idx, coh in enumerate(coherences):
        coh = float(np.clip(coh, 0.0, 1.0))
        scr = src_bgr.copy() if coh >= 0.999 else scramble_phase_rgb(src_bgr, coh, rand_phase)
        out_name = f"{current_file.stem}_coh_{int(round(coh * 100)):03d}.png"
        suite.save(scr, out_name)

        scr_gray = cv2.cvtColor(scr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        scr_spec = radial_spectrum(scr_gray)
        # Orijinal ve kontrol uyaranı arasındaki spektral korelasyon (1.000 ideal)
        r_corr = float(np.corrcoef(ref_spec[1:], scr_spec[1:])[0, 1]) if len(ref_spec) > 2 else 1.0
        l_star, rms = basic_stats(scr)
        rows.append({
            "file": out_name,
            "coherence": round(coh, 2),
            "mean_L_star": round(l_star, 2),
            "rms_contrast": round(rms, 4),
            "fft_corr_r": round(r_corr, 4),
        })
        strip_imgs.append((coh, cv2.cvtColor(scr, cv2.COLOR_BGR2RGB)))
        spectra[coh] = scr_spec
        suite.progress(idx + 1, len(coherences), f"Koherans {coh:.2f}")

    df = pd.DataFrame(rows)
    suite.save_table(df, "phase_scramble_validation.csv")
    print(f"{len(df)} kontrol uyaranı üretildi -> {output_dir}")

    if plt is not None:
        n = len(strip_imgs)
        fig = plt.figure(figsize=(max(8, n * 2.6), 5.6))
        gs = fig.add_gridspec(2, n, height_ratios=[1.2, 1.0], hspace=0.35, wspace=0.12)
        for i, (coh, rgb_im) in enumerate(strip_imgs):
            ax = fig.add_subplot(gs[0, i])
            ax.imshow(rgb_im)
            ax.set_title(f"Koherans: {coh:.2f}", fontsize=10)
            ax.axis("off")

        ax_sp = fig.add_subplot(gs[1, :])
        freqs = np.arange(1, len(ref_spec))
        for coh, sp in spectra.items():
            ax_sp.plot(freqs, np.log10(sp[1:] + 1e-6), linewidth=1.6, alpha=0.85, label=f"coh={coh:.2f}")
        ax_sp.set_xscale("log")
        ax_sp.set_title("Radyal 1B Genlik Spektrumu Doğrulaması (Eğriler örtüşmeli)")
        ax_sp.set_xlabel("Uzamsal Frekans (döngü / görsel)")
        ax_sp.set_ylabel("log10(Genlik)")
        ax_sp.legend(ncol=min(4, len(spectra)), fontsize=8.5)
        ax_sp.grid(True, alpha=0.25)
        suite.show(fig, title=f"Faz Karıştırma & FFT — {current_file.name}")
        plt.close(fig)
""",
    },
    {
        "id": "tpl_visual_clutter",
        "category": "attention",
        "tags": ["clutter", "attention", "heatmap"],
        "title_tr": "Görsel Kalabalıklaşma (Feature Congestion)",
        "title_en": "Visual Clutter (Feature Congestion)",
        "title_ku": "Qerebalixiya Dîtbarî (Feature Congestion)",
        "desc_tr": "Rosenholtz yaklaşımına benzer çok ölçekli parlaklık, renk ve yönelim yerel varyansını ölçer; ısı haritası ve karşılaştırmalı grafik üretir.",
        "desc_en": "Estimates multi-scale luminance, chromatic, and orientation clutter inspired by Rosenholtz et al., exporting heatmaps, charts, and CSV metrics.",
        "desc_ku": "Qerebalixiya ronahî, reng û arasteyê dipîve; nexşeya germahiyê, grafîk û tabloya CSV çêdike.",
        "code": """# ---------------------------------------------------------------------------
# 2) GÖRSEL KALABALIKLAŞMA (VISUAL CLUTTER / FEATURE CONGESTION)
# Amaç: Görsel arama (visual search) ve dikkat deneylerinde arka planın
#       dikkat dağıtıcı karmaşıklığını çok ölçekli renk, parlaklık ve
#       yönelim yerel varyansıyla nicelleştirmek (Rosenholtz et al. esinli).
# Parametreler (JSON Params ile değiştirilebilir):
#   {"scales": [3, 7, 15]}
# ---------------------------------------------------------------------------
scales = [int(s) for s in params.get("scales", [3, 7, 15])]

def local_std(channel, sigma):
    # Gaussian pencereli yerel standart sapma: E[X^2] - E[X]^2
    mu = cv2.GaussianBlur(channel, (0, 0), sigmaX=sigma)
    mu2 = cv2.GaussianBlur(channel * channel, (0, 0), sigmaX=sigma)
    return np.sqrt(np.maximum(0.0, mu2 - mu * mu))

def compute_clutter_map(bgr_u8):
    # CIE Lab renk uzayı algısal olarak daha dengelidir (L*, a*, b*)
    lab = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2Lab).astype(np.float32) / 255.0
    L, a, b = lab[:, :, 0], lab[:, :, 1], lab[:, :, 2]
    # Sobel ile yatay/dikey kenar enerjisi -> yönelim kanalı
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
    ori_mag = np.hypot(gx, gy)
    ori_cos = np.cos(2.0 * np.arctan2(gy, gx)) * ori_mag
    ori_sin = np.sin(2.0 * np.arctan2(gy, gx)) * ori_mag

    lum_maps, col_maps, ori_maps = [], [], []
    for sig in scales:
        lum_maps.append(local_std(L, sig))
        col_maps.append(np.hypot(local_std(a, sig), local_std(b, sig)))
        ori_maps.append(np.hypot(local_std(ori_cos, sig), local_std(ori_sin, sig)))

    lum_m = np.mean(lum_maps, axis=0)
    col_m = np.mean(col_maps, axis=0)
    ori_m = np.mean(ori_maps, axis=0)
    # Bileşik Feature Congestion haritası (normalize ağırlıklı birleşim)
    total = (lum_m / 0.25) + (col_m / 0.12) + (ori_m / 0.65)
    return total, lum_m, col_m, ori_m

if not files:
    print("Önce bir girdi görseli veya klasör seçin.")
else:
    rows = []
    best_score = -1.0
    best_payload = None
    for idx, path in enumerate(files):
        bgr = suite.load(path)
        cmap, lum_m, col_m, ori_m = compute_clutter_map(bgr)
        score = float(np.mean(cmap))
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        rows.append({
            "file": path.name,
            "clutter_total": round(score, 4),
            "clutter_lum": round(float(np.mean(lum_m)), 4),
            "clutter_color": round(float(np.mean(col_m)), 4),
            "clutter_orient": round(float(np.mean(ori_m)), 4),
            "rms_contrast": round(float(np.std(gray)), 4),
        })
        if score > best_score:
            best_score = score
            best_payload = (path.name, bgr, cmap)
        suite.progress(idx + 1, len(files), path.name)

    df = pd.DataFrame(rows).sort_values("clutter_total", ascending=False).reset_index(drop=True)
    suite.save_table(df, "visual_clutter_metrics.csv")
    print(f"{len(df)} görsel puanlandı. En kalabalık: {df.iloc[0]['file']} ({df.iloc[0]['clutter_total']:.3f})")

    if best_payload is not None:
        b_name, b_bgr, b_map = best_payload
        norm_m = np.clip((b_map - b_map.min()) / (b_map.max() - b_map.min() + 1e-6), 0.0, 1.0)
        heat = cv2.applyColorMap((norm_m * 255.0).astype(np.uint8), cv2.COLORMAP_TURBO)
        overlay = cv2.addWeighted(b_bgr, 0.45, heat, 0.55, 0)
        suite.save(overlay, f"clutter_heatmap_{Path(b_name).stem}.png")
        suite.show(overlay, title=f"En Yüksek Kalabalıklaşma: {b_name}")

    if plt is not None:
        fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.8))
        top_df = df.head(12).iloc[::-1]
        axes[0].barh(top_df["file"], top_df["clutter_total"], color="#F97316", edgecolor="#0D0F12")
        axes[0].set_title("Feature Congestion Sıralaması")
        axes[0].set_xlabel("Ortalama Clutter Skoru")
        axes[0].grid(True, axis="x", alpha=0.25)

        axes[1].scatter(df["rms_contrast"], df["clutter_total"], s=55, color="#38BDF8", edgecolor="#0D0F12")
        axes[1].set_title("Clutter vs. RMS Kontrast")
        axes[1].set_xlabel("RMS Kontrast")
        axes[1].set_ylabel("Clutter Skoru")
        axes[1].grid(True, alpha=0.25)
        fig.tight_layout()
        suite.show(fig, title="Görsel Kalabalıklaşma Analiz Grafiği")
        plt.close(fig)
""",
    },
    {
        "id": "tpl_foveal_acuity",
        "category": "perception",
        "tags": ["fovea", "eccentricity", "peripheral"],
        "title_tr": "Foveal–Periferal Görüş & Eksantriklik",
        "title_en": "Foveal–Peripheral Acuity & Eccentricity",
        "title_ku": "Dîtina Foveal–Perîferal & Eksantrîkî",
        "desc_tr": "Fiksasyon noktasından uzaklaştıkça görme keskinliğinin düşüşünü simüle eder; 4 retinal halka (Fovea → Periferi) için detay kaybını tablolar ve çizer.",
        "desc_en": "Simulates eccentricity-dependent visual acuity falloff from fixation and quantifies high-frequency detail loss across 4 retinal rings.",
        "desc_ku": "Kêmbûna tûjiya dîtinê ya ji xala fîksasyonê simûle dike û di 4 xelekên retînayî de windabûna detayê dipîve.",
        "code": """# ---------------------------------------------------------------------------
# 3) FOVEAL–PERİFERAL GÖRÜŞ SİMÜLASYONU & EKSANTRİKLİK ANALİZİ
# Amaç: Katılımcı bir fiksasyon noktasına bakarken periferal görselin
#       nasıl bulanıklaştığını göstermek ve 4 retinal halka için yerel
#       kontrast/detay kaybını nicel olarak raporlamak.
# Parametreler (JSON Params ile değiştirilebilir):
#   {"ppd": 35.0, "fix_x": 0.5, "fix_y": 0.5, "blur_gain": 0.7}
# ---------------------------------------------------------------------------
ppd = float(params.get("ppd", 35.0))
fix_x_frac = float(params.get("fix_x", 0.5))
fix_y_frac = float(params.get("fix_y", 0.5))
blur_gain = float(params.get("blur_gain", 0.7))

if current_file is None:
    print("Önce bir girdi görseli veya klasör seçin.")
else:
    bgr = suite.load(current_file)
    h, w = bgr.shape[:2]
    fx = int(np.clip(fix_x_frac * w, 0, w - 1))
    fy = int(np.clip(fix_y_frac * h, 0, h - 1))

    # Her pikselin fiksasyon noktasına uzaklığı (görsel derece cinsinden)
    yy, xx = np.ogrid[:h, :w]
    ecc_deg = np.hypot(xx - fx, yy - fy).astype(np.float32) / max(1.0, ppd)
    max_ecc = float(np.max(ecc_deg)) + 1e-6

    # Çok ölçekli Gaussian piramit harmanlama (hızlı ve pürüzsüz foveasyon)
    sigmas = [0.0, 1.5, 3.5, 7.0, 13.0]
    layers = [
        bgr.astype(np.float32) if s == 0.0 else cv2.GaussianBlur(bgr, (0, 0), sigmaX=s).astype(np.float32)
        for s in sigmas
    ]
    # Eksantriklik -> katman indeksi [0 .. len(sigmas)-1]
    t = np.clip((ecc_deg * blur_gain) / max(1.0, max_ecc * 0.55), 0.0, 1.0) * (len(layers) - 1)
    idx0 = np.floor(t).astype(np.int32)
    idx1 = np.minimum(idx0 + 1, len(layers) - 1)
    frac = (t - idx0)[..., None]

    fov_f = np.zeros_like(layers[0])
    for k in range(len(layers)):
        m0 = (idx0 == k)[..., None]
        m1 = (idx1 == k)[..., None]
        fov_f += layers[k] * np.where(m0, 1.0 - frac, 0.0)
        fov_f += layers[k] * np.where(m1, frac, 0.0)
    fov_bgr = np.clip(fov_f, 0, 255).astype(np.uint8)

    out_path = suite.save(fov_bgr, f"{current_file.stem}_foveated.png")
    suite.show(fov_bgr, title=f"Foveasyon Simülasyonu ({out_path.name})")

    # 4 retinal halka: yüksek frekans detay (Laplacian varyansı) ve RMS kontrast
    orig_g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    fov_g = cv2.cvtColor(fov_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    orig_lap = np.abs(cv2.Laplacian(orig_g, cv2.CV_32F))
    fov_lap = np.abs(cv2.Laplacian(fov_g, cv2.CV_32F))

    rings = [
        ("Fovea (0-2°)", 0.0, 2.0),
        ("Parafovea (2-5°)", 2.0, 5.0),
        ("Perifovea (5-8°)", 5.0, 8.0),
        ("Periferi (>8°)", 8.0, 999.0),
    ]
    rows = []
    for label, lo, hi in rings:
        mask = (ecc_deg >= lo) & (ecc_deg < hi)
        px_n = int(np.count_nonzero(mask))
        if px_n == 0:
            continue
        o_det = float(np.mean(orig_lap[mask]))
        f_det = float(np.mean(fov_lap[mask]))
        retained = (f_det / (o_det + 1e-6)) * 100.0
        rows.append({
            "ring": label,
            "pixels": px_n,
            "orig_detail": round(o_det, 5),
            "fov_detail": round(f_det, 5),
            "detail_retained_pct": round(retained, 1),
            "orig_rms": round(float(np.std(orig_g[mask])), 4),
            "fov_rms": round(float(np.std(fov_g[mask])), 4),
        })

    df = pd.DataFrame(rows)
    suite.save_table(df, "eccentricity_ring_analysis.csv")
    print(f"Fiksasyon: ({fx}, {fy}), PPD: {ppd}, Maks eksantriklik: {max_ecc:.1f}°")

    if plt is not None and not df.empty:
        fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.6))
        axes[0].imshow(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        axes[0].plot(fx, fy, "+", color="#F43F5E", markersize=14, markeredgewidth=2)
        axes[0].set_title("Orijinal + Fiksasyon (+)")
        axes[0].axis("off")

        axes[1].imshow(cv2.cvtColor(fov_bgr, cv2.COLOR_BGR2RGB))
        axes[1].set_title("Foveal–Periferal Çıktı")
        axes[1].axis("off")

        axes[2].plot(df["ring"], df["detail_retained_pct"], marker="o", linewidth=2, color="#2F81F7")
        axes[2].set_ylim(0, 110)
        axes[2].set_title("Korunan Detay (%)")
        axes[2].set_ylabel("% Yüksek Frekans")
        axes[2].tick_params(axis="x", rotation=20, labelsize=8)
        axes[2].grid(True, alpha=0.25)
        fig.tight_layout()
        suite.show(fig, title=f"Eksantriklik Analizi — {current_file.name}")
        plt.close(fig)
""",
    },
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scripts_file_path() -> Path:
    cfg_dir = Path(get_config_dir())
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / "python_scripts.json"


def _read_all_scripts() -> list[dict[str, Any]]:
    path = _scripts_file_path()
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return [item for item in raw if isinstance(item, dict)]
    except Exception:
        pass
    return []


def _write_all_scripts(items: list[dict[str, Any]]) -> None:
    path = _scripts_file_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def list_saved_scripts(owner: str | None = None) -> list[dict[str, Any]]:
    with _LIBRARY_LOCK:
        items = _read_all_scripts()
        if owner:
            filtered = [x for x in items if str(x.get("owner") or "") in ("", owner)]
            filtered.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
            return filtered
        items.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
        return items


def upsert_saved_script(payload: dict[str, Any], *, owner: str) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    code = str(payload.get("code") or "")
    if not name:
        raise ValueError("Script name is required.")
    if not code.strip():
        raise ValueError("Script code cannot be empty.")

    raw_tags = payload.get("tags")
    if isinstance(raw_tags, list):
        tags = [str(t).strip() for t in raw_tags if str(t).strip()][:12]
    elif isinstance(raw_tags, str):
        tags = [t.strip() for t in raw_tags.split(",") if t.strip()][:12]
    else:
        tags = []

    category = str(payload.get("category") or "custom").strip()[:40] or "custom"
    description = str(payload.get("description") or "").strip()[:400]
    script_id = str(payload.get("id") or "").strip()
    now = _utc_now_iso()

    with _LIBRARY_LOCK:
        items = _read_all_scripts()
        existing_idx = next(
            (i for i, x in enumerate(items) if script_id and str(x.get("id") or "") == script_id),
            None,
        )
        if existing_idx is not None:
            record = dict(items[existing_idx])
            record.update(
                {
                    "name": name[:120],
                    "description": description,
                    "category": category,
                    "tags": tags,
                    "code": code,
                    "owner": record.get("owner") or owner,
                    "updated_at": now,
                }
            )
            items[existing_idx] = record
        else:
            record = {
                "id": uuid.uuid4().hex[:12],
                "name": name[:120],
                "description": description,
                "category": category,
                "tags": tags,
                "code": code,
                "owner": owner,
                "created_at": now,
                "updated_at": now,
            }
            items.insert(0, record)
        _write_all_scripts(items)
        return record


def delete_saved_script(script_id: str) -> bool:
    clean_id = str(script_id or "").strip()
    if not clean_id:
        return False
    with _LIBRARY_LOCK:
        items = _read_all_scripts()
        new_items = [x for x in items if str(x.get("id") or "") != clean_id]
        if len(new_items) == len(items):
            return False
        _write_all_scripts(new_items)
        return True


def _probe_python_packages() -> dict[str, str]:
    pkgs: dict[str, str] = {}
    for mod_name in ("numpy", "cv2", "PIL", "pandas", "scipy", "matplotlib", "torch"):
        try:
            mod = __import__(mod_name)
            pkgs[mod_name] = str(getattr(mod, "__version__", "installed"))
        except Exception:
            pkgs[mod_name] = "missing"
    return pkgs


def get_python_lab_status(*, enabled: bool) -> dict[str, Any]:
    return {
        "enabled": bool(enabled),
        "python_version": sys.version.split()[0],
        "packages": _probe_python_packages(),
    }


def _kill_process(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=2.5)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=2.5)
        except Exception:
            pass


def run_python_lab_job(jobs: JobManager, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Execute a Python Lab script inside an isolated child process with live streaming."""
    t0 = time.monotonic()
    timeout_sec = max(10, min(3600, int(payload.get("timeout_sec", 300) or 300)))
    output_dir = str(payload.get("output_dir") or "").strip()
    if not output_dir:
        output_dir = str(Path(tempfile.gettempdir()) / f"yerb_py_lab_{job_id[:8]}")

    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    images: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []
    saved_files: list[str] = []
    last_progress = 0.05
    last_message = "Running Python script..."
    exit_code: int | None = None

    def _consume_events(event_path: Path, offset: int) -> int:
        nonlocal last_progress, last_message, exit_code
        if not event_path.is_file():
            return offset
        changed = False
        with open(event_path, "r", encoding="utf-8", errors="replace") as fp:
            fp.seek(offset)
            while True:
                line = fp.readline()
                if not line:
                    break
                if not line.endswith("\n"):
                    # Partial write; retry on next poll
                    break
                offset += len(line.encode("utf-8"))
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                etype = ev.get("type")
                data = ev.get("data")
                if etype == "stdout":
                    stdout_parts.append(str(data))
                    changed = True
                elif etype == "stderr":
                    stderr_parts.append(str(data))
                    changed = True
                elif etype == "progress" and isinstance(data, dict):
                    last_progress = max(0.0, min(0.99, float(data.get("progress", last_progress))))
                    msg = str(data.get("message") or "").strip()
                    if msg:
                        last_message = msg
                    changed = True
                elif etype == "image" and isinstance(data, dict):
                    images.append(data)
                    changed = True
                elif etype == "table" and isinstance(data, dict):
                    tables.append(data)
                    changed = True
                elif etype == "summary" and isinstance(data, dict):
                    exit_code = int(data.get("exit_code", 0))
                    sf = data.get("saved_files")
                    if isinstance(sf, list):
                        saved_files.extend(str(x) for x in sf)
                    changed = True

        if changed:
            jobs.update_progress(
                job_id,
                last_progress,
                message=last_message,
                extra_result={
                    "stdout": "".join(stdout_parts),
                    "stderr": "".join(stderr_parts),
                    "images": images,
                    "tables": tables,
                    "saved_files": saved_files,
                    "output_dir": output_dir,
                },
            )
        return offset

    with tempfile.TemporaryDirectory(prefix="yerb_py_lab_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        spec_path = tmp_path / "spec.json"
        event_path = tmp_path / "events.jsonl"
        event_path.write_text("", encoding="utf-8")
        spec_data = {
            "code": str(payload.get("code") or ""),
            "input_dir": str(payload.get("input_dir") or ""),
            "single_file": str(payload.get("single_file") or ""),
            "output_dir": output_dir,
            "params": payload.get("params") if isinstance(payload.get("params"), dict) else {},
            "event_file": str(event_path),
        }
        spec_path.write_text(json.dumps(spec_data, ensure_ascii=False), encoding="utf-8")

        jobs.update_progress(job_id, 0.02, message="Starting isolated Python process...")
        proc = subprocess.Popen(
            [sys.executable, "-m", "backend_api.python_lab_worker", str(spec_path)],
            cwd=str(_REPO_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        offset = 0
        cancelled = False
        timed_out = False

        try:
            while proc.poll() is None:
                offset = _consume_events(event_path, offset)
                if jobs.is_cancelled(job_id):
                    cancelled = True
                    _kill_process(proc)
                    break
                if (time.monotonic() - t0) >= timeout_sec:
                    timed_out = True
                    _kill_process(proc)
                    break
                time.sleep(0.08)
            # Final flush of any remaining events
            offset = _consume_events(event_path, offset)
        finally:
            if proc.poll() is None:
                _kill_process(proc)

    duration_ms = int(round((time.monotonic() - t0) * 1000.0))
    rc = proc.returncode if exit_code is None else exit_code
    final_result = {
        "stdout": "".join(stdout_parts),
        "stderr": "".join(stderr_parts),
        "images": images,
        "tables": tables,
        "saved_files": saved_files,
        "exit_code": rc,
        "duration_ms": duration_ms,
        "output_dir": output_dir,
    }

    if cancelled:
        jobs.finish_job(
            job_id,
            status="cancelled",
            result=final_result,
            message="Python script cancelled",
        )
    elif timed_out:
        err = f"Script timed out after {timeout_sec}s"
        final_result["stderr"] = (final_result["stderr"] + "\n" + err).strip()
        jobs.finish_job(
            job_id,
            status="failed",
            result=final_result,
            error=err,
            message=err,
        )
    elif rc != 0:
        err_tail = (final_result["stderr"].strip().splitlines() or [f"Exit code {rc}"])[-1]
        jobs.finish_job(
            job_id,
            status="failed",
            result=final_result,
            error=err_tail,
            message=f"Script failed: {err_tail}",
        )
    else:
        jobs.finish_job(
            job_id,
            status="completed",
            result=final_result,
            message=f"Completed in {duration_ms} ms ({len(images)} figure(s), {len(tables)} table(s))",
        )
    return final_result
