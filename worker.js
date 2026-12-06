// 根路径 "/" 直接返回完整工作台，与 NAS 站点 index.html=workbench.html 的行为一致。
// 同时支持 /share/<view>、/share/report/<id>、/share/review/<date> 友好短链（带或不带 .html 均可访问），
// 直接读取 ASSETS 中对应的轻量化独立分享页，不改变地址栏 URL。
const HOME_KEY = "A股市场结构工作台.html";

function resolveSharePath(pathname) {
  if (!pathname.startsWith("/share/")) return null;
  const sub = pathname.slice("/share/".length).replace(/\/+$/, "");
  if (!sub || sub === "meta.json") return null;
  if (sub.endsWith(".html")) return "/share/" + sub;
  if (sub.startsWith("report/")) return "/share/report-" + sub.slice("report/".length) + ".html";
  if (sub.startsWith("review/")) return "/share/review-" + sub.slice("review/".length) + ".html";
  return "/share/" + sub + ".html";
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/" || url.pathname === "") {
      const asset = await env.ASSETS.fetch(new URL("/" + HOME_KEY, url).toString());
      if (asset.ok) {
        return new Response(asset.body, {
          status: 200,
          headers: {
            "content-type": "text/html; charset=utf-8",
            "cache-control": "no-cache"
          }
        });
      }
      return asset;
    }

    const shareAssetPath = resolveSharePath(url.pathname);
    if (shareAssetPath) {
      const asset = await env.ASSETS.fetch(new URL(shareAssetPath, url).toString());
      if (asset.ok) {
        return new Response(asset.body, {
          status: 200,
          headers: {
            "content-type": "text/html; charset=utf-8",
            "cache-control": "public, max-age=300"
          }
        });
      }
      return asset;
    }

    return env.ASSETS.fetch(request);
  }
};
