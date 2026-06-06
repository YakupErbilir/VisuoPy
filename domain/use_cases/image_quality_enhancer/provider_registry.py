"""Registry/factory for IQE providers."""

from __future__ import annotations

from dataclasses import dataclass

from application.services.model_cache_service import model_cache_dir_for
from domain.use_cases.image_quality_enhancer.providers.aura_sr_provider import (
    AuraSrProvider,
    build_spec as build_aura_spec,
)
from domain.use_cases.image_quality_enhancer.providers.base import IqeProviderBase, IqeProviderSpec
from domain.use_cases.image_quality_enhancer.providers.fftformer_provider import (
    FftFormerProvider,
    build_spec as build_fftformer_spec,
)
from domain.use_cases.image_quality_enhancer.providers.pft_sr_provider import (
    PftSrProvider,
    build_spec as build_pft_spec,
)
from domain.use_cases.image_quality_enhancer.providers.restormer_provider import (
    RestormerProvider,
    build_spec as build_restormer_spec,
)
from domain.use_cases.image_quality_enhancer.providers.scunet_provider import (
    ScuNetProvider,
    build_spec as build_scunet_spec,
)
from domain.use_cases.image_quality_enhancer.providers.swinir_provider import (
    SwinIrProvider,
    build_spec as build_swinir_spec,
)
from utils.config_manager import (
    default_vision_iqe_aurasr_hf_id,
    default_vision_iqe_fftformer_hf_id,
    default_vision_iqe_pftsr_hf_id,
    default_vision_iqe_restormer_hf_id,
    default_vision_iqe_scunet_hf_id,
    default_vision_iqe_swinir_hf_id,
)

@dataclass(frozen=True)
class IqeModelMeta:
    key: str
    task: str
    label: str
    model_id: str
    available: bool

def _specs() -> list[IqeProviderSpec]:
    return [
        build_aura_spec(default_vision_iqe_aurasr_hf_id()),
        build_pft_spec(default_vision_iqe_pftsr_hf_id()),
        build_restormer_spec(default_vision_iqe_restormer_hf_id()),
        build_scunet_spec(default_vision_iqe_scunet_hf_id()),
        build_fftformer_spec(default_vision_iqe_fftformer_hf_id()),
        build_swinir_spec(default_vision_iqe_swinir_hf_id()),
    ]

def list_model_meta() -> list[IqeModelMeta]:
    out: list[IqeModelMeta] = []
    for sp in _specs():
        available = model_cache_dir_for(sp.model_id).exists()
        out.append(
            IqeModelMeta(
                key=sp.key,
                task=sp.task,
                label=sp.label,
                model_id=sp.model_id,
                available=available,
            )
        )
    return out

def create_provider(model_key: str) -> IqeProviderBase:
    key = str(model_key or "").strip().lower()
    for sp in _specs():
        if sp.key == key:
            cache_dir = model_cache_dir_for(sp.model_id)
            if key == "aura_sr":
                return AuraSrProvider(sp, cache_dir)
            if key == "pft_sr":
                return PftSrProvider(sp, cache_dir)
            if key == "restormer":
                return RestormerProvider(sp, cache_dir)
            if key == "scunet":
                return ScuNetProvider(sp, cache_dir)
            if key == "fftformer":
                return FftFormerProvider(sp, cache_dir)
            if key == "swinir":
                return SwinIrProvider(sp, cache_dir)
    raise ValueError(f"Unsupported IQE model_key: {model_key}")
