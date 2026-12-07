"""Register Bailian TTS providers in the AstrBot model dashboard."""

import os
from pathlib import Path
from uuid import uuid4

from astrbot.api import logger
from astrbot.api.provider import ProviderType
from astrbot.api.star import Star
from astrbot.core.provider.provider import TTSProvider
from astrbot.core.provider.register import (
    provider_cls_map,
    provider_registry,
    register_provider_adapter,
)
from astrbot.core.utils.astrbot_path import get_astrbot_temp_path

from .bailian import (
    DEFAULT_TIMEOUT,
    STANDARD_BASE,
    STANDARD_MODEL,
    TOKEN_PLAN_BASE,
    TOKEN_PLAN_MODEL,
    TOKEN_PLAN_VOICE,
    BailianTTSClient,
    BailianTTSError,
)


class BailianTTSProvider(TTSProvider):
    token_plan = False
    base = STANDARD_BASE
    model = STANDARD_MODEL
    voice = "Cherry"
    key_env = "DASHSCOPE_API_KEY"

    def __init__(self, provider_config: dict, provider_settings: dict) -> None:
        super().__init__(provider_config, provider_settings)
        self.set_model(str(provider_config.get("model") or self.model).strip())

    def client(self) -> BailianTTSClient:
        config = self.provider_config
        try:
            timeout = float(config.get("timeout") or DEFAULT_TIMEOUT)
        except (TypeError, ValueError):
            raise BailianTTSError("超时时间须填写秒数。") from None
        return BailianTTSClient(
            api_key=str(config.get("api_key") or "").strip()
            or os.getenv(self.key_env, "").strip(),
            base=str(config.get("api_base") or self.base).strip().rstrip("/"),
            model=self.get_model(),
            voice=str(config.get("dashscope_tts_voice", self.voice) or "").strip(),
            token_plan=self.token_plan,
            timeout=timeout,
            proxy=str(config.get("proxy") or "").strip() or None,
        )

    async def get_audio(self, text: str) -> str:
        data = await self.client().synthesize(text)
        directory = Path(get_astrbot_temp_path())
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"bailian_tts_{uuid4().hex}.wav"
        try:
            path.write_bytes(data)
        except OSError:
            path.unlink(missing_ok=True)
            raise BailianTTSError("无法将合成音频写入 AstrBot 临时目录。") from None
        return str(path)

    async def test(self) -> None:
        path = await self.get_audio("你好，这是百炼语音合成测试。")
        Path(path).unlink(missing_ok=True)


class TokenPlanTTSProvider(BailianTTSProvider):
    token_plan = True
    base = TOKEN_PLAN_BASE
    model = TOKEN_PLAN_MODEL
    voice = TOKEN_PLAN_VOICE
    key_env = "BAILIAN_TOKEN_PLAN_API_KEY"


ADAPTERS = {
    "aliyun_bailian_tts": (BailianTTSProvider, "阿里云百炼 TTS", "bailian_tts"),
    "aliyun_bailian_token_plan_tts": (
        TokenPlanTTSProvider,
        "阿里云百炼 Token Plan TTS",
        "bailian_token_plan_tts",
    ),
}


class BailianTTSPlugin(Star):
    async def initialize(self) -> None:
        manager = self.context.provider_manager
        async with manager.reload_lock:
            for name, (provider, display, provider_id) in ADAPTERS.items():
                register_provider_adapter(
                    name,
                    display,
                    provider_type=ProviderType.TEXT_TO_SPEECH,
                    provider_display_name=display,
                    default_config_tmpl={
                        "id": provider_id,
                        "provider": "dashscope",
                        "type": name,
                        "provider_type": "text_to_speech",
                        "enable": False,
                        "api_key": "",
                        "api_base": provider.base,
                        "model": provider.model,
                        "dashscope_tts_voice": provider.voice,
                        "timeout": DEFAULT_TIMEOUT,
                        "proxy": "",
                    },
                )(provider)

            # The core initializes configured providers after loading plugins on cold start.
            if getattr(manager, "_mcp_init_task", None) is None:
                return
            for config in manager.providers_config:
                merged = manager.get_merged_provider_config(config)
                if (
                    merged.get("type") not in ADAPTERS
                    or not merged.get("enable")
                    or merged["id"] in manager.inst_map
                ):
                    continue
                try:
                    await manager.load_provider(config)
                except Exception as error:
                    logger.warning(
                        "百炼 TTS 提供商 %s 加载失败：%s", merged["id"], error
                    )

    async def terminate(self) -> None:
        manager = self.context.provider_manager
        async with manager.reload_lock:
            for provider_id, instance in list(manager.inst_map.items()):
                if isinstance(instance, BailianTTSProvider):
                    await manager.terminate_provider(provider_id)
            for name, (provider, _, _) in ADAPTERS.items():
                metadata = provider_cls_map.get(name)
                if metadata is not None and metadata.cls_type is provider:
                    del provider_cls_map[name]
                    provider_registry.remove(metadata)
            if manager.curr_tts_provider_inst is None and manager.tts_provider_insts:
                manager.curr_tts_provider_inst = manager.tts_provider_insts[0]
