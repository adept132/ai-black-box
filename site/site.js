"use strict";
const tabs = document.querySelector(".switch");
if (tabs) {
  const screen = document.getElementById("screen");
  tabs.hidden = false;
  for (const button of tabs.querySelectorAll("button")) {
    button.addEventListener("click", () => {
      for (const choice of tabs.children)
        choice.setAttribute("aria-pressed", String(button === choice));
      screen.src = button.dataset.src;
      screen.alt = button.textContent;
    });
  }
}
