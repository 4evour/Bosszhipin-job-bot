/** Tauri updater / process 插件的运行时封装。
 * 单独成文件，纯逻辑（update.ts / releaseNotes.ts）的单测不需要加载 Tauri API。
 */
import { check, type Update } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";

export type UpdaterHandle = Update;

/** 查询更新源；无新版本时插件返回 null。 */
export function checkForUpdate(): Promise<Update | null> {
  return check();
}

/** 重启应用（macOS / Linux 安装完成后使用）。 */
export function relaunchApp(): Promise<void> {
  return relaunch();
}
