// Reference images read in the browser before generation (Builder slots, the Variations source image).

export const imageTypes = ["image/png", "image/jpeg", "image/webp"];
export const maxImageBytes = 20 * 1024 * 1024;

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
