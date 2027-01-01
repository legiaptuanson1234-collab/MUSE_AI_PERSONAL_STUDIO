// Đăng nhập, đăng ký, tạo tài khoản chủ và đổi mật khẩu tạm.
import { tr } from "./lang.js";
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
  const eye = button(tr("Hiện"), () => { const show = box.type === "password"; box.type = show ? "text" : "password"; eye.textContent = show ? tr("Ẩn") : tr("Hiện"); }, "text");
  const node = field(label, box, hint);
  node.append(eye);
  return [box, node];
}

/** Chỉ nhớ tên đăng nhập, không bao giờ nhớ mật khẩu. Tắt sẵn vì có người dùng máy chung. */
const LAST = "last-username";
const lastUser = () => { try { return localStorage.getItem(LAST) || ""; } catch { return ""; } };
const remember = (name) => { try { if (name) localStorage.setItem(LAST, name); else localStorage.removeItem(LAST); } catch { /* lần sau gõ lại */ } };

function login(state) {
  const user = input("username", "text", "username", { autocapitalize: "none", spellcheck: false, value: lastUser() });
  const keepName = el("input", { type: "checkbox", checked: !!user.value });
  const [pass, passField] = secret(tr("Mật khẩu"), "current-password");
  form(tr("Đăng nhập"), state.studio_name, [field(tr("Tên đăng nhập"), user), passField, el("label", { className: "check" }, keepName, el("span", {}, tr("Ghi nhớ tên đăng nhập trên máy này")))], tr("Đăng nhập"),
    async () => { const r = await api("/api/auth/login", { json: { username: user.value, password: pass.value } }); remember(keepName.checked ? user.value.trim() : ""); if (r.user.must_change) change(r.user, pass.value); else go(r.user); },
    state.signup_open ? el("p", {}, tr("Chưa có tài khoản? "), button(tr("Tạo tài khoản"), () => signup(state), "text strong")) : null,
    el("p", { className: "hint" }, tr`Quên mật khẩu? Hãy nhắn quản trị viên để được cấp lại${state.contact ? `: ${state.contact}` : ""}.`));
  if (user.value) pass.focus();
}

function signup(state, owner = false) {
  const user = input("username", "text", "username", { autocapitalize: "none", spellcheck: false });
  const name = input("name", "text", "name", { maxLength: 60 });
  const mail = input("email", "email", "email", { autocapitalize: "none", spellcheck: false, maxLength: 120 });
  const contact = input("contact", "text", "tel", { maxLength: 120 });
  const [pass, passField] = secret(tr("Mật khẩu"), "new-password", tr("Từ 8 ký tự."));
  const code = input("setup-code", "password", "off");
  const agree = el("input", { type: "checkbox" });
  form(owner ? tr("Tạo tài khoản chủ") : tr("Tạo tài khoản"), owner ? tr("Chỉ làm một lần. Sau bước này, ai mở Studio cũng phải đăng nhập.") : tr("Miễn phí. Chỉ trừ token khi tạo video."),
    [owner && state.setup_code_needed ? field(tr("Mã thiết lập"), code, tr("Nằm trong log của Studio trên máy chủ, hoặc là STUDIO_SETUP_TOKEN bạn đã đặt.")) : null, field(tr("Tên đăng nhập"), user, tr("Chữ không dấu và số, viết liền.")), passField, field(tr("Tên hiển thị"), name),
      owner ? null : field("Email", mail, tr("Để quản trị viên tìm đúng tài khoản của bạn khi cần hỗ trợ.")),
      owner ? null : field(tr("Số điện thoại hoặc Zalo (không bắt buộc)"), contact, tr("Để quản trị viên liên hệ khi video hoặc tiền nạp có vấn đề.")),
      owner ? null : el("div", { className: "stack tight" }, el("details", {}, el("summary", {}, tr("Những gì không được tạo")), el("ul", { className: "banned" }, BANNED.map((r) => el("li", {}, r)))),
        el("label", { className: "check" }, agree, el("span", {}, tr("Tôi đồng ý không tạo các nội dung trên, và hiểu rằng quản trị viên xem được video tôi tạo."))))],
    owner ? tr("Tạo tài khoản chủ") : tr("Tạo tài khoản"),
    async () => {
      if (!owner && !mail.value.trim()) throw new Error(tr("Hãy nhập email của bạn."));
      go((await api(owner ? "/api/auth/setup" : "/api/auth/signup", { json: { username: user.value, password: pass.value, name: name.value, contact: contact.value, email: mail.value, accepted_rules: owner || agree.checked, ...(owner ? { setup_code: code.value } : {}) } })).user);
    },
    owner ? el("p", { className: "hint" }, tr("Hãy ghi lại mật khẩu. Nếu quên, chạy file QUEN_MAT_KHAU_CHU trong thư mục Studio trên máy này."))
      : el("p", {}, tr("Đã có tài khoản? "), button(tr("Đăng nhập"), () => login(state), "text strong")));
}

function change(user, old) {
  const [now, nowField] = secret(tr("Mật khẩu hiện tại"), "current-password");
  const [pass, passField] = secret(tr("Mật khẩu mới"), "new-password", tr("Từ 8 ký tự."));
  form(tr("Đặt mật khẩu mới"), user.must_change ? tr("Bạn đang dùng mật khẩu tạm. Hãy đặt mật khẩu của riêng bạn.") : user.name, [old ? null : nowField, passField], tr("Lưu và vào"),
    async () => { go((await api("/api/auth/password", { json: { old: old || now.value, new: pass.value } })).user); });
}

const state = await api("/api/auth/state").catch(() => null);
if (!state) main.append(el("p", { className: "notice" }, tr("Chưa kết nối được. Hãy tải lại trang.")));
else {
  document.title = state.studio_name;
  if (!state.accounts_on) signup(state, true);
  else if (state.user && (state.user.must_change || location.hash === "#password")) change(state.user);
  else if (state.user) go(state.user);
  else login(state);
}
