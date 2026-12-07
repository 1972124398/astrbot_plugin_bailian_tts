# Alibaba Cloud Bailian TTS for AstrBot

[简体中文](README.md) · [0BSD license](LICENSE)

Requires AstrBot 4.29.4 or newer in the 4.x series. Install this repository from AstrBot's plugin page, then go to **Providers → Text to Speech** and add a provider.

- `aliyun_bailian_token_plan_tts` uses `qwen-audio-3.0-tts-plus` with a subscription key or `BAILIAN_TOKEN_PLAN_API_KEY`. The default endpoint is Beijing. Use `https://token-plan.ap-southeast-1.maas.aliyuncs.com/api/v1` for a Singapore subscription. Configure a voice your subscription and chosen model can use. [Token Plan TTS](https://help.aliyun.com/en/model-studio/token-plan-speech-synthesis)
- `aliyun_bailian_tts` supports Qwen3-TTS-Flash and Qwen-Audio 3.0/3.1 Plus/Flash with a standard Model Studio key or `DASHSCOPE_API_KEY`.

Enable the provider, then select it as the effective TTS model in **Config Files → AI → Models**. The provider returns a local WAV file and works with AstrBot clients that consume its standard TTS interface. [Companion ASR plugin](https://github.com/1972124398/astrbot_plugin_bailian_asr)
