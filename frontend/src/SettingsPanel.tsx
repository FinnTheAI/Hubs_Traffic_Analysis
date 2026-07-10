import type { ConfigStatus } from "./types";

export default function SettingsPanel({ config }: { config: ConfigStatus }) {
  const checks = [
    ["Web服务 Key（静态地图）", config.web_service_key_configured],
    ["Web端 JS API Key", config.js_key_configured],
    ["JS API 安全密钥", config.js_security_code_configured]
  ] as const;
  return (
    <section className="settings-page">
      <header className="panel-heading">
        <div>
          <span className="eyebrow">密钥不会在此页面回显</span>
          <h2>高德 API 配置</h2>
          <p>修改项目根目录的 .env 后重启后端。</p>
        </div>
      </header>
      <div className="settings-card">
        {checks.map(([label, ready]) => (
          <div key={label} className="config-check">
            <span>{label}</span>
            <strong className={ready ? "ok" : "missing"}>{ready ? "已配置" : "未配置"}</strong>
          </div>
        ))}
        <div className="security-note">
          <strong>安全提示</strong>
          <p>不要把完整Key发到聊天、截图或Git。生产环境通过后端代理使用JsCode。</p>
        </div>
      </div>
    </section>
  );
}

