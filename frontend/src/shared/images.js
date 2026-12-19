// Reference images read in the browser before generation (Builder slots, the Variations source image).

export const imageTypes = ["image/png", "image/jpeg", "image/webp"];
export const maxImageBytes = 20 * 1024 * 1024;

/**
 * The image a paste carries, or null. A paste into a text field that also carries text stays a text paste, so
 * copying text from a page with pictures still pastes the words.
 */
export function pastedImage(clipboard, target) {
  const editable = !!target && (target.isContentEditable || ["INPUT", "TEXTAREA"].includes(target.tagName));
  if (!clipboard || (editable && clipboard.getData("text/plain"))) return null;
  const file = [...(clipboard.files || [])].find((item) => imageTypes.includes(item.type));
  if (!file) return null;
  // Screenshots arrive as "image.png"; give them a name that says where they came from.
  return file.name && file.name !== "image.png" ? file
    : new File([file], `Pasted image ${new Date().toLocaleTimeString()}.png`, { type: file.type });
}

/** Read a chosen file as a data URL: { data, name }. Throws with a message the page can show. */
export async function readImageFile(file) {
  if (!imageTypes.includes(file.type) || file.size > maxImageBytes) {
    throw new Error("Choose a PNG, JPG, or WEBP image no larger than 20 MiB.");
  }
  const data = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Could not read this image."));
    reader.readAsDataURL(file);
  });
  return { data, name: file.name };
}
