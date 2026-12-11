/* Hướng dẫn sử dụng từng bước. Tự hiện ở lần mở đầu tiên (mỗi trang một lần),
 * mở lại bằng nút "Hướng dẫn" trên thanh trên cùng. */
import { esc } from "../util.js";

const TOURS = {
  main: [
    { title: "Chào mừng đến VadCLIP Demo",
      text: "Web minh họa mô hình VadCLIP phát hiện bất thường trong video giám sát. Đi qua vài bước để làm quen, mất khoảng 1 phút." },
    { el: '[data-tour="source"]', title: "1. Chọn video",
      text: "Tải video mới lên, chọn video mẫu UCF-Crime (có sẵn ground truth), hoặc dùng lại video đã tải lên trước đó." },
    { el: '[data-tour="model"]', title: "2. Chọn mô hình rồi bấm Phân tích",
      text: "Mỗi checkpoint là một mô hình: VadCLIP gốc, bản cải tiến… Cùng video và mô hình đã chạy rồi thì kết quả được dùng lại ngay." },
    { el: 'a[data-route="history"]', title: "Lịch sử",
      text: "Mọi lần chạy được lưu cùng chỉ số. Tích chọn nhiều lần chạy trên cùng một video để so sánh." },
    { el: 'a[data-route="compare"]', title: "So sánh mô hình",
      text: "Chạy nhiều mô hình trên cùng video: đồ thị chồng nhau, dải cảnh báo theo từng mô hình và bảng chênh lệch chỉ số." },
    { el: "#btn-theme", title: "Chế độ sáng / tối", text: "Chuyển giao diện sáng hoặc tối. Lựa chọn được ghi nhớ." },
    { el: "#btn-tour", title: "Xem lại bất cứ lúc nào", text: "Bấm nút này để mở lại hướng dẫn của trang đang xem." },
  ],
  run: [
    { el: '[data-tour="player"]', title: "Video gốc và overlay",
      text: "Chế độ Song song: bên trái là video gốc, bên phải là overlay của VadCLIP — viền đỏ khi vượt ngưỡng, loại bất thường và đường điểm toàn video." },
    { el: '[data-tour="controls"]', title: "Nhánh và ngưỡng",
      text: "Chọn điểm từ nhánh C (phân loại) hoặc nhánh A (căn chỉnh video–văn bản) và kéo ngưỡng cảnh báo. Thay đổi áp dụng cho mọi tab." },
    { el: '[data-tour="chart"]', title: "Điểm theo thời gian",
      text: "Vùng đỏ là đoạn cảnh báo, dải xanh dưới đáy là ground truth. Bấm vào bất kỳ điểm nào trên đồ thị để tua video tới đó." },
    { el: '[data-tour="segments"]', title: "Các đoạn cảnh báo",
      text: "Mỗi đoạn có loại bất thường dự đoán và (nếu có ground truth) được đánh giá Đúng hay Cảnh báo sai. Bấm một dòng để tua." },
    { el: "#tabs", title: "Chỉ số, phân tích lỗi và xuất",
      text: "Chỉ số: AUC, AP, IoU, độ trễ. Phân tích lỗi: đoạn cảnh báo sai và bỏ sót. Xuất: báo cáo HTML/PDF và CSV." },
  ],
};

let current = null;

export function tourFor(hash = location.hash) {
  return /^#\/runs\//.test(hash) ? "run" : "main";
}

export function startTour(force = false, name = tourFor()) {
  if (current) return;
  const key = `vad-tour-${name}`;
  if (!force) {
    try { if (localStorage.getItem(key)) return; } catch { return; }
    if (name === "main" && !/^#?\/?$/.test(location.hash.replace(/^#/, ""))) return;
  }
  const steps = TOURS[name].filter((s) => !s.el || document.querySelector(s.el));
  if (!steps.length) return;
  current = new Tour(steps, () => {
    try { localStorage.setItem(key, "1"); } catch { /* ignore */ }
    current = null;
  });
}

class Tour {
  constructor(steps, onEnd) {
    this.steps = steps; this.i = 0; this.onEnd = onEnd;
    this.spot = document.createElement("div");
    this.spot.className = "tour-spot";
    this.pop = document.createElement("div");
    this.pop.className = "tour-pop";
    this.pop.setAttribute("role", "dialog");
    document.body.append(this.spot, this.pop);
    this._place = () => this.place();
    this._key = (e) => {
      if (e.key === "Escape") this.end();
      if (e.key === "ArrowRight") this.go(1);
      if (e.key === "ArrowLeft") this.go(-1);
    };
    window.addEventListener("resize", this._place);
    window.addEventListener("scroll", this._place, true);
    document.addEventListener("keydown", this._key);
    this.show();
  }

  go(d) {
    const n = this.i + d;
    if (n < 0) return;
    if (n >= this.steps.length) return this.end();
    this.i = n;
    this.show();
  }

  show() {
    const s = this.steps[this.i], last = this.i === this.steps.length - 1;
    this.pop.innerHTML = `
      <div class="tour-top"><span class="mono">${this.i + 1} / ${this.steps.length}</span>
        <span class="tour-dots">${this.steps.map((_, k) => `<i class="${k === this.i ? "on" : ""}"></i>`).join("")}</span></div>
      <h3>${esc(s.title)}</h3><p>${esc(s.text)}</p>
      <div class="tour-actions">
        ${last ? "" : '<button class="btn ghost sm" data-a="skip">Bỏ qua</button>'}
        <span class="grow"></span>
        ${this.i ? '<button class="btn ghost sm" data-a="back">Quay lại</button>' : ""}
        <button class="btn primary sm" data-a="next">${last ? "Bắt đầu dùng" : "Tiếp"}</button>
      </div>`;
    this.pop.querySelectorAll("[data-a]").forEach((b) => (b.onclick = () =>
      ({ skip: () => this.end(), back: () => this.go(-1), next: () => this.go(1) })[b.dataset.a]()));
    const el = s.el && document.querySelector(s.el);
    if (el) el.scrollIntoView({ block: "center", behavior: "instant" });
    this.place();
    this.pop.querySelector('[data-a="next"]').focus();
  }

  place() {
    const s = this.steps[this.i], el = s.el && document.querySelector(s.el);
    const pw = this.pop.offsetWidth, ph = this.pop.offsetHeight, vw = innerWidth, vh = innerHeight, gap = 12;
    if (!el) {
      this.spot.style.cssText = `left:${vw / 2}px;top:${vh / 2}px;width:0;height:0`;
      this.pop.style.left = `${(vw - pw) / 2}px`;
      this.pop.style.top = `${(vh - ph) / 2}px`;
      return;
    }
    const r = el.getBoundingClientRect(), pad = 6;
    this.spot.style.cssText = `left:${r.left - pad}px;top:${r.top - pad}px;width:${r.width + pad * 2}px;height:${r.height + pad * 2}px`;
    const fits = (x, y) => x >= 8 && y >= 8 && x + pw <= vw - 8 && y + ph <= vh - 8;
    const cands = [
      [r.left, r.bottom + gap], [r.left, r.top - ph - gap],           // dưới, trên
      [r.right + gap, r.top], [r.left - pw - gap, r.top],             // phải, trái
      [r.right - pw, r.bottom + gap], [r.right - pw, r.top - ph - gap],
    ];
    let [left, top] = cands.find(([x, y]) => fits(x, y)) || [vw - pw - 16, vh - ph - 16];
    left = Math.min(Math.max(8, left), vw - pw - 8);
    top = Math.min(Math.max(8, top), vh - ph - 8);
    this.pop.style.left = `${left}px`;
    this.pop.style.top = `${top}px`;
  }

  end() {
    window.removeEventListener("resize", this._place);
    window.removeEventListener("scroll", this._place, true);
    document.removeEventListener("keydown", this._key);
    this.spot.remove();
    this.pop.remove();
    this.onEnd();
  }
}
