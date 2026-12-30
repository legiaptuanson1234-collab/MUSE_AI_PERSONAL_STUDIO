// Thư viện prompt và mẫu. Mẫu chỉ được dùng khi người dùng bấm.
import { api, attempt, button, choices, confirmBox, copy, el, empty, field, head, icon, openDialog, select, state } from "./ui.js";
import { usePrompt } from "./create.js";

let box, data = { items: [], categories: {}, templates: [] };
const filter = { q: "", category: "", tag: "" };
const fold = (s) => s.toLowerCase().replaceAll("đ", "d").normalize("NFD").replace(/[̀-ͯ]/g, "");

export async function open(main) {
  box = el("div", { className: "stack" });
  const q = el("input", { type: "search", value: filter.q, placeholder: "Tìm theo tên, nội dung, thẻ", "aria-label": "Tìm prompt", oninput: () => { filter.q = q.value; draw(); } });
  main.append(head("Prompt", "Lưu prompt hay dùng và mẫu theo thể loại.", button("Thêm prompt", () => editPrompt(), "primary")), el("div", { className: "filters" }, q), box);
  await load();
}
export function leave() { box = null; }
async function load() {
  data = await api("/api/prompts");
  if (box) draw();
}

function draw() {
  const words = fold(filter.q).split(/\s+/).filter(Boolean);
  const match = (p) => (!filter.category || p.category === filter.category) && (!filter.tag || p.tags?.includes(filter.tag))
    && words.every((w) => fold([p.title, p.prompt, ...(p.tags || [])].join(" ")).includes(w));
  const tags = [...new Set(data.items.flatMap((p) => p.tags))].sort();
  if (!tags.includes(filter.tag)) filter.tag = "";
  const saved = data.items.filter(match), templates = data.templates.filter((t) => !filter.tag && match(t));
  box.replaceChildren(choices("Nhóm", [["", "Tất cả"], ...Object.entries(data.categories)], filter.category, (v) => { filter.category = v; draw(); }),
    tags.length ? choices("Thẻ", tags.map((t) => [t, `#${t}`]), filter.tag, (t) => { filter.tag = filter.tag === t ? "" : t; draw(); }) : "",
    el("section", {}, el("h2", {}, "Của bạn"), saved.length ? el("div", { className: "prompt-grid" }, saved.map(savedCard))
      : data.items.length ? empty("Không có kết quả", "Thử bỏ bớt điều kiện lọc.") : empty("Chưa lưu prompt nào", "Lưu prompt ưng ý để dùng lại, hoặc chép một mẫu bên dưới.")),
    templates.length ? el("section", {}, el("h2", {}, "Mẫu có sẵn"), el("div", { className: "prompt-grid" }, templates.map((t) => el("article", { className: "panel prompt" }, el("b", {}, t.title), el("p", { className: "hint" }, data.categories[t.category]), el("p", { className: "four" }, t.prompt),
      el("div", { className: "tools" }, button("Đưa sang Tạo video", () => usePrompt(t.prompt), "text"), button("Lưu bản riêng", () => editPrompt({ ...t }), "text")))))) : "");
}
function savedCard(p) {
  const star = button(icon("star"), async () => { await attempt(() => api(`/api/prompts/${p.id}`, { method: "PUT", json: fields({ ...p, favorite: !p.favorite }) })); load(); }, `icon-button star ${p.favorite ? "on" : ""}`, { "aria-label": "Yêu thích", "aria-pressed": String(p.favorite) });
  return el("article", { className: "panel prompt" }, el("div", { className: "between" }, el("b", {}, p.title), star),
    el("p", { className: "hint" }, [data.categories[p.category], ...p.tags.map((t) => `#${t}`)].filter(Boolean).join(" · ") || "Chưa phân nhóm"), el("p", { className: "four" }, p.prompt),
    el("div", { className: "tools" }, button("Đưa sang Tạo video", () => usePrompt(p.prompt, p.negative_prompt), "text"), button("Sao chép", () => copy(p.prompt), "text"), button("Sửa", () => editPrompt(p), "text"),
      button("Xoá", async () => { if (await confirmBox("Xoá prompt này?", `"${p.title}" sẽ bị xoá khỏi thư viện prompt.`, "Xoá", true)) { await attempt(() => api(`/api/prompts/${p.id}`, { method: "DELETE" }), "Đã xoá."); load(); } }, "text")));
}
const fields = ({ title, prompt, negative_prompt = "", category = "", tags = [], favorite = false }) => ({ title, prompt, negative_prompt, category, tags, favorite });

/** Hộp thoại thêm hoặc sửa. p.id có thì là sửa. */
export async function editPrompt(p = {}) {
  if (!Object.keys(data.categories).length) data = await api("/api/prompts");
  const title = el("input", { type: "text", maxLength: 120, required: true, value: p.title || "" });
  const prompt = el("textarea", { rows: 6, required: true, maxLength: state.config.max_prompt_chars, value: p.prompt || "" });
  const negative = el("textarea", { rows: 2, maxLength: 2000, value: p.negative_prompt || "" });
  const category = select([["", "Chưa phân nhóm"], ...Object.entries(data.categories)], p.category || "");
  const tags = el("input", { type: "text", value: (p.tags || []).join(", ") });
  const favorite = el("input", { type: "checkbox", checked: !!p.favorite });
  const form = el("form", { className: "stack", onsubmit: async (e) => {
    e.preventDefault();
    const json = fields({ title: title.value, prompt: prompt.value, negative_prompt: negative.value, category: category.value, tags: [...new Set(tags.value.split(",").map((t) => t.trim()).filter(Boolean))], favorite: favorite.checked });
    if (await attempt(() => api(p.id ? `/api/prompts/${p.id}` : "/api/prompts", { method: p.id ? "PUT" : "POST", json }), "Đã lưu prompt.")) { box_.close(); load(); }
  } }, field("Tên", title), field("Prompt", prompt), field("Negative prompt", negative), field("Nhóm", category), field("Thẻ", tags, "Cách nhau bằng dấu phẩy."),
  el("label", { className: "check" }, favorite, el("span", {}, "Yêu thích")), el("div", { className: "actions end" }, el("button", { type: "submit", className: "primary" }, "Lưu")));
  const box_ = openDialog(p.id ? "Sửa prompt" : "Lưu prompt", form);
  title.focus();
}
