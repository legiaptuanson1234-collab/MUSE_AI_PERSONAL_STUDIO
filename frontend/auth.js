// Đăng nhập, đăng ký, tạo tài khoản chủ và đổi mật khẩu tạm.
import { api, BANNED, button, el, field } from "./ui.js";

const main = document.getElementById("main");
const go = (user) => { location.replace(user.role === "owner" ? "/" : "/app.html"); };

function form(title, sub, fields, label, send, ...after) {
  const error = el("p", { className: "error", role: "alert", hidden: true });
  const submit = el("button", { type: "submit", className: "primary big" }, label);
  const node = el("form", { className: "panel form", noValidate: true, onsubmit: async (e) => {
    e.preventDefault();
    error.hidden = true;
    submit.disabled = true;
    try { await send(); } catch (err) { error.textContent = err.message; error.hidden = false; }
    submit.disabled = false;
  } }, el("div", {}, el("h1", {}, title), sub ? el("p", { className: "hint" }, sub) : null), fields, error, submit, after);
  main.replaceChildren(el("img", { src: "icon.svg", alt: "", width: 44, height: 44 }), node);
  node.querySelector("input")?.focus();
}
const input = (name, type, autocomplete, extra = {}) => el("input", { name, type, autocomplete, maxLength: 128, ...extra });
/** Ô mật khẩu có nút xem, để gõ trên điện thoại đỡ nhầm. */
function secret(label, autocomplete, hint) {
  const box = input("password", "password", autocomplete);
  const eye = button("Hiện", () => { const show = box.type === "password"; box.type = show ? "text" : "password"; eye.textContent = show ? "Ẩn" : "Hiện"; }, "text");
  const node = field(label, box, hint);
  node.append(eye);
  return [box, node];
}

function login(state) {
  const user = input("username", "text", "username", { autocapitalize: "none", spellcheck: false });
  const [pass, passField] = secret("Mật khẩu", "current-password");
  form("Đăng nhập", state.studio_name, [field("Tên đăng nhập", user), passField], "Đăng nhập",
    async () => { const r = await api("/api/auth/login", { json: { username: user.value, password: pass.value } }); if (r.user.must_change) change(r.user, pass.value); else go(r.user); },
    state.signup_open ? el("p", {}, "Chưa có tài khoản? ", button("Tạo tài khoản", () => signup(state), "text strong")) : null,
    el("p", { className: "hint" }, `Quên mật khẩu? Hãy nhắn quản trị viên để được cấp lại${state.contact ? `: ${state.contact}` : ""}.`));
}

function signup(state, owner = false) {
  const user = input("username", "text", "username", { autocapitalize: "none", spellcheck: false });
  const name = input("name", "text", "name", { maxLength: 60 });
  const contact = input("contact", "text", "tel", { maxLength: 120 });
  const [pass, passField] = secret("Mật khẩu", "new-password", "Từ 8 ký tự.");
  const agree = el("input", { type: "checkbox" });
  form(owner ? "Tạo tài khoản chủ" : "Tạo tài khoản", owner ? "Chỉ làm một lần. Sau bước này, ai mở Studio cũng phải đăng nhập." : "Miễn phí. Chỉ trả tiền khi tạo video.",
    [field("Tên đăng nhập", user, "Chữ không dấu và số, viết liền."), passField, field("Tên hiển thị", name),
      owner ? null : field("Số điện thoại hoặc Zalo (không bắt buộc)", contact, "Để quản trị viên liên hệ khi video hoặc tiền nạp có vấn đề."),
      owner ? null : el("div", { className: "stack tight" }, el("details", {}, el("summary", {}, "Những gì không được tạo"), el("ul", { className: "banned" }, BANNED.map((r) => el("li", {}, r)))),
        el("label", { className: "check" }, agree, el("span", {}, "Tôi đồng ý không tạo các nội dung trên, và hiểu rằng quản trị viên xem được video tôi tạo.")))],
    owner ? "Tạo tài khoản chủ" : "Tạo tài khoản",
    async () => { go((await api(owner ? "/api/auth/setup" : "/api/auth/signup", { json: { username: user.value, password: pass.value, name: name.value, contact: contact.value, accepted_rules: owner || agree.checked } })).user); },
    owner ? el("p", { className: "hint" }, "Hãy ghi lại mật khẩu. Nếu quên, chạy file QUEN_MAT_KHAU_CHU trong thư mục Studio trên máy này.")
      : el("p", {}, "Đã có tài khoản? ", button("Đăng nhập", () => login(state), "text strong")));
}

function change(user, old) {
  const [now, nowField] = secret("Mật khẩu hiện tại", "current-password");
  const [pass, passField] = secret("Mật khẩu mới", "new-password", "Từ 8 ký tự.");
  form("Đặt mật khẩu mới", user.must_change ? "Bạn đang dùng mật khẩu tạm. Hãy đặt mật khẩu của riêng bạn." : user.name, [old ? null : nowField, passField], "Lưu và vào",
    async () => { go((await api("/api/auth/password", { json: { old: old || now.value, new: pass.value } })).user); });
}

const state = await api("/api/auth/state").catch(() => null);
if (!state) main.append(el("p", { className: "notice" }, "Chưa kết nối được. Hãy tải lại trang."));
else {
  document.title = state.studio_name;
  if (!state.accounts_on) signup(state, true);
  else if (state.user && (state.user.must_change || location.hash === "#password")) change(state.user);
  else if (state.user) go(state.user);
  else login(state);
}
