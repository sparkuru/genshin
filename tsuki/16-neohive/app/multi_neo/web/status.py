"""Self-contained administration UI. No third-party requests or stored credentials."""

STATUS_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>neohive · 节点管理</title>
<style>
:root{color-scheme:light;--ink:#162c31;--low:#536a70;--line:#dbe4e3;--green:#006b59;--mint:#e3f5ec}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:#f4f7f6;color:var(--ink);font:14px/1.6 system-ui,sans-serif}
header{background:#102c30;color:white}
.wrap{width:min(1120px,92%);margin:auto}
header .wrap{min-height:68px}
.brand,.row,.spread,.actions{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.brand{font-size:21px;font-weight:750;letter-spacing:-.6px}
.spread{justify-content:space-between}
h1,h2,p,pre{margin:0}
h1{font-size:26px;line-height:1.35;overflow-wrap:anywhere}
h2{font-size:17px}
p,small,summary{color:var(--low)}
small{font-size:12px}
button,input,select,.button{border:1px solid #ccdad8;background:white;border-radius:8px;color:inherit;font:inherit;padding:8px 13px}
button,.button,summary{cursor:pointer;font-weight:550;text-decoration:none}
button:hover,.button:hover{border-color:var(--green);color:var(--green)}
button:disabled{opacity:.55;cursor:progress}
.primary,.primary:hover{color:white;background:var(--green);border-color:var(--green)}
.primary:hover{background:#005447}
button.ghost{background:transparent;border-color:#557478;color:white}
.row>div,.spread>div,.grid>*{min-width:0}
input:not([type=checkbox]),select{display:block;width:100%;margin-top:5px;min-width:0}
input[type=checkbox]{accent-color:var(--green)}
:focus-visible{outline:3px solid #5ac5ab;outline-offset:2px}
.grid{display:grid;gap:18px;grid-template-columns:minmax(0,1.5fr) minmax(300px,1fr)}
.stack,form,section,dialog{display:grid;align-content:start;gap:16px}
section,dialog{border:1px solid var(--line);background:white;border-radius:15px;padding:23px;color:var(--ink)}
main{padding:32px 0 60px}
#login{margin:clamp(32px,11vh,140px) auto 0;max-width:432px;padding:32px;gap:22px;box-shadow:0 15px 45px #12392e0a}
#login button{padding:11px}
.eyebrow{color:var(--green);font-size:12px;font-weight:700;letter-spacing:1px}
#overview{padding-bottom:24px}
#overview p{margin-top:6px}
.badge{display:inline-flex;gap:7px;align-items:center;border-radius:30px;background:#fff2d8;color:#8a4d00;padding:4px 11px;font-size:13px}
.badge:before{content:'';background:currentColor;width:7px;height:7px;border-radius:50%}
.good{color:var(--green);background:var(--mint)}
code,pre{font:13px/1.65 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{background:#eff4f3;padding:14px;border-radius:9px}
#toml{background:#142f34;color:#cefae3}
.list{max-height:360px;overflow:auto}
.item{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:13px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
.item:last-child{padding-bottom:0}
.item button{flex:none;padding:5px 10px;font-size:13px}
.danger{color:#aa3434}
details>summary{font-size:13px}
details[open]>summary{margin-bottom:10px}
dialog{width:min(92%,490px);max-height:90vh;padding:26px;box-shadow:0 24px 72px #0a2c3033}
dialog:not([open]){display:none}
dialog::backdrop{background:#0a252b70}
.actions{justify-content:flex-end}
.notice{position:fixed;bottom:26px;left:50%;transform:translateX(-50%);z-index:2;border-radius:10px;background:#123d3c;color:white;max-width:90vw;padding:12px 20px;overflow-wrap:anywhere}
.error{color:#a83333;overflow-wrap:anywhere}
.error:empty{display:none}
.pair{display:grid;grid-template-columns:2fr 1fr;gap:10px}
@media(max-width:780px){.grid{grid-template-columns:minmax(0,1fr)}section{padding:18px}.brand{font-size:18px}main{padding-top:22px}#login{padding:22px}.actions{gap:8px}}
</style>
</head>
<body>
<header><div class="wrap spread">
  <div class="brand"><svg width="31" height="34" viewBox="0 0 32 36" aria-hidden="true" fill="none" stroke="#7ce4c3" stroke-width="3" stroke-linejoin="round"><path d="M16 2 30 10V26L16 34 2 26V10Z"/><path d="M9 23V14L23 22V13"/></svg>neohive</div>
  <button id="logout" class="ghost" hidden>退出管理</button>
</div></header>
<main class="wrap">
  <section id="login">
    <div><p class="eyebrow">NEOHIVE / ADMIN</p><h1>登录节点管理台</h1></div>
    <form id="loginForm" autocomplete="off">
      <label>登录码或管理员令牌<input id="admin" type="password" autocomplete="off" required autofocus placeholder="粘贴一次性登录码或管理员令牌"></label>
      <p id="loginError" class="error" role="alert"></p>
      <button class="primary">登录</button>
    </form>
    <p>在宿主机终端运行 <code>neohive setup-code</code> 获取 5 分钟有效的一次性登录码。请勿将登录码发送给 Agent。</p>
    <details><summary>只想登录网站或接管浏览器？</summary>
      <p>无需登录管理台。<a href="/vnc/vnc.html?autoconnect=true&amp;resize=scale&amp;path=vnc%2Fwebsockify" target="_blank" rel="noopener noreferrer">打开浏览器桌面 ↗</a></p>
      <p>默认用户名为 <code>neohive</code>。在宿主机的私人终端运行 <code>neohive assist --password</code> 查看桌面密码。操作完成后告诉 Agent 继续。</p>
    </details>
  </section>
  <div id="panel" hidden>
    <div class="spread" id="overview">
      <div><div class="row"><h1 id="name"></h1><span class="badge" id="ready"></span></div><p id="summary"></p></div>
      <div class="row"><button id="refresh">刷新</button><button class="primary" id="openDesktop">打开浏览器 ↗</button></div>
    </div>
    <div class="grid">
      <div class="stack">
        <section>
          <div class="spread"><h2>Agent 令牌</h2><button class="primary" data-open="create">创建令牌</button></div>
          <div class="list" id="tokens"></div>
        </section>
        <section>
          <div class="spread"><h2>节点配对</h2><div class="row"><button id="generate">生成配对码</button><button data-open="pair">添加节点</button></div></div>
          <div class="list" id="peers"></div>
          <details><summary>发现的候选节点</summary><div class="list" id="discovered"></div></details>
          <p class="error" id="conflicts"></p>
        </section>
        <section><h2>当前连接</h2><div class="list" id="connections"></div></section>
      </div>
      <div class="stack">
        <section>
          <div class="spread"><h2>客户端接入</h2><button data-copy="toml">复制配置</button></div>
          <p>同机接入请运行 <code>neohive install --all</code> 并重新启动客户端。下方配置供远程 Codex 使用。</p>
          <pre id="toml"></pre>
          <p>将配置加入 Codex，并将 Agent 令牌存入客户端环境变量 <code>NEOHIVE_TOKEN</code>。客户端需要能访问此地址并信任 HTTPS 证书。</p>
          <p id="loopback" hidden>当前地址只适用于同机客户端。远端接入时请改用已开放且与证书匹配的地址。</p>
        </section>
        <section>
          <h2>本机身份</h2>
          <div><small>节点 ID</small><pre id="nodeId"></pre></div>
          <div><small>证书指纹 · SHA-256</small><pre id="fingerprint"></pre></div>
          <button data-copy="fingerprint">复制指纹</button>
        </section>
        <section>
          <h2>浏览器桌面</h2>
          <p>登录后点击“打开浏览器”即可进入桌面。单独访问 noVNC 时可使用独立密码，用户名为 <code id="username"></code>。退出管理台不会关闭已打开的桌面。</p>
          <button data-open="password">重设桌面密码</button>
        </section>
      </div>
    </div>
  </div>
  <div class="notice" id="notice" role="status" hidden></div>
</main>
<dialog id="create" aria-labelledby="createTitle">
  <h2 id="createTitle">创建 Agent 令牌</h2>
  <form autocomplete="off">
    <label>名称<input name="name" placeholder="例如 Codex" maxlength="100" required></label>
    <label>有效期<select name="ttl"><option value="3600">1 小时</option><option value="86400">1 天</option><option value="604800">7 天</option><option value="2592000">30 天</option><option value="">长期有效</option></select></label>
    <label>节点<select id="target" name="target"></select></label>
    <label>资源标签（可选）<input name="labels" placeholder="用英文逗号分隔"></label>
    <label><input name="once" type="checkbox"> 仅限一次兑换</label>
    <p class="error" role="alert"></p>
    <div class="actions"><button type="button" data-close>取消</button><button class="primary">创建</button></div>
  </form>
</dialog>
<dialog id="pair" aria-labelledby="pairTitle">
  <h2 id="pairTitle">添加节点</h2>
  <p>先在另一台节点上核对证书指纹，并生成配对码。</p>
  <form autocomplete="off">
    <div class="pair"><label>对端地址<input name="address" required placeholder="IP 或主机名"></label><label>端口<input name="port" type="number" min="1" max="65535" required></label></div>
    <label>对端 SHA-256 指纹<input name="fingerprint" required></label>
    <label>一次性配对码<input name="code" type="password" autocomplete="off" required></label>
    <p class="error" role="alert"></p>
    <div class="actions"><button type="button" data-close>取消</button><button class="primary">配对</button></div>
  </form>
</dialog>
<dialog id="password" aria-labelledby="passwordTitle">
  <h2 id="passwordTitle">重设桌面密码</h2>
  <form autocomplete="off">
    <label>新密码<input name="password" type="password" required minlength="8" autocomplete="new-password"></label>
    <label>重复新密码<input name="repeat" type="password" required minlength="8" autocomplete="new-password"></label>
    <p class="error" role="alert"></p>
    <div class="actions"><button type="button" data-close>取消</button><button class="primary">保存密码</button></div>
  </form>
</dialog>
<dialog id="reveal" aria-labelledby="revealTitle">
  <h2 id="revealTitle"></h2><p id="expiration"></p>
  <pre id="secret"></pre><p>请立即妥善保存，关闭后无法再次查看。</p>
  <div class="actions"><button data-close>关闭</button><button class="primary" data-copy="secret">复制</button></div>
</dialog>
<script>
"use strict";
const $ = id => document.getElementById(id);
const show = (id, text) => { $(id).textContent = text; };
const date = ts => ts ? new Date(ts * 1000).toLocaleString("zh-CN", {hour12:false}) : "长期有效";
let token = "", timer;
function notify(message) {
  clearTimeout(timer);
  show("notice", message);
  $("notice").hidden = false;
  timer = setTimeout(() => { $("notice").hidden = true; }, 4500);
}
function logout() {
  token = "";
  $("admin").value = "";
  show("secret", "");
  location.reload();
}
$("logout").onclick = () => api("logout", "POST").finally(logout);
window.addEventListener("pagehide", () => { token = ""; show("secret", ""); $("panel").hidden = true; });
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

async function api(path, method="GET", body) {
  const headers = {Authorization:"Bearer " + token};
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/v1/" + path, {
    method, headers, body:JSON.stringify(body), cache:"no-store", credentials:path === "desktop" ? "same-origin" : "omit", redirect:"error"
  });
  if (response.status === 401) {
    if (!$("panel").hidden) logout();
    throw new Error("管理员令牌无效，请重新登录。");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || "操作失败，HTTP " + response.status);
  return data;
}
function action(button, run, error) {
  button.disabled = true;
  if (error) error.textContent = "";
  Promise.resolve().then(run).catch(e => {
    if (error && error.getClientRects().length) error.textContent = e.message;
    else if (error && error.closest("dialog")?.open) error.textContent = e.message;
    else if (error === $("loginError")) error.textContent = e.message;
    else notify(e.message);
  }).finally(() => { button.disabled = false; });
}
function list(id, items, empty, render) {
  const box = $(id);
  box.replaceChildren();
  if (!items.length) box.append(Object.assign(document.createElement("p"), {textContent:empty}));
  for (const item of items) {
    const [title, info, ...actions] = render(item);
    const line = document.createElement("div"), text = document.createElement("div");
    line.className = "item";
    text.append(Object.assign(document.createElement("strong"), {textContent:title}),
      document.createElement("br"), Object.assign(document.createElement("small"), {textContent:info}));
    line.append(text);
    while (actions.length) {
      const [label, run] = actions.splice(0, 2);
      if (!label) continue;
      const button = document.createElement("button");
      button.textContent = label;
      button.onclick = () => action(button, run);
      line.append(button);
    }
    box.append(line);
  }
}
function remove(path, message) {
  return async () => {
    if (!confirm(message)) return;
    await api(path, "DELETE");
    await refresh();
  };
}
function renderToken(t) {
  const expired = t.expires_at && t.expires_at * 1000 <= Date.now();
  const used = t.max_uses && t.uses >= t.max_uses;
  const state = t.revoked_at ? "已吊销" : expired ? "已过期" : used ? "已兑换" :
    (t.kind === "once" ? "一次性 · " : "") + (t.expires_at ? "到期 " : "") + date(t.expires_at);
  return [t.name || "未命名", t.token_id + " · " + state, !t.revoked_at && !expired && "吊销",
    remove("tokens/" + encodeURIComponent(t.token_id), "吊销此令牌并终止它的连接？")];
}
async function refresh() {
  const [status, nodes, tokens, connections] = await Promise.all(
    ["status", "nodes", "tokens", "connections"].map(path => api(path))
  );
  const ready = status.neo.ready;
  show("name", status.name);
  show("ready", ready ? "Neo 就绪" : "Neo 未就绪");
  $("ready").classList.toggle("good", ready);
  show("summary", "v" + status.version + " · 更新于 " + new Date().toLocaleTimeString("zh-CN"));
  show("nodeId", status.node_id);
  show("fingerprint", status.display_fingerprint);
  show("username", status.novnc.username);
  $("pair").querySelector("[name=port]").defaultValue = location.port || "443";
  $("target").replaceChildren(new Option("自动选择", ""), new Option("本机 · " + status.name, status.node_id));
  for (const peer of nodes.peers) {
    if (peer.can_access_peer) $("target").add(new Option(peer.name, peer.node_id));
  }
  list("tokens", tokens, "暂无令牌。创建后可用于接入 MCP。", renderToken);
  list("connections", connections.filter(c => !c.closed_at && c.expires_at * 1000 > Date.now()),
    "当前没有活动连接。", c => [c.target_name, (c.target_kind === "local" ? "本机" : "远端") +
      " · " + c.connection_id + " · 到期 " + date(c.expires_at)]);
  list("peers", nodes.peers, "尚未配对。可在此生成配对码，交给另一台节点使用。", p => [
    p.name, p.address + ":" + p.port + " · " + (p.pair_state === "paired" ? "双向配对" : "未完成配对") +
      " · " + (!p.status_fresh ? "状态已过期" : p.neo_ready ? "就绪" : "未就绪"),
    "改地址", async () => {
      const address = prompt("对端 IP 或域名（将校验证书指纹）", p.address);
      if (!address) return;
      const port = prompt("对端 HTTPS 端口", p.port);
      if (!port) return;
      await api("nodes/" + encodeURIComponent(p.node_id), "PATCH", {address:address.trim(),port:Number(port)});
      await refresh();
      notify("已验证对端身份并更新地址");
    },
    "解除", remove("nodes/" + encodeURIComponent(p.node_id), "解除配对并撤销此节点的访问权限？")
  ]);
  list("discovered", nodes.discovered, "没有发现候选节点。", p => [p.name, p.address + ":" + p.port,
    "填入地址", () => {
      const form = $("pair").querySelector("form");
      form.elements.address.value = p.address;
      form.elements.port.value = p.port;
      $("pair").showModal();
    }]);
  show("conflicts", nodes.conflicts.length ? "发现节点身份冲突，请核对节点 ID 和证书指纹。" : "");
}
$("loginForm").onsubmit = event => {
  event.preventDefault();
  action(event.submitter, async () => {
    token = $("admin").value.trim();
    $("admin").value = "";
    try {
      if (token.startsWith("nhsetup_")) token = (await api("login", "POST")).token;
      await refresh();
    } catch (error) { token = ""; throw error; }
    $("login").hidden = true;
    $("panel").hidden = $("logout").hidden = false;
  }, $("loginError"));
};
if (location.hash.startsWith("#nhsetup_")) {
  $("admin").value = location.hash.slice(1);
  history.replaceState(null, "", "/");
  $("loginForm").requestSubmit($("loginForm").querySelector("button"));
}
const desktopUrl = "/vnc/vnc.html?autoconnect=true&resize=scale&path=vnc%2Fwebsockify";
if (location.hash.startsWith("#nhweb_desktop_")) {
  const code = location.hash.slice(1);
  history.replaceState(null, "", "/");
  $("login").hidden = true;
  notify("正在连接浏览器桌面…");
  fetch("/api/v1/desktop", {
    method:"POST", headers:{Authorization:"Bearer " + code}, redirect:"error"
  }).then(response => {
    if (!response.ok) throw new Error();
    location.replace(desktopUrl);
  }).catch(() => {
    $("notice").hidden = true;
    $("login").hidden = false;
    show("loginError", "桌面连接失败，请重新运行 neohive assist。");
  });
}
$("openDesktop").onclick = event => {
  const tab = window.open("about:blank", "_blank");
  if (!tab) return notify("请允许此站点打开新标签页。");
  tab.opener = null;
  action(event.currentTarget, async () => {
    try {
      await api("desktop", "POST");
      tab.location.replace(desktopUrl);
    } catch (error) {
      tab.close();
      throw error;
    }
  });
};
$("refresh").onclick = () => action($("refresh"), refresh);
function reveal(title, value, expires) {
  show("revealTitle", title);
  show("expiration", expires ? "有效期至 " + date(expires) : "长期有效");
  show("secret", value);
  $("reveal").showModal();
}
$("generate").onclick = () => action($("generate"), async () => {
  const code = await api("pairing-codes", "POST", {});
  reveal("配对码", code.pairing_code, code.expires_at);
});
function formAction(id, submit) {
  const dialog = $(id), form = dialog.querySelector("form");
  form.onsubmit = event => {
    event.preventDefault();
    action(event.submitter, async () => {
      const data = Object.fromEntries(new FormData(form));
      const result = await submit(data);
      dialog.close();
      if (result) result();
      await refresh();
    }, form.querySelector(".error"));
  };
}
formAction("create", async data => {
  const result = await api("tokens", "POST", {
    name:data.name.trim(), ttl_seconds:Number(data.ttl) || null, once:!!data.once,
    labels:data.labels.split(",").map(x => x.trim()).filter(Boolean), node_id:data.target || null
  });
  return () => reveal("Agent 令牌", result.token, result.expires_at);
});
formAction("pair", async data => {
  const result = await api("nodes/pair", "POST", {
    address:data.address.trim(), port:Number(data.port), fingerprint:data.fingerprint.trim(),
    pairing_code:data.code.trim()
  });
  return () => notify(result.complete ? "配对成功" : "配对尚未完成，请检查双方的连接。");
});
formAction("password", async data => {
  if (data.password !== data.repeat) throw new Error("两次输入的密码不同。");
  const result = await api("novnc-password", "POST", {password:data.password});
  return () => notify(result.nginx_reloaded ? "桌面密码已更新" : "密码已保存，请检查网关是否已重新加载。");
});
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.onclose = () => {
    dialog.querySelector("form")?.reset();
    if (dialog.id === "reveal") show("secret", "");
    const error = dialog.querySelector(".error");
    if (error) error.textContent = "";
  };
}
for (const button of document.querySelectorAll("[data-open]")) {
  button.onclick = () => $(button.dataset.open).showModal();
}
for (const button of document.querySelectorAll("[data-close]")) {
  button.onclick = () => button.closest("dialog").close();
}
for (const button of document.querySelectorAll("[data-copy]")) {
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText($(button.dataset.copy).textContent);
      button.textContent = "已复制";
    } catch {
      button.textContent = "请手动复制";
    }
    setTimeout(() => { button.textContent = button.dataset.copy === "secret" ? "复制" :
      button.dataset.copy === "toml" ? "复制配置" : "复制指纹"; }, 1800);
  };
}
show("toml", '[mcp_servers.neohive]\nurl = "' + location.origin + '/mcp"\nbearer_token_env_var = "NEOHIVE_TOKEN"');
$("loopback").hidden = !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);
</script>
</body>
</html>
"""
