# 雾站值夜 · Android 调试版 0.2.8-r14

适用于 Android 7.0 及以上版本，ARM64 或 ARMv7。包名 `org.fogstation.s1`。编写和测试 Bot 无需安装。

## 从分卷还原 APK

1. [下载 Android 分支 ZIP](https://github.com/qui11zxy/fog-station/archive/refs/heads/android.zip) 并解压，保留 `parts` 文件夹。
2. 在解压后的目录运行 `python assemble.py`，需要 Python 3，无需安装依赖。脚本只读取本地分卷，校验通过后生成 `fog-station-0.2.8-r14-debug.apk`。
3. 将生成的 APK 复制到安卓设备安装。

Windows 也可以在解压后的目录打开 PowerShell，直接合并并查看校验值。

```powershell
cmd /c copy /b parts\001+parts\002+parts\003+parts\004+parts\005+parts\006+parts\007+parts\008+parts\009+parts\010+parts\011+parts\012+parts\013+parts\014+parts\015+parts\016+parts\017+parts\018+parts\019+parts\020 fog-station-0.2.8-r14-debug.apk
Get-FileHash fog-station-0.2.8-r14-debug.apk -Algorithm SHA256
```

安装包大小为 60,479,902 字节。请确认 SHA-256 与下方一致。

```text
8f7030f99736a5a1fdfafcbd05ac0d1fc5c8420ac8b2ce5a9b53edee24dca8c2
```
