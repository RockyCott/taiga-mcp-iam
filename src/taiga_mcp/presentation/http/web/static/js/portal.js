/* Progressive enhancements for Taiga MCP IAM's native forms and decorative artwork. */
(() => {
  "use strict";

  for (const scope of document.querySelectorAll("[data-lock]")) {
    const submits = Array.from(scope.querySelectorAll("[data-submit]"), (button) => {
      const label = button.querySelector("[data-button-label]");
      return { button, label, idleLabel: label.textContent };
    });

    scope.addEventListener("submit", (event) => {
      if (scope.dataset.busy) {
        event.preventDefault();
        return;
      }

      scope.dataset.busy = "true";
      for (const { button, label } of submits) {
        button.setAttribute("aria-disabled", "true");
        label.textContent = button.dataset.busyLabel;
      }
      const status = event.target.querySelector("[data-submit-status]");
      status.textContent = event.target.querySelector("[data-submit]").dataset.busyLabel;
    });

    window.addEventListener("pageshow", (event) => {
      if (!event.persisted) return;
      delete scope.dataset.busy;
      for (const { button, label, idleLabel } of submits) {
        button.removeAttribute("aria-disabled");
        label.textContent = idleLabel;
      }
      for (const status of scope.querySelectorAll("[data-submit-status]")) {
        status.textContent = "";
      }
    });
  }

  for (const field of document.querySelectorAll("[data-password]")) {
    const input = field.querySelector("input");
    const control = field.querySelector(".control");
    const caps = field.querySelector(".caps");
    const toggle = document.createElement("button");
    const label = "Mostrar " + field.querySelector("label").textContent.toLocaleLowerCase("es");

    toggle.type = "button";
    toggle.className = "button button-quiet visibility-toggle";
    toggle.setAttribute("aria-label", label);
    toggle.setAttribute("aria-controls", input.id);
    toggle.setAttribute("aria-pressed", "false");
    toggle.title = label;
    toggle.innerHTML = `<svg class="icon" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z"/>
      <circle cx="12" cy="12" r="2.5"/>
      <path class="eye-slash" d="m3 3 18 18"/>
    </svg>`;
    toggle.addEventListener("click", () => {
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      toggle.setAttribute("aria-pressed", String(reveal));
      toggle.title = reveal ? label.replace("Mostrar ", "Ocultar ") : label;
    });
    control.append(toggle);

    const reportCapsLock = (event) => {
      const active = event.getModifierState("CapsLock");
      if (active === !caps.hidden) return;
      caps.hidden = !active;
      caps.textContent = active ? "Caps Lock is on" : "";
    };
    input.addEventListener("keydown", reportCapsLock);
    input.addEventListener("keyup", reportCapsLock);
    input.addEventListener("blur", () => {
      caps.hidden = true;
      caps.textContent = "";
    });
  }

  const artwork = document.querySelector("[data-mouse-swarm]");
  if (!artwork) return;

  const motion = matchMedia(
    "(min-width: 48rem) and (hover: hover) and (pointer: fine) and " +
    "(prefers-reduced-motion: no-preference) and (forced-colors: none)"
  );
  let frame;
  let position;

  function resetPetals() {
    cancelAnimationFrame(frame);
    frame = undefined;
    artwork.style.removeProperty("--swarm-x");
    artwork.style.removeProperty("--swarm-y");
  }

  artwork.addEventListener("pointermove", (event) => {
    if (!motion.matches || event.pointerType !== "mouse" || navigator.connection?.saveData) return;
    position = { x: event.clientX, y: event.clientY };
    if (frame !== undefined) return;

    frame = requestAnimationFrame(() => {
      frame = undefined;
      const bounds = artwork.getBoundingClientRect();
      const x = Math.max(-1, Math.min(1, (position.x - bounds.left) / bounds.width * 2 - 1));
      const y = Math.max(-1, Math.min(1, (position.y - bounds.top) / bounds.height * 2 - 1));
      artwork.style.setProperty("--swarm-x", `${x * 10}px`);
      artwork.style.setProperty("--swarm-y", `${y * 10}px`);
    });
  });
  artwork.addEventListener("pointerleave", resetPetals);
  artwork.addEventListener("pointercancel", resetPetals);
  motion.addEventListener("change", resetPetals);
})();
