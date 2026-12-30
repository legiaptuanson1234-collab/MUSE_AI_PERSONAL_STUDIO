// Chạy trước khi vẽ trang để không bị chớp màu. Cài đặt thật nằm ở máy chủ, đây chỉ là bản nhớ tạm.
(() => {
  let theme = "dark";
  try { theme = localStorage.getItem("studio-theme") || "dark"; } catch { /* bộ nhớ trình duyệt bị tắt */ }
  if (theme === "system") theme = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
})();
