import base64
import io
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import MagicMock, patch

from aiohttp import web
from aiohttp.test_utils import TestServer
from astrbot.core.provider.manager import ProviderManager
from astrbot.core.provider.register import provider_cls_map
from astrbot.dashboard.services.config_service import ProviderConfigService

from astrbot_plugin_bailian_tts import bailian
from astrbot_plugin_bailian_tts.main import BailianTTSPlugin


def wav_data() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\0\0" * 100)
    return buffer.getvalue()


class IntegrationTest(IsolatedAsyncioTestCase):
    async def test_webui_registration_synthesis_and_reload(self):
        calls = []
        audio = wav_data()

        async def synthesize(request):
            calls.append(
                (
                    request.path,
                    request.headers.get("Authorization"),
                    await request.json(),
                )
            )
            return web.json_response(
                {"output": {"audio": {"data": base64.b64encode(audio).decode()}}}
            )

        app = web.Application()
        app.router.add_post(bailian.QWEN_TTS_PATH, synthesize)
        app.router.add_post(bailian.AUDIO_TTS_PATH, synthesize)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        base = str(server.make_url(""))
        config = {"provider": [], "provider_settings": {}}
        manager = ProviderManager(
            SimpleNamespace(confs={"default": config}),
            None,
            SimpleNamespace(default_persona=None),
        )
        plugin = BailianTTSPlugin(SimpleNamespace(provider_manager=manager))
        self.addAsyncCleanup(plugin.terminate)
        await plugin.initialize()
        dashboard = ProviderConfigService(
            SimpleNamespace(astrbot_config=config, provider_manager=manager)
        )
        templates = dashboard.get_provider_schema()["config_schema"]["provider"][
            "config_template"
        ]
        with (
            TemporaryDirectory() as directory,
            patch(
                "astrbot_plugin_bailian_tts.main.get_astrbot_temp_path",
                return_value=directory,
            ),
            patch.object(bailian, "STANDARD_BASES", {base}),
            patch.object(bailian, "TOKEN_PLAN_BASES", {base}),
        ):
            for adapter, key in (
                ("aliyun_bailian_tts", "sk-test"),
                ("aliyun_bailian_token_plan_tts", "sk-sp-test"),
            ):
                template = templates[adapter]
                self.assertEqual(template["provider_type"], "text_to_speech")
                provider_config = {
                    **template,
                    "enable": True,
                    "api_base": base,
                    "api_key": key,
                }
                config["provider"].append(provider_config)
                await manager.load_provider(provider_config)
                provider = manager.inst_map[template["id"]]
                path = Path(await provider.get_audio("你好"))
                self.assertEqual(path.read_bytes(), audio)
                self.assertEqual(path.suffix, ".wav")
        self.assertEqual(
            calls,
            [
                (
                    bailian.QWEN_TTS_PATH,
                    "Bearer sk-test",
                    {
                        "model": bailian.STANDARD_MODEL,
                        "input": {"text": "你好", "voice": "Cherry"},
                    },
                ),
                (
                    bailian.AUDIO_TTS_PATH,
                    "Bearer sk-sp-test",
                    {
                        "model": bailian.TOKEN_PLAN_MODEL,
                        "input": {
                            "text": "你好",
                            "voice": bailian.TOKEN_PLAN_VOICE,
                            "format": "wav",
                            "sample_rate": 24000,
                        },
                    },
                ),
            ],
        )
        await plugin.terminate()
        self.assertNotIn("aliyun_bailian_token_plan_tts", provider_cls_map)
        self.assertEqual(manager.tts_provider_insts, [])
        manager._mcp_init_task = object()
        await plugin.initialize()
        self.assertEqual(len(manager.tts_provider_insts), 2)

    async def test_oss_download_preserves_signature_and_sends_no_key(self):
        expected = wav_data()
        session = MagicMock()
        response = session.get.return_value.__aenter__.return_value
        response.status = 200
        response.content = MagicMock()
        response.content.iter_chunked.return_value.__aiter__.return_value = [expected]
        url = "http://dashscope-result-bj.oss-cn-beijing.aliyuncs.com/file.wav?Signature=abc%2Bdef"
        self.assertEqual(await bailian.download_audio(session, url, None), expected)
        self.assertEqual(str(session.get.call_args.args[0]), "https" + url[4:])
        self.assertEqual(
            session.get.call_args.kwargs, {"proxy": None, "allow_redirects": False}
        )
        with self.assertRaises(bailian.BailianTTSError):
            await bailian.download_audio(
                session, url.replace(".com/", ".com.example.net/"), None
            )

    async def test_token_plan_and_standard_credentials_are_distinct(self):
        with self.assertRaisesRegex(bailian.BailianTTSError, "套餐 Key"):
            bailian.BailianTTSClient(
                "sk-sp-test",
                bailian.STANDARD_BASE,
                bailian.STANDARD_MODEL,
                "Cherry",
                False,
            )
        with self.assertRaisesRegex(bailian.BailianTTSError, "套餐 Key"):
            bailian.BailianTTSClient(
                "sk-test",
                bailian.TOKEN_PLAN_BASE,
                bailian.TOKEN_PLAN_MODEL,
                bailian.TOKEN_PLAN_VOICE,
                True,
            )
