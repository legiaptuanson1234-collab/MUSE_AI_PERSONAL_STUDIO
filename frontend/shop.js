// Phần bán hàng của chủ Studio: việc cần xử lý, khách hàng, video mẫu, giá và nhận tiền.
import { api, attempt, bonusOf, button, choices, confirmBox, copy, count, el, empty, field, head, MODE, openDialog, select, state, STATUS, toast, when } from "./ui.js";
import { countFiles, shareById } from "./themmau.js";

const KEEPS = [[2, "2 phút"], [3, "3 phút"], [5, "5 phút"], [10, "10 phút"], [15, "15 phút"], [30, "30 phút"], [60, "1 giờ"], [180, "3 giờ"], [720, "12 giờ"]];

const money = (v) => `${count(Math.round(v))}₫`;
const TOKEN = 50;  // 1 token = 50₫, khớp TOKEN_VND trong config.py
const token = (v) => `${count(Math.trunc(v / TOKEN))} token`;
const STANDING = { active: ["completed", "Đang dùng"], paused: ["waiting", "Tạm dừng"], locked: ["failed", "Đã khoá"] };
const KIND = { auto: "Video lỗi", report: "Khách báo", blocked: "Nội dung bị chặn", system: "Chưa nhận được video", bank: "Tiền vào cần xem" };
const standing = (u) => el("span", { className: `status ${STANDING[u.status][0]}` }, STANDING[u.status][1]);
const switchBox = (checked, text, onchange) => { const box = el("input", { type: "checkbox", checked, onchange: () => onchange(box.checked) }); return el("label", { className: "check" }, box, el("span", {}, text)); };

/** Bọc một trang: chưa có tài khoản chủ thì mời tạo, thay vì hiện trang trống. */
const guarded = (page) => ({ ...page, async open(main, arg) {
  if (!state.auth.accounts_on) {
    main.append(empty("Tạo tài khoản chủ trước", "Phần này dành cho việc bán cho khách. Tạo tài khoản chủ xong thì Studio bắt đầu yêu cầu đăng nhập, video cũ của bạn vẫn giữ nguyên.", el("a", { className: "primary", href: "login.html" }, "Tạo tài khoản chủ")));
    return;
  }
  await page.open(main, arg);
} });

// --- Việc cần xử lý -------------------------------------------------------------------------------------

let box, closed = false, drawn = "";
async function drawInbox(force) {
  const data = await api(`/api/admin/inbox?closed=${closed}`), key = JSON.stringify(data);
  if (!box?.isConnected || (key === drawn && !force)) return;
  drawn = key;
  const again = () => { drawInbox(true); document.dispatchEvent(new Event("jobs-changed")); };
  const topup = (t) => el("li", { className: "panel" }, el("div", { className: "between" }, el("b", {}, `Nạp ${money(t.amount)}`), el("span", { className: "hint" }, when(t.created_at))),
    el("p", {}, `${t.user_name} (${t.username}), nội dung chuyển khoản `, el("b", { className: "code" }, t.code)),
    el("p", { className: t.phase === "sent" && !data.auto ? "notice" : "hint" }, data.auto ? "Tiền về đúng mã và đúng số thì Studio tự cộng, bạn không cần làm gì. Chỉ bấm Đã nhận tiền khi khoản này bị báo lệch." : t.phase === "sent" ? "Khách báo đã chuyển. Mở ứng dụng ngân hàng, tìm đúng nội dung này, thấy tiền rồi mới bấm xác nhận." : t.phase === "expired" ? "Mã QR đã hết hạn, khách chưa báo chuyển. Nếu thấy tiền về với nội dung này thì vẫn xác nhận được." : "Khách chưa báo đã chuyển. Thấy tiền về rồi mới bấm xác nhận."),
    el("div", { className: "actions" }, button("Đã nhận tiền", () => received(t, data.bonus_tiers, again), "primary"), button("Không nhận được", async () => {
      if (await confirmBox("Từ chối yêu cầu nạp?", `Khách ${t.user_name} sẽ thấy yêu cầu ${t.code} không được nhận.`, "Từ chối", true)) { await attempt(() => api(`/api/admin/topups/${t.id}`, { json: { note: "Không tìm thấy khoản chuyển này" } })); again(); }
    })));
  const ticket = (t) => el("li", { className: "panel" }, el("div", { className: "between" }, el("b", {}, `${KIND[t.kind]}${t.reason ? `: ${t.reason.title} (${t.reason.code})` : ""}`), el("span", { className: "hint" }, `${t.code} · ${when(t.created_at)}`)),
    el("p", { className: "hint" }, t.kind === "system" ? "Khách bấm tạo nhưng hệ thống từ chối. Chưa ai bị trừ tiền." : [t.user_name || (t.kind === "bank" ? "Chưa rõ khách nào" : "Video của bạn"), t.job ? `video ${t.job.code}` : null, t.job?.price_vnd != null ? `${t.job.price_vnd ? money(t.job.price_vnd) : "lượt miễn phí"}, ${t.job.refunded ? "đã hoàn" : "chưa hoàn"}` : null].filter(Boolean).join(" · ")),
    t.job ? el("a", { className: "link two", href: `#video/${t.job_id}` }, t.job.prompt) : null,
    t.kind === "auto" ? el("p", { className: "error" }, t.job?.error || t.message) : el("p", { className: t.kind === "system" ? "error" : "" }, t.message),
    t.job?.remote_error ? el("p", { className: "hint" }, `Lời máy chủ: ${t.job.remote_error}`) : null, t.job?.provider_job_id ? el("p", { className: "hint" }, `Mã phía máy chủ: ${t.job.provider_job_id}`) : null,
    t.reason?.fix ? el("p", { className: "notice" }, `Nên làm: ${t.reason.fix}`) : null, t.reply ? el("p", { className: "hint" }, `Đã trả lời: ${t.reply}`) : null,
    closed ? null : el("div", { className: "actions" },
      t.kind === "report" ? button("Trả lời", () => answer(t, again), "primary") : null,
      t.job?.price_vnd != null && !t.job.refunded && !["waiting", "processing"].includes(t.job.status) ? button("Hoàn tiền", async () => {
        if (await confirmBox("Hoàn tiền video này?", `${t.job.price_vnd ? `${money(t.job.price_vnd)} sẽ về ví của` : "Một lượt miễn phí được trả lại cho"} ${t.user_name}. Không rút lại được bằng nút này.`, "Hoàn tiền")) { await attempt(() => api(`/api/admin/jobs/${t.job_id}/refund`, { method: "POST" }), "Đã hoàn tiền."); again(); }
      }) : null, t.user_id && (t.kind === "blocked" || t.kind === "bank") ? el("a", { className: "ghost", href: `#customers/${t.user_id}` }, "Xem khách") : null,
      button("Đã xử lý", async () => { await attempt(() => api(`/api/admin/tickets/${t.id}`, { json: {} })); again(); }, t.kind === "report" ? "ghost" : "primary")));
  const late = data.topups.filter((t) => t.phase === "expired"), live = data.topups.filter((t) => t.phase !== "expired").sort((a, b) => (b.phase === "sent") - (a.phase === "sent"));
  const rest = late.length ? [el("li", {}, el("details", {}, el("summary", {}, `Mã nạp hết hạn, khách chưa báo chuyển (${late.length})`), el("ul", { className: "inbox" }, late.map(topup))))] : [];
  box.replaceChildren(...(live.length || data.tickets.length || late.length ? [...live.map(topup), ...data.tickets.map(ticket), ...rest] : [el("li", {}, empty(closed ? "Chưa có gì" : "Không còn việc nào", closed ? "" : "Yêu cầu nạp tiền, video lỗi và tin của khách sẽ hiện ở đây."))]));
}
function received(t, tiers, again) {
  const amount = el("input", { type: "text", inputMode: "numeric", value: String(t.amount) }), extra = el("p", { className: "hint" });
  const draw = () => { const v = Number(amount.value.replace(/\D/g, "")), b = bonusOf(tiers, v); extra.textContent = b.extra ? `Tặng thêm ${b.percent}% là ${token(b.extra)}. Ví khách được cộng ${token(v + b.extra)}.` : `Ví khách được cộng ${token(v)}.`; };
  amount.oninput = draw;
  draw();
  const dialog = openDialog("Xác nhận đã nhận tiền", el("p", {}, `Khách ${t.user_name}, nội dung ${t.code}.`), field("Số tiền thật sự nhận được", amount, "Sửa lại nếu khách chuyển khác số đã đặt."), extra,
    el("div", { className: "actions end" }, button("Thôi", () => dialog.close()), button("Cộng vào ví", async () => {
      if (await attempt(() => api(`/api/admin/topups/${t.id}`, { json: { received: Number(amount.value.replace(/\D/g, "")) } }), "Đã cộng tiền vào ví khách.")) { dialog.close(); again(); }
    }, "primary")));
}
function answer(t, again) {
  const text = el("textarea", { rows: 4, maxLength: 1000 });
  const dialog = openDialog(`Trả lời ${t.user_name}`, el("p", { className: "hint" }, t.message), field("Nội dung", text), el("div", { className: "actions end" }, button("Thôi", () => dialog.close()), button("Gửi và đóng phiếu", async () => {
    if (await attempt(() => api(`/api/admin/tickets/${t.id}`, { json: { reply: text.value } }), "Đã trả lời.")) { dialog.close(); again(); }
  }, "primary")));
  text.focus();
}
export const inbox = guarded({
  async open(main) {
    const tabs = el("div");
    const draw = () => tabs.replaceChildren(choices("Lọc", [["false", "Cần xử lý"], ["true", "Đã xử lý"]], String(closed), (v) => { closed = v === "true"; draw(); drawInbox(true); }));
    draw();
    box = el("ul", { className: "inbox" });
    main.append(head("Việc cần xử lý", "Khách nạp tiền, video lỗi, khách báo lỗi và nội dung bị chặn.", tabs), box);
    await drawInbox(true);
  },
  update: () => state.auth.accounts_on ? drawInbox() : null,
});

// --- Khách hàng --------------------------------------------------------------------------------------------

export const customers = guarded({
  async open(main, id) {
    if (/^[0-9a-f]{32}$/.test(id)) { await customer(main, id); return; }
    const all = (await api("/api/admin/users")).filter((u) => u.role !== "owner");
    const body = el("tbody"), q = el("input", { type: "search", placeholder: "Tìm email, tên, tên đăng nhập, số điện thoại", "aria-label": "Tìm khách" });
    const draw = () => { const find = q.value.trim().toLowerCase(); body.replaceChildren(...all.filter((u) => `${u.email} ${u.name} ${u.username} ${u.contact}`.toLowerCase().includes(find)).map((u) => el("tr", { className: "link-row", onclick: () => { location.hash = `customers/${u.id}`; } },
      el("td", {}, el("a", { className: "link", href: `#customers/${u.id}` }, u.name), el("p", { className: "hint" }, [u.username, u.email, u.contact].filter(Boolean).join(" · "))), el("td", {}, standing(u), u.blocked ? el("p", { className: "hint" }, `${u.blocked} lần bị chặn`) : null),
      el("td", { className: "num" }, money(u.balance)), el("td", { className: "num" }, money(u.topped)), el("td", { className: "num" }, `${u.videos}`, u.failed ? el("p", { className: "hint" }, `${u.failed} lỗi`) : null), el("td", { className: "nowrap" }, u.last_seen ? when(u.last_seen) : "–")))); };
    q.oninput = draw;
    draw();
    main.append(head("Khách hàng", `${all.length} tài khoản, đang giữ ${money(all.reduce((s, u) => s + u.balance, 0))} trong ví.`, button("Thêm khách", addCustomer, "primary")),
      all.length ? el("div", {}, el("div", { className: "filters" }, q), el("div", { className: "table-wrap" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Khách"), el("th", {}, "Trạng thái"), ["Trong ví", "Đã nạp", "Video"].map((t) => el("th", { className: "num" }, t)), el("th", {}, "Vào gần nhất"))), body)))
        : empty("Chưa có khách nào", "Khách tự tạo tài khoản ở trang đăng nhập, hoặc bạn tạo giúp họ."));
  },
});
/** Nhận tiền tự động. Khoá chỉ dán vào được, không hiện lại ở đâu. */
function autoMoney(first, hasBank) {
  const box = el("section", { className: "panel form" }), key = el("input", { type: "password", autocomplete: "off", maxLength: 512, spellcheck: false });
  const act = async (path, options, done) => { const b = await attempt(() => api(`/api/admin/bank${path}`, options)); if (b) { draw(b); if (done) toast(b.error || done, !!b.error); } else draw(first); };
  const draw = (b) => {
    first = b;
    box.replaceChildren(...[el("div", { className: "between" }, el("h2", {}, "Nhận tiền tự động"), el("span", { className: `status ${b.on ? b.working ? "completed" : "failed" : "waiting"}` }, b.on ? b.working ? "Đang chạy" : "Có vấn đề" : "Đang tắt")),
      el("p", { className: "hint" }, "Studio hỏi SePay xem tiền đã về chưa. Đúng mã và đúng số tiền thì tự cộng ví khách. Sai số tiền, sai mã hoặc chuyển hai lần thì không cộng, báo ở Việc cần xử lý."),
      b.has_key ? null : el("ol", { className: "numbered" }, ["Đăng ký SePay và nối đúng tài khoản ngân hàng đang dùng để nhận tiền.", "Ở SePay, mở Cấu hình Công ty, API Access, bấm Thêm API. Mục IP chọn Mọi IP.", "Chép khoá rồi dán vào ô dưới đây."].map((t) => el("li", {}, t))),
      b.error ? el("p", { className: "error" }, b.error) : null,
      b.other_account ? el("p", { className: "notice" }, "SePay chưa thấy giao dịch nào của số tài khoản bạn đang cho khách chuyển vào. Kiểm tra xem đã nối đúng tài khoản chưa.") : null,
      b.has_key ? el("p", { className: "hint" }, `${b.checked_at ? `Hỏi gần nhất ${when(b.checked_at)}. ` : ""}Đã tự cộng ${count(b.credited.count)} lần, ${money(b.credited.amount)}.`) : null,
      b.has_key ? switchBox(b.on, "Tự cộng ví khi tiền về", (on) => act("/enabled", { json: { on } }, on ? "Đã bật nhận tiền tự động." : "Đã tắt.")) : null,
      hasBank || !b.has_key ? null : el("p", { className: "notice" }, "Hãy lưu ngân hàng và số tài khoản ở mục Nhận tiền trước."),
      field(b.has_key ? "Thay khoá khác" : "Khoá API của SePay", key, "Lưu mã hoá trên máy này. Khách không thấy tên SePay."),
      el("div", { className: "actions" }, button("Lưu và thử khoá", async () => { const v = key.value.trim(); key.value = ""; if (v) await act("/key", { method: "PUT", json: { api_key: v } }, "Khoá dùng được."); else toast("Hãy dán khoá vào ô trước.", true); }, b.has_key ? "ghost" : "primary"),
        b.has_key ? button("Kiểm tra ngay", () => act("/check", { method: "POST" }, "SePay trả lời bình thường.")) : null,
        b.has_key ? button("Xoá khoá", async () => { if (await confirmBox("Xoá khoá SePay?", "Nhận tiền tự động tắt ngay. Bạn vẫn xác nhận tay được.", "Xoá khoá", true)) act("/key", { method: "DELETE" }, "Đã xoá khoá."); }, "danger") : null)].filter(Boolean));
  };
  draw(first);
  return box;
}
function addCustomer() {
  const user = el("input", { type: "text", autocomplete: "off" }), pass = el("input", { type: "text", autocomplete: "off" }), name = el("input", { type: "text" }), mail = el("input", { type: "email", autocomplete: "off" }), contact = el("input", { type: "text" });
  const dialog = openDialog("Thêm khách", el("div", { className: "form" }, field("Tên đăng nhập", user, "Chữ không dấu và số, viết liền."), field("Mật khẩu ban đầu", pass, "Từ 8 ký tự. Khách đổi lại sau trong Trợ giúp."), field("Tên hiển thị", name), field("Email", mail, "Không bắt buộc. Để tìm khách khi cộng ví."), field("Số điện thoại hoặc Zalo", contact)),
    el("div", { className: "actions end" }, button("Thôi", () => dialog.close()), button("Tạo", async () => {
      const made = await attempt(() => api("/api/admin/users", { json: { username: user.value, password: pass.value, name: name.value, email: mail.value, contact: contact.value } }), "Đã tạo tài khoản.");
      if (made) { dialog.close(); location.hash = `customers/${made.id}`; }
    }, "primary")));
}
async function customer(main, id) {
  const d = await api(`/api/admin/users/${id}`), u = d.user;
  const again = async () => { main.replaceChildren(); await customer(main, id); };
  const act = async (path, json, done) => { if (await attempt(() => api(`/api/admin/users/${id}/${path}`, { json }), done)) again(); };
  const setStatus = (status, title, text, yes) => async () => { if (await confirmBox(title, text, yes, status === "locked")) act("status", { status }, "Đã cập nhật."); };
  main.append(el("a", { className: "link back", href: "#customers" }, "Khách hàng"),
    head(u.name, [u.username, u.email || "chưa có email", u.contact, `tạo ${when(u.created_at)}`, u.signup_ip ? `IP ${u.signup_ip}${u.same_ip ? `, trùng ${u.same_ip} tài khoản khác` : ""}` : null].filter(Boolean).join(" · "), standing(u)),
    u.status_note && u.status !== "active" ? el("p", { className: "notice" }, u.status_note) : "",
    el("div", { className: "shop-grid" },
      el("section", { className: "panel form" }, el("h2", {}, "Ví"), el("p", { className: "big-money" }, token(u.balance)), el("p", { className: "hint" }, `Bằng ${money(u.balance)}`), el("div", { className: "actions" }, button("Cộng hoặc trừ token", () => adjust(u, act)))),
      el("section", { className: "panel form" }, el("h2", {}, "Tài khoản"), el("div", { className: "actions" },
        button(u.email ? "Đổi email" : "Thêm email", () => setEmail(u, again)),
        button("Cấp mật khẩu tạm", async () => {
          if (!await confirmBox("Cấp mật khẩu tạm?", "Khách bị đăng xuất ở mọi máy và phải đặt mật khẩu mới khi vào lại.", "Cấp mật khẩu")) return;
          const r = await attempt(() => api(`/api/admin/users/${id}/password`, { method: "POST" }));
          if (r) openDialog("Mật khẩu tạm", el("p", { className: "big-money code" }, r.temporary), el("p", {}, "Chỉ hiện một lần. Chép và gửi riêng cho khách."), button("Sao chép", () => copy(r.temporary), "primary"));
        }),
        u.status === "active" ? button("Tạm dừng", setStatus("paused", "Tạm dừng tài khoản?", "Khách vẫn đăng nhập, xem video và ví, nhưng không tạo video mới được.", "Tạm dừng")) : button("Mở lại", setStatus("active", "Mở lại tài khoản?", "Khách tạo video được như bình thường. Số lần vi phạm đếm lại từ đầu.", "Mở lại"), "primary"),
        u.status !== "locked" ? button("Khoá", setStatus("locked", "Khoá tài khoản?", "Khách bị đăng xuất ngay và không vào lại được. Tiền trong ví vẫn còn ghi, bạn tự thoả thuận với khách.", "Khoá"), "danger") : null))),
    el("section", { className: "section" }, el("h2", {}, `Video (${d.total})`), d.jobs.length ? el("div", { className: "table-wrap" }, el("table", {}, el("tbody", {}, d.jobs.map((j) => el("tr", {}, el("td", { className: "nowrap" }, el("b", { className: "code" }, j.code), el("p", { className: "hint" }, when(j.created_at))),
      el("td", { className: "wide" }, el("a", { className: "link two", href: `#video/${j.id}` }, j.prompt), j.reason ? el("p", { className: "error" }, `${j.reason.title} (${j.reason.code})`) : null), el("td", {}, el("span", { className: `status ${j.status}` }, STATUS[j.status])), el("td", { className: "num" }, j.price_vnd ? money(j.price_vnd) : j.price_vnd === 0 ? "Miễn phí" : "–", j.refunded ? el("p", { className: "hint" }, "đã hoàn") : null)))))) : el("p", { className: "hint" }, "Chưa có video nào.")),
    el("section", { className: "section" }, el("h2", {}, "Lịch sử ví"), d.entries.length ? el("div", { className: "table-wrap" }, el("table", {}, el("tbody", {}, d.entries.map((e) => el("tr", {}, el("td", { className: "nowrap" }, when(e.created_at)), el("td", {}, e.note, e.job_code ? ` ${e.job_code}` : ""), el("td", { className: `num ${e.amount > 0 ? "plus" : ""}` }, `${e.amount > 0 ? "+" : ""}${money(e.amount)}`)))))) : el("p", { className: "hint" }, "Chưa có giao dịch nào.")));
}
function setEmail(u, again) {
  const mail = el("input", { type: "email", autocomplete: "off", maxLength: 120, value: u.email });
  const dialog = openDialog(`Email của ${u.name}`, el("div", { className: "form" }, field("Email", mail, "Mỗi email chỉ dùng cho một tài khoản. Để trống là bỏ email.")),
    el("div", { className: "actions end" }, button("Thôi", () => dialog.close()), button("Lưu", async () => {
      if (await attempt(() => api(`/api/admin/users/${u.id}/email`, { json: { email: mail.value } }), "Đã lưu email.")) { dialog.close(); again(); }
    }, "primary")));
}
function adjust(u, act) {
  const amount = el("input", { type: "text", inputMode: "numeric" }), note = el("input", { type: "text", maxLength: 200 });
  let sign = 1;
  const pick = el("div"), draw = () => pick.replaceChildren(choices("Loại", [[1, "Cộng"], [-1, "Trừ"]], sign, (v) => { sign = v; draw(); }));
  draw();
  const dialog = openDialog(`Ví của ${u.name}`, el("div", { className: "form" }, el("p", { className: "hint" }, [u.username, u.email, u.contact].filter(Boolean).join(" · ")), el("p", {}, `Đang có ${token(u.balance)}, bằng ${money(u.balance)}.`), pick, field("Số token", amount), field("Lý do", note, "Khách nhìn thấy dòng này.")),
    el("div", { className: "actions end" }, button("Thôi", () => dialog.close()), button("Lưu", () => { const v = Number(amount.value.replace(/\D/g, "")) * sign * TOKEN; if (!v || !note.value.trim()) { toast("Hãy nhập số token và lý do.", true); return; } dialog.close(); act("adjust", { amount: v, note: note.value }, "Đã cập nhật ví."); }, "primary")));
}

// --- Video mẫu ------------------------------------------------------------------------------------------------

export const samples = guarded({
  async open(main) {
    const items = await api("/api/samples"), missing = items.filter((s) => !s.video_url && !s.hidden).length;
    const again = async () => { main.replaceChildren(); await samples.open(main); };
    main.append(head("Video mẫu", missing ? `Còn ${missing} mục chưa có video. Khách vẫn dùng được mô tả mẫu.` : "Mọi mục đều đã có video.", button("Thêm loại mới", () => editSample(null, again)), button("Thêm từ video đã tạo", () => pickVideo("Chọn video làm mẫu", (j) => shareById(j.id, again)), "primary")),
      el("div", { className: "cards" }, items.map((s) => el("article", { className: "panel job-card" },
        el("div", { className: "sample" }, s.video_url ? el("video", { src: s.video_url, controls: true, preload: "metadata", playsInline: true }) : el("p", { className: "hint" }, "Chưa có video")),
        el("div", { className: "between" }, el("h2", {}, s.title), s.hidden ? el("span", { className: "hint" }, "Đang ẩn") : null), el("p", { className: "hint" }, s.note), s.prompt ? el("p", { className: "four" }, s.prompt) : null, s.setup ? el("p", { className: "hint" }, [MODE[s.setup.mode], `${s.duration} giây`, s.ratio, countFiles(s.setup.need) && `${countFiles(s.setup.need)}, ${s.setup.files.length ? "khách dùng luôn" : "khách tự thêm"}`].filter(Boolean).join(" · ")) : null,
        el("div", { className: "actions" }, button(s.video_url ? "Thay video" : "Tải video lên", () => uploadSample(s, again), s.video_url ? "ghost" : "primary"), button("Lấy từ thư viện", () => fromLibrary(s, again)),
          s.is_guide ? null : button("Sửa", () => editSample(s, again), "text"),
          s.video_url ? button("Gỡ video", async () => { if (await confirmBox("Gỡ video mẫu này?", "File mẫu bị xoá khỏi máy. Video gốc trong Thư viện, nếu có, không bị ảnh hưởng.", "Gỡ", true)) { release(); await attempt(() => api(`/api/admin/samples/${s.id}/video`, { method: "DELETE" })); again(); } }, "text") : null,
          s.is_guide ? null : button("Xoá mẫu", async () => { if (await confirmBox("Xoá mẫu này?", `"${s.title}" biến mất khỏi trang của khách, không lấy lại được. Video gốc trong Thư viện vẫn còn.`, "Xoá", true)) { release(); await attempt(() => api(`/api/admin/samples/${s.id}`, { method: "DELETE" }), "Đã xoá mẫu."); again(); } }, "text"))))));
  },
});
const release = () => { for (const v of document.querySelectorAll("main video")) { v.pause(); v.removeAttribute("src"); v.load(); } };
function uploadSample(s, again) {
  const file = el("input", { type: "file", accept: "video/mp4", hidden: true });
  file.onchange = async () => { if (!file.files[0]) return; release(); toast("Đang tải lên…"); await attempt(() => api(`/api/admin/samples/${s.id}/video`, { method: "PUT", body: file.files[0] }), "Đã gắn video."); again(); };
  file.click();
}
const fromLibrary = (s, again) => pickVideo(`Chọn video cho ${s.title}`, async (j) => { release(); await attempt(() => api(`/api/admin/samples/${s.id}/from-job`, { json: { job_id: j.id } }), "Đã gắn video."); again(); });
async function pickVideo(title, use) {
  const data = await attempt(() => api("/api/library?status=completed&limit=60"));
  if (!data) return;
  const mine = data.items.filter((j) => !j.is_demo && !j.user_name);
  const dialog = openDialog(title, mine.length ? el("ul", { className: "picks" }, mine.map((j) => el("li", {}, el("button", { type: "button", className: "pick", onclick: () => { dialog.close(); use(j); } }, el("b", {}, `Mã ${j.code}, ${j.duration} giây`), el("span", { className: "two" }, j.prompt))))) : el("p", {}, "Thư viện chưa có video thật nào do bạn tạo."));
}
function editSample(s, again) {
  const title = el("input", { type: "text", value: s?.title || "", maxLength: 80 }), note = el("input", { type: "text", value: s?.note || "", maxLength: 160 }), prompt = el("textarea", { rows: 6, value: s?.prompt || "" });
  const now = { ratio: s?.ratio || "9:16", duration: s?.duration || 4, hidden: s?.hidden || false, ...(s?.setup ? { share_files: s.setup.share } : {}) };
  const dialog = openDialog(s ? "Sửa mục mẫu" : "Thêm loại mới", el("div", { className: "form" }, field("Tên loại", title), field("Mô tả ngắn", note), field("Prompt mẫu cho khách", prompt),
    field("Khung hình", select([["9:16", "Dọc 9:16"], ["16:9", "Ngang 16:9"], ["1:1", "Vuông 1:1"]], now.ratio, (v) => { now.ratio = v; })), field("Số giây", select([...new Set([4, 5, 6, 8, 9, 10, 15, now.duration])].sort((a, b) => a - b).map((n) => [n, `${n} giây`]), now.duration, (v) => { now.duration = Number(v); })),
    switchBox(now.hidden, "Ẩn khỏi trang của khách", (v) => { now.hidden = v; }), s?.setup && countFiles(s.setup.need) ? switchBox(now.share_files, `Cho khách dùng luôn ${countFiles(s.setup.need)} của video gốc`, (v) => { now.share_files = v; }) : null),
  el("div", { className: "actions end" }, button("Thôi", () => dialog.close()), button("Lưu", async () => {
    if (await attempt(() => api(`/api/admin/samples${s ? `/${s.id}` : ""}`, { method: s ? "PUT" : "POST", json: { title: title.value, note: note.value, prompt: prompt.value, ...now } }), "Đã lưu.")) { dialog.close(); again(); }
  }, "primary")));
}

// --- Giá và nhận tiền --------------------------------------------------------------------------------------------

export const shop = guarded({
  async open(main) {
    let s = await api("/api/admin/shop");
    const bankState = await api("/api/admin/bank");
    const again = async () => { main.replaceChildren(); await shop.open(main); };
    const save = async (changes) => { const r = await attempt(() => api("/api/admin/shop", { method: "PUT", json: changes }), "Đã lưu."); if (r) { s = r; again(); } };
    const text = (key, label, hint, extra = {}) => { const i = el("input", { type: "text", value: String(s[key] || ""), autocomplete: "off", ...extra }); i.dataset.key = key; return field(label, i, hint); };
    const values = (node) => Object.fromEntries([...node.querySelectorAll("[data-key]")].map((i) => [i.dataset.key, i.value.trim()]));
    const price = el("input", { type: "text", inputMode: "numeric", value: s.price_vnd_per_second || "" }), table = el("div");
    const base = s.cost_vnd_per_second;
    const draw = () => {
      const p = Number(price.value.replace(/\D/g, ""));
      table.replaceChildren(!p ? el("p", { className: "hint" }, base ? `Giá gốc khoảng ${money(base)} mỗi giây. Nhập giá bán để xem lãi.` : "Nhập giá bán mỗi giây.") : el("div", { className: "stack tight" },
        p % TOKEN ? el("p", { className: "notice" }, `Giá phải chia hết cho ${TOKEN}₫ để ra số token chẵn.`) : el("p", {}, `Khách thấy: ${token(p)} mỗi giây.`), base && p < base ? el("p", { className: "notice" }, `Giá này thấp hơn giá gốc ${money(base)}, bán là lỗ.`) : "",
        el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Video"), ["Khách trả", "Giá gốc", "Còn lại"].map((t) => el("th", { className: "num" }, t)))), el("tbody", {}, [4, 10, 30].map((n) => el("tr", {}, el("td", {}, `${n} giây`), el("td", { className: "num" }, money(p * n)), el("td", { className: "num" }, base ? money(base * n) : "–"), el("td", { className: "num" }, base ? money((p - base) * n) : "–"))))),
        el("p", { className: "hint" }, "Phần còn lại chưa trừ thuế, phí ngân hàng và video bạn hoàn tiền.")));
    };
    price.oninput = draw;
    draw();
    const lite = el("input", { type: "text", inputMode: "numeric", value: s.lite_price_vnd || "" });
    const number = (i) => Number(i.value.replace(/\D/g, "")), typed = (value, props) => el("input", { type: "text", inputMode: "numeric", value: value || "", ...props });
    const floor = typed(s.min_margin_percent), every = typed(s.free_every_vnd), least = typed(s.free_min_topup), long = select([5, 8, 10, 12, 15].concat([5, 8, 10, 12, 15].includes(s.free_seconds) ? [] : [s.free_seconds]).sort((a, b) => a - b).map((n) => [n, `${n} giây`]), s.free_seconds, () => drawGain());
    const rows = Array.from({ length: Math.max(4, s.bonus_tiers.length) }, (_, i) => ["amount", "percent"].map((k) => typed(s.bonus_tiers[i]?.[k], { "aria-label": `${k === "amount" ? "Nạp từ" : "Thưởng"}, mức ${i + 1}` })));
    const left = rows.map(() => el("td", { className: "num" })), gets = rows.map(() => el("p", { className: "hint nowrap" })), loss = el("p", { className: "notice", hidden: true });
    const rooms = Array.from({ length: Math.max(2, s.active_tiers.length) }, (_, i) => ["amount", "limit"].map((k) => typed(s.active_tiers[i]?.[k], { "aria-label": `${k === "amount" ? "Nạp tổng từ" : "Video cùng lúc"}, mức ${i + 1}` })));
    const tiers = () => rows.map(([a, b]) => ({ amount: number(a), percent: number(b) })).filter((t) => t.amount && t.percent);
    /** Lãi khi khách nạp đúng mức này rồi tiêu hết cả thưởng lẫn lượt miễn phí. */
    const gain = (paid, percent) => { const all = paid + Math.floor(paid * percent / 100), turns = number(every) && paid >= number(least) ? Math.floor(all / number(every)) : 0; return paid - all / number(price) * base - turns * Number(long.value) * s.gift_cost_vnd; };
    const drawGain = () => {
      let bad = false;
      rows.forEach(([a, b], i) => {
        const paid = number(a), known = paid && number(b) && number(price) && base, v = known ? gain(paid, number(b)) : 0;
        gets[i].replaceChildren(paid ? token(paid + Math.floor(paid * number(b) / 100)) : "");
        left[i].replaceChildren(known ? `${money(v)} (${Math.round(v / paid * 100)}%)` : "–");
        left[i].classList.toggle("error", v < 0);
        bad ||= v < 0;
      });
      loss.hidden = !bad;
      loss.textContent = "Có mức đang lỗ. Hãy giảm thưởng, giảm lượt tặng hoặc tăng giá.";
    };
    for (const i of [...rows.flat(), every, least]) i.oninput = drawGain;
    price.addEventListener("input", drawGain);
    drawGain();
    const offers = el("section", { className: "panel form wide-panel" }, el("h2", {}, "Gói token"), el("p", { className: "hint" }, `1 token = ${TOKEN}₫. Trang ví của khách luôn có gói 50.000₫, cộng thêm mỗi mức bên dưới là một gói. Khách nạp số khác thì được thưởng theo mức gần nhất đã đạt. Để trống là không có.`),
      el("div", { className: "table-wrap" }, el("table", { className: "bonus" }, el("thead", {}, el("tr", {}, el("th", {}, "Nạp từ (₫)"), el("th", {}, "Thưởng (%)"), el("th", { className: "num" }, "Bạn còn lãi"))), el("tbody", {}, rows.map(([a, b], i) => el("tr", {}, el("td", {}, a, gets[i]), el("td", {}, b), left[i]))))), loss,
      el("h3", {}, "Lượt miễn phí"), el("p", { className: "hint" }, `Ví khách không bị trừ, bạn trả giá gốc${s.gift_cost_vnd ? `, khoảng ${money(s.gift_cost_vnd * s.free_seconds)} cho video ${s.free_seconds} giây` : ""}. ${s.gift_lite ? "Video tặng chỉ chạy bằng APIMax, khách thấy tên Muse 2.0. Khách tự chọn độ dài, dài ngắn đều tính 1 lượt. Video tặng chỉ tạo từ mô tả." : "APIMax đang tắt hoặc mất kết nối nên khách tạm chưa dùng được lượt tặng. Lượt của họ vẫn còn."}`),
      field("Chỉ khách đã nạp tổng từ (₫)", least), field("Tặng 1 lượt mỗi khi khách tiêu (₫)", every, "Để trống là không tặng."), field("Mỗi lượt dài tối đa", long),
      field("Lãi thấp nhất cho phép (%)", floor, s.margin_percent == null ? "Để trống là không chặn." : `Hiện tại trường hợp xấu nhất còn lãi ${Math.round(s.margin_percent)}%. Giá hay thưởng làm lãi thấp hơn mức này thì Studio không cho lưu. Để trống là không chặn.`),
      el("div", {}, button("Lưu gói và ưu đãi", () => save({ min_margin_percent: number(floor), bonus_tiers: tiers(), free_every_vnd: number(every), free_min_topup: number(least), free_seconds: Number(long.value) }), "primary")),
      el("p", { className: "hint" }, "Cột lãi tính khi khách tiêu hết tiền thưởng và lượt miễn phí, chưa trừ thuế và phí ngân hàng. Mức mới áp dụng cả cho yêu cầu nạp đang chờ xác nhận."));
    const bin = select([["", s.bank_name && !s.bank_bin ? "Ngân hàng khác" : "Chọn ngân hàng"], ...Object.entries(s.banks).sort((a, b) => a[1].localeCompare(b[1])), ...(s.bank_name && !s.bank_bin ? [] : [["khac", "Ngân hàng khác"]])], s.bank_bin);
    const other = text("bank_name", "Tên ngân hàng", "Ngân hàng này chưa có QR tự động, bạn có thể thêm ảnh QR riêng.");
    const swap = () => { other.hidden = !!s.banks[bin.value] || (!bin.value && !s.bank_name); };
    bin.onchange = swap;
    swap();
    const receive = () => { const v = values(bank), known = s.banks[bin.value]; return { ...v, bank_bin: known ? bin.value : "", bank_name: known || (other.hidden ? "" : v.bank_name) }; };
    const bank = el("div", { className: "form" }, field("Ngân hàng", bin), other, text("bank_account", "Số tài khoản"), text("bank_holder", "Chủ tài khoản"), text("contact", "Liên hệ cho khách", "Số điện thoại hoặc Zalo. Hiện ở trang đăng nhập và Trợ giúp."), text("group_url", "Link nhóm Zalo", "Hiện ở góc trên mọi trang của khách và trong Trợ giúp. Để trống là ẩn."));
    const qr = el("input", { type: "file", accept: "image/png,image/jpeg", hidden: true, onchange: async () => { if (qr.files[0]) { await attempt(() => api("/api/admin/qr", { method: "PUT", body: qr.files[0] }), "Đã lưu mã QR."); again(); } } });
    const backup = el("div", {}, text("backup_dir", "Chép thêm bản sao lưu ra thư mục", "Nên để ổ khác, ví dụ E:\\SaoLuuStudio. Để trống thì chỉ lưu trong storage\\backups."));
    main.append(head("Giá và nhận tiền", null), s.problem ? el("p", { className: "notice" }, `Khách chưa tạo được video. ${s.problem}`) : el("p", { className: "hint" }, "Khách tạo được video."),
      el("dl", { className: "tiles section" }, [["Khách đã nạp", money(s.paid_vnd)], ["Khách đã tiêu", money(s.sold_vnd)], ["Giá gốc đã trả", money(s.cost_vnd)], ["Đã thưởng", money(s.bonus_vnd)], ["Lượt miễn phí đã dùng", s.free_used ? `${count(s.free_used)}, tốn ${money(s.free_vnd)}` : "0"], ["Còn trong ví khách", money(s.owed_vnd)], ["Lãi tạm tính", s.profit_vnd == null ? "–" : money(s.profit_vnd)]].map(([k, v]) => el("div", { className: "tile" }, el("dt", {}, k), el("dd", {}, v)))), el("p", { className: "hint" }, "Lãi tạm tính = tiền khách đã nạp, trừ giá gốc đã trả, trừ giá gốc cho số tiền còn trong ví khách. Đã gồm thưởng và lượt đã dùng, chưa trừ thuế và phí ngân hàng."),
      el("div", { className: "shop-grid section" },
        el("section", { className: "panel form" }, el("h2", {}, "Giá bán"), field("Giá mỗi giây video (₫)", price), table, el("div", {}, button("Lưu giá", () => save({ price_vnd_per_second: Number(price.value.replace(/\D/g, "")) }), "primary")), el("p", { className: "hint" }, `Tổng chi mỗi ngày vẫn theo giới hạn ${state.settings.daily_limit_usd} USD ở trang Chi phí. Chạm giới hạn thì khách tạm thời không tạo được.`)),
        el("section", { className: "panel form" }, el("div", { className: "between" }, el("h2", {}, s.lite_name), el("span", { className: "hint" }, s.lite_open && !s.lite_problem ? "Đang bán" : "Chưa bán")),
          el("p", { className: "hint" }, `Chạy bằng nguồn APIMax, khách chỉ thấy tên ${s.lite_name}. Giá gốc khoảng ${money(s.lite_cost_vnd)} mỗi giây.`), field("Giá mỗi giây video (₫)", lite, `Khách thấy: ${token(s.lite_price_vnd)} mỗi giây. Lãi thấp nhất, tính cả thưởng và lượt miễn phí: ${s.lite_margin_percent == null ? "–" : `${Math.round(s.lite_margin_percent)}%`}.`),
          el("div", {}, button("Lưu giá", () => save({ lite_price_vnd: number(lite) }), "primary")),
          el("p", { className: "notice" }, "Lưu ý: điều khoản APIMax (đọc ngày 31/12/2026) không cho bán lại khi chưa được họ đồng ý. Nếu vẫn bán, nên nạp ít một: bị khoá tài khoản thì tiền đã nạp hầu như không được hoàn."),
          switchBox(s.lite_open, `Bán ${s.lite_name} cho khách`, (v) => save({ lite_open: v })), s.lite_open && s.lite_problem ? el("p", { className: "error" }, "Đã mở nhưng khách chưa dùng được. Kiểm tra key và công tắc APIMax trong Cài đặt.") : ""),
        offers,
        el("section", { className: "panel form" }, el("h2", {}, "Nhận tiền"), el("p", { className: "hint" }, "Khách nhìn thấy thông tin này khi nạp. Chưa bật nhận tiền tự động thì bạn tự xem tiền về rồi bấm xác nhận."), bank,
          el("div", { className: "actions" }, button("Lưu thông tin", () => save(receive()), "primary"), s.auto_qr ? null : button(s.has_qr ? "Thay mã QR" : "Thêm ảnh mã QR", () => qr.click()), qr),
          s.auto_qr ? el("div", { className: "qr-box" }, el("img", { className: "qr", src: `/api/admin/test-qr?t=${Date.now()}`, alt: "Mã QR thử 10.000₫" }), el("p", { className: "notice" }, "Quét thử bằng ứng dụng ngân hàng: tên hiện ra phải đúng tên bạn. Chỉ cần xem, không cần chuyển.")) : null,
          field("Mã QR của khách có hạn", select([5, 10, 15, 30, 60].map((n) => [n, `${n} phút`]), s.topup_minutes, (v) => save({ topup_minutes: Number(v) }))), !s.auto_qr && s.has_qr ? el("img", { className: "qr", src: `/api/my/qr?t=${Date.now()}`, alt: "Mã QR hiện tại" }) : null),
        autoMoney(bankState, s.auto_qr),
        el("section", { className: "panel form" }, el("h2", {}, "Quy định"), switchBox(s.signup_open, "Cho khách tự tạo tài khoản", (v) => save({ signup_open: v })),
          switchBox(s.one_per_ip, "Mỗi IP chỉ tạo được 1 tài khoản", (v) => save({ one_per_ip: v })), el("p", { className: "hint" }, "Người chung wifi hoặc 4G có thể trùng IP. Khách bị chặn oan thì bạn tạo giúp ở trang Khách hàng. Vào từ chính máy này thì không tính."),
          field("Mỗi khách được tạo cùng lúc", select([1, 2, 3, 5, 10].map((n) => [n, `${n} video`]), s.max_active_per_user, (v) => save({ max_active_per_user: Number(v) })), "Mức cho khách nạp ít."),
          el("h3", {}, "Nạp nhiều được tạo nhiều hơn"),
          el("div", { className: "table-wrap" }, el("table", { className: "bonus" }, el("thead", {}, el("tr", {}, el("th", {}, "Nạp tổng từ (₫)"), el("th", {}, "Video cùng lúc"))), el("tbody", {}, rooms.map(([a, b]) => el("tr", {}, el("td", {}, a), el("td", {}, b)))))),
          el("div", {}, button("Lưu mức", () => save({ active_tiers: rooms.map(([a, b]) => ({ amount: number(a), limit: number(b) })).filter((t) => t.amount && t.limit) }))),
          el("p", { className: "hint" }, "Tính theo tiền thật khách đã nạp. Tối đa 10. Mỗi mô hình chạy nhiều nhất 5 video cùng lúc, phần dư xếp hàng chờ."),
          field("Số video tạo cùng lúc", select([1, 2, 3, 4, 5].map((n) => [n, n === 1 ? "1, lần lượt từng video" : `${n} video`]), s.parallel_videos, (v) => save({ parallel_videos: Number(v) })), "Nhiều hơn thì khách chờ ít hơn, nhưng không đối chiếu riêng được số dư của từng video."),
          field("Tạm dừng tài khoản sau", select([1, 2, 3, 5, 10].map((n) => [n, `${n} mô tả bị cấm trong 24 giờ`]), s.strike_limit, (v) => save({ strike_limit: Number(v) }))),
          el("h3", {}, "Tự xoá video của khách"),
          field("Video thường, tính từ lúc tạo xong", select([["0", "Giữ mãi"], ...KEEPS.map(([m, t]) => [`m${m}`, t]), ...[1, 3, 7, 30, 60, 90].map((d) => [`d${d}`, `${d} ngày`])], s.keep_minutes ? `m${s.keep_minutes}` : s.keep_days ? `d${s.keep_days}` : "0", async (v) => {
            const minutes = v[0] === "m" ? Number(v.slice(1)) : 0, days = v[0] === "d" ? Number(v.slice(1)) : 0, text = minutes ? KEEPS.find(([m]) => m === minutes)[1] : `${days} ngày`;
            if ((minutes || days) && !await confirmBox("Tự xoá video của khách?", `Video của khách bị xoá hẳn sau ${text}, không khôi phục được, kể cả khi khách chưa kịp tải. ${minutes && minutes < 15 ? "Khách đang không mở trang lúc video xong sẽ mất video đã trả tiền. " : ""}Video khách đang có được giữ thêm tới 1 ngày. Video của bạn không bị xoá.`, "Bật tự xoá", true)) { again(); return; }
            save({ keep_minutes: minutes, keep_days: days });
          }), "Khách thấy lời nhắc trước khi tạo và đồng hồ đếm ngược trên từng video. Video của bạn không bị xoá."),
          s.keep_minutes ? field("Video ở trang Quy trình, tính từ cảnh cuối cùng", select([[15, "15 phút"], [30, "30 phút"], [60, "1 giờ"], [120, "2 giờ"], [360, "6 giờ"], [720, "12 giờ"], [1440, "24 giờ"]], s.flow_keep_minutes, (v) => save({ flow_keep_minutes: Number(v) })), "Khách còn video đang chờ hoặc đang chạy thì chưa xoá cảnh nào. Mọi video xong mới bắt đầu đếm.") : null,
          el("div", { className: "form" }, el("p", { className: "hint" }, "Database được sao lưu mỗi ngày, giữ 14 bản gần nhất."), backup, el("div", {}, button("Lưu thư mục", () => save(values(backup))))))));
  },
});
