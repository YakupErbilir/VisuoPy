"""
VisuoPy - Yapılandırma Yöneticisi ve Dosya İşlemleri

``json_safe_deep`` / ``preset_params_to_json_safe`` burada **re-export** edilir
(``from utils.json_safe import …`` ile aynı nesneler). Yalnızca serileştirme
yardımcısı gerekiyorsa doğrudan ``utils.json_safe`` kullanın.
"""
import sys
import os
import json
import hmac
import hashlib
import secrets
import uuid
from datetime import datetime
from pathlib import Path

from utils.json_safe import json_safe_deep, preset_params_to_json_safe

# ─────────────────────────────────────────────────────────────────────────────
# FILE MANAGEMENT
# ─────────────────────────────────────────────────────────────────────────────

def get_resource_path(relative_path: str) -> str:
    """
    PyInstaller EXE veya normal Python ortamında kaynak dosyalarının
    doğru yolunu döndürür.
    """
    if hasattr(sys, '_MEIPASS'):
        bundled_path = os.path.join(sys._MEIPASS, relative_path)
        if os.path.exists(bundled_path):
            return bundled_path
    
    base_path = os.path.dirname(os.path.abspath(__file__))
    local_path = os.path.join(base_path, '..', relative_path)
    if os.path.exists(local_path):
        return local_path
    
    cwd_path = os.path.join(os.getcwd(), relative_path)
    return cwd_path

def get_user_data_dir() -> str:
    r"""
    Kullanıcı verilerinin saklanacağı yazılabilir dizini döndürür.
    Windows: %LOCALAPPDATA%\VisuoPy
    """
    app_data = os.environ.get('LOCALAPPDATA') or os.environ.get('APPDATA')
    if app_data:
        user_dir = os.path.join(app_data, 'VisuoPy')
    else:
        # Fallback: kullanıcı dizini altında .visuopy klasörü
        user_home = os.path.expanduser('~')
        user_dir = os.path.join(user_home, '.visuopy')
    
    os.makedirs(user_dir, exist_ok=True)
    return user_dir

def get_config_dir() -> str:
    r"""
    Config dosyalarının saklanacağı dizini döndürür.
    Yapı: %LOCALAPPDATA%\VisuoPy\config
    """
    config_dir = os.path.join(get_user_data_dir(), 'config')
    os.makedirs(config_dir, exist_ok=True)
    return config_dir

def get_logs_dir() -> str:
    r"""
    Log dosyalarının saklanacağı dizini döndürür.
    Yapı: %LOCALAPPDATA%\VisuoPy\logs
    """
    logs_dir = os.path.join(get_user_data_dir(), 'logs')
    os.makedirs(logs_dir, exist_ok=True)
    return logs_dir

def get_profiles_dir() -> str:
    r"""
    Profil dosyalarının saklanacağı dizini döndürür.
    Yapı: %LOCALAPPDATA%\VisuoPy\profiles
    """
    profiles_dir = os.path.join(get_user_data_dir(), 'profiles')
    os.makedirs(profiles_dir, exist_ok=True)
    return profiles_dir

def get_scenarios_dir() -> str:
    r"""
    Senaryo dosyalarının saklanacağı dizini döndürür.
    Yapı: %LOCALAPPDATA%\VisuoPy\scenarios
    """
    scenarios_dir = os.path.join(get_user_data_dir(), 'scenarios')
    os.makedirs(scenarios_dir, exist_ok=True)
    return scenarios_dir

# Profil birleştirmede liste alanları: skalerlerde olduğu gibi çakışmada RAM (dst) öncelikli,
# diskten yalnızca **yeni** öğeler eklenir.
PROFILE_MERGE_LIST_KEYS = frozenset({"notes", "saved_scenarios"})

def _profile_item_dedup_key(item) -> str:
    """Liste birleştirmede öğe eşsizliği (JSON-serialize edilebilir yapılar için)."""
    try:
        return json.dumps(item, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        return repr(item)

def merge_profile_list_field(key: str, dst_list: list, src_list: list) -> bool:
    """
    ``notes`` / ``saved_scenarios`` için disk (``src_list``) → bellek (``dst_list``) birleşimi.

    - **saved_scenarios:** ``name`` doluysa ada göre; dst'te aynı isim varsa o kayıt korunur,
      yeni isimler eklenir. ``name`` yoksa (``None``) veya eksikse öğe, ``notes`` gibi
      tam içerik eşsizliğiyle eklenir (``dst`` ile aynı serileştirme zaten varsa atlanır).
    - **notes:** tam öğe eşitliği (JSON anahtar sırasından bağımsız); dst'te olmayanlar eklenir.
    """
    if not isinstance(dst_list, list) or not isinstance(src_list, list):
        return False
    changed = False
    if key == "saved_scenarios":
        seen_full = {
            _profile_item_dedup_key(s) for s in dst_list if isinstance(s, dict)
        }
        names_in_dst = {
            s.get("name")
            for s in dst_list
            if isinstance(s, dict) and s.get("name") is not None
        }
        for item in src_list:
            if not isinstance(item, dict):
                continue
            n = item.get("name")
            if n is not None:
                if n in names_in_dst:
                    continue
                dk = _profile_item_dedup_key(item)
                if dk in seen_full:
                    continue
                dst_list.append(item)
                names_in_dst.add(n)
                seen_full.add(dk)
                changed = True
            else:
                dk = _profile_item_dedup_key(item)
                if dk in seen_full:
                    continue
                dst_list.append(item)
                seen_full.add(dk)
                changed = True
        return changed
    if key == "notes":
        seen = {_profile_item_dedup_key(x) for x in dst_list}
        for item in src_list:
            dk = _profile_item_dedup_key(item)
            if dk in seen:
                continue
            dst_list.append(item)
            seen.add(dk)
            changed = True
        return changed
    return False

def merge_missing_profile_fields(dst: dict, src: dict) -> bool:
    """
    ``src`` içinden ``dst``'ye yalnızca **henüz olmayan** anahtarları ekler (özyinelemeli).
    Aynı anahtar her iki tarafta da varsa mevcut ``dst`` değeri korunur; iç içe ``dict``
    için eksik alt anahtarlar ``src``'den tamamlanır.

    ``notes`` ve ``saved_scenarios`` için her iki tarafta da ``list`` varsa, yukarıdaki
    skaler kuralına ek olarak diskten **yalnızca yeni** liste öğeleri eklenir (çakışan
    senaryo adı / aynı not içeriği korunur).
    """
    if not isinstance(dst, dict) or not isinstance(src, dict):
        return False
    changed = False
    for k, v in src.items():
        if k not in dst:
            dst[k] = v
            changed = True
        elif (
            k in PROFILE_MERGE_LIST_KEYS
            and isinstance(dst.get(k), list)
            and isinstance(v, list)
        ):
            if merge_profile_list_field(k, dst[k], v):
                changed = True
        elif isinstance(dst.get(k), dict) and isinstance(v, dict):
            if merge_missing_profile_fields(dst[k], v):
                changed = True
    return changed

def scenario_profile_stub(scenario_data: dict, owner: str) -> dict:
    """
    ``users[user].saved_scenarios`` içinde saklanacak senaryo **özeti**.
    Adımlar ve ağır alanlar yalnızca ``scenarios/<safe_name>.json`` dosyasında tutulur;
    böylece ``app_config.json`` / profil JSON şişmesi azalır.
    """
    steps = scenario_data.get("steps", [])
    n_steps = len(steps) if isinstance(steps, list) else 0
    return {
        "name": scenario_data.get("name", "unnamed"),
        "created_at": scenario_data.get("created_at"),
        "updated_at": scenario_data.get("updated_at"),
        "step_count": int(scenario_data.get("step_count", n_steps)),
        "in_dir": scenario_data.get("in_dir", ""),
        "out_dir": scenario_data.get("out_dir", ""),
        "owner": scenario_data.get("owner", owner),
    }

def upsert_saved_scenario_stub_in_users(users: dict, owner: str, scenario_data: dict) -> bool:
    """
    ``users[owner]['saved_scenarios']`` listesine ``scenario_profile_stub`` ekler veya
    aynı ``name`` varsa günceller. ``owner`` ``users`` içinde yoksa ``False`` döner.
    """
    if owner not in users or not isinstance(users.get(owner), dict):
        return False
    u = users[owner]
    if "saved_scenarios" not in u or not isinstance(u.get("saved_scenarios"), list):
        u["saved_scenarios"] = []
    scenarios = u["saved_scenarios"]
    name = scenario_data.get("name", "unnamed")
    stub = scenario_profile_stub(scenario_data, owner)
    existing = next(
        (i for i, s in enumerate(scenarios) if isinstance(s, dict) and s.get("name") == name),
        None,
    )
    if existing is not None:
        scenarios[existing] = stub
    else:
        scenarios.append(stub)
    return True

def migrate_users_saved_scenarios_to_stubs(users: dict) -> bool:
    """
    Eski biçimde ``saved_scenarios`` içinde ``steps`` taşıyan kayıtları
    ``scenario_profile_stub`` ile değiştirir (tek seferlik şişkinlik azaltma).
    Zaten özet olan öğelere dokunmaz. Değişiklik olduysa ``True``.
    """
    if not isinstance(users, dict):
        return False
    changed = False
    for owner, profile in users.items():
        if not isinstance(profile, dict):
            continue
        ss = profile.get("saved_scenarios")
        if not isinstance(ss, list):
            continue
        new_ss: list = []
        row_changed = False
        for item in ss:
            if isinstance(item, dict) and "steps" in item:
                new_ss.append(scenario_profile_stub(item, str(owner)))
                row_changed = True
            else:
                new_ss.append(item)
        if row_changed:
            profile["saved_scenarios"] = new_ss
            changed = True
    return changed

def rewrite_existing_profile_json_files(profiles_dir: str | None, users: dict | None, save_profile) -> int:
    """
    ``profiles_dir`` altında ``<kullanıcı>.json`` dosyası varsa, içeriği
    bellekteki ``users[kullanıcı]`` ile günceller (migration sonrası disk senkronu).
    ``save_profile(name, data)`` çağrısı yapılır. Yazılan dosya sayısını döndürür.
    """
    if not profiles_dir or not os.path.isdir(profiles_dir):
        return 0
    if not isinstance(users, dict):
        return 0
    n = 0
    for key, pdata in users.items():
        if not isinstance(pdata, dict):
            continue
        path = os.path.join(profiles_dir, f"{key}.json")
        if os.path.isfile(path):
            save_profile(key, pdata)
            n += 1
    return n

def merge_profile_json_files_into_users(profiles_dir: str, users: dict) -> bool:
    """
    ``profiles_dir`` altındaki ``*.json`` dosyalarını ``users`` ile birleştirir
    (dosya adı kökü = kullanıcı anahtarı).

    - Kullanıcı anahtarı yoksa: profil JSON tamamen eklenir.
    - Varsa: diskte olup ``users`` kaydında eksik olan alanlar **tamamlanır**;
      çakışan alanlarda ``users`` içindeki değerler önceliklidir; ``notes`` /
      ``saved_scenarios`` listelerinde yeni öğeler diskten **eklenir** (bkz.
      ``merge_profile_list_field``).
    """
    if not profiles_dir or not os.path.isdir(profiles_dir):
        return False
    if not isinstance(users, dict):
        return False
    changed = False
    for fn in sorted(os.listdir(profiles_dir)):
        if not fn.endswith(".json"):
            continue
        path = os.path.join(profiles_dir, fn)
        stem = fn[:-5]
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeError) as e:
            print(f"[WARN] Profil okunamadı {path}: {e}")
            continue
        if not isinstance(data, dict):
            continue
        key = stem
        if key not in users:
            users[key] = data
            changed = True
            continue
        existing = users[key]
        if isinstance(existing, dict) and merge_missing_profile_fields(existing, data):
            changed = True
    return changed

def init_directories():
    """
    Tüm gerekli dizinleri oluşturur ve varsayılan dosyaları hazırlar.
    """
    # Ana dizinleri oluştur
    user_dir = get_user_data_dir()
    config_dir = get_config_dir()
    profiles_dir = get_profiles_dir()
    scenarios_dir = get_scenarios_dir()
    
    # Log dosyası yolu
    log_path = os.path.join(user_dir, 'visuopy_debug.log')
    
    # Ana config dosyası
    config_file = os.path.join(config_dir, 'visuopy_config.json')
    
    if not os.path.exists(config_file):
        default_config = {
            "version": "3.0",
            "active_user": "Varsayilan",
            "settings": {
                "startup_panel": "home",
                "theme": "dark",
                "language": "tr",
                "step_delay": 0.5,
                "stop_on_error": False,
                "log_level": "info",
                "excel_sheet_name": "Image Properties"
            }
        }
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[WARN] Config dosyası oluşturulamadı: {e}")
    
    # Varsayılan profil - teknik ID "default" kullan (çeviri bağımsız)
    default_profile_file = os.path.join(profiles_dir, 'default.json')
    if not os.path.exists(default_profile_file):
        default_profile = {
            "name": "default",
            "display_name": "Default User",
            "description": "Automatically created main workspace.",
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "color": "#6366F1",
            "presets": {
                "hash_finder": {},
                "analyzer": {},
                "ai_classification": {},
                "image_quality_enhancer": {},
                "smart_studio": {},
                "renamer": {},
                "resizer": {},
                "editor": {}
            },
            "saved_scenarios": [],
            "notes": []
        }
        try:
            with open(default_profile_file, 'w', encoding='utf-8') as f:
                json.dump(default_profile, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[WARN] Varsayılan profil oluşturulamadı: {e}")
    
    return config_file, log_path

def ensure_user_files():
    """
    Kullanıcı veri dizininde gerekli dosyaları kontrol eder, yoksa oluşturur.
    """
    user_dir = get_user_data_dir()
    presets_path = os.path.join(user_dir, 'visuopy_presets.json')
    log_path = os.path.join(user_dir, 'visuopy_debug.log')
    
    if not os.path.exists(presets_path):
        default_presets = {
            "profiles": {
                "default": {
                    "name": "default",
                    "display_name": "Default User",
                    "description": "Default profile",
                    "color": "#6366F1",
                    "presets": {
                        "hash_finder": {},
                        "analyzer": {},
                        "ai_classification": {},
                        "image_quality_enhancer": {},
                        "smart_studio": {},
                        "renamer": {},
                        "resizer": {},
                        "editor": {}
                    },
                    "saved_scenarios": [],
                    "notes": []
                }
            },
            "active_profile": "default",
            "settings": {
                "startup_panel": "home",
                "theme": "dark",
                "language": "tr",
                "step_delay": 0.5,
                "stop_on_error": False,
                "log_level": "info",
                "excel_sheet_name": "Image Properties"
            }
        }
        try:
            with open(presets_path, 'w', encoding='utf-8') as f:
                json.dump(default_presets, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[WARN] Ayar dosyası oluşturulamadı: {e}")
    
    return presets_path, log_path

def get_models_dir() -> str:
    """
    Model dosyalarının saklanacağı dizini döndürür.
    EXE'nin bulunduğu dizinde 'models' klasörü oluşturur.
    """
    if hasattr(sys, '_MEIPASS'):
        exe_dir = os.path.dirname(sys.executable)
    else:
        # __file__ utils/ içinde olduğu için, proje köküne çıkmak için iki kez dirname alınır
        exe_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if not exe_dir:
            exe_dir = os.getcwd()
    
    models_dir = os.path.join(exe_dir, 'models')
    
    if not os.path.exists(models_dir):
        try:
            os.makedirs(models_dir, exist_ok=True)
        except Exception as e:
            print(f"[WARN] Models klasörü oluşturulamadı: {e}")
    
    return models_dir

# Analyzer / IQE — Torch/HF vision (SigLIP 2, HSEmotion ONNX, PerceptCLIP, Florence-2, Grounding DINO, RT-DETRv2).
# ``VISUOPY_*_MODEL`` ortam değişkenleriyle override edilebilir.
DEFAULT_VISION_EMOTIC_HF = "sb-ai-lab/EmotiEffLib-enet-b0-8-va-mtl"
DEFAULT_VISION_PERCEPTCLIP_HF = "PerceptCLIP/PerceptCLIP_Emotions"
DEFAULT_VISION_SIGLIP_HF = "google/siglip2-base-patch16-224"
DEFAULT_VISION_FLORENCE2_HF = "florence-community/Florence-2-base"
DEFAULT_VISION_BLIP_HF = DEFAULT_VISION_FLORENCE2_HF
DEFAULT_VISION_GROUNDING_DINO_HF = "IDEA-Research/grounding-dino-tiny"
DEFAULT_VISION_DEPTH_ANYTHING_HF = "depth-anything/Depth-Anything-V2-Small-hf"
DEFAULT_VISION_DINOV2_HF = "facebook/dinov2-small"
DEFAULT_VISION_DEEPGAZE_HF = "matthias-k/DeepGaze"
DEFAULT_VISION_MEMORABILITY_HF = "PerceptCLIP/PerceptCLIP_Memorability"
DEFAULT_VISION_RTDETR_HF = "PekingU/rtdetr_v2_r50vd"
DEFAULT_VISION_IQE_AURASR_HF = "fal/AuraSR-v2"
# Public/default-fallback IQE repos for preload compatibility.
DEFAULT_VISION_IQE_PFTSR_HF = "Hoshino-Yumetsuki/PFT-SR-pretrained_models"
DEFAULT_VISION_IQE_RESTORMER_HF = "deepinv/Restormer"
DEFAULT_VISION_IQE_SCUNET_HF = "deepinv/scunet"
# IQE deblur alias (legacy fftformer key routes to Restormer deblur checkpoint).
DEFAULT_VISION_IQE_FFTFORMER_HF = "deepinv/Restormer"
DEFAULT_VISION_IQE_SWINIR_HF = "deepinv/swinir"
# Akıllı Stüdyo (Smart Studio): Arka plan kaldırma (BiRefNet / BiRefNet HR) & nesne silme (LaMa).
DEFAULT_VISION_STUDIO_BIREFNET_HF = "ZhengPeng7/BiRefNet"
DEFAULT_VISION_STUDIO_BIREFNET_HR_HF = "ZhengPeng7/BiRefNet_HR"
DEFAULT_VISION_STUDIO_RMBG_HF = "briaai/RMBG-1.4"
DEFAULT_VISION_STUDIO_INSPYRENET_HF = "plemeri/InSPyReNet"
DEFAULT_VISION_STUDIO_U2NET_HF = "flannel/u2net-onnx"
DEFAULT_VISION_STUDIO_LAMA_HF = "Carve/LaMa-ONNX"
DEFAULT_DETECTION_MODE = "quality"

def default_vision_emotic_hf_id() -> str:
    return os.environ.get("VISUOPY_EMOTIC_MODEL", "").strip() or DEFAULT_VISION_EMOTIC_HF

def default_vision_perceptclip_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_PERCEPTCLIP_MODEL", "").strip()
        or DEFAULT_VISION_PERCEPTCLIP_HF
    )

def default_vision_siglip_hf_id() -> str:
    return os.environ.get("VISUOPY_SIGLIP_MODEL", "").strip() or DEFAULT_VISION_SIGLIP_HF

def default_vision_florence2_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_FLORENCE2_MODEL", "").strip()
        or DEFAULT_VISION_FLORENCE2_HF
    )

def default_vision_blip_hf_id() -> str:
    return os.environ.get("VISUOPY_BLIP_MODEL", "").strip() or default_vision_florence2_hf_id()

def default_vision_grounding_dino_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_GROUNDING_DINO_MODEL", "").strip()
        or DEFAULT_VISION_GROUNDING_DINO_HF
    )

def default_vision_depth_anything_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_DEPTH_ANYTHING_MODEL", "").strip()
        or DEFAULT_VISION_DEPTH_ANYTHING_HF
    )

def default_vision_dinov2_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_DINOV2_MODEL", "").strip()
        or DEFAULT_VISION_DINOV2_HF
    )

def default_vision_deepgaze_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_DEEPGAZE_MODEL", "").strip()
        or DEFAULT_VISION_DEEPGAZE_HF
    )

def default_vision_memorability_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_MEMORABILITY_MODEL", "").strip()
        or DEFAULT_VISION_MEMORABILITY_HF
    )

def default_vision_rtdetr_hf_id() -> str:
    return os.environ.get("VISUOPY_RTDETR_MODEL", "").strip() or DEFAULT_VISION_RTDETR_HF

def default_vision_iqe_aurasr_hf_id() -> str:
    return os.environ.get("VISUOPY_IQE_AURASR_MODEL", "").strip() or DEFAULT_VISION_IQE_AURASR_HF

def default_vision_iqe_pftsr_hf_id() -> str:
    return os.environ.get("VISUOPY_IQE_PFTSR_MODEL", "").strip() or DEFAULT_VISION_IQE_PFTSR_HF

def default_vision_iqe_restormer_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_IQE_RESTORMER_MODEL", "").strip()
        or DEFAULT_VISION_IQE_RESTORMER_HF
    )

def default_vision_iqe_scunet_hf_id() -> str:
    return os.environ.get("VISUOPY_IQE_SCUNET_MODEL", "").strip() or DEFAULT_VISION_IQE_SCUNET_HF

def default_vision_iqe_fftformer_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_IQE_FFTFORMER_MODEL", "").strip()
        or DEFAULT_VISION_IQE_FFTFORMER_HF
    )

def default_vision_iqe_swinir_hf_id() -> str:
    return os.environ.get("VISUOPY_IQE_SWINIR_MODEL", "").strip() or DEFAULT_VISION_IQE_SWINIR_HF

def default_vision_studio_birefnet_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_STUDIO_BIREFNET_MODEL", "").strip()
        or DEFAULT_VISION_STUDIO_BIREFNET_HF
    )

def default_vision_studio_birefnet_hr_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_STUDIO_BIREFNET_HR_MODEL", "").strip()
        or DEFAULT_VISION_STUDIO_BIREFNET_HR_HF
    )

def default_vision_studio_rmbg_hf_id() -> str:
    return os.environ.get("VISUOPY_STUDIO_RMBG_MODEL", "").strip() or DEFAULT_VISION_STUDIO_RMBG_HF

def default_vision_studio_inspyrenet_hf_id() -> str:
    return (
        os.environ.get("VISUOPY_STUDIO_INSPYRENET_MODEL", "").strip()
        or DEFAULT_VISION_STUDIO_INSPYRENET_HF
    )

def default_vision_studio_u2net_hf_id() -> str:
    return os.environ.get("VISUOPY_STUDIO_U2NET_MODEL", "").strip() or DEFAULT_VISION_STUDIO_U2NET_HF

def default_vision_studio_lama_hf_id() -> str:
    return os.environ.get("VISUOPY_STUDIO_LAMA_MODEL", "").strip() or DEFAULT_VISION_STUDIO_LAMA_HF

def default_detection_mode() -> str:
    """
    Analyzer nesne tespiti: ``quality`` = RT-DETR (HF önbelleği gerekir), ``off`` = kapalı.
    Eski ``fast`` (YOLO) artık desteklenmez; çağıranlar ``merge_analyzer_step_params`` ile ``quality``ye normalize edilir.
    """
    v = os.environ.get("VISUOPY_DETECTION_MODE", "").strip().lower() or DEFAULT_DETECTION_MODE
    if v == "fast":
        return "quality"
    return v if v in {"quality", "off"} else DEFAULT_DETECTION_MODE

def resolve_hf_cache_dir() -> Path:
    """
    Hugging Face Hub snapshot kök dizini (``models--*`` klasörleri).

    Sıra:
    1. ``HF_HUB_CACHE`` doluysa doğrudan bu yol.
    2. ``HF_HOME`` doluysa ``<HF_HOME>/hub``.
    3. Aksi halde ``~/.cache/huggingface/hub``.

    ``application.services.model_cache_service`` bu fonksiyonu içe aktarır; yeni
    kod doğrudan buradan veya servis üzerinden aynı kökü kullanmalıdır.
    """
    explicit = os.environ.get("HF_HUB_CACHE", "").strip()
    if explicit:
        return Path(explicit)
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        return Path(hf_home) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"

def onnx_accelerator_available() -> bool:
    """
    ONNX Runtime içinde CUDA, DirectML, ROCm veya TensorRT gibi
    CPU dışı bir yürütücü kullanılabiliyorsa True (daha ağır modeller makul).
    """
    try:
        import onnxruntime as ort
    except Exception:
        return False
    ap = set(ort.get_available_providers())
    return bool(
        ap
        & {
            "CUDAExecutionProvider",
            "DmlExecutionProvider",
            "ROCMExecutionProvider",
            "TensorrtExecutionProvider",
        }
    )

def resolve_prefer_accurate(explicit: bool | None) -> bool:
    """
    True: daha büyük / daha doğru ONNX dosyalarına öncelik (YOLO/seg/HQ listeleri).
    False: daha hafif dosyalara öncelik (yalnız CPU veya hız önceliği).

    ``explicit is None`` iken:
    - ``VISUOPY_ONNX_PREFER_ACCURATE`` ortam değişkeni: ``accurate|light|gpu|cpu|1|0`` vb.
    - tanımsızsa: ``onnx_accelerator_available()`` (GPU varsa doğru model önceliği).
    """
    if explicit is not None:
        return explicit
    ev = os.environ.get("VISUOPY_ONNX_PREFER_ACCURATE", "").strip().lower()
    if ev in ("0", "false", "no", "off", "light", "cpu", "fast", "small"):
        return False
    if ev in ("1", "true", "yes", "on", "accurate", "gpu", "heavy", "large"):
        return True
    return onnx_accelerator_available()

# Analyzer: YOLO — büyükten küçüğe (GPU), ters sıra (CPU)
_YOLO_ACCURATE_FIRST = [
    "yolov8x.onnx",
    "yolov8l.onnx",
    "yolov8m.onnx",
    "yolov8s.onnx",
    "yolov8n.onnx",
    "yolo11x.onnx",
    "yolo11l.onnx",
    "yolo11m.onnx",
    "yolo11s.onnx",
    "yolo11n.onnx",
    "yolov5x.onnx",
    "yolov5l.onnx",
    "yolov5m.onnx",
    "yolov5s.onnx",
    "yolo.onnx",
]
_YOLO_LIGHT_FIRST = [
    "yolov8n.onnx",
    "yolov8s.onnx",
    "yolov8m.onnx",
    "yolov8l.onnx",
    "yolov8x.onnx",
    "yolo11n.onnx",
    "yolo11s.onnx",
    "yolo11m.onnx",
    "yolo11l.onnx",
    "yolo11x.onnx",
    "yolov5s.onnx",
    "yolov5m.onnx",
    "yolov5l.onnx",
    "yolov5x.onnx",
    "yolo.onnx",
]

# Analyzer: segmentasyon — ResNet101/50 önce (GPU), MobileNet önce (CPU)
_SEG_ACCURATE_FIRST = [
    "deeplabv3_resnet101.onnx",
    "deeplabv3_resnet50.onnx",
    "segmentation_hq.onnx",
    "deeplabv3_mobilenet.onnx",
    "deeplabv3.onnx",
    "segmentation.onnx",
    "mask2former.onnx",
]
_SEG_LIGHT_FIRST = [
    "deeplabv3_mobilenet.onnx",
    "deeplabv3.onnx",
    "segmentation.onnx",
    "deeplabv3_resnet50.onnx",
    "deeplabv3_resnet101.onnx",
    "segmentation_hq.onnx",
    "mask2former.onnx",
]

# Kalite ImageNet — büyük mimariler önce (GPU), küçük önce (CPU)
_HQ_ACCURATE_FIRST = [
    "imagenet_quality.onnx",
    "classifier_imagenet_hq.onnx",
    "convnext_large_imagenet.onnx",
    "convnext_base_imagenet.onnx",
    "convnext_small_imagenet.onnx",
    "convnext_imagenet.onnx",
    "efficientnetv2_l_imagenet.onnx",
    "efficientnetv2_m_imagenet.onnx",
    "efficientnetv2_imagenet.onnx",
]
_HQ_LIGHT_FIRST = [
    "efficientnetv2_s_imagenet.onnx",
    "efficientnetv2_imagenet.onnx",
    "convnext_small_imagenet.onnx",
    "convnext_imagenet.onnx",
    "classifier_imagenet_hq.onnx",
    "efficientnetv2_m_imagenet.onnx",
    "efficientnetv2_l_imagenet.onnx",
    "convnext_base_imagenet.onnx",
    "convnext_large_imagenet.onnx",
    "imagenet_quality.onnx",
]

def check_onnx_model(model_name: str | None = None) -> str | None:
    """
    ONNX model dosyasının varlığını kontrol eder.
    Varsayılan: mobilenetv3-large.onnx (önce), mobilenetv2-12.onnx (fallback)
    """
    models_dir = get_models_dir()
    
    def _is_valid_onnx_candidate(path: str) -> bool:
        """
        Çok küçük/bozuk ONNX adaylarını ele.
        Geçerli mobilenet sınıflandırıcı modelleri tipik olarak MB seviyesindedir;
        <1MB dosyalar çoğunlukla eksik indirme / yanlış export kalıntısıdır.
        """
        if not os.path.isfile(path):
            return False
        try:
            return os.path.getsize(path) >= 1_000_000
        except OSError:
            return False

    # Önce belirtilen modeli veya V3-Large adaylarını dene
    candidates = []
    if model_name:
        candidates.append(model_name)
    candidates.extend(
        [
            "MobileNet-v3-Large.onnx",
            "mobilenetv3-large.onnx",
            "mobilenetv3_large.onnx",
            "mobilenetv2-12.onnx",
        ]
    )
    
    for name in candidates:
        model_path = os.path.join(models_dir, name)
        if _is_valid_onnx_candidate(model_path):
            return model_path
        # Eski konumları da kontrol et
        alt_path = get_resource_path(name)
        if _is_valid_onnx_candidate(alt_path):
            return alt_path
    
    return None

def check_onnx_classifier_hq(
    model_name: str | None = None,
    *,
    prefer_accurate: bool | None = None,
) -> str | None:
    """
    ImageNet-1000 benzeri kalite sınıflandırma ONNX'i (ConvNeXt/EfficientNet vb.).

    Öncelik:
    1. ``VISUOPY_ONNX_CLASSIFIER_HQ_PATH`` ortam değişkeni (tam dosya yolu)
    2. ``model_name`` (``models/`` altında)
    3. Dosya adı listesi: GPU kullanılabiliyorsa (veya ``prefer_accurate``) daha büyük
       mimariler önce; aksi halde daha hafif dosyalar önce (bkz. ``resolve_prefer_accurate``).
    """
    env = os.environ.get("VISUOPY_ONNX_CLASSIFIER_HQ_PATH", "").strip()
    if env and os.path.isfile(env):
        return env

    prefer = resolve_prefer_accurate(prefer_accurate)
    tier = _HQ_ACCURATE_FIRST if prefer else _HQ_LIGHT_FIRST

    models_dir = get_models_dir()
    candidates: list[str] = []
    if model_name:
        candidates.append(model_name)
    candidates.extend(tier)
    for name in candidates:
        model_path = os.path.join(models_dir, name)
        if os.path.isfile(model_path):
            return model_path
        alt_path = get_resource_path(name)
        if os.path.isfile(alt_path):
            return alt_path
    return None

def check_yolo_onnx_path(
    model_name: str | None = None,
    *,
    prefer_accurate: bool | None = None,
) -> str | None:
    """
    Nesne tespiti ONNX — GPU ile aynı ``InferenceSession`` zinciri (CUDA/DirectML/CPU).

    Öncelik:
    1. ``VISUOPY_ONNX_YOLO_PATH`` (tam dosya yolu)
    2. ``model_name`` (``models/`` altında)
    3. GPU hızlandırıcısı varsa (veya ``prefer_accurate``): ``yolov8x/l/m/…`` önce;
       yalnız CPU'da: ``yolov8n/s/m/…`` önce (daha hafif).
    """
    env = os.environ.get("VISUOPY_ONNX_YOLO_PATH", "").strip()
    if env and os.path.isfile(env):
        return env

    prefer = resolve_prefer_accurate(prefer_accurate)
    tier = _YOLO_ACCURATE_FIRST if prefer else _YOLO_LIGHT_FIRST

    models_dir = get_models_dir()
    candidates: list[str] = []
    if model_name:
        candidates.append(model_name)
    candidates.extend(tier)
    for name in candidates:
        model_path = os.path.join(models_dir, name)
        if os.path.isfile(model_path):
            return model_path
        alt_path = get_resource_path(name)
        if os.path.isfile(alt_path):
            return alt_path
    return None

def check_segmentation_onnx_path(
    model_name: str | None = None,
    *,
    prefer_accurate: bool | None = None,
) -> str | None:
    """
    Semantik segmentasyon ONNX — GPU ile aynı oturum zinciri.

    Öncelik:
    1. ``VISUOPY_ONNX_SEGMENTATION_PATH`` (tam dosya yolu)
    2. ``model_name`` (``models/`` altında)
    3. GPU varsa (veya ``prefer_accurate``): ResNet101/50 önce; yalnız CPU'da:
       MobileNet / genel adlar önce (daha hafif).
    """
    env = os.environ.get("VISUOPY_ONNX_SEGMENTATION_PATH", "").strip()
    if env and os.path.isfile(env):
        return env

    prefer = resolve_prefer_accurate(prefer_accurate)
    tier = _SEG_ACCURATE_FIRST if prefer else _SEG_LIGHT_FIRST

    models_dir = get_models_dir()
    candidates: list[str] = []
    if model_name:
        candidates.append(model_name)
    candidates.extend(tier)
    for name in candidates:
        model_path = os.path.join(models_dir, name)
        if os.path.isfile(model_path):
            return model_path
        alt_path = get_resource_path(name)
        if os.path.isfile(alt_path):
            return alt_path
    return None

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG MANAGER (JSON Tabanlı - QSettings Yerine)
# ─────────────────────────────────────────────────────────────────────────────

class ConfigManager:
    """
    Merkezi JSON tabanlı yapılandırma yöneticisi.
    QSettings yerine taşınabilir (portable) JSON dosyası kullanır.
    """
    _instance = None
    _file_path = None
    _profiles_dir = None
    _config_data = None
    _config_file = None
    _scenarios_dir = None
    _config_dir = None
    _logs_dir = None
    _current_log_file = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigManager, cls).__new__(cls)
            cls._instance._data = {}
            cls._instance._load_config()
        return cls._instance
    
    def _load_config(self):
        """JSON config dosyasını yükle veya oluştur"""
        self._config_dir = get_config_dir()
        self._profiles_dir = get_profiles_dir()
        self._scenarios_dir = get_scenarios_dir()
        self._logs_dir = get_logs_dir()
        self._config_file = os.path.join(self._config_dir, "app_config.json")
        if os.path.exists(self._config_file):
            try:
                with open(self._config_file, 'r', encoding='utf-8') as f:
                    self._data = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._data = self._default_config()
        else:
            self._data = self._default_config()
            self._save_config()
        self._hydrate_users_from_profile_dir()
        if self._migrate_saved_scenario_stubs_in_users():
            self._save_config()
            self._rewrite_profile_json_files_from_users()

    def _rewrite_profile_json_files_from_users(self) -> None:
        """``profiles/*.json`` dosyalarını ``users`` bellek görüntüsüyle eşitler."""
        users = self._data.get("users")
        rewrite_existing_profile_json_files(self._profiles_dir, users, self._save_profile_file)

    def _migrate_saved_scenario_stubs_in_users(self) -> bool:
        """Bellekteki ``users`` içinde eski tam senaryo gövdelerini özete indirger."""
        if "users" not in self._data or not isinstance(self._data["users"], dict):
            return False
        return migrate_users_saved_scenarios_to_stubs(self._data["users"])

    def _hydrate_users_from_profile_dir(self) -> None:
        """
        Profil klasöründeki ``*.json`` dosyalarını ``users`` içine alır (yalnızca
        anahtar henüz yoksa). Böylece yalnızca diskte kalan profiller de listelenir.
        """
        if "users" not in self._data or not isinstance(self._data["users"], dict):
            self._data["users"] = {}
        users = self._data["users"]
        if merge_profile_json_files_into_users(self._profiles_dir, users):
            self._save_config()

    def _default_config(self) -> dict:
        """Varsayılan yapılandırma değerleri"""
        return {
            "last_folder": "",
            "window": {
                "width": 1400,
                "height": 900,
                "maximized": False,
                "sidebar_collapsed": False
            },
            "ui": {
                "theme": "dark",
                "language": "tr",
                "font_scale": 1.0
            },
            "presets": {},
            "recent_files": [],
            "max_recent_files": 10
        }
    
    def _save_config(self):
        """Yapılandırmayı JSON dosyasına kaydet"""
        try:
            safe = json_safe_deep(self._data)
            with open(self._config_file, 'w', encoding='utf-8') as f:
                json.dump(safe, f, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as e:
            print(f"Config kaydetme hatası: {e}")

    def save(self) -> None:
        """Ana JSON yapılandırmayı (`app_config.json`) diske yazar."""
        self._save_config()

    def get_users(self) -> dict:
        users = self._data.get("users")
        if not isinstance(users, dict):
            return {}
        return users

    def get_active_user(self) -> str:
        return str(self._data.get("active_user", "Varsayilan"))

    def set_active_user(self, name: str) -> None:
        self._data["active_user"] = name
        self._save_config()

    # ── Public API ───────────────────────────────────────────────────────────
    
    def get(self, key: str, default=None):
        """Nokta notasyonuyla değer al (örn: 'window.width')"""
        keys = key.split('.')
        value = self._data
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value
    
    def set(self, key: str, value):
        """Nokta notasyonuyla değer ayarla (örn: 'window.width', 1200)"""
        keys = key.split('.')
        data = self._data
        for k in keys[:-1]:
            if k not in data:
                data[k] = {}
            data = data[k]
        data[keys[-1]] = value
        self._save_config()
    
    def get_last_folder(self) -> str:
        """Son kullanılan klasör yolunu döndür"""
        return self.get("last_folder", "")
    
    def set_last_folder(self, path: str):
        """Son kullanılan klasör yolunu kaydet"""
        if path and os.path.exists(path):
            self.set("last_folder", path)
    
    def get_window_settings(self) -> dict:
        """Pencere boyutu ve durum ayarlarını döndür"""
        return self.get("window", self._default_config()["window"])
    
    def set_window_settings(self, width: int = None, height: int = None, 
                           maximized: bool = None, sidebar_collapsed: bool = None):
        """Pencere ayarlarını güncelle"""
        current = self.get_window_settings()
        if width is not None:
            current["width"] = width
        if height is not None:
            current["height"] = height
        if maximized is not None:
            current["maximized"] = maximized
        if sidebar_collapsed is not None:
            current["sidebar_collapsed"] = sidebar_collapsed
        self.set("window", current)
    
    def add_recent_file(self, filepath: str):
        """Son kullanılan dosyalar listesine ekle"""
        recent = self.get("recent_files", [])
        if not isinstance(recent, list):
            recent = []
        raw_max = self.get("max_recent_files", 10)
        try:
            max_files = max(1, int(raw_max))
        except (TypeError, ValueError):
            max_files = 10
        # Dosyayı listeden kaldır (varsa) ve başa ekle
        if filepath in recent:
            recent.remove(filepath)
        recent.insert(0, filepath)
        # Maksimum sayıyı aşma
        self.set("recent_files", recent[:max_files])
    
    def get_recent_files(self) -> list:
        """Son kullanılan dosyalar listesini döndür"""
        return self.get("recent_files", [])

    def _save_profile_file(self, name: str, data: dict):
        """Profili ayrı JSON dosyası olarak kaydet"""
        profile_path = os.path.join(self._profiles_dir, f"{name}.json")
        try:
            safe = json_safe_deep(data)
            with open(profile_path, 'w', encoding='utf-8') as f:
                json.dump(safe, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[WARN] Profil kaydedilemedi {name}: {e}")

    def create_user(
        self,
        name: str,
        display_name: str,
        description: str,
        color: str,
        *,
        contact_email: str = "",
        contact_phone: str = "",
    ):
        user_data = {
            "name": name,
            "display_name": display_name,
            "description": description,
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "color": color,
            "presets": {},
            "saved_scenarios": [],
            "notes": [],
            "note_notebooks": {
                "Genel": [],
            },
            "password_enabled": False,
            "password_kdf": "pbkdf2_sha256",
            "password_hash": "",
            "password_salt": "",
            "password_updated_at": "",
            "usage_stats": {
                "total_runs": 0,
                "total_steps": 0,
                "total_processed": 0,
                "total_errors": 0,
                "history": [],
                "last_run_at": "",
            },
            "favorite_tools": {},
            "profile_defaults": {
                "default_input_folder": "",
                "default_output_folder": "",
            },
            "contact": {
                "email": str(contact_email or "").strip(),
                "phone": str(contact_phone or "").strip(),
            },
        }
        # Ayrı dosya olarak kaydet
        self._save_profile_file(name, user_data)
        # Ana config'de kullanıcı listesini güncelle (geriye uyumluluk)
        if "users" not in self._data:
            self._data["users"] = {}
        self._data["users"][name] = user_data
        self.save()

    def delete_user(self, name: str):
        if name != "Varsayilan":
            # Dosyayı sil
            profile_path = os.path.join(self._profiles_dir, f"{name}.json")
            if os.path.exists(profile_path):
                try:
                    os.remove(profile_path)
                except Exception as e:
                    print(f"[WARN] Profil dosyası silinemedi {name}: {e}")
            
            # Ana config'den kaldır
            if "users" in self._data and name in self._data["users"]:
                del self._data["users"][name]
            
            if self.get_active_user() == name:
                self.set_active_user("Varsayilan")
            self.save()

    def update_user(
        self,
        name: str,
        display_name: str = None,
        description: str = None,
        color: str = None,
        contact_email: str = None,
        contact_phone: str = None,
    ):
        users = self.get_users()
        if name not in users:
            return False
        user = users[name]
        if display_name is not None:
            user["display_name"] = display_name
        if description is not None:
            user["description"] = description
        if color is not None:
            user["color"] = color
        contact = user.setdefault("contact", {"email": "", "phone": ""})
        if isinstance(contact, dict):
            if contact_email is not None:
                contact["email"] = str(contact_email).strip()
            if contact_phone is not None:
                contact["phone"] = str(contact_phone).strip()
        
        # Ayrı dosyaya kaydet
        self._save_profile_file(name, user)
        
        # Ana config'i de güncelle (geriye uyumluluk)
        if "users" not in self._data:
            self._data["users"] = {}
        self._data["users"][name] = user
        self.save()
        return True

    def _ensure_user_security_defaults(self, user: dict) -> None:
        if not isinstance(user, dict):
            return
        user.setdefault("password_enabled", False)
        user.setdefault("password_kdf", "pbkdf2_sha256")
        user.setdefault("password_hash", "")
        user.setdefault("password_salt", "")
        user.setdefault("password_updated_at", "")
        user.setdefault("favorite_tools", {})
        user.setdefault("profile_defaults", {"default_input_folder": "", "default_output_folder": ""})
        contact = user.setdefault("contact", {})
        if isinstance(contact, dict):
            contact.setdefault("email", "")
            contact.setdefault("phone", "")
        usage = user.setdefault("usage_stats", {})
        if isinstance(usage, dict):
            usage.setdefault("total_runs", 0)
            usage.setdefault("total_steps", 0)
            usage.setdefault("total_processed", 0)
            usage.setdefault("total_errors", 0)
            usage.setdefault("history", [])
            usage.setdefault("last_run_at", "")
        self._ensure_note_notebook_defaults(user)

    def _ensure_note_notebook_defaults(self, user: dict) -> None:
        if not isinstance(user, dict):
            return
        notebooks = user.get("note_notebooks")
        if not isinstance(notebooks, dict):
            notebooks = {"Genel": []}
        if "Genel" not in notebooks or not isinstance(notebooks.get("Genel"), list):
            notebooks["Genel"] = []
        legacy_notes = user.get("notes", [])
        if isinstance(legacy_notes, list) and legacy_notes:
            for note in legacy_notes:
                if note not in notebooks["Genel"]:
                    notebooks["Genel"].append(note)
            user["notes"] = []
        user["note_notebooks"] = notebooks

    def _hash_password(self, password: str, salt_hex: str | None = None) -> tuple[str, str]:
        salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 300_000)
        return salt.hex(), digest.hex()

    def is_user_password_enabled(self, name: str) -> bool:
        users = self.get_users()
        u = users.get(name)
        if not isinstance(u, dict):
            return False
        self._ensure_user_security_defaults(u)
        return bool(u.get("password_enabled")) and bool(u.get("password_hash"))

    def verify_user_password(self, name: str, password: str) -> bool:
        users = self.get_users()
        u = users.get(name)
        if not isinstance(u, dict):
            return False
        self._ensure_user_security_defaults(u)
        if not self.is_user_password_enabled(name):
            return True
        salt_hex = str(u.get("password_salt", "") or "")
        stored = str(u.get("password_hash", "") or "")
        if not salt_hex or not stored:
            return False
        _, computed = self._hash_password(password, salt_hex=salt_hex)
        return hmac.compare_digest(stored, computed)

    def set_user_password(self, name: str, password: str) -> bool:
        users = self.get_users()
        if name not in users or not isinstance(users[name], dict):
            return False
        salt_hex, digest_hex = self._hash_password(password)
        users[name]["password_enabled"] = True
        users[name]["password_kdf"] = "pbkdf2_sha256"
        users[name]["password_salt"] = salt_hex
        users[name]["password_hash"] = digest_hex
        users[name]["password_updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        self._save_profile_file(name, users[name])
        self.save()
        return True

    def clear_user_password(self, name: str) -> bool:
        users = self.get_users()
        if name not in users or not isinstance(users[name], dict):
            return False
        users[name]["password_enabled"] = False
        users[name]["password_salt"] = ""
        users[name]["password_hash"] = ""
        users[name]["password_updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        self._save_profile_file(name, users[name])
        self.save()
        return True

    def get_note_notebooks(self) -> dict[str, list]:
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return {"Genel": []}
        u = users[user]
        self._ensure_note_notebook_defaults(u)
        return u.get("note_notebooks", {"Genel": []})

    def create_note_notebook(self, notebook_name: str) -> bool:
        name = str(notebook_name or "").strip()
        if not name:
            return False
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return False
        u = users[user]
        self._ensure_note_notebook_defaults(u)
        books = u["note_notebooks"]
        if name not in books:
            books[name] = []
            self._save_profile_file(user, u)
        return True

    def delete_note_notebook(self, notebook_name: str) -> bool:
        name = str(notebook_name or "").strip()
        if not name or name == "Genel":
            return False
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return False
        u = users[user]
        self._ensure_note_notebook_defaults(u)
        books = u["note_notebooks"]
        if name not in books:
            return False
        books["Genel"].extend(books.get(name, []))
        del books[name]
        self._save_profile_file(user, u)
        return True

    def get_notes(self, notebook_name: str | None = None) -> list:
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return []
        u = users[user]
        self._ensure_note_notebook_defaults(u)
        books = u.get("note_notebooks", {"Genel": []})
        if notebook_name:
            return list(books.get(str(notebook_name), []))
        merged: list = []
        for items in books.values():
            if isinstance(items, list):
                merged.extend(items)
        return merged

    def add_note(self, text: str, notebook_name: str = "Genel"):
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return False
        self._ensure_note_notebook_defaults(users[user])
        books = users[user]["note_notebooks"]
        nb = str(notebook_name or "Genel").strip() or "Genel"
        if nb not in books:
            books[nb] = []
        note = {
            "text": text,
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "notebook": nb,
        }
        books[nb].append(note)
        
        # Dosyaya kaydet
        self._save_profile_file(user, users[user])
        return True

    def delete_note(self, index: int, notebook_name: str = "Genel"):
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return False
        self._ensure_note_notebook_defaults(users[user])
        books = users[user]["note_notebooks"]
        nb = str(notebook_name or "Genel").strip() or "Genel"
        notes = books.get(nb, [])
        if 0 <= index < len(notes):
            notes.pop(index)
            # Dosyaya kaydet
            self._save_profile_file(user, users[user])
            return True
        return False

    def get_presets(self, tool_name: str) -> dict:
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return {}
        if "presets" not in users[user]:
            users[user]["presets"] = {}
        if tool_name not in users[user]["presets"]:
            users[user]["presets"][tool_name] = {}
        return users[user]["presets"][tool_name]

    def save_preset(self, tool_name: str, preset_name: str, params: dict):
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return
        if "presets" not in users[user]:
            users[user]["presets"] = {}
        if tool_name not in users[user]["presets"]:
            users[user]["presets"][tool_name] = {}
        users[user]["presets"][tool_name][preset_name] = json_safe_deep(params)

        # Dosyaya kaydet
        self._save_profile_file(user, users[user])

    def delete_preset(self, tool_name: str, preset_name: str):
        user = self.get_active_user()
        users = self.get_users()
        if user in users and "presets" in users[user]:
            if tool_name in users[user]["presets"]:
                if preset_name in users[user]["presets"][tool_name]:
                    del users[user]["presets"][tool_name][preset_name]
                    # Dosyaya kaydet
                    self._save_profile_file(user, users[user])

    def get_all_presets(self) -> dict:
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return {}
        p = users[user].get("presets", {})
        return p if isinstance(p, dict) else {}

    def export_all_presets(self, output_path: str) -> bool:
        try:
            data = self.get_all_presets()
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(json_safe_deep(data), f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

    def import_all_presets(self, input_path: str) -> bool:
        user = self.get_active_user()
        users = self.get_users()
        if user not in users:
            return False
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                incoming = json.load(f)
            if not isinstance(incoming, dict):
                return False
            users[user].setdefault("presets", {})
            for tool_name, tool_presets in incoming.items():
                if not isinstance(tool_presets, dict):
                    continue
                users[user]["presets"].setdefault(str(tool_name), {})
                users[user]["presets"][str(tool_name)].update(json_safe_deep(tool_presets))
            self._save_profile_file(user, users[user])
            return True
        except Exception:
            return False

    def _normalize_scenario_visibility(self, scenario_data: dict) -> dict:
        s = dict(scenario_data or {})
        owner = str(s.get("owner_id") or s.get("owner") or self.get_active_user())
        s["owner"] = owner
        s["owner_id"] = owner
        s["visibility"] = str(s.get("visibility") or "private")
        shared = s.get("shared_with")
        s["shared_with"] = [str(x) for x in shared] if isinstance(shared, list) else []
        s.setdefault("scenario_id", str(uuid.uuid4()))
        s.setdefault("schema_version", 2)
        return s

    def _can_user_see_scenario(self, user: str, scenario_data: dict) -> bool:
        if not user:
            return True
        s = self._normalize_scenario_visibility(scenario_data)
        if s.get("owner_id") == user:
            return True
        vis = s.get("visibility")
        if vis == "public":
            return True
        return user in s.get("shared_with", [])

    def get_scenarios(self, for_user: str | None = None) -> list:
        """Tüm senaryoları senaryo klasöründen oku"""
        scenarios = []
        if os.path.exists(self._scenarios_dir):
            for filename in sorted(os.listdir(self._scenarios_dir)):
                if filename.endswith('.json'):
                    scenario_path = os.path.join(self._scenarios_dir, filename)
                    try:
                        with open(scenario_path, 'r', encoding='utf-8') as f:
                            scenario = self._normalize_scenario_visibility(json.load(f))
                            scenarios.append(scenario)
                    except Exception as e:
                        print(f"[WARN] Senaryo okunamadı {filename}: {e}")
        
        # Geriye uyumluluk - eski formattan oku
        user = self.get_active_user()
        users = self.get_users()
        if user in users:
            old_scenarios = users[user].get("saved_scenarios", [])
            if old_scenarios and not scenarios:
                scenarios = old_scenarios
                # Yeni formata kaydet
                for scenario in scenarios:
                    self._save_scenario_file(scenario)
        
        if for_user:
            scenarios = [s for s in scenarios if self._can_user_see_scenario(for_user, s)]
        scenarios.sort(key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""), reverse=True)
        return scenarios
    
    def _save_scenario_file(self, scenario_data: dict):
        """Senaryoyu ayrı JSON dosyası olarak kaydet"""
        name = str(scenario_data.get("name", "unnamed") or "unnamed")
        scenario_id = str(scenario_data.get("scenario_id", "") or "").strip()
        scenario_path = self._scenario_file_path(scenario_id=scenario_id, name=name)
        try:
            safe_body = json_safe_deep(scenario_data)
            with open(scenario_path, 'w', encoding='utf-8') as f:
                json.dump(safe_body, f, indent=2, ensure_ascii=False)
            # scenario_id tabanlı yeni depolamaya geçerken eski "name.json" dosyasını temizle.
            if scenario_id:
                legacy_path = self._scenario_file_path(name=name)
                if legacy_path != scenario_path and os.path.exists(legacy_path):
                    try:
                        os.remove(legacy_path)
                    except OSError:
                        pass
        except Exception as e:
            print(f"[WARN] Senaryo kaydedilemedi {name}: {e}")

    def _scenario_file_path(self, *, scenario_id: str | None = None, name: str | None = None) -> str:
        """Senaryo dosya yolunu üretir (öncelik: scenario_id, geriye uyumluluk: name)."""
        sid = str(scenario_id or "").strip()
        if sid:
            safe_sid = "".join(ch for ch in sid if ch.isalnum() or ch in ("-", "_"))
            if safe_sid:
                return os.path.join(self._scenarios_dir, f"{safe_sid}.json")
        safe_name = str(name or "unnamed").replace(" ", "_").replace("/", "_").replace("\\", "_")
        return os.path.join(self._scenarios_dir, f"{safe_name}.json")

    def save_scenario(self, name: str, steps: list, in_dir: str, out_dir: str, owner: str = None):
        """Senaryoyu kaydet - ayrı dosya olarak"""
        if owner is None:
            owner = self.get_active_user()
        
        scenario_data = {
            "name": name,
            "steps": steps,
            "in_dir": in_dir,
            "out_dir": out_dir,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "step_count": len(steps),
            "owner": owner,
            "owner_id": owner,
            "visibility": "private",
            "shared_with": [],
            "scenario_id": str(uuid.uuid4()),
            "schema_version": 2,
        }
        
        # Ayrı dosyaya kaydet
        self._save_scenario_file(scenario_data)
        self._upsert_scenario_stub_in_user_profile(scenario_data, owner)
        return True

    def _upsert_scenario_stub_in_user_profile(self, scenario_data: dict, owner: str) -> None:
        """Profil JSON'unda ``saved_scenarios`` özetini yazar (tam gövde ``scenarios/*.json``)."""
        users = self.get_users()
        if upsert_saved_scenario_stub_in_users(users, owner, scenario_data):
            self._save_profile_file(owner, users[owner])

    def load_scenario(self, name: str, for_user: str | None = None, scenario_id: str | None = None) -> dict | None:
        scenarios = self.get_scenarios(for_user=for_user)
        for s in scenarios:
            if scenario_id and s.get("scenario_id") == scenario_id:
                return s
            if s.get("name") == name:
                return s
        return None

    def delete_scenario(self, name: str, requester: str | None = None, scenario_id: str | None = None):
        """Senaryoyu dosyadan ve profilden sil"""
        req = requester or self.get_active_user()
        scenario = self.load_scenario(name, for_user=req, scenario_id=scenario_id)
        if not scenario:
            return False
        if scenario.get("owner_id") not in ("", req):
            return False
        name = str(scenario.get("name") or name)
        sid = str(scenario.get("scenario_id") or scenario_id or "").strip()
        # Dosyayı sil (önce scenario_id tabanlı yeni yol, sonra legacy name tabanlı yol).
        delete_paths = []
        if sid:
            delete_paths.append(self._scenario_file_path(scenario_id=sid, name=name))
        delete_paths.append(self._scenario_file_path(name=name))
        for scenario_path in delete_paths:
            if not os.path.exists(scenario_path):
                continue
            try:
                os.remove(scenario_path)
            except Exception as e:
                print(f"[WARN] Senaryo dosyası silinemedi {name}: {e}")
                return False
        
        # Profilden kaldır (geriye uyumluluk)
        user = self.get_active_user()
        users = self.get_users()
        if user in users:
            if "saved_scenarios" not in users[user]:
                users[user]["saved_scenarios"] = []
            users[user]["saved_scenarios"] = [
                s for s in users[user]["saved_scenarios"] if s.get("name") != name
            ]
            self._save_profile_file(user, users[user])
        return True

    def update_scenario_sharing(
        self,
        name: str,
        requester: str,
        *,
        scenario_id: str | None = None,
        visibility: str = "private",
        shared_with: list[str] | None = None,
    ) -> bool:
        """Senaryo paylaşım ayarını günceller (yalnız owner değiştirebilir)."""
        scenario = self.load_scenario(name, for_user=requester, scenario_id=scenario_id)
        if not scenario:
            return False
        owner = str(scenario.get("owner_id") or scenario.get("owner") or "")
        if owner and owner != requester:
            return False
        vis = str(visibility or "private").strip().lower()
        if vis not in {"private", "shared", "public"}:
            vis = "private"
        shared = []
        for x in (shared_with or []):
            sx = str(x or "").strip()
            if sx and sx != owner and sx not in shared:
                shared.append(sx)
        scenario["visibility"] = vis
        scenario["shared_with"] = shared if vis == "shared" else []
        scenario["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        self._save_scenario_file(scenario)
        self._upsert_scenario_stub_in_user_profile(scenario, owner or requester)
        return True

    def update_profile_usage_stats(self, user_key: str, entry: dict) -> bool:
        users = self.get_users()
        if user_key not in users or not isinstance(users[user_key], dict):
            return False
        self._ensure_user_security_defaults(users[user_key])
        usage = users[user_key].setdefault("usage_stats", {})
        history = usage.setdefault("history", [])
        if not isinstance(history, list):
            history = []
            usage["history"] = history
        item = {
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "tool": str(entry.get("tool", "unknown")),
            "processed": int(entry.get("processed", 0) or 0),
            "total": int(entry.get("total", 0) or 0),
            "errors": int(entry.get("errors", 0) or 0),
            "success": bool(entry.get("success", False)),
            "bytes_input": int(entry.get("bytes_input", 0) or 0),
        }
        history.insert(0, item)
        usage["history"] = history[:200]
        usage["total_steps"] = int(usage.get("total_steps", 0)) + 1
        usage["total_processed"] = int(usage.get("total_processed", 0)) + max(0, item["processed"])
        usage["total_errors"] = int(usage.get("total_errors", 0)) + max(0, item["errors"])
        usage["total_bytes_processed"] = int(usage.get("total_bytes_processed", 0)) + max(0, item["bytes_input"])
        usage["last_run_at"] = item["ts"]
        fav = users[user_key].setdefault("favorite_tools", {})
        fav[item["tool"]] = int(fav.get(item["tool"], 0)) + 1
        self._save_profile_file(user_key, users[user_key])
        return True

    def increment_profile_workflow_run(self, user_key: str, success: bool, step_count: int) -> bool:
        users = self.get_users()
        if user_key not in users or not isinstance(users[user_key], dict):
            return False
        self._ensure_user_security_defaults(users[user_key])
        usage = users[user_key].setdefault("usage_stats", {})
        usage["total_runs"] = int(usage.get("total_runs", 0)) + 1
        usage["last_run_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        usage["last_run_success"] = bool(success)
        usage["last_run_steps"] = int(step_count or 0)
        self._save_profile_file(user_key, users[user_key])
        return True

    def get_profile_defaults(self, user_key: str) -> dict:
        users = self.get_users()
        u = users.get(user_key)
        if not isinstance(u, dict):
            return {"default_input_folder": "", "default_output_folder": ""}
        self._ensure_user_security_defaults(u)
        d = u.get("profile_defaults", {})
        if not isinstance(d, dict):
            return {"default_input_folder": "", "default_output_folder": ""}
        return {
            "default_input_folder": str(d.get("default_input_folder", "") or ""),
            "default_output_folder": str(d.get("default_output_folder", "") or ""),
        }

    def set_profile_defaults(self, user_key: str, *, default_input_folder: str | None = None, default_output_folder: str | None = None) -> bool:
        users = self.get_users()
        if user_key not in users or not isinstance(users[user_key], dict):
            return False
        self._ensure_user_security_defaults(users[user_key])
        d = users[user_key].setdefault("profile_defaults", {})
        if default_input_folder is not None:
            d["default_input_folder"] = str(default_input_folder or "")
        if default_output_folder is not None:
            d["default_output_folder"] = str(default_output_folder or "")
        self._save_profile_file(user_key, users[user_key])
        return True
    
    def export_profile(self, name: str, export_path: str):
        """Profili dışa aktar"""
        users = self.get_users()
        if name not in users:
            return False
        try:
            safe = json_safe_deep(users[name])
            with open(export_path, 'w', encoding='utf-8') as f:
                json.dump(safe, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"[WARN] Profil dışa aktarılamadı {name}: {e}")
            return False
    
    def import_profile(self, import_path: str) -> str | None:
        """Profili içe aktar, yeni isim döndür"""
        try:
            with open(import_path, 'r', encoding='utf-8') as f:
                profile_data = json.load(f)
            
            # Benzersiz isim oluştur
            base_name = profile_data.get("name", "imported_profile")
            name = base_name
            counter = 1
            users = self.get_users()
            while name in users:
                name = f"{base_name}_{counter}"
                counter += 1
            
            profile_data["name"] = name
            profile_data["display_name"] = profile_data.get("display_name", name) + " (İçe Aktarıldı)"
            profile_data["imported_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            
            # Kaydet
            self._save_profile_file(name, profile_data)
            
            # Geriye uyumluluk
            if "users" not in self._data:
                self._data["users"] = {}
            self._data["users"][name] = profile_data
            self.save()
            
            return name
        except Exception as e:
            print(f"[WARN] Profil içe aktarılamadı: {e}")
            return None
    
    def export_scenario(self, name: str, export_path: str):
        """Senaryoyu dışa aktar"""
        scenario = self.load_scenario(name)
        if not scenario:
            return False
        try:
            with open(export_path, 'w', encoding='utf-8') as f:
                json.dump(
                    json_safe_deep(scenario),
                    f,
                    indent=2,
                    ensure_ascii=False,
                )
            return True
        except Exception as e:
            print(f"[WARN] Senaryo dışa aktarılamadı {name}: {e}")
            return False
    
    def import_scenario(self, import_path: str) -> str | None:
        """Senaryoyu içe aktar, yeni isim döndür"""
        try:
            with open(import_path, 'r', encoding='utf-8') as f:
                scenario_data = json.load(f)
            
            # Benzersiz isim oluştur
            base_name = scenario_data.get("name", "imported_scenario")
            name = base_name
            counter = 1
            while os.path.exists(os.path.join(self._scenarios_dir, f"{name.replace(' ', '_')}.json")):
                name = f"{base_name}_{counter}"
                counter += 1
            
            scenario_data["name"] = name
            scenario_data["imported_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            owner = self.get_active_user()
            scenario_data.setdefault("owner", owner)
            scenario_data.setdefault("owner_id", owner)
            scenario_data.setdefault("visibility", "private")
            scenario_data.setdefault("shared_with", [])
            scenario_data.setdefault("scenario_id", str(uuid.uuid4()))
            scenario_data.setdefault("schema_version", 2)

            self._save_scenario_file(scenario_data)
            self._upsert_scenario_stub_in_user_profile(scenario_data, owner)

            return name
        except Exception as e:
            print(f"[WARN] Senaryo içe aktarılamadı: {e}")
            return None
    
    def get_config_dir(self) -> str:
        return self._config_dir
    
    def get_profiles_dir(self) -> str:
        return self._profiles_dir
    
    def get_scenarios_dir(self) -> str:
        return self._scenarios_dir

    def get_logs_dir(self) -> str:
        return self._logs_dir

    def get_current_log_path(self) -> str:
        """Oturum bazlı log dosyası (bir process içinde tek yol önbelleklenir)."""
        if self._current_log_file is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            self._current_log_file = os.path.join(self._logs_dir, f"visuopy_session_{ts}.log")
        return self._current_log_file
