/* Dropdown thay cho <select>: mỗi lựa chọn có tên + dòng mô tả, điều khiển được bằng bàn phím.
 *
 *   const dd = new Dropdown(host, { options: [{value, label, hint, disabled}], value, onChange, block, placeholder })
 *   dd.value        // giá trị đang chọn
 *   dd.setOptions(options, value)
 */
import { esc } from "../util.js";

let uid = 0;
const CHECK = '<svg class="dd-check" viewBox="0 0 24 24"><path fill="currentColor" d="m9.5 16.2-4.2-4.2-1.4 1.4 5.6 5.6L21 7.5l-1.4-1.4z"/></svg>';

export class Dropdown {
  constructor(host, { options = [], value, onChange, block = false, placeholder = "Chọn…", label = "", align = "" } = {}) {
    this.id = `dd${++uid}`;
    this.onChange = onChange || (() => {});
    this.placeholder = placeholder;
    this.el = document.createElement("div");
    this.el.className = `dd${block ? " block" : ""}${align === "right" ? " right" : ""}`;
    this.el.innerHTML = `
      <button type="button" class="dd-btn" aria-haspopup="listbox" aria-expanded="false" aria-controls="${this.id}-menu" ${label ? `aria-label="${esc(label)}"` : ""}>
        <span class="dd-val"></span><span class="dd-chev"></span>
      </button>
      <div class="dd-menu hidden" role="listbox" id="${this.id}-menu" tabindex="-1"></div>`;
    host.replaceChildren(this.el);
    this.btn = this.el.querySelector(".dd-btn");
    this.menu = this.el.querySelector(".dd-menu");
    this.hl = -1;

    this.btn.addEventListener("click", () => (this.isOpen ? this.close() : this.open()));
    this.btn.addEventListener("keydown", (e) => this._key(e));
    this.menu.addEventListener("keydown", (e) => this._key(e));
    this._outside = (e) => { if (!this.el.contains(e.target)) this.close(); };
    this.setOptions(options, value);
  }

  get isOpen() { return !this.menu.classList.contains("hidden"); }

  setOptions(options, value = this.value) {
    this.options = options;
    const first = options.find((o) => !o.disabled);
    this.value = options.some((o) => o.value === value) ? value : first ? first.value : undefined;
    this._renderValue();
    this._renderMenu();
  }

  set(value, emit = false) {
    if (value === this.value) return;
    this.value = value;
    this._renderValue();
    this._renderMenu();
    if (emit) this.onChange(value);
  }

  open() {
    if (!this.options.length) return;
    // mở lên trên nếu phía dưới không đủ chỗ
    const r = this.btn.getBoundingClientRect();
    this.el.classList.toggle("up", innerHeight - r.bottom < 260 && r.top > innerHeight - r.bottom);
    this.menu.classList.remove("hidden");
    this.el.classList.toggle("right", r.left + Math.max(this.menu.offsetWidth, 220) > innerWidth - 8);
    this.el.classList.add("open");
    this.btn.setAttribute("aria-expanded", "true");
    this.hl = Math.max(0, this.options.findIndex((o) => o.value === this.value));
    this._highlight();
    document.addEventListener("mousedown", this._outside);
  }

  close(focus = false) {
    this.menu.classList.add("hidden");
    this.el.classList.remove("open");
    this.btn.setAttribute("aria-expanded", "false");
    document.removeEventListener("mousedown", this._outside);
    if (focus) this.btn.focus();
  }

  _renderValue() {
    const o = this.options.find((x) => x.value === this.value);
    this.el.querySelector(".dd-val").innerHTML = o
      ? `<b>${esc(o.label)}</b>${o.hint ? `<small>${esc(o.hint)}</small>` : ""}`
      : `<b class="faint">${esc(this.placeholder)}</b>`;
  }

  _renderMenu() {
    this.menu.innerHTML = this.options.map((o, i) => `
      <div class="dd-opt" role="option" id="${this.id}-o${i}" data-i="${i}"
           aria-selected="${o.value === this.value}" ${o.disabled ? 'aria-disabled="true"' : ""}>
        <b>${esc(o.label)}</b>${CHECK}${o.hint ? `<small class="${o.error ? "err" : ""}">${esc(o.hint)}</small>` : ""}
      </div>`).join("");
    this.menu.querySelectorAll(".dd-opt").forEach((el) => {
      el.addEventListener("mousemove", () => { this.hl = +el.dataset.i; this._highlight(false); });
      el.addEventListener("click", () => this._choose(+el.dataset.i));
    });
  }

  _highlight(scroll = true) {
    this.menu.querySelectorAll(".dd-opt").forEach((el, i) => el.classList.toggle("hl", i === this.hl));
    const cur = this.menu.querySelector(`#${this.id}-o${this.hl}`);
    if (cur) {
      this.btn.setAttribute("aria-activedescendant", cur.id);
      if (scroll) cur.scrollIntoView({ block: "nearest" });
    }
  }

  _choose(i) {
    const o = this.options[i];
    if (!o || o.disabled) return;
    const changed = o.value !== this.value;
    this.value = o.value;
    this._renderValue();
    this._renderMenu();
    this.close(true);
    if (changed) this.onChange(o.value);
  }

  _move(d) {
    const n = this.options.length;
    for (let k = 1; k <= n; k++) {
      const i = (this.hl + d * k + n) % n;
      if (!this.options[i].disabled) { this.hl = i; break; }
    }
    this._highlight();
  }

  _key(e) {
    const k = e.key;
    if (!this.isOpen) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(k)) { e.preventDefault(); this.open(); }
      return;
    }
    if (k === "ArrowDown") { e.preventDefault(); this._move(1); }
    else if (k === "ArrowUp") { e.preventDefault(); this._move(-1); }
    else if (k === "Home") { e.preventDefault(); this.hl = -1; this._move(1); }
    else if (k === "End") { e.preventDefault(); this.hl = this.options.length; this._move(-1); }
    else if (k === "Enter" || k === " ") { e.preventDefault(); this._choose(this.hl); }
    else if (k === "Escape") { e.preventDefault(); this.close(true); }
    else if (k === "Tab") this.close();
  }
}

/** Lựa chọn mô hình cho Dropdown, kèm mô tả / lỗi nạp. */
export function modelOptions(models) {
  return models.map((m) => ({
    value: m.key, label: m.name,
    hint: m.error ? `Lỗi: ${m.error}` : m.description || (m.kind === "mock" ? "Điểm giả lập, chỉ để thử giao diện" : `Checkpoint: ${m.key}`),
    error: !!m.error,
  }));
}
