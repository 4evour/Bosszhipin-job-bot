import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";
import { installIpcFetchRetry } from "./lib/ipcTransport";

// 必须在第一次 IPC 调用前安装：Tauri 的 IPC 回退是页面级不可逆的。
installIpcFetchRetry();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
