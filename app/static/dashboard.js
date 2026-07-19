document.addEventListener("DOMContentLoaded", () => {
  const selector = document.querySelector("#broadband-selector");
  if (!selector) return;

  selector.addEventListener("change", () => {
    htmx.ajax("GET", `/api/broadbands/${encodeURIComponent(selector.value)}/timeline`, {
      target: "#timeline-panel",
      swap: "outerHTML",
    });
  });
});
