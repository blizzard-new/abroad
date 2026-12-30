/* The menus of the navigation bar, on the app and on server-written pages. A mouse opens them on hover, a click or a key
   press opens and keeps them; without this file they are plain disclosures. In the narrow layout they are open lists. */
(() => {
  // At the top of a page the bar stands on the page itself; once the page moves, it floats above as a glass capsule.
  const mark = () => document.documentElement.classList.toggle("is-scrolled", window.scrollY > 4);
  window.addEventListener("scroll", mark, { passive: true });
  mark();

  const menus = [...document.querySelectorAll(".nav-menu")];
  if (!menus.length) return;
  const narrow = window.matchMedia("(max-width: 900px)");
  let timer = 0;

  const close = (menu) => { menu.open = false; delete menu.dataset.hover; };
  const open = (menu) => { menus.forEach((other) => { if (other !== menu) close(other); }); menu.open = true; };
  const sync = () => menus.forEach((menu) => { menu.open = narrow.matches; delete menu.dataset.hover; });
  narrow.addEventListener("change", sync);
  sync();

  menus.forEach((menu) => {
    const summary = menu.querySelector("summary");
    menu.addEventListener("pointerenter", (event) => {
      if (event.pointerType !== "mouse" || narrow.matches) return;
      clearTimeout(timer);
      if (menu.open) return;
      timer = setTimeout(() => { open(menu); menu.dataset.hover = "true"; }, 90);
    });
    menu.addEventListener("pointerleave", (event) => {
      if (event.pointerType !== "mouse" || narrow.matches) return;
      clearTimeout(timer);
      if (menu.dataset.hover) timer = setTimeout(() => close(menu), 220);
    });
    summary.addEventListener("click", (event) => {
      event.preventDefault();
      clearTimeout(timer);
      if (narrow.matches) return;
      // The first click on a menu that hovering opened keeps it; it does not take it away.
      if (menu.open && !menu.dataset.hover) close(menu);
      else { open(menu); delete menu.dataset.hover; }
    });
    menu.addEventListener("focusout", (event) => {
      if (!narrow.matches && event.relatedTarget && !menu.contains(event.relatedTarget)) close(menu);
    });
  });
  document.addEventListener("click", (event) => {
    if (narrow.matches) return;
    menus.forEach((menu) => { if (menu.open && (!menu.contains(event.target) || event.target.closest("a"))) close(menu); });
  });
  document.addEventListener("keydown", (event) => {
    const menu = event.key === "Escape" && !narrow.matches && menus.find((item) => item.open);
    if (!menu) return;
    event.preventDefault();
    clearTimeout(timer);
    close(menu);
    menu.querySelector("summary").focus();
  });

  // Server-written pages fold the whole bar behind one button; the app has its drawer for that.
  const bar = document.querySelector(".reading-header");
  const toggle = bar?.querySelector(".reading-menu-toggle");
  if (!toggle) return;
  bar.classList.add("has-toggle");
  toggle.hidden = false;
  const show = (on) => {
    bar.classList.toggle("is-open", on);
    toggle.setAttribute("aria-expanded", String(on));
    toggle.setAttribute("aria-label", on ? "關閉選單" : "開啟選單");
  };
  toggle.addEventListener("click", () => show(toggle.getAttribute("aria-expanded") !== "true"));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && bar.classList.contains("is-open")) { show(false); toggle.focus(); }
  });
})();
