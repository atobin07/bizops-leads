/* Cross-dashboard navigation. After deployment the three URLs are filled in
   here (identical file in each repo) so the top-nav links to the sibling apps.
   Until then, unresolved links fall back to "#". */
window.BIZOPS_LINKS = {
  pipeline: "",
  leads: "",
  kpi: "",
};
(function () {
  document.querySelectorAll(".nav a[data-x]").forEach((a) => {
    const url = window.BIZOPS_LINKS[a.dataset.x];
    if (url) { a.href = url; } else { a.setAttribute("aria-disabled", "true"); a.style.opacity = ".55"; }
  });
})();
