const KEY = "vad-theme";

export function currentTheme() {
  return document.documentElement.dataset.theme || "light";
}

export function setTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem(KEY, t); } catch { /* chế độ riêng tư */ }
  window.dispatchEvent(new CustomEvent("themechange", { detail: t }));
}

export function initTheme(button) {
  button.addEventListener("click", () => setTheme(currentTheme() === "dark" ? "light" : "dark"));
  // theo hệ thống nếu người dùng chưa chọn
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
    let saved = null;
    try { saved = localStorage.getItem(KEY); } catch { /* ignore */ }
    if (!saved) {
      document.documentElement.dataset.theme = e.matches ? "dark" : "light";
      window.dispatchEvent(new CustomEvent("themechange"));
    }
  });
}
