# AstrBot 阿里云百炼 TTS

[English](README.en.md) · [0BSD 许可证](LICENSE)

为 AstrBot 提供文字转语音模型。选中提供商后，AstrBot 的语音回复以及「陪它玩」的语音对话和小说朗读都可以使用它。服务接收待朗读文本，插件把合成音频保存为 AstrBot 可播放的本地 WAV 文件。

## 安装与启用

需要 AstrBot 4.29.4 或更新的 4.x 版本。打开 **插件 → 安装插件**，粘贴仓库地址 `https://github.com/1972124398/astrbot_plugin_bailian_tts`，也可上传 Release 的 ZIP。[GitHub Releases](https://github.com/1972124398/astrbot_plugin_bailian_tts/releases)

在 **模型提供商 → 文字转语音 → 新增** 选择一种提供商。

| 提供商 | API Key | 默认模型 | 默认音色 |
| --- | --- | --- | --- |
| `aliyun_bailian_token_plan_tts` | `sk-sp-` 开头的套餐 Key，或环境变量 `BAILIAN_TOKEN_PLAN_API_KEY` | `qwen-audio-3.0-tts-plus` | `longanhuan_v3.6`（接入文档示例） |
| `aliyun_bailian_tts` | 按量 API Key，或环境变量 `DASHSCOPE_API_KEY` | `qwen3-tts-flash` | `Cherry` |

保存并启用后，先在提供商页面运行「测试模型」。再到 **配置文件 → AI → 模型** 启用文本转语音，选择刚添加的默认文本转语音模型。

## 地域与音色

- 套餐 API Base URL 默认 `https://token-plan.cn-beijing.maas.aliyuncs.com/api/v1`。新加坡套餐使用 `https://token-plan.ap-southeast-1.maas.aliyuncs.com/api/v1`。[Token Plan TTS 接入](https://help.aliyun.com/zh/model-studio/token-plan-speech-synthesis)
- 按量 API Base URL 默认 `https://dashscope.aliyuncs.com/api/v1`。新加坡公共地址为 `https://dashscope-intl.aliyuncs.com/api/v1`。使用业务空间专属地址时填写 `https://<WorkspaceId>.<地域>.maas.aliyuncs.com/api/v1`，地域为 `cn-beijing` 或 `ap-southeast-1`。[Qwen-TTS API](https://help.aliyun.com/zh/model-studio/qwen-tts-api) · [Qwen-Audio-TTS API](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-http-api)
- 按量提供商也支持 `qwen-audio-3.0-tts-plus`、`qwen-audio-3.0-tts-flash`、`qwen-audio-3.1-tts-plus` 和 `qwen-audio-3.1-tts-flash`。换模型时请同时修改音色。如果套餐接口拒绝示例音色，填入你的套餐及目标模型可用的音色 ID。[Qwen-Audio-TTS 音色列表](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-voice-list)
- 默认超时 60 秒，覆盖合成及下载，输出上限 16 MiB。调用耗用按量额度或 Token Plan Credits，依据所选提供商和账号权益。

需要语音输入时也可启用 [配套 ASR 插件](https://github.com/1972124398/astrbot_plugin_bailian_asr)。

## 开发

测试使用本地 HTTP 模拟服务，验证普通和套餐提供商、授权头、响应解析、音频下载校验与结果落盘。

```sh
python -m pip install -r requirements.txt "AstrBot==4.30.3"
python -m unittest discover -s tests -t .. -v
```
