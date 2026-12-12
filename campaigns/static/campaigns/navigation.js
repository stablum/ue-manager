const menu = document.querySelector(".menu-toggle");
if (menu) {
  const sidebar = menu.closest(".sidebar");
  const editions = sidebar.querySelector(".edition-list");
  const mobile = window.matchMedia("(max-width: 760px)");

  function setExpanded(expanded) {
    menu.setAttribute("aria-expanded", String(expanded));
    if (!expanded && editions) editions.open = false;
  }

  menu.hidden = false;
  setExpanded(!mobile.matches);
  mobile.addEventListener("change", () => setExpanded(!mobile.matches));
  menu.addEventListener("click", () => setExpanded(menu.getAttribute("aria-expanded") !== "true"));
  document.addEventListener("click", event => {
    if (editions && !editions.contains(event.target)) editions.open = false;
    if (mobile.matches && !sidebar.contains(event.target)) setExpanded(false);
  });
  sidebar.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    if (editions?.open) {
      editions.open = false;
      editions.querySelector("summary").focus();
    } else if (mobile.matches) {
      setExpanded(false);
      menu.focus();
    }
  });
}
