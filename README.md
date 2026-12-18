# WeChat Agent Bridge

在 Windows 上，用自己的微信接收 Codex 和 OpenCode 的进度与回复，也可以按编号同意或拒绝一次权限申请。可搭配 [TriBody Duo](https://github.com/hayatuosan/TriBody-Duo) 使用。独立社区工具，非微信、OpenAI 或 OpenCode 官方产品。

## 先了解数据范围

安装后，后台会读取当前用户的 Codex 会话文件和 OpenCode 本地数据库。绑定开启后，它会把所有项目中新生成的助手文字、项目名和部分会话标识发往绑定微信。启用审批后还会发送工作目录和工具参数。只在获准外发这些信息的个人工作站使用。脱敏规则无法识别所有秘密。

账号令牌、通知队列、日志和配置备份保存在本机 ~/.codex/wechat-notify。不要上传、同步或分享该目录。其他有权写入这些文件的本地进程可能影响审批。请锁好电脑并保护微信账户。

## 安装与绑定

需要 Windows、Python 3.11+ 和已有的 Codex 或 OpenCode。建议使用独立安装的 Python 和 Codex CLI。以下为 PowerShell 命令，默认使用当前用户目录。

    git clone https://github.com/hayatuosan/WeChat-Agent-Bridge.git
    cd WeChat-Agent-Bridge
    python test_approval.py
    python test_v2.py
    python setup_bridge.py
    $dir = Join-Path $HOME ".codex\wechat-notify"
    python "$dir\bridge.py" login
    python "$dir\observer.py" watch

按终端提示扫码或在本人微信中打开登录链接，再给微信助手发送终端显示的绑定码。保持最后一个命令运行。首次使用建议在空白项目发一条无敏感信息的测试消息。视频、文档等附件不自动上传。

以后可用下面的命令在后台启动。需要开机运行时，可将同一命令做成当前用户的登录启动项。

    $dir = Join-Path $HOME ".codex\wechat-notify"
    Start-Process pythonw.exe -WindowStyle Hidden -WorkingDirectory $dir -ArgumentList "-I observer.py watch"

## 单次审批（可选）

首次安装时可用下面的命令替代普通安装命令。已安装的用户请先关闭通知进程，再执行并重新启动。

    python setup_bridge.py --approvals --opencode-v2

- Codex 使用 [PermissionRequest hook](https://developers.openai.com/codex/hooks)。在 CLI 输入 /hooks，审核并信任指向 approval.py 的那一项，重启客户端。已有其他审批脚本时，安装器会停止，请先人工检查。路径包含空格或特殊字符时建议改用简单路径。
- OpenCode v2 适配 2.5.1 的本地 [审批接口](https://opencode.ai/docs/server/)。只在确认 127.0.0.1:28894 是自己的 OpenCode 服务时启用 --opencode-v2。它使用当前用户的本机服务配置凭据。服务地址或版本不同，请先核对接口。不要将接口开放到公网。
- 旧版 OpenCode 的备选插件为 wechat-alerts.js，支持 SDK 的 postSessionIdPermissionsPermissionId 方法。只在不用 v2 轮询时复制到 ~/.config/opencode/plugins，再重启客户端。使用默认目录，确保 python.exe 可用。
- 手机收到申请后核对项目、目录和完整参数。回复「同意 8位编号」或「拒绝 8位编号」，编号换成消息中的值。有效期 120 秒。不会授予永久许可。请求过长、疑似含密钥、无回复或发送失败时请在本机处理。已发送的普通通知可能会延迟重试。
- 回复「暂停审批」或「恢复审批」切换远程审批。普通文字不会当作命令执行。若微信助手暂时无法主动发消息，可发一条普通消息刷新会话。

## 停用与排查

    python "$dir\bridge.py" pause
    python "$dir\bridge.py" resume

查看目录中的 observer.json、receiver.json、status.json 和 opencode-v2.json。接口接收成功不保证手机已读。检查 enabled 和 paused 文件，以及脚本信任状态。不要在公开 issue 粘贴原始聊天记录、配置和凭据。

卸载时先停止后台进程和自行配置的启动项。使用原 Python 解释器运行 python setup_bridge.py --remove，恢复原通知配置并移除本安装器匹配的审批项。若安装过旧版插件，请单独移走。确认不再需要本地数据后自行清理备份与账号文件，并在微信中解除绑定。

## 测试范围

同意与拒绝、超时、重复回复、错误编号、非本人回复和暂停恢复有离线测试。Codex 验证过 Windows 实机单次批准。OpenCode v2 验证了真实待办读取和模拟回执，真实任务审批仍需在你的客户端核对。客户端更新可能改变文件格式或接口。

微信 iLink 对接参考 [mcp-wechat-server](https://github.com/Howardzhangdqs/mcp-wechat-server)。本仓库采用 MIT 许可。

## English

Windows bridge for personal WeChat notifications and optional one-time approval of Codex and OpenCode requests. This forwards assistant messages from all local projects. Review the data policy and scripts before enabling it. Run the two offline tests, install with Python 3.11+, bind your own account and start the observer. Never share the runtime directory.
