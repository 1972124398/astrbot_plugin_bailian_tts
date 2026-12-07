"""HTTP speech synthesis for Alibaba Cloud Model Studio and Token Plan."""

import asyncio
import base64
import re
from dataclasses import dataclass, field

import aiohttp
from yarl import URL

STANDARD_BASE = "https://dashscope.aliyuncs.com/api/v1"
TOKEN_PLAN_BASE = "https://token-plan.cn-beijing.maas.aliyuncs.com/api/v1"
TOKEN_PLAN_MODEL = "qwen-audio-3.0-tts-plus"
STANDARD_MODEL = "qwen3-tts-flash"
TOKEN_PLAN_VOICE = "longanhuan_v3.6"
AUDIO_TTS_PATH = "/services/audio/tts/SpeechSynthesizer"
QWEN_TTS_PATH = "/services/aigc/multimodal-generation/generation"
TOKEN_PLAN_BASES = {
    TOKEN_PLAN_BASE,
    "https://token-plan.ap-southeast-1.maas.aliyuncs.com/api/v1",
}
STANDARD_BASES = {STANDARD_BASE, "https://dashscope-intl.aliyuncs.com/api/v1"}
WORKSPACE_BASE = re.compile(
    r"https://(?!token-plan\.)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
    r"(?:cn-beijing|ap-southeast-1)\.maas\.aliyuncs\.com/api/v1"
)
QWEN_AUDIO_MODELS = {
    f"qwen-audio-3.{version}-tts-{variant}"
    for version in (0, 1)
    for variant in ("plus", "flash")
}
OSS_HOST = re.compile(r"[a-z0-9-]+\.oss-[a-z0-9-]+\.aliyuncs\.com")
MAX_AUDIO_BYTES = 16 * 1024 * 1024
DEFAULT_TIMEOUT = 60


class BailianTTSError(RuntimeError):
    """A configuration or synthesis error that omits text and credentials."""


@dataclass(frozen=True, slots=True)
class BailianTTSClient:
    api_key: str = field(repr=False)
    base: str
    model: str
    voice: str
    token_plan: bool
    timeout: float = DEFAULT_TIMEOUT
    proxy: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not self.api_key or any(c.isspace() for c in self.api_key):
            raise BailianTTSError("请填写对应的百炼 API Key。")
        if self.token_plan:
            if self.base not in TOKEN_PLAN_BASES or not self.api_key.startswith(
                "sk-sp-"
            ):
                raise BailianTTSError(
                    "Token Plan 请使用官方套餐地址及 sk-sp- 开头的套餐 Key。"
                )
            if self.model != TOKEN_PLAN_MODEL:
                raise BailianTTSError(f"Token Plan 语音合成请使用 {TOKEN_PLAN_MODEL}。")
        else:
            if self.api_key.startswith("sk-sp-"):
                raise BailianTTSError(
                    "套餐 Key 请配置到 aliyun_bailian_token_plan_tts 提供商。"
                )
            if self.base not in STANDARD_BASES and not WORKSPACE_BASE.fullmatch(
                self.base
            ):
                raise BailianTTSError(
                    "请填写阿里云百炼北京或新加坡的官方 API Base URL。"
                )
            if self.model != STANDARD_MODEL and self.model not in QWEN_AUDIO_MODELS:
                raise BailianTTSError(
                    "请选择 qwen3-tts-flash 或 Qwen-Audio 3.0/3.1 TTS Plus/Flash。"
                )
        if not self.voice:
            raise BailianTTSError("请填写与模型匹配的音色 ID。")
        if not 0 < self.timeout <= 600:
            raise BailianTTSError("超时时间须大于 0 秒且不超过 600 秒。")

    async def synthesize(self, text: str) -> bytes:
        if not text.strip():
            raise BailianTTSError("待合成文本为空。")
        path = QWEN_TTS_PATH if self.model == STANDARD_MODEL else AUDIO_TTS_PATH
        data = {"text": text, "voice": self.voice}
        if path == AUDIO_TTS_PATH:
            data.update(format="wav", sample_rate=24000)

        try:
            async with asyncio.timeout(self.timeout):
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        self.base + path,
                        json={"model": self.model, "input": data},
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        proxy=self.proxy,
                        allow_redirects=False,
                    ) as response:
                        if response.status != 200:
                            raise BailianTTSError(
                                f"阿里云百炼语音合成失败（HTTP {response.status}）。请检查 Key、地域、模型和音色。"
                            )
                        result = await response.json(content_type=None)
                    try:
                        audio = result["output"]["audio"]
                        inline_audio = audio.get("data")
                        if inline_audio:
                            if len(inline_audio) > ((MAX_AUDIO_BYTES + 2) // 3) * 4:
                                raise BailianTTSError("合成音频超过 16 MiB。")
                            return validate_audio(
                                base64.b64decode(inline_audio, validate=True)
                            )
                        url = audio["url"]
                    except (AttributeError, KeyError, TypeError, ValueError):
                        raise BailianTTSError(
                            "百炼响应缺少有效音频。请检查所选音色是否适用。"
                        ) from None
                    return await download_audio(session, url, self.proxy)
        except TimeoutError:
            raise BailianTTSError("阿里云百炼语音合成超时。") from None
        except (aiohttp.ClientError, ValueError):
            raise BailianTTSError("阿里云百炼语音合成请求失败或响应无效。") from None


def validate_audio(audio: bytes) -> bytes:
    if len(audio) > MAX_AUDIO_BYTES:
        raise BailianTTSError("合成音频超过 16 MiB。")
    if len(audio) <= 44 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise BailianTTSError("百炼返回了无效的 WAV 音频。")
    return audio


async def download_audio(
    session: aiohttp.ClientSession, source: str, proxy: str | None
) -> bytes:
    if not isinstance(source, str):
        raise BailianTTSError("百炼响应缺少音频地址。")
    url = URL(source, encoded=True)
    if (
        not OSS_HOST.fullmatch(url.host or "")
        or url.scheme not in {"http", "https"}
        or url.user is not None
        or url.password is not None
        or url.explicit_port is not None
    ):
        raise BailianTTSError("百炼返回了非预期的音频下载地址。")
    # Some Model Studio responses use an HTTP OSS URL. Preserve the signed
    # path and query and use HTTPS for the actual download.
    url = url.with_scheme("https")
    async with session.get(url, proxy=proxy, allow_redirects=False) as response:
        if response.status != 200:
            raise BailianTTSError(f"百炼音频下载失败（HTTP {response.status}）。")
        audio = bytearray()
        async for chunk in response.content.iter_chunked(65536):
            audio.extend(chunk)
            if len(audio) > MAX_AUDIO_BYTES:
                raise BailianTTSError("合成音频超过 16 MiB。")
    return validate_audio(bytes(audio))
