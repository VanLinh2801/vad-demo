const BASE = window.VAD_API_BASE || "";

async function req(method, path, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(BASE + path, opts);
  let data = null;
  try { data = await r.json(); } catch { /* không phải JSON */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : `Lỗi ${r.status}`);
  }
  return data;
}

export const api = {
  get: (p) => req("GET", p),
  post: (p, b = {}) => req("POST", p, b),
  put: (p, b) => req("PUT", p, b),
  del: (p) => req("DELETE", p),
  url: (p) => BASE + p,

  /** Tải video lên kèm tiến độ. onProgress(0..1) */
  upload(file, onProgress) {
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      fd.append("file", file);
      const x = new XMLHttpRequest();
      x.open("POST", BASE + "/api/videos");
      x.upload.onprogress = (e) => e.lengthComputable && onProgress && onProgress(e.loaded / e.total);
      x.onload = () => {
        let d = {};
        try { d = JSON.parse(x.responseText); } catch { /* ignore */ }
        x.status < 300 ? resolve(d) : reject(new Error(d.detail || `Lỗi ${x.status}`));
      };
      x.onerror = () => reject(new Error("Mất kết nối khi tải lên"));
      x.send(fd);
    });
  },
};
