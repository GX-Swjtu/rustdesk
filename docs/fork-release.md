# RustDesk GX 发布流程

本 fork 的发布仓库是 `GX-Swjtu/rustdesk`。合并上游和正式发布均由维护者手动决定；工作流不会定时合并上游，不会自动发布正式版本，也不会部署任何服务器。

## 联合发布的组件

客户端 Release 同时附带 hbbs/hbbr/rustdesk-utils（三个平台）、账号服务（五个平台及一个 Linux x86_64 容器包）、客户端和服务端各自的 hbb_common 源码、离线部署/客户端配置指南。客户端自身的全平台矩阵保持原样。

[res/fork-components.json](../res/fork-components.json) 固定所有组件的完整提交与版本。`hbb_common` 是编入程序的依赖，不是独立服务；客户端和服务端各自保留兼容的 common 基线，不把它们强行合为一份。`suite-components.json` 与 `fork-release.json` 随 Release 记录这些提交。

更新组件时，先推送组件仓库改动，再修改锁定清单。server/account 的 commit 还须同步到 `.github/workflows/suite-build.yml` 对应的 `uses: ...@完整SHA`；CI 会拒绝两处不一致。客户端 common 的 pin 必须等于本次客户端提交的 gitlink；服务端 common 必须等于锁定服务端提交自己的 gitlink。版本号必须与对应 Cargo.toml 一致，不能只更新显示版本。

联合发布从这些提交直接编译，**不要求组件仓库有 Release**。各仓库的独立构建与发布互不触发：

| 仓库 | 只构建，不建 Release | 独立发布（可不运行） |
| --- | --- | --- |
| rustdesk | `Companion suite build (artifacts only)`；只验证配套组件，不编译客户端整套安装包 | 原 `*-gx.*` tag，生成包含全部组件的客户端草稿 |
| rustdesk-server | `Fork server build (artifacts only)` | `server-v<服务端版本>-gx.N` tag，生成服务端自己的草稿 |
| rustdesk-account-server | `Account server build (artifacts only)` | `v<账号版本>` tag，保留原独立草稿流程 |
| hbb_common | 随所属程序编译；可在各自兼容基线用 Cargo 单独构建/测试库 | 可以自己发布源码 tag/Release；联合发布不依赖它，没有单独可安装服务 |

Actions 的手动入口要求工作流已在默认分支。默认分支尚未合入时，可从当前提交推送专用构建分支，例如在客户端仓库执行 `git push origin HEAD:refs/heads/build/suite/check-001`；服务端使用 `build/server/check-001`，账号仓库使用 `build/account/check-001`。这些分支仅生成 Actions Artifacts，不创建 tag、Release 或部署。联合预览的指南名使用 `preview-<commit>`，正式发布时使用客户端 tag。

部署请使用 [服务器指南](server-deployment.md) 和 [客户端填写指南](client-setup.md)。联合发布没有自动服务器升级功能；客户端更新提示仍只引导下载客户端。

## Android 主控端

Android 安装包的名称为 GxDesk，应用 ID 为 `com.gxdesk.android`。Kotlin 命名空间与上游一致，已有的 `rustdesk://` 链接继续可用。GxDesk 可与旧包并存，两者的设置独立。

Android 安装包仅支持从手机主动连接其他设备。合并上游时，录屏、无障碍输入、开机启动及悬浮窗的改动应落在 `flutter/android/app/src/upstreamHost/`。Gradle 的应用构建不使用这个目录。主动连接使用的麦克风、剪贴板、文件选择器和网络接口保留在 `src/main/`。

“设置”中的“保持 GxDesk 后台服务”默认开启。手机主动连接远程桌面并收到第一帧后，应用会在前台启动 `RemoteSessionService`，通过通知提供返回和断开连接的入口。退出远控、网络连接断开或从最近任务划掉应用时停止服务。关闭开关、禁用通知或拒绝通知权限时，仍可使用原有的切回恢复逻辑。Android 13 及以上首次连接会请求一次通知权限，拒绝后可在系统设置中允许 GxDesk 发送通知。

发布清单仅允许 `connectedDevice` 类型的前台服务。它使用 `FOREGROUND_SERVICE`、`FOREGROUND_SERVICE_CONNECTED_DEVICE` 和 `CHANGE_NETWORK_STATE`，通知使用 `POST_NOTIFICATIONS`。该服务不更改网络设置，也不请求忽略电池优化。验收时分别检查通知断开、远端断开、拒绝通知和关闭开关，确认没有残留通知或自动重连。

合并时让 Git 跟踪被控专用文件的重命名。`upstreamHost` 内保留上游原文和相对路径，新增的被控专用文件也按相同规则移入。用 `git diff --find-renames=100% --name-status 1.5.5 -- flutter/android/app/src` 核对，版本号换成本次合并的上游标签。这些文件通常应显示为 `R100`。共享文件逐项合并，避免整份选用某一侧，防止丢失上游对主控功能的修复。

在仓库根目录执行 `python -m unittest discover -s .github/scripts -p 'test_fork_release.py' -k android_controller` 可快速核对主控 JNI。先看 `src/main` 的实际调用，再核对 Kotlin 声明和 Rust 导出。确认新接口用于主控后，同步更新 [主控接口清单](../.github/scripts/fork_release.py) 中的 `ANDROID_CONTROLLER_JNI`。例如 1.5.5 的文档日志需要 `setDocumentLogsEnabled`，只有被控服务调用的 `setInputServiceOpen` 留在编译范围外。

Fork CI 和发布前检查还会核对被控文件及清单中的服务和广播接收器。发布时逐个检查各架构和通用 APK 的合并清单、DEX 和 Rust 动态库，报告新增或缺失的 JNI 名称。

本地打 Android 测试包时，在 `flutter/` 目录确认 `flutter pub get` 成功，再执行 `flutter build apk --release`。Flutter 会生成 Android 插件注册类。跳过失败的依赖准备、直接执行 Gradle 可能产出可安装但启动黑屏的 APK。发布检查也会检查最终 DEX 中的注册类。

Android 合并时重点复核以下路径。

- `flutter/android/app/build.gradle`、应用清单和资源决定系统包名、可启动组件及 APK 依赖。Kotlin 的 `MainActivity`、`AudioRecordHandle`、`RdClipboardManager`、`common.kt` 和 `ffi.kt` 保留主控会话、文件选择、麦克风通话和剪贴板。
- `src/flutter_ffi.rs`、`src/server.rs`、`src/rendezvous_mediator.rs` 和 `libs/scrap/src/android/ffi.rs` 控制 Android 原生宿主入口。语音使用部分共享音频代码，接收画面使用共享解码库。
- Flutter 的移动主页、远控页、摄像头页和 `server_model`、`chat_model`、`shortcut_model` 控制主控界面和通话权限。Rust 的 `common`、`ui_interface` 和 `lang` 提供显示名称。Flutter 的 `main.dart` 和 `common.dart` 处理启动参数与深链接，日志应避免包含原始参数、连接链接或口令。

## 客户端更新规则

- 客户端检查官方 `rustdesk/rustdesk` 和本 fork 的 GitHub 最新正式 Release。草稿、预发布、nightly 和只有 Git tag 的版本不算正式更新。
- 官方新版只产生通知。比较基线来自 `res/fork-upstream-version`，表示已经手动合并的官方稳定标签；不能用上游 master 中提前递增的 Cargo 版本代替这项基线。
- fork 按 `(major, minor, patch, gx revision)` 比较，因此 `gx.10` 新于 `gx.9`。只有版本更高、含构建完成标记 `fork-release.json`，并有当前平台安装包的正式 Release 才出现下载按钮。
- 下载按钮打开 `https://github.com/GX-Swjtu/rustdesk/releases/tag/<version>`。不跳转官方安装包，不调用原版后台自动安装器。
- 无网络或 GitHub API 限流时提示检查暂不可用，不把错误解释为已经是最新版。主界面首次检查后每小时复查，失败时 15 分钟后重试；提示卡也可以点击“检查更新”。检查遵循原客户端的“启动时检查更新”设置，关闭后停止发起检查。后台服务不自动安装更新。
- `fork-updates` 是本 fork 默认 Cargo feature；关闭它可恢复官方更新路径。开发工作区显示 `1.5.5-gx.0`，发布工作流在临时构建目录写入实际 tag。

## 一次发布

1. 在开发分支手动合并需要的官方稳定 tag，解决冲突并测试。将 `res/fork-upstream-version` 改为所合并的稳定版本，例如 `1.5.5`。工作流会验证该官方 tag 确实是发布提交的祖先。
2. 决定 fork tag：`Cargo.toml` 的版本加 `-gx.N`，例如 `1.5.5-gx.1`。同一基线每次递增 N，不移动或覆盖发布过的 tag。当前源码与已合并的官方稳定基线均为 `1.5.5`。
3. 提交本次改动，推送分支后创建并推送 tag：

   ```sh
   git tag -a 1.5.5-gx.1 -m "RustDesk GX 1.5.5-gx.1"
   git push origin 1.5.5-gx.1
   ```

4. 在 Actions 查看 **Fork release (all platforms, draft only)**。首次构建需要下载并编译大量原生依赖。失败时修复源码并选择新 tag；仅临时网络故障可重新运行同一个失败作业。手动重新运行 workflow 时必须选择原 tag。
5. 全部成功后，在 Releases 审核草稿的中英文防诈骗提醒、安装包和 SHA256SUMS。工作流会把草稿从预发布状态改为正式发布候选，但仍保持 Draft。
6. 手动点击 **Publish release**，并设为 **Latest**，客户端随后检查时才会出现此版本的下载入口。不得在构建完成前发布草稿。

## 平台和版本

复用上游 Windows x64/ARM64 EXE、MSI 和 x86 Sciter、macOS Intel/Apple Silicon DMG、Linux x64/ARM64 的 DEB/RPM/AppImage/Flatpak、Linux RISC-V 64 位 DEB、Linux Sciter ARMv7/x64、Arch 和 Android ARM64/ARMv7/x64/Universal 构建。上游已将 DRM 捕获集成到常规 Linux DEB 中，不再单独发布无人值守 Wayland DEB。

iOS 生成未签名 `.xcarchive.zip`，需要维护者自己的 Apple 分发签名才能安装，因此客户端不把它当作 iOS 可安装更新。macOS 当前生成未公证 DMG，Windows 当前没有 Authenticode 签名。官方 Web 和 App Store 链接是官方服务，不能冒充本 fork 的发布；此源码中的旧 Web 构建被上游禁用，保持该状态。

显示版本和发布资产名使用完整 fork tag。保留 Cargo 的三段版本用于协议兼容和原生版本资源；Windows MSI、macOS/Windows Flutter build number 使用 fork revision；Android versionCode 使用递增编码，同一版本的各架构 APK 和 Universal APK 使用相同编码，允许互相覆盖安装，CI 会检查实际签名包；DEB、RPM 和 Arch 包修订号也递增。`N` 范围为 1–999。客户端更新比较不依赖 Cargo/SemVer 将后缀视为 prerelease 的规则。

## 签名与权限

GitHub Actions 只需自动提供的 `GITHUB_TOKEN`，权限 `contents: write`，不需要个人访问令牌。Android 要求以下四个仓库 Secrets，缺任一个会在构建前失败，不能发布临时 debug 签名包：

| Secret | 内容 |
| --- | --- |
| ANDROID_SIGNING_KEY | PKCS12/JKS 文件的 Base64 |
| ANDROID_ALIAS | 固定密钥别名 |
| ANDROID_KEY_STORE_PASSWORD | 密钥库密码 |
| ANDROID_KEY_PASSWORD | 私钥密码 |

签名密钥和密码不得提交 Git。旧包与 GxDesk 可以并存。若已装同 ID 的本地测试 APK，请先备份设置，签名不同时需卸载测试包。以后全部 fork 发布保持同一签名。发布工作流只生成安装文件和草稿，绝不升级运行中的客户端、hbbs、hbbr、账号服务或数据库。

## 维护与检查

- `python3 -m unittest discover -s .github/scripts -p test_fork_release.py` 检查版本、原生版本注入和发布门槛。
- `cargo test --locked --release --lib --features flutter,hwcodec fork_update::tests` 检查更新来源、版本比较、草稿/缺包/非本 fork URL 拒绝规则。
- `.github/scripts/fork_release.py prepare` 只允许在 CI 临时 checkout 中运行；它会修改构建文件，不用于日常开发目录。
- 上游改变安装包名称、平台矩阵或打包脚本时，更新 `required_assets` 和对应准备逻辑。发布检查会在不匹配时拒绝补上完成标记。
- 完成标记在客户端和配套组件均构建成功后最后上传。逐项要求 29 个客户端构建附件及 13 个组件/指南/源码清单附件，共 42 项；任一缺失或为空、组件清单与本次源码不一致，都不写入完成标记。另生成 `SHA256SUMS` 和 `fork-release.json`，正式附件共 44 项（不含 GitHub 自动源码链接）。工作流失败只留下草稿；客户端不会拿失败草稿更新。

参考：[官方发布页](https://github.com/rustdesk/rustdesk/releases)、[GitHub Releases API](https://docs.github.com/en/rest/releases/releases)、[复用工作流](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)。
