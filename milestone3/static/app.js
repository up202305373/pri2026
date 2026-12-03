// Click a result card to reveal the complete review text.
document.querySelectorAll(".result.has-more").forEach((card) => {
  const button = card.querySelector(".expand");
  const full = card.querySelector(".review-full");
  const snippet = card.querySelector(".review-snippet");
  const label = button && button.querySelector("span");
  if (!button || !full) return;

  const toggle = () => {
    const open = full.hidden;
    full.hidden = !open;
    card.classList.toggle("is-open", open);
    button.setAttribute("aria-expanded", String(open));
    if (snippet) snippet.hidden = open;
    if (label) label.textContent = open ? "Show less" : "Show full review";
  };

  card.addEventListener("click", (event) => {
    if (event.target.closest("a")) return;
    // Do not toggle when the click finished a text selection.
    if (window.getSelection().toString()) return;
    toggle();
  });
});
