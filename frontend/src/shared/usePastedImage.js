import { useEffect, useEffectEvent } from "react";
import { pastedImage } from "./images.js";

/** While ``active``, an image pasted anywhere on the page (a screenshot, a copied picture) goes to ``onImage``. */
export function usePastedImage(active, onImage) {
  const receive = useEffectEvent((file) => onImage(file));
  useEffect(() => {
    if (!active) return undefined;
    function paste(event) {
      const file = pastedImage(event.clipboardData, event.target);
      if (!file) return;
      event.preventDefault();
      receive(file);
    }
    window.addEventListener("paste", paste);
    return () => window.removeEventListener("paste", paste);
  }, [active]);
}
