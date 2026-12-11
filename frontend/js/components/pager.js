import { $$, esc } from "../util.js";

/** Thanh phân trang dùng chung cho Lịch sử và Video mẫu.
 *  state: { page (0-based), size, total }, onChange(page, size) */
export function renderPager(host, state, onChange, { unit = "mục", sizes = [10, 20, 50] } = {}) {
  const { page, size, total } = state;
  const pages = Math.max(1, Math.ceil(total / size));
  if (!total) { host.innerHTML = ""; return; }
  const from = page * size + 1, to = Math.min(total, (page + 1) * size);

  // 1 … 4 5 [6] 7 8 … 20
  const nums = [];
  for (let i = 0; i < pages; i++) {
    if (i === 0 || i === pages - 1 || Math.abs(i - page) <= 1) nums.push(i);
    else if (nums.at(-1) !== "gap") nums.push("gap");
  }
  host.innerHTML = `
    <div class="pager">
      <span class="pager-info">${from}–${to} trên ${total} ${esc(unit)}</span>
      <div class="pager-pages">
        <button class="pg" data-p="${page - 1}" ${page === 0 ? "disabled" : ""} aria-label="Trang trước"><i class="ic ic-back"></i></button>
        ${nums.map((n) => n === "gap" ? '<span class="pg-gap">…</span>'
          : `<button class="pg ${n === page ? "on" : ""}" data-p="${n}" ${n === page ? 'aria-current="page"' : ""}>${n + 1}</button>`).join("")}
        <button class="pg next" data-p="${page + 1}" ${page >= pages - 1 ? "disabled" : ""} aria-label="Trang sau"><i class="ic ic-back"></i></button>
      </div>
      <label class="pager-size">Mỗi trang
        <select>${sizes.map((s) => `<option value="${s}" ${s === size ? "selected" : ""}>${s}</option>`).join("")}</select>
      </label>
    </div>`;
  $$("button.pg", host).forEach((b) => (b.onclick = () => onChange(+b.dataset.p, size)));
  host.querySelector("select").onchange = (e) => onChange(0, +e.target.value);
}
